import math
from dataclasses import dataclass

import numpy as np
import torch

from . import benchmark, financial_core
from .train import apply_reader, average_error, linear_reader, mask_bank, neutralize, weights_for


def as_tensor(x, device, dtype=torch.float64):
    return torch.as_tensor(x, device=device, dtype=dtype)


@dataclass
class Arm:
    recipe: str
    key: str
    seed: int
    draw: int
    matrix: np.ndarray
    model: torch.nn.Module | None = None
    fp: str = "FP32"

    @property
    def linear(self):
        return self.model is None or self.recipe.startswith("L_")

    @property
    def effective_map(self):
        if self.model is None:
            return self.matrix
        if self.linear:
            return self.model.online.weight.detach().cpu().double().numpy() @ self.matrix
        return None


def baseline_arms(train, p, d, panel, generator):
    """Produce both spectral references and four fixed draws per randomized family."""
    residual = benchmark.residual_map(*benchmark.preprocessor(train))
    for draw in range(4):
        seed = 120001 + draw + 10 * panel
        if generator == "G":
            maps = benchmark.baselines(train, d, random_seed=seed)
        else:
            maps = financial_core.baseline_maps(train, residual, d, seed=seed)
            maps["PCA_SPREAD_q"] = maps.pop("PCA_SPREAD")
            maps["RANDOM_WHITE_q"] = maps.pop("RANDOM_WHITE")
        for recipe, matrix in maps.items():
            if draw and not recipe.startswith("RANDOM"):
                continue
            yield Arm(recipe, f"{generator}_p{p}_d{d}_panel{panel}_{recipe}_{draw}", seed, draw, matrix)


class FrozenArm:
    def __init__(self, arm, train, device, orientation=False, sign=False):
        self.arm = arm
        self.device = torch.device(device)
        self.model = arm.model
        linear = arm.effective_map
        self.matrix = as_tensor(linear if arm.linear else arm.matrix, self.device)
        self.sign = sign
        latent = self.latent(as_tensor(train, self.device)).cpu().numpy()
        self.geometry = geometry(latent)
        center, white = benchmark.fit_whitener(latent)
        if orientation:
            _, axes = np.linalg.eigh(np.cov(latent, rowvar=False))
            axes = axes[:, ::-1].copy()
            signs = np.sign(axes[np.argmax(np.abs(axes), axis=0), np.arange(len(center))])
            white = white @ (axes * signs)
        self.center = as_tensor(np.zeros_like(center) if sign else center, self.device)
        self.white = as_tensor(white, self.device)
        if self.arm.linear:
            self.white_matrix = self.matrix.T @ self.white
            self.white_center = self.center @ self.white

    @torch.inference_mode()
    def latent(self, raw):
        """Extract full odd features from raw rows and preserve leading dimensions."""
        if self.arm.linear:
            return raw @ self.matrix.T
        b = 256 if self.arm.recipe.startswith("T_") else 8192
        flat = raw.flatten(0, -2)
        values = []
        with torch.autocast(self.device.type, dtype=torch.bfloat16, enabled=self.arm.fp == "BF16" and self.device.type == "cuda"):
            for block in flat.split(b):
                values.append(self.model.encode_full((block @ self.matrix.T).float()).double())
        latent = torch.cat(values)
        return latent.reshape(*raw.shape[:-1], latent.shape[-1])

    @torch.inference_mode()
    def features(self, raw, ties=None):
        """Use frozen TRAIN whitening and deterministic preassigned tie bits if signed."""
        if self.arm.linear:
            y = raw @ self.white_matrix - self.white_center
        else:
            y = (self.latent(raw) - self.center) @ self.white
        if self.sign:
            if ties is None or ties.shape != y.shape:
                raise ValueError("a common fair tie array is required for SIGN")
            y = torch.where(y == 0, ties, y.sign())
        return y


class FullScan:
    def __init__(self, horizon, d, device, alpha=benchmark.ALPHA):
        self.device = torch.device(device)
        self.horizon = horizon
        self.d = d
        if self.device.type == "cuda":
            steps = torch.arange(horizon, device=device)
            lengths = steps[:, None] - steps[None, :] + 1
            s2 = 2 * math.log(horizon / alpha) / (horizon * d)
            arg = lengths.clamp_min(1).double() * s2
            self.cost = (-.5 * d * torch.log1p(arg)).masked_fill(lengths < 1, -torch.inf)
            self.weight = .5 * s2 / (1 + arg)
        self.alpha = alpha

    @torch.inference_mode()
    def __call__(self, y):
        if y.ndim != 3 or y.shape[1:] != (self.horizon, self.d):
            raise ValueError(f"FULL shape mismatch: {y.shape}")
        if self.device.type == "cpu":
            return benchmark.scan(y.numpy(), self.alpha)
        prefix = torch.nn.functional.pad(y.cumsum(1), (0, 0, 1, 0))
        head, tail = prefix[:, 1:], prefix[:, :-1]
        power = prefix.square().sum(-1)
        gram = power[:, 1:, None] + power[:, None, :-1]
        gram.baddbmm_(head, tail.transpose(1, 2), alpha=-2.).clamp_min_(0.)
        return gram.mul_(self.weight).add_(self.cost).amax(2).cpu().numpy()


def geometry(latent):
    """Summarize numerical rank and spectrum of an unwhitened latent."""
    centered = latent - latent.mean(0)
    singular = np.linalg.svd(centered, compute_uv=False)
    eigenvalues = singular**2
    total = eigenvalues.sum()
    if not np.isfinite(total) or total <= 0:
        raise ValueError("constant or nonfinite latent")
    prob = singular[singular > 0] / singular.sum()
    return {"d_eff": int((eigenvalues > eigenvalues[0] * 1e-12).sum()),
            "pr": float(total**2 / (eigenvalues**2).sum()),
            "rankme": float(np.exp(-(prob * np.log(prob)).sum())),
            "condition": float(eigenvalues[0] / eigenvalues[-1]) if eigenvalues[-1] > 0 else None,
            "var_min": float(eigenvalues[-1] / (len(latent) - 1)),
            "var_max": float(eigenvalues[0] / (len(latent) - 1))}


def additivity(frozen, rows):
    """Measure deviation from additivity and oddness on disjoint normal row pairs."""
    a, b = [as_tensor(chunk, frozen.device) for chunk in np.split(rows[:512], 2)]
    za = frozen.latent(a)
    zb = frozen.latent(b)
    residual = frozen.latent(a + b) - za - zb
    odd = frozen.latent(-a) + za
    return {"nonlinearity": float((residual.norm() / (za + zb).norm()).cpu()),
            "odd_error": float((odd.norm() / za.norm()).cpu())}


@torch.inference_mode()
def prediction_diagnostics(spec, model, train, reference, valid, anchors):
    """Score held-out prediction against TRAIN/PROBE centroids and latent controls."""
    device = next(model.parameters()).device
    scale, loading = benchmark.preprocessor(train)
    loading = as_tensor(loading, device, torch.float32)
    x_train, x_ref, x_valid = [as_tensor(rows / scale, device, torch.float32) for rows in (train, reference, valid)]
    mask_table = as_tensor(mask_bank(spec), device, torch.bool)
    target_anchor = anchors["target"].to(device)
    output = []
    moments = weights_for(x_train) if spec.recipe == "L_ANALYTIC" else None
    for domain, bank, fit_rows in (("seen", mask_table[:8], x_train), ("unseen", mask_table[64:], x_ref)):
        values = []
        spectra = []
        for slot, mask in enumerate(bank):
            start = 64 * slot
            m = mask.expand(64, -1)
            observed = neutralize(x_valid[start:start + 64], loading, m)
            reference = neutralize(fit_rows[start:start + 64], loading, m)
            z = model.context(observed, m)
            raw_context = z.float().cpu().numpy().astype(np.float64)
            if np.isfinite(raw_context).all() and np.any(raw_context != raw_context[:1]):
                spectra.append(geometry(raw_context))
            else:
                spectra.append(dict(d_eff=0, pr=0., rankme=0.))
            target = model.targets(observed, m)
            center = model.targets(reference, m).mean(0)
            if moments:
                slopes, offsets, _ = linear_reader(model, *moments, loading, mask[None])
                p = apply_reader(z, slopes, offsets)
                shuffle = apply_reader(z.roll(1, 0), slopes, offsets)
                zero = offsets.expand_as(p)
            else:
                p = model.predict(z, m)
                shuffle = model.predict(z.roll(1, 0), m)
                zero = model.predict(torch.zeros_like(z), m)
            values.append([float(average_error(((v - target) / target_anchor).square(), m))
                           for v in (p, center, shuffle, zero)] + [float(average_error((p - target).square(), m))])
        risk, baseline, shuffle, zero, raw = np.mean(values, axis=0)
        output.append(dict(config_id=spec.key, recipe=spec.recipe, panel=spec.panel, seed=spec.seed, step=spec.steps,
                           cohort="VALID", mask_domain=domain, risk_model=risk, risk_id=baseline, risk_shuffle=shuffle,
                           risk_zero=zero, risk_mask_only=zero, raw_mse=raw, score=1 - risk / baseline if baseline > 0 else None,
                           context_d_eff_min=min(row["d_eff"] for row in spectra),
                           context_pr_mean=np.mean([row["pr"] for row in spectra]),
                           context_rankme_mean=np.mean([row["rankme"] for row in spectra]),
                           target_kind="TOKEN_EMA" if spec.recipe.startswith("T_") else "GLOBAL_EMA"))
    return output

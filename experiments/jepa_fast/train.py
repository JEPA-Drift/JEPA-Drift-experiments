import math
import subprocess
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch

from . import benchmark
from .dense import Dense

SIG_RECIPE = "RMLP_GATE_SIG"
SIG_WEIGHT = .5


@dataclass(frozen=True)
class FitSpec:
    generator: str
    panel: int
    recipe: str
    p: int
    n_train: int
    seed: int = 101
    d: int = 8
    steps: int = 800
    batch: int = 128
    geometry: str = "native"

    @property
    def key(self):
        return f"{self.generator}_{self.geometry}_p{self.p}_d{self.d}_n{self.n_train}_panel{self.panel}_{self.recipe}_s{self.seed}_u{self.steps}_b{self.batch}"


def make_model(spec):
    """Initialize an isolated seed on CPU before placing a model on its device."""
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(spec.seed)
        if spec.recipe.startswith("T_"):
            from .attention import Attention

            return Attention(spec.recipe, spec.p, spec.d)
        return Dense("RMLP_GATE" if spec.recipe == SIG_RECIPE else spec.recipe, spec.p, spec.d)


def seeded(spec, role, seed):
    """Key the bank and update samples without depending on process order."""
    generator = ("G", "F1_SYNTH_PARAM", "F2_SBOOT_SYNTH").index(spec.generator)
    return np.random.default_rng(np.random.SeedSequence([2026121803, generator, spec.p, spec.panel, role, seed]))


def mask_bank(spec):
    """Build eight fixed-cardinality and 56 variable-cardinality training masks."""
    rng = seeded(spec, 0, 0)
    fixed = math.floor(.4 * spec.p)
    low, high = math.ceil(.3 * spec.p), math.floor(.5 * spec.p)
    sizes = [fixed] * 8 + list(rng.integers(low, high + 1, 56)) + [fixed] * 16
    if any(not 0 < size < spec.p or count > math.comb(spec.p, size) for size, count in Counter(sizes).items()):
        raise ValueError(f"not enough distinct masks for p={spec.p}")
    used = set()
    masks = np.zeros((len(sizes), spec.p), dtype=bool)
    for row, size in zip(masks, sizes, strict=True):
        ids = tuple(sorted(rng.choice(spec.p, size, replace=False)))
        while ids in used:
            ids = tuple(sorted(rng.choice(spec.p, size, replace=False)))
        used.add(ids)
        row[list(ids)] = True
    return masks


def neutralize(standardized, loading, hidden=None):
    """Remove a factor estimated solely from visible standardized coordinates."""
    if hidden is None:
        return standardized - ((standardized @ loading) / (loading.square().sum() + .001))[..., None] * loading
    visible = loading * ~hidden
    contribution = standardized.masked_fill(hidden, 0) * visible
    factor = contribution.sum(-1, keepdim=True) / ((visible * loading).sum(-1, keepdim=True) + .001)
    return standardized - factor * loading


def linear_reader(model, covariance, center, loading, group_masks):
    """Fit detached conditional slopes and intercepts from TRAIN moments."""
    with torch.no_grad():
        hidden = group_masks[:, None, :]
        loading = loading.to(covariance.dtype)
        visible = loading * ~hidden
        factor = visible / ((visible * loading).sum(-1, keepdim=True) + .001)
        online = model.online.weight.to(covariance.dtype) * ~hidden
        target = model.target.weight.to(covariance.dtype) * hidden
        online = online - (online @ loading)[..., None] * factor
        target = target - (target @ loading)[..., None] * factor
        sc = covariance @ online.mT
        gram = online @ sc
        cross = target @ sc
        d = gram.shape[-1]
        scale = gram.diagonal(dim1=-2, dim2=-1).mean(-1)[:, None, None]
        eye = torch.eye(d, dtype=gram.dtype, device=gram.device)
        for ridge in (0., 1e-6, 1e-4):
            slope, info = torch.linalg.solve_ex(gram + (ridge * scale) * eye, cross.mT)
            if bool(((info == 0).all() & torch.isfinite(slope).all()).item()):
                break
        else:
            raise FloatingPointError("conditional TRAIN regression is singular")
        slope = slope.mT
        offset = target @ center - (slope @ (online @ center)[..., None]).squeeze(-1)
    return slope.float(), offset.float(), ridge


def vicreg(z):
    """Return the anchored variance and off-diagonal covariance terms."""
    z = z.float() - z.float().mean(0)
    covariance = z.T @ z / (len(z) - 1)
    deviation = covariance.diag()
    variance = (1 - (deviation + 1e-4).sqrt()).relu().mean()
    off_diagonal = (covariance - deviation.diag()).square().sum() / len(deviation)
    return variance + .4 * off_diagonal


def sliced_cf(z, directions):
    """Compute an independently implemented sliced Epps–Pulley regularizer."""
    unit = torch.nn.functional.normalize(directions.float(), dim=0)
    knots = torch.linspace(0, 5, 17, dtype=torch.float32, device=z.device)
    gaussian = (-.5 * knots.square()).exp()
    phase = (z.float() @ unit)[..., None] * knots
    error = (phase.cos().mean(0) - gaussian).square() + phase.sin().mean(0).square()
    return 64 * torch.trapezoid(error * gaussian, knots, dim=-1).mean()


def anchor(variances):
    sd = variances.float().mean(0).clamp_min(0).sqrt()
    positive = sd[sd > 0]
    if not len(positive) or not bool(torch.isfinite(sd).all()):
        raise FloatingPointError("degenerate anchor")
    return sd.clamp_min((.05 * positive.median()).clamp_min(1e-6))


@torch.no_grad()
def fit_anchors(model, standardized, loading, bank, token):
    """Pool variances within 64 equally sized TRAIN mask strata."""
    hidden = bank[:64, None].expand(-1, 8, -1).flatten(0, 1)
    batch = standardized[:512]
    if len(batch) != len(hidden):
        raise ValueError("512 rows required to fit the anchors")
    masked = neutralize(batch, loading, hidden)
    context_var, target_var, full = [], [], []
    for x, raw, m in zip(masked.split(64), batch.split(64), hidden.split(64), strict=True):
        context = model.context(x, m).unflatten(0, (-1, 8))
        target = model.targets(x, m).unflatten(0, (-1, 8))
        pooled = target.var(dim=1)
        target_var.append(pooled[m[::8]] if token else pooled)
        context_var.append(context.var(dim=1))
        full.append(model.encode_full(neutralize(raw, loading)))
    return {
        "context": anchor(torch.cat(context_var)),
        "target": anchor(torch.cat(target_var)),
        "full": anchor(torch.cat(full).var(0, keepdim=True)),
    }


def average_error(error, mask):
    """Average by day, weighting available target tokens equally within each day."""
    return error.mean() if error.ndim == 2 else ((error.mean(-1) * mask).sum(-1) / mask.sum(-1)).mean()


def apply_reader(z, slopes, offsets):
    return (z.unflatten(0, (len(slopes), -1)).float() @ slopes.mT + offsets[:, None]).flatten(0, 1)


def weights_for(standardized):
    batch = standardized.double()
    mean = batch.mean(0)
    centered = batch - mean
    return centered.T @ centered / (len(batch) - 1), mean


def one_update(model, x, mask_groups, loading, anchors, moments, token, amp, sig_directions=None):
    group_size = len(x) // len(mask_groups)
    hidden = mask_groups.repeat_interleave(group_size, dim=0)
    masked = neutralize(x, loading, hidden)
    reader = linear_reader(model, *moments, loading, mask_groups) if moments else None
    with torch.autocast(x.device.type, dtype=torch.bfloat16, enabled=amp):
        context = model.context(masked, hidden)
        target = model.targets(masked, hidden)
        pred = apply_reader(context, *reader[:2]) if reader else model.predict(context, hidden)
        full = model.encode_full(neutralize(x, loading))
        auxiliary = model.online_targets(masked[:group_size], hidden[:group_size])
    scaled_aux = auxiliary.float() / anchors["target"]
    if token:
        scaled_aux = scaled_aux[:, mask_groups[0]]
        scaled_aux = (scaled_aux - scaled_aux.mean(0)).flatten(0, 1)
    pred_loss = average_error(((pred.float() - target.float()) / anchors["target"]).square(), hidden)
    views = (context[:group_size] / anchors["context"], full / anchors["full"], scaled_aux)
    if sig_directions is None:
        reg = sum(vicreg(view) for view in views) / len(views)
    else:
        reg = SIG_WEIGHT * sum(sliced_cf(view, sig_directions) for view in views) / len(views)
    return pred_loss + reg, pred_loss, reg, (reader[2] if reader else 0.)


def cohort_rows(spec, role, n):
    """Get independent synthetic daily TRAIN or diagnostic rows."""
    if spec.generator == "G":
        return benchmark.rows(spec.panel, role, n)
    from .financial_run import Source

    return Source(spec.generator, spec.p, spec.panel, spec.geometry).rows(role, n)


def checkpoint_path(root, spec):
    return Path(root) / "checkpoints" / f"{spec.key}.pt"


def load_model(root, spec, device):
    """Load a compatible local state_dict and its training metadata."""
    saved = torch.load(checkpoint_path(root, spec), weights_only=True, map_location="cpu")
    if saved["spec"] != asdict(spec):
        raise ValueError("local checkpoint configuration mismatch")
    model = make_model(spec).to(device)
    model.load_state_dict(saved["model"])
    return model.eval(), saved


def gpu_sample():
    """Take one local utilization sample during a CUDA fit."""
    try:
        summary = subprocess.check_output(["nvidia-smi", "--id=0", "--query-gpu=utilization.gpu,memory.used",
                                           "--format=csv,noheader,nounits"], text=True, timeout=3).strip()
        utilization, mib = map(int, summary.split(","))
        return utilization, mib
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, None


def fit(spec, root, device="cpu", precision="FP32", profile=False):
    """Train a complete, restartable configuration on its normal TRAIN rows only."""
    path = None if profile else checkpoint_path(root, spec)
    if path is not None and path.exists():
        _, saved = load_model(root, spec, "cpu")
        return saved["metadata"]
    if spec.batch % 4 or not 1 <= spec.steps or not 8 <= spec.batch <= spec.n_train:
        raise ValueError("invalid training schedule")
    torch.set_num_threads(1)
    torch.set_float32_matmul_precision("highest")
    wall0, cpu0 = time.perf_counter(), time.process_time()
    amp = device.startswith("cuda") and precision == "BF16"
    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats(device)
    train = cohort_rows(spec, "TRAIN", spec.n_train)
    scale, pc1 = benchmark.preprocessor(train)
    x = torch.as_tensor(train / scale, dtype=torch.float32, device=device)
    loading = torch.as_tensor(pc1, dtype=torch.float32, device=device)
    bank = torch.as_tensor(mask_bank(spec), device=device)
    model = make_model(spec).to(device)
    token = spec.recipe.startswith("T_")
    moments = weights_for(x) if spec.recipe == "L_ANALYTIC" else None
    anchors = fit_anchors(model, x, loading, bank, token)
    names = [(name, param) for name, param in model.named_parameters() if param.requires_grad]
    optim = torch.optim.AdamW([
        {"params": [param for _, param in names if param.ndim > 1]},
        {"params": [param for _, param in names if param.ndim <= 1], "weight_decay": 0},
    ], lr=3e-4, weight_decay=.01)
    rng = seeded(spec, 1, spec.seed)
    sig_rng = seeded(spec, 2, spec.seed) if spec.recipe == SIG_RECIPE else None
    if device.startswith("cuda"):
        torch.cuda.synchronize(device)
    start_updates = time.perf_counter()
    max_ridge = 0.
    utilization, busy_memory = None, None
    for step in range(spec.steps):
        indices = torch.as_tensor(rng.choice(spec.n_train, spec.batch, replace=False), device=device)
        slots = torch.as_tensor(rng.choice(64, 4, replace=False), device=device)
        optim.zero_grad(set_to_none=True)
        directions = torch.as_tensor(sig_rng.standard_normal((spec.d, 64)), device=device) if sig_rng else None
        loss, pred, reg, ridge = one_update(model, x[indices], bank[slots], loading, anchors, moments, token, amp, directions)
        loss.backward()
        optim.step()
        schedule = max(3200 if spec.generator == "G" else 800, spec.steps)
        beta = .9995 - (.9995 - .996) * .5 * (1 + math.cos(math.pi * step / max(schedule - 1, 1)))
        model.ema_update(beta)
        max_ridge = max(max_ridge, ridge)
        if device.startswith("cuda") and not profile and step + 1 == spec.steps // 2:
            utilization, busy_memory = gpu_sample()
        if (step + 1) % 100 == 0 or step + 1 == spec.steps:
            if not bool(torch.isfinite(loss)):
                raise FloatingPointError(f"nonfinite loss at update {step + 1}")
    if device.startswith("cuda"):
        torch.cuda.synchronize(device)
    update_seconds = time.perf_counter() - start_updates
    metadata = dict(asdict(spec), config_id=spec.key, status="COMPLETE", reason="",
                    h=32 if token else (64 if spec.recipe.startswith("RMLP_") else 0), depth=1 if token else 0,
                    mask_scheme="64_STRATIFIED_4_PER_BATCH", loss_kind="EMA_SIG_ADAPTATION" if sig_rng else "EMA_VIC",
                    lambda_cov=0 if sig_rng else .4, lambda_sig=SIG_WEIGHT if sig_rng else 0, ema_start=.996, ema_end=beta,
                    params=sum(param.numel() for _, param in names), device=device,
                    precision="BF16" if amp else "FP32", wall_s=time.perf_counter() - wall0,
                    cpu_s=time.process_time() - cpu0, update_s=update_seconds, updates_per_s=spec.steps / update_seconds,
                    peak_mem=torch.cuda.max_memory_allocated(device) if device.startswith("cuda") else None,
                    gpu_util_mid_pct=utilization, gpu_used_mid_mib=busy_memory,
                    loss=float(loss.detach().cpu()), prediction_loss=float(pred.detach().cpu()),
                    regularization=float(reg.detach().cpu()), reader_ridge=max_ridge)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        torch.save({"spec": asdict(spec), "model": model.state_dict(), "metadata": metadata,
                    "anchors": {key: value.cpu() for key, value in anchors.items()}}, tmp)
        tmp.replace(path)
    return metadata

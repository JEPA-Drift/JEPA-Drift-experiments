import copy
import hashlib
import json
import math
import time
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import torch
from torch import nn

from jepadrift.jepa import ca_tjepa, gaussian_adapter as legacy


MODEL = {"d_model": 64, "heads": 4, "layers": 3, "ffn": 256, "d": 8, "pred_hidden": 128}
D = MODEL["d"]
BANK_SIZE = 8
PASS, FAIL, INCONCLUSIVE, NOT_EVALUABLE = "PASS", "FAIL", "INCONCLUSIVE", "NOT_EVALUABLE"
Z95 = 1.6448536269514722


class NotGranted(ValueError):
    code = "NOT_GRANTED"


class BlockedIntegrity(ValueError):
    code = "BLOCKED_INTEGRITY"


class AnchorDegenerate(ValueError):
    code = "ANCHOR_DEGENERATE"


class Bank(NamedTuple):
    masks: np.ndarray
    train_slots: np.ndarray


class Space(NamedTuple):
    a: np.ndarray
    floor: float
    sd: np.ndarray
    var_init: np.ndarray
    means: np.ndarray
    counts: np.ndarray


class Anchors(NamedTuple):
    digest: str
    spaces: MappingProxyType
    bank: Bank
    prep: tuple
    recipe: str
    init_sha: str
    train_sha: str
    days: int


class Selection(NamedTuple):
    best_epoch: int | None = None
    best_score: float = -math.inf
    first: int | None = None
    stale: int = 0


class GlobalRecipe(nn.Module):
    def __init__(self, n, recipe):
        super().__init__()
        self.online = (nn.Linear(n, D, bias=False) if recipe == "G1" else
                       nn.Sequential(nn.Linear(n, 64), nn.GELU(), nn.Linear(64, 64), nn.GELU(), nn.Linear(64, D)))
        self.target = copy.deepcopy(self.online).requires_grad_(False)
        self.A = nn.Parameter(torch.zeros(D, D))
        self.B = nn.Parameter(torch.zeros(D, n))

    def predict(self, latent, mask):
        return latent + latent @ self.A.T + mask.to(latent.dtype) @ self.B.T


def _device(device):
    try:
        permitted = isinstance(device, (str, torch.device)) and torch.device(device) == torch.device("cpu")
    except (RuntimeError, ValueError):
        permitted = False
    if not permitted:
        raise NotGranted(f"explicit CPU route required, got {device!r}")


def build(recipe, n, words, *, device):
    _device(device)
    if type(n) is not int or n not in legacy.N_SUPPORTED:
        raise ValueError(f"unsupported panel width: {n!r}")
    if recipe in ("L0", "T1"):
        model = legacy.build_network(dict(MODEL), words)
    elif recipe in ("G1", "G2"):
        generator = torch.Generator()
        generator.manual_seed(int(np.random.SeedSequence(legacy._words(words)).generate_state(1, dtype=np.uint64)[0]))
        with torch.random.fork_rng(devices=[]):
            model = GlobalRecipe(n, recipe)
        with torch.no_grad():
            for parameter in model.online.parameters():
                if parameter.ndim == 1:
                    parameter.zero_()
                else:
                    nn.init.trunc_normal_(parameter, std=.02, a=-.04, b=.04, generator=generator)
            model.target.load_state_dict(model.online.state_dict())
    else:
        raise NotGranted(f"unknown recipe {recipe!r}")
    model.jr_recipe = recipe
    return model


def _bank(bank, n, days):
    masks, slots = np.asarray(bank.masks), np.asarray(bank.train_slots)
    if (masks.dtype != bool or masks.shape != (BANK_SIZE, n) or np.any(masks.sum(1) == 0)
            or np.any(masks.sum(1) == n) or len(np.unique(masks, axis=0)) != BANK_SIZE
            or slots.shape != (days,) or slots.dtype.kind not in "iu" or np.any(slots < 0)
            or np.any(slots >= BANK_SIZE)):
        raise ValueError("invalid fixed mask bank or TRAIN slots")
    return Bank(masks, slots)


def _masks(mask, shape):
    value = np.asarray(mask)
    if value.dtype != bool or value.shape not in (shape, shape[1:]):
        raise ValueError("invalid observation masks")
    value = np.broadcast_to(value, shape)
    if not np.all(value.any(1) & (~value).any(1)):
        raise ValueError("empty visible or masked side")
    return torch.tensor(value, dtype=torch.bool)


def _inputs(model, x, prep):
    standardized = legacy.standardize(x, *prep)
    dtype = next(model.parameters()).dtype
    if dtype == torch.float32:
        return legacy.as_tensors(standardized, prep[1])
    n = standardized.shape[1]
    ids = torch.tensor(legacy.id4(n), dtype=dtype).expand(len(x), n, ca_tjepa.N_CHARS)
    return (torch.tensor(standardized, dtype=dtype), ids, torch.tensor(prep[1], dtype=dtype),
            torch.ones(standardized.shape, dtype=torch.bool))


def _encode(model, features, keep):
    if isinstance(model, GlobalRecipe):
        return model.online(features[..., 0].masked_fill(~keep, 0.))
    return model.summary(features, keep)[1]


def _predict(model, latent, ids, mask):
    if isinstance(model, GlobalRecipe):
        return model.predict(latent, mask)
    return model.predict(latent, ids)


def _masked_views(model, batch, mask):
    u, ids, loading, present = batch
    visible = ~mask
    features, factor = ca_tjepa.features(u, ids, loading, visible, legacy.LAMBDA_F)
    z = _encode(model, features, visible)
    with torch.no_grad():
        if isinstance(model, GlobalRecipe):
            target = model.target(features[..., 0].masked_fill(visible, 0.))
        else:
            target = model.target(features, present)
    return z, target, factor


def odd_even64(gp, gm):
    plus, minus = gp.double(), gm.double()
    return (plus - minus) * .5, (plus + minus) * .5


def _full(model, batch):
    u, ids, b, keep = batch
    plus, factor = ca_tjepa.features(u, ids, b, keep, legacy.LAMBDA_F)
    minus, _ = ca_tjepa.features(-u, ids, b, keep, legacy.LAMBDA_F)
    odd, even = odd_even64(_encode(model, plus, keep), _encode(model, minus, keep))
    return odd, even, factor


@torch.no_grad()
def extract(model, x, prep, *, mode, mask=None, batch_days=64):
    if type(batch_days) is not int or batch_days < 1:
        raise ValueError("batch_days must be positive")
    if mode == "full" and mask is not None:
        raise ValueError("full extraction does not accept a mask")
    if mode not in ("full", "context", "target") or (mode != "full" and mask is None):
        raise ValueError("unsupported extraction view")
    if mode == "full" and model.jr_recipe == "L0":
        odd, even, factor = legacy.extract(model, x, *prep, batch_size=batch_days)
        return {"odd": odd, "even": even, "f": factor}
    u, ids, b, keep = _inputs(model, x, prep)
    masked = None if mode == "full" else _masks(mask, u.shape)
    keys = {"full": ("odd", "even", "f"), "context": ("z", "f_v"), "target": ("y",)}[mode]
    results = {key: [] for key in keys}
    for lo in range(0, len(x), batch_days):
        part = slice(lo, lo + batch_days)
        batch = u[part], ids[part], b, keep[part]
        if mode == "full":
            values = _full(model, batch)
        else:
            features, factor = ca_tjepa.features(batch[0], batch[1], b, ~masked[part], legacy.LAMBDA_F)
            if mode == "context":
                values = (_encode(model, features, ~masked[part]), factor)
            elif isinstance(model, GlobalRecipe):
                values = (model.target(features[..., 0].masked_fill(~masked[part], 0.)),)
            else:
                values = (model.target(features, batch[3]),)
        for key, value in zip(keys, values, strict=True):
            results[key].append(value.double().numpy())
    out = {key: np.concatenate(parts) for key, parts in results.items()}
    if not all(np.isfinite(v).all() for v in out.values()):
        raise BlockedIntegrity("nonfinite model output")
    return out


def _sealed(array):
    frozen = np.array(array, copy=True)
    frozen.flags.writeable = False
    return frozen


def _digest(*items):
    digest = hashlib.sha256()
    for item in items:
        if isinstance(item, np.ndarray):
            digest.update(json.dumps((item.dtype.str, item.shape), separators=(",", ":")).encode())
            digest.update(np.ascontiguousarray(item).tobytes())
        else:
            digest.update(json.dumps(item, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
        digest.update(b"\0")
    return digest.hexdigest()


def _state_sha(model):
    items = model.state_dict()
    return _digest(list(items), *(v.detach().numpy() for v in items.values()))


def _pool(rows, used, slots, groups):
    counts, means, group_scales = [], [], []
    sum_sq, dof = np.zeros(rows.shape[1:]), np.zeros(rows.shape[1:], dtype=np.int64)
    for slot in range(groups):
        block, mask = rows[slots == slot], used[slots == slot]
        count = mask.sum(0)
        divisor = np.maximum(1, count)
        mean = np.where(mask, block, 0.).sum(0) / divisor
        mean += np.where(mask, block - mean, 0.).sum(0) / divisor
        residual = np.where(mask, block - mean, 0.)
        squared = (residual ** 2).sum(0)
        sum_sq += np.where(count >= 2, squared, 0.)
        dof += np.maximum(count - 1, 0)
        counts.append(count)
        means.append(mean)
        group_scales.append(np.sqrt(squared[count >= 2] / (count[count >= 2] - 1)))
    variance = np.divide(sum_sq, dof, out=np.zeros_like(sum_sq), where=dof > 0)
    return variance, np.stack(means), np.stack(counts), np.concatenate(group_scales)


def _space(rows, mask, slots, groups, name):
    variance, means, counts, _ = _pool(rows, mask, slots, groups)
    sd = np.sqrt(variance)
    positive = sd[sd > 0]
    if not len(positive) or not np.isfinite(variance).all():
        raise AnchorDegenerate(f"no stable TRAIN scale for {name}")
    floor = max(1e-6, .05 * float(np.median(positive)))
    return Space(_sealed(np.maximum(sd, floor)), floor, _sealed(sd), _sealed(variance), _sealed(means),
                 _sealed(counts))


def _anchor_digest(recipe, days, bank, prep, init_sha, train_sha, spaces):
    return _digest(recipe, days, *bank, *prep, init_sha, train_sha, list(spaces),
                   *(v for space in spaces.values() for v in space))


@torch.no_grad()
def fit_anchors(model, train, bank, prep):
    bank = _bank(bank, train.shape[1], len(train))
    days = min(512, len(train))
    masks = Bank(_sealed(bank.masks), _sealed(bank.train_slots[:days]))
    prep = tuple(_sealed(v) for v in prep)
    x = train[:days]
    assigned = masks.masks[masks.train_slots]
    batch = _inputs(model, x, prep)
    masked = _masks(assigned, batch[0].shape)
    z, target, _ = _masked_views(model, batch, masked)
    odd, _, _ = _full(model, batch)
    u, ids, b, present = batch
    features, _ = ca_tjepa.features(u, ids, b, ~masked, legacy.LAMBDA_F)
    if isinstance(model, GlobalRecipe):
        auxiliary = _encode(model, features, masked)
        valid = np.ones(target.shape, dtype=bool)
        name = "g_m"
    else:
        auxiliary = model.context(features, present)
        valid = np.broadcast_to(assigned[..., None], target.shape)
        name = "tokens"
    slots = masks.train_slots
    spaces = {
        "target": _space(target.double().numpy(), valid, slots, BANK_SIZE, "target"),
        "z_v": _space(z.double().numpy(), np.ones(z.shape, dtype=bool), slots, BANK_SIZE, "z_v"),
        "odd": _space(odd.numpy(), np.ones(odd.shape, dtype=bool), np.zeros(days, int), 1, "odd"),
        name: _space(auxiliary.double().numpy(), valid, slots, BANK_SIZE, name),
    }
    init_sha, train_sha = _state_sha(model), _digest(x)
    digest = _anchor_digest(model.jr_recipe, days, masks, prep, init_sha, train_sha, spaces)
    return Anchors(digest, MappingProxyType(spaces), masks, prep, model.jr_recipe, init_sha, train_sha, days)


def _var_cov(z):
    if z.ndim != 2 or z.shape[0] < 2 or z.shape[1] < 1:
        raise ValueError("variance and covariance require at least two rows")
    centered = z - z.mean(0)
    cov = centered.T @ centered / (len(z) - 1)
    diagonal = torch.diagonal(cov)
    return torch.relu(1 - torch.sqrt(diagonal + .0001)).mean(), (cov - torch.diag(diagonal)).square().sum() / z.shape[1]


def _risk(prediction, target, masked, scale):
    terms = ((prediction - target) / scale).square().mean(-1)
    if target.ndim == 2:
        return terms
    return terms.masked_fill(~masked, 0.).sum(-1) / masked.sum(-1)


def _losses(model, batch, masked, anchors, step):
    u, ids, b, present = batch
    z, target, _ = _masked_views(model, batch, masked)
    scales = {key: torch.tensor(space.a, dtype=u.dtype) for key, space in anchors.spaces.items()}
    pretext = _risk(_predict(model, z, ids, masked), target, masked, scales["target"])
    auxiliary = _masks(anchors.bank.masks[step % BANK_SIZE], u.shape)
    features, _ = ca_tjepa.features(u, ids, b, ~auxiliary, legacy.LAMBDA_F)
    odd, _, _ = _full(model, batch)
    terms = [_var_cov(_encode(model, features, ~auxiliary) / scales["z_v"]),
             _var_cov(odd.to(u.dtype) / scales["odd"])]
    if isinstance(model, GlobalRecipe):
        terms.append(_var_cov(_encode(model, features, auxiliary) / scales["g_m"]))
    else:
        tokens = model.context(features, present)
        selected = torch.nonzero(auxiliary[0]).flatten().tolist()
        terms_by_asset = [_var_cov((tokens[:, i] - tokens[:, i].mean(0)) / scales["tokens"][i])
                          for i in selected]
        terms.append(tuple(torch.stack(group).mean() for group in zip(*terms_by_asset)))
    variance, covariance = (torch.stack(group).mean() for group in zip(*terms))
    return {"pretext": pretext, "variance": variance, "covariance": covariance, "spaces": tuple(terms)}


def step_losses(model, x, prep, mask, anchors, *, step=0):
    batch = _inputs(model, x, prep)
    return _losses(model, batch, _masks(mask, batch[0].shape), anchors, step)


def select_step(selection, epoch, admissible, score, patience=10):
    if admissible and (score is None or not math.isfinite(score)):
        raise BlockedIntegrity("admissible epoch without a finite score")
    if admissible and (selection.best_epoch is None or score > selection.best_score + 1e-12):
        return Selection(epoch, score, selection.first or epoch), False
    if selection.first is None:
        return selection, False
    selection = selection._replace(stale=selection.stale + 1)
    return selection, selection.stale >= patience


def _spectrum(cov, centered):
    eigen = np.maximum(0., np.linalg.eigvalsh(cov)[::-1])
    singular = np.linalg.svd(centered, compute_uv=False)
    positive = singular[singular > 0]
    weights = positive / positive.sum() if len(positive) else positive
    return {
        "eig": eigen,
        "pr": float(eigen.sum()**2 / (eigen**2).sum()) if eigen[0] else None,
        "cond": float(eigen[0] / eigen[-1]) if eigen[-1] > 0 else None,
        "rankme": float(np.exp(-(weights * np.log(weights)).sum())) if len(weights) else None,
    }


def geometry(rows, floor):
    z = np.asarray(rows, dtype=np.float64)
    if z.ndim != 2 or not z.shape[1] or not np.isfinite(z).all():
        raise BlockedIntegrity("geometry requires finite row features")
    if len(z) <= 1:
        return {"status": NOT_EVALUABLE, "reason": "TOO_FEW_ROWS"}
    minimum = np.broadcast_to(np.asarray(floor, dtype=np.float64), (z.shape[1],))
    if np.any(minimum < 0) or not np.isfinite(minimum).all():
        raise ValueError("invalid raw scale floor")
    centered = z - z[0]
    centered -= centered.mean(0)
    cov = centered.T @ centered / (len(z) - 1)
    sd = np.sqrt(np.diag(cov))
    c = _spectrum(cov, centered)
    result = {"sd": sd, "C": c, "rank_C": int(np.count_nonzero(c["eig"] > max(1e-12*c["eig"][0],
                                                                           float(minimum.max())**2)))}
    if not (sd > minimum).all():
        return {**result, "status": FAIL, "reason": "RAW_SCALE_GUARD"}
    standardized = centered / sd
    r = _spectrum(standardized.T @ standardized / (len(z) - 1), standardized)
    k = int(np.count_nonzero(r["eig"] > 1e-12*r["eig"][0]))
    d = z.shape[1]
    if len(z) <= d:
        status = NOT_EVALUABLE
    else:
        status = (PASS if k == d and r["cond"] is not None and r["cond"] <= 1e4
                  and r["pr"] >= .5*d and r["rankme"] >= .75*d else FAIL)
    return {**result, "R": r, "rank_R": k, "status": status}


def _target_gate(metrics):
    names = ("target_var", "target_var_init", "target_group_sd", "target_floor")
    if any(metrics.get(name) is None for name in names):
        return NOT_EVALUABLE
    var, initial, group_sd, floor = (np.asarray(metrics[name], dtype=np.float64) for name in names)
    if (var.shape != initial.shape or not var.size or not group_sd.size or not np.any(initial > 0)
            or not all(np.isfinite(a).all() for a in (var, initial, group_sd, floor))
            or np.any(floor <= 0) or np.any(initial < 0) or np.any(var < 0)):
        return NOT_EVALUABLE
    ratio = var / np.maximum(initial, floor**2)
    return (PASS if ratio.mean() >= .1 and np.median(ratio) >= .1 and (ratio > .1).mean() >= .5
            and np.median(group_sd) > 1e-6 else FAIL)


def _lower(diff):
    return float(diff.mean() - Z95 * diff.std(ddof=1) / math.sqrt(len(diff)))


def _predictive_gate(risk):
    names = ("model", "constant", "id", "latent_zero", "shuffle")
    if any(risk.get(name) is None for name in names):
        return NOT_EVALUABLE, None
    actual, constant, identity, zero, shuffled = (np.asarray(risk[name], dtype=np.float64) for name in names)
    if (actual.ndim != 1 or len(actual) < 32 or
            any(x.shape != actual.shape or not np.isfinite(x).all() or np.any(x < 0)
                for x in (actual, constant, identity, zero, shuffled)) or
            min(constant.mean(), identity.mean(), zero.mean(), shuffled.mean()) <= 1e-12):
        return NOT_EVALUABLE, None
    score = float(1 - actual.mean() / identity.mean())
    if score < .1 or actual.mean() >= min(constant.mean(), zero.mean(), shuffled.mean()):
        return FAIL, score
    if min(_lower(identity - actual), _lower(shuffled - actual)) <= 0:
        return INCONCLUSIVE, score
    return PASS, score


def epoch_gates(metrics, cfg):
    gates = {key: NOT_EVALUABLE for key in ("G0", "G1", "G2", "G3")}
    gates.update(admissible=False, score=None)
    gates["G0"] = PASS if metrics.get("integrity") is True else FAIL
    if gates["G0"] != PASS:
        return gates
    gates["G1"] = _target_gate(metrics)
    if gates["G1"] != PASS:
        return gates
    gates["G2"], gates["score"] = _predictive_gate(metrics.get("risk", {}))
    if gates["G2"] != PASS:
        return gates
    layouts = metrics.get("geometry", {})
    masks = layouts.get("z_v", ())
    states = [layouts.get("odd", NOT_EVALUABLE), *masks]
    if len(masks) != BANK_SIZE or NOT_EVALUABLE in states:
        return gates
    gates["admissible"] = all(state == PASS for state in states)
    gates["G3"] = PASS if gates["admissible"] else FAIL
    return gates


def _raw_floor(values):
    return np.maximum(1e-8, 4 * 2.0**-24 * np.max(np.abs(values), axis=0))


def precision_check(model, prep, fit_rows, check_rows, *, batches=(1, 64, 256)):
    if model.jr_recipe == "L0":
        raise ValueError("the L0 bridge uses the historical extraction precision")
    clone = copy.deepcopy(model).double().eval().requires_grad_(False)
    fit = extract(clone, fit_rows, prep, mode="full")
    reference = extract(clone, check_rows, prep, mode="full")
    reference_fp32 = extract(model, check_rows, prep, mode="full")
    absolute_scale = np.maximum(np.abs(fit["even"] + fit["odd"]), np.abs(fit["even"] - fit["odd"]))
    floor = _raw_floor(absolute_scale)
    fit_sd = {channel: fit[channel].std(0, ddof=1) for channel in ("odd", "even")}
    if not all(np.isfinite(sd).all() for sd in fit_sd.values()):
        raise BlockedIntegrity("precision reference needs two finite FIT rows")
    result = {}
    for channel, sd in fit_sd.items():
        result[channel] = {"fit_sd": sd.tolist(), "degenerate": (sd <= floor).tolist(), "batches": []}
    for size in batches:
        if size > len(check_rows) and size != 64:
            continue
        actual = extract(model, check_rows, prep, mode="full", batch_days=size)
        clone_batch = extract(clone, check_rows[::-1].copy(), prep, mode="full", batch_days=size)
        flipped = extract(model, -check_rows, prep, mode="full", batch_days=size)
        for channel, sign in (("odd", -1), ("even", 1)):
            sd = fit_sd[channel]
            live = sd > floor
            baseline = clone_batch[channel][::-1]
            rms = np.sqrt(np.mean((actual[channel] - baseline)**2, axis=0))
            clone_rms = np.sqrt(np.mean((baseline - reference[channel])**2, axis=0))
            batch_rms = np.sqrt(np.mean((actual[channel] - reference_fp32[channel])**2, axis=0))
            parity = np.sqrt(np.mean((actual[channel] - sign * flipped[channel])**2, axis=0))
            limit = np.maximum(1e-8, .01 * sd[live])
            if (np.any(rms[live] > limit) or np.any(batch_rms[live] > limit)
                    or np.any(clone_rms[live] > np.maximum(1e-10, 1e-8 * sd[live]))
                    or np.any(parity[live] > 1e-6 * sd[live])):
                raise BlockedIntegrity(f"NUMERIC_READOUT_UNSAFE for {channel} at batch {size}")
            result[channel]["batches"].append({"size": size, "rms": rms.tolist(), "parity": parity.tolist(),
                                                "batch_rms": batch_rms.tolist(), "clone_batch_rms": clone_rms.tolist()})
    return result


def _slice(batch, index):
    return batch[0][index], batch[1][index], batch[2], batch[3][index]


def _optimizer(model):
    plain = {id(p) for layer in model.modules() if isinstance(layer, nn.LayerNorm) for p in layer.parameters()}
    decay, no_decay = [], []
    for name, parameter in model.named_parameters():
        if parameter.requires_grad:
            (no_decay if name.endswith("bias") or id(parameter) in plain else decay).append(parameter)
    return torch.optim.AdamW([{"params": decay, "weight_decay": .01},
                             {"params": no_decay, "weight_decay": 0.}], lr=.0003, betas=(.9, .999), eps=1e-8)


@torch.no_grad()
def _ema(model, momentum):
    if not isinstance(model, GlobalRecipe):
        ca_tjepa.ema_step(model, momentum)
        return
    for old, online in zip(model.target.parameters(), model.online.parameters(), strict=True):
        old.mul_(momentum).add_(online, alpha=1 - momentum)


def _gradient_report(model, terms):
    if isinstance(model, GlobalRecipe):
        layers = [layer for layer in model.online.modules() if isinstance(layer, nn.Linear)]
        blocks = {"context": tuple(p for layer in layers[:-1] for p in layer.parameters()),
                  "bottleneck": tuple(layers[-1].parameters()), "predictor": (model.A, model.B)}
        encoder = model.online
    else:
        blocks = {"context": tuple(model.context.parameters()), "bottleneck": tuple(model.head.parameters()),
                  "predictor": tuple(model.predictor.parameters())}
        encoder = model.context
    names = [(name, parameter) for name, block in blocks.items() for parameter in block]
    parts = {"pretext": terms["pretext"].mean()}
    for index, (variance, covariance) in enumerate(terms["spaces"]):
        parts[f"var_{index}"] = variance
        parts[f"cov_{index}"] = .04 * covariance
    grads = {}
    for term, objective in parts.items():
        derivatives = torch.autograd.grad(objective, tuple(p for _, p in names), allow_unused=True,
                                          retain_graph=(term != next(reversed(parts))))
        grads[term] = {
            block: torch.cat([g.detach().ravel() if g is not None else torch.zeros_like(p).ravel()
                              for (label, p), g in zip(names, derivatives, strict=True) if label == block])
            if params else torch.empty(0)
            for block, params in blocks.items()
        }
    report = {}
    for term, entries in grads.items():
        report[term] = {}
        for block, gradient in entries.items():
            base = grads["pretext"][block]
            norm, base_norm = (float(torch.linalg.vector_norm(v)) for v in (gradient, base))
            if not math.isfinite(norm) or (term != "pretext" and block == "predictor" and norm != 0):
                raise BlockedIntegrity("invalid objective gradient path")
            report[term][block] = {"norm": norm, "relative_to_pretext": norm / base_norm if base_norm else None,
                                   "cosine": float((gradient @ base)/(norm*base_norm)) if norm and base_norm else None}
    report["parameter_norms"] = {
        "online": math.sqrt(sum(float(p.detach().double().square().sum()) for p in encoder.parameters())),
        "ema": math.sqrt(sum(float(p.detach().double().square().sum()) for p in model.target.parameters())),
        "distance": math.sqrt(sum(float((p.detach().double() - q.detach().double()).square().sum())
                                  for p, q in zip(encoder.parameters(), model.target.parameters(), strict=True))),
    }
    return report


def _observed_targets(target, mask):
    return (np.ones(target.shape, dtype=bool) if target.ndim == 2 else
            np.broadcast_to(mask.numpy()[..., None], target.shape))


@torch.no_grad()
def _risk_controls(model, train, valid, anchors, train_mask, valid_mask, valid_slots):
    _, reference, _ = _masked_views(model, train, train_mask)
    z, target, _ = _masked_views(model, valid, valid_mask)
    channel_scale = torch.tensor(anchors.spaces["target"].a, dtype=torch.float64)
    reference_rows = reference.double().numpy()
    mask = _observed_targets(reference_rows, train_mask)
    train_slots = anchors.bank.train_slots
    _, group_mean, counts, _ = _pool(reference_rows, mask, train_slots, BANK_SIZE)
    target_rows = target.double().numpy()
    target_mask = _observed_targets(target_rows, valid_mask)
    current_var, current_mean, current_n, group_sd = _pool(target_rows, target_mask, valid_slots, BANK_SIZE)
    if (reference.ndim == 2 and np.any(counts < 2)) or (
            reference.ndim != 2 and np.any((current_n > 0) & (counts < 2))):
        current_var = None
    shuffled = np.arange(len(valid_slots))
    for slot in range(BANK_SIZE):
        rows = np.flatnonzero(valid_slots == slot)
        shuffled[rows] = np.roll(rows, 1)
    observed = counts.sum(0)
    if reference.ndim == 2:
        constant = reference_rows.mean(0)
        identity = group_mean[valid_slots]
        coverage = bool(np.all(counts[valid_slots] >= 2))
    else:
        baseline = (group_mean * counts).sum(0)
        constant = baseline.sum(0) / np.maximum(1, observed.sum(0))
        identity = baseline / np.maximum(1, observed)
        coverage = bool(not np.any(target_mask & (observed[None] == 0)))
    latent = {
        "model": _predict(model, z, valid[1], valid_mask),
        "constant": torch.tensor(constant, dtype=torch.float64).expand_as(target),
        "id": torch.tensor(identity, dtype=torch.float64).expand_as(target) if coverage else None,
        "latent_zero": _predict(model, torch.zeros_like(z), valid[1], valid_mask),
        "shuffle": _predict(model, z[shuffled], valid[1], valid_mask) if np.all(shuffled != np.arange(len(z))) else None,
    }
    risk = {
        key: (_risk(value.double(), target.double(), valid_mask, channel_scale).numpy() if value is not None else None)
        for key, value in latent.items()
    }
    raw_error = (latent["model"].double() - target.double()).square()
    raw_mse = float((raw_error if target.ndim == 2 else raw_error[valid_mask]).mean())
    metrics = {
        "target_var": current_var, "target_var_init": anchors.spaces["target"].var_init,
        "target_floor": anchors.spaces["target"].floor, "target_group_sd": group_sd, "risk": risk,
    }
    summary = {"means_sha256": _digest(constant, identity), "coverage": coverage, "raw_mse": raw_mse,
               "risk_means": {key: (float(value.mean()) if value is not None else None) for key, value in risk.items()},
               "group_sd_median": float(np.median(group_sd)) if group_sd.size else None,
               "group_counts": current_n[..., 0].tolist(),
               "group_means_sha256": _digest(current_mean)}
    return metrics, summary


@torch.no_grad()
def _epoch_geometry(model, batch, masks):
    odd, even, _ = _full(model, batch)
    odd, even = odd.numpy(), even.numpy()
    full_floor = _raw_floor(np.maximum(np.abs(even + odd), np.abs(even - odd)))
    full = geometry(odd, full_floor)
    visible = []
    for mask in masks:
        keep = ~_masks(mask, batch[0].shape)
        features, _ = ca_tjepa.features(batch[0], batch[1], batch[2], keep, legacy.LAMBDA_F)
        z = _encode(model, features, keep).double().numpy()
        visible.append(geometry(z, _raw_floor(z)))
    return {"odd": full["status"], "z_v": [row["status"] for row in visible]}


def _checkpoint_model(model, tensors):
    expected = model.state_dict()
    if not isinstance(tensors, dict) or list(tensors) != list(expected):
        raise BlockedIntegrity("checkpoint parameter order differs")
    for (name, value), target in zip(tensors.items(), expected.values(), strict=True):
        if (not isinstance(value, torch.Tensor) or value.device.type != "cpu" or value.shape != target.shape
                or value.dtype != target.dtype or not torch.isfinite(value).all()):
            raise BlockedIntegrity(f"invalid checkpoint tensor {name}")
    model.load_state_dict(tensors)
    model.target.requires_grad_(False)


def _training_shape(train, valid, cfg):
    if train.ndim != 2 or valid.ndim != 2 or train.shape[1] != valid.shape[1]:
        raise NotGranted("incompatible CPU qualification panels")
    maximum = cfg["train"]["max_epochs"]
    days = cfg["train"]["batch_days"]
    if type(maximum) is not int or type(days) is not int or not (1 <= maximum <= 200 and 2 <= days <= 64):
        raise NotGranted("epochs and batch days exceed the signed model limits")
    groups = math.ceil(len(train) / days)
    if (not groups or len(train) // groups < 2 or len(train) > 128 or not 2 <= len(valid) <= 64
            or train.shape[1] not in legacy.N_SUPPORTED or (train.shape[1] == 239 and maximum * groups > 2)):
        raise NotGranted("shape or steps exceed the signed QUAL envelope")
    return maximum, groups


def _fit_l0(train, valid, cfg, seeds, checkpoint, identity):
    payload = checkpoint.load() if checkpoint is not None else None
    if payload is not None:
        if payload.get("identity") != identity or payload.get("phase") != "L0_SEALED":
            raise BlockedIntegrity("legacy checkpoint identity differs")
        model = build("L0", train.shape[1], seeds["init"], device="cpu")
        _checkpoint_model(model, payload["model"])
        return model.eval().requires_grad_(False), payload["record"]
    cpu_start, wall_start = time.process_time_ns(), time.monotonic_ns()
    model, record = legacy.train_gaussian(np.vstack((train, valid)), np.arange(len(train)),
                                         np.arange(len(train), len(train)+len(valid)), config=cfg, seeds=seeds)
    model.jr_recipe = "L0"
    record.update(status=PASS, resources={"cpu_ns": time.process_time_ns() - cpu_start,
                                          "wall_ns": time.monotonic_ns() - wall_start})
    if checkpoint is not None:
        checkpoint.save({"identity": identity, "phase": "L0_SEALED", "model": copy.deepcopy(model.state_dict()),
                         "record": record})
    return model, record


def fit(train, valid, *, recipe, anchors, cfg, seeds, device, checkpoint):
    _device(device)
    maximum, groups = _training_shape(train, valid, cfg)
    words = legacy._seeds(seeds)
    identity = _digest("jr02-lot2/1", recipe, train, valid, cfg, words,
                       anchors.digest if anchors is not None else None)
    if recipe == "L0":
        return _fit_l0(train, valid, cfg, words, checkpoint, identity)
    model = build(recipe, train.shape[1], words["init"], device=device)
    prep = legacy.fit_preprocessor(train)
    if (not isinstance(anchors, Anchors) or anchors.recipe != recipe or anchors.init_sha != _state_sha(model)
            or anchors.days != min(512, len(train)) or anchors.train_sha != _digest(train[:anchors.days])
            or any(not np.array_equal(old, new) for old, new in zip(anchors.prep, prep, strict=True))
            or anchors.digest != _anchor_digest(anchors.recipe, anchors.days, anchors.bank, anchors.prep,
                                               anchors.init_sha, anchors.train_sha, anchors.spaces)):
        raise BlockedIntegrity("TRAIN anchors or initial weights differ")
    train_batch, valid_batch = _inputs(model, train, prep), _inputs(model, valid, prep)
    rng = {k: np.random.default_rng(np.random.SeedSequence(words[k])) for k in legacy.SEED_LABELS[1:]}
    valid_slots = np.empty(len(valid), dtype=np.int64)
    valid_slots[rng["eval_masks"].permutation(len(valid))] = np.arange(len(valid)) % BANK_SIZE
    train_slots = anchors.bank.train_slots
    train_mask = _masks(anchors.bank.masks[train_slots], train_batch[0].shape)
    valid_mask = _masks(anchors.bank.masks[valid_slots], valid_batch[0].shape)
    opt = _optimizer(model)
    first, step, history, selection, best, stopped = 1, 0, [], Selection(), None, False
    best_raw = None
    payload = checkpoint.load() if checkpoint is not None else None
    if payload is not None:
        if (payload.get("identity") != identity or payload.get("phase") != "EPOCH_SEALED"
                or type(payload.get("epoch")) is not int or not 1 <= payload["epoch"] <= maximum
                or payload.get("step") != payload["epoch"] * groups
                or tuple(payload.get("rng", {}).keys()) != tuple(rng)
                or len(payload.get("history", ())) != payload["epoch"]):
            raise BlockedIntegrity("incompatible epoch checkpoint")
        _checkpoint_model(model, payload["model"])
        opt.load_state_dict(payload["optimizer"])
        for key, generator in rng.items():
            generator.bit_generator.state = payload["rng"][key]
        first, step = payload["epoch"] + 1, payload["step"]
        history, selection, best, stopped = (payload[key] for key in ("history", "selection", "best", "stopped"))
        best_raw = payload.get("best_raw")
    horizon = 200 * math.ceil(len(train) / 64)
    for epoch in range(first, maximum + 1) if not stopped else ():
        cpu_start, wall_start = time.process_time_ns(), time.monotonic_ns()
        model.train()
        objective_sum = 0.
        for indices in np.array_split(rng["batches"].permutation(len(train)), groups):
            mask = legacy.draw_masks(train.shape[1], len(indices), rng["train_masks"])
            terms = _losses(model, _slice(train_batch, indices), mask, anchors, step)
            loss = terms["pretext"].mean() + terms["variance"] + .04 * terms["covariance"]
            if not torch.isfinite(loss):
                raise BlockedIntegrity("nonfinite objective")
            opt.zero_grad()
            loss.backward()
            opt.step()
            _ema(model, ca_tjepa.momentum(step, horizon, .996, .9995))
            step += 1
            objective_sum += float(loss.detach()) * len(indices)
        model.eval()
        opt.zero_grad()
        sample = slice(0, min(64, len(train)))
        grad = _gradient_report(model, _losses(model, _slice(train_batch, sample), train_mask[sample], anchors, 0))
        target, controls = _risk_controls(model, train_batch, valid_batch, anchors, train_mask, valid_mask, valid_slots)
        target["geometry"] = _epoch_geometry(model, valid_batch, anchors.bank.masks)
        precision = precision_check(model, prep, train, valid, batches=(1, 64))
        target["integrity"] = all(not p.requires_grad and p.grad is None for p in model.target.parameters())
        gates = epoch_gates(target, cfg)
        if gates["G0"] != PASS:
            raise BlockedIntegrity("G0 failed")
        next_selection, stopped = select_step(selection, epoch, gates["admissible"], gates["score"])
        if next_selection.best_epoch == epoch:
            best = copy.deepcopy(model.state_dict())
        selection = next_selection
        history.append({"epoch": epoch, "step": step, "objective": objective_sum / len(train),
                        "gates": gates, "target_controls": controls, "geometry": target["geometry"],
                        "precision": precision, "gradients": grad, "cpu_ns": time.process_time_ns() - cpu_start,
                        "wall_ns": time.monotonic_ns() - wall_start})
        if checkpoint is not None:
            weights = copy.deepcopy(model.state_dict())
            if best_raw is None or controls["raw_mse"] < best_raw["mse"]:
                best_raw = {"epoch": epoch, "mse": controls["raw_mse"], "model": weights}
            checkpoint.save({"identity": identity, "phase": "EPOCH_SEALED", "epoch": epoch, "step": step,
                             "model": weights, "optimizer": copy.deepcopy(opt.state_dict()), "best_raw": best_raw,
                             "rng": {k: v.bit_generator.state for k, v in rng.items()},
                             "history": list(history), "selection": selection, "best": best, "stopped": stopped})
        if stopped:
            break
    record = {"status": PASS if best is not None else "NO_ELIGIBLE_CHECKPOINT", "recipe": recipe,
              "view": "OVERLAPPING_VIEW" if recipe == "T1" else "DISJOINT_OBSERVATIONS_SHARED_VISIBLE_FACTOR",
              "best_epoch": selection.best_epoch, "steps": step, "history": history, "anchor_sha256": anchors.digest,
              "frozen": {"s": prep[0].tolist(), "b": prep[1].tolist()}}
    if best is None:
        return None, record
    _checkpoint_model(model, best)
    return model.eval().requires_grad_(False), record

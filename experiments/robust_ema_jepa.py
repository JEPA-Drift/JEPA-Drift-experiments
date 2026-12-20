"""Causal multi-horizon EMA-JEPA with matched FIT-only prediction controls."""
import copy
import time

import numpy as np
import torch
from torch import nn

from experiments.pca_ia_hapt_bridge import BATCH, HIDDEN, LAG, LR, _embed, _linear, _moments, _network, lag_windows


CONTEXT = TARGET = LAG
HORIZONS = (1, 4, 16)
DECAY = .99
FLOOR = 1.
FLOOR_EPS = 1e-4
LAST = 20
MODES = ("EMA_ALIGNED", "EMA_SHUFFLED", "FROZEN_RANDOM", "MOMENT_CROSS")
EMA_MODES = ("EMA_ALIGNED", "EMA_SHUFFLED")
TARGETS = {"EMA_ALIGNED": "EMA_TEACHER", "EMA_SHUFFLED": "EMA_TEACHER_SHUFFLED_TUPLES",
           "FROZEN_RANDOM": "FROZEN_INIT_TEACHER", "MOMENT_CROSS": "FIXED_MOMENT_PROJECTION"}


def _values(segment, channels=None):
    values = np.asarray(segment, dtype=float)
    if (values.ndim != 2 or not values.shape[1] or not np.isfinite(values).all()
            or channels is not None and values.shape[1] != channels):
        raise ValueError("segments must be finite (time, features) arrays with the fitted feature count")
    return values


def _count(value, name, low):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < low:
        raise ValueError(f"{name} must be an integer of at least {low}")
    return int(value)


def _horizons(horizons):
    found = tuple(_count(h, "every horizon", 1) for h in horizons)
    if not found or len(set(found)) != len(found):
        raise ValueError("horizons must be distinct positive integers")
    return found


def pair_indices(lengths, horizons=HORIZONS):
    """Find every complete FIT context and its same-segment targets starting h bins after the context ends."""
    horizons = _horizons(horizons)
    reach = max(horizons) + CONTEXT - 1
    offset, found = 0, [np.empty(0, dtype=np.int64)]
    for n in lengths:
        windows = max(n - CONTEXT + 1, 0)
        found.append(offset + np.arange(max(windows - reach, 0), dtype=np.int64))
        offset += windows
    contexts = np.concatenate(found)
    return contexts, contexts[:, None] + np.asarray(horizons, dtype=np.int64) + CONTEXT - 1


def variance_floor(state):
    """Mean hinge keeping each online coordinate's batch standard deviation above FLOOR (same in every mode)."""
    return torch.relu(FLOOR - torch.sqrt(state.var(dim=0) + FLOOR_EPS)).mean()


@torch.no_grad()
def ema_update(teacher, online, decay=DECAY):
    """Move teacher parameters a (1 - decay) step towards their online counterparts."""
    torch._foreach_lerp_(list(teacher.parameters()), list(online.parameters()), 1 - decay)


def fit_ranks(z):
    """Effective rank (exp entropy of normalized singular values) and float32-tolerance rank of centered z."""
    s = np.linalg.svd(z - z.mean(axis=0), compute_uv=False)
    if not s.size or not s[0] > 0:
        return 0., 0
    p = s[s > 0] / s.sum()
    return float(np.exp(-(p * np.log(p)).sum())), int((s > s[0] * max(z.shape) * np.finfo(np.float32).eps).sum())


def _flat(module):
    return torch.cat([p.detach().flatten() for p in module.parameters()]).double()


class MomentProjection:
    """Fixed FIT-standardized per-channel mean and mean square of crops, projected on orthonormal columns."""

    def __init__(self, windows, dimension, seed):
        moments = _moments(windows)
        self.mean, self.scale = moments.mean(axis=0), moments.std(axis=0)
        self.scale[self.scale == 0] = 1
        rng = np.random.default_rng(np.random.SeedSequence([seed, dimension, 2]))
        self.basis = np.linalg.qr(rng.standard_normal((moments.shape[1], dimension)))[0]

    def __call__(self, windows):
        return (_moments(windows) - self.mean) / self.scale @ self.basis


class JepaModel:
    """FIT-trained encoders whose outputs are aligned to the latest observation of each crop."""

    def __init__(self, mode, horizons, channels, online, predictor, teacher, moment, contexts, targets, diagnostics):
        self.mode, self.horizons, self.channels, self.dimension = mode, horizons, channels, diagnostics["dimension"]
        self.online, self.predictor, self.teacher, self.moment = online, predictor, teacher, moment
        self.contexts, self.targets, self.diagnostics = contexts, targets, diagnostics

    def encode(self, segment):
        """Return online and teacher embeddings with NaN warm-up rows and an absent MOMENT_CROSS teacher."""
        values = _values(segment, self.channels)
        windows = lag_windows(values)
        online, target = (np.full((len(values), self.dimension), np.nan) for _ in range(2))
        if len(windows):
            online[CONTEXT - 1:] = _embed(self.online, windows)
            if self.teacher is not None:
                target[CONTEXT - 1:] = _embed(self.teacher, windows)
        return online, target

    def residual(self, segment, horizon):
        """Subtract the prediction from the current target crop, timestamped at the target crop's last bin."""
        horizon = _count(horizon, "horizon", 1)
        if horizon not in self.horizons:
            raise ValueError(f"horizon must be one of the trained horizons {self.horizons}")
        values = _values(segment, self.channels)
        windows = lag_windows(values)
        out = np.full((len(values), self.dimension), np.nan)
        lead = horizon + CONTEXT - 1
        if len(windows) > lead:
            current = self.moment(windows[lead:]) if self.teacher is None else _embed(self.teacher, windows[lead:])
            out[lead + CONTEXT - 1:] = current - self._predict(windows[:-lead], self.horizons.index(horizon))
        return out

    def _predict(self, windows, head):
        with torch.no_grad():
            state = self.online(torch.as_tensor(windows, dtype=torch.float32))
            return self.predictor(state).view(len(windows), len(self.horizons), -1)[:, head].double().numpy()


def fit_jepa(segments, dimension, *, mode, steps=300, seed=0, horizons=HORIZONS):
    """Train one mode on finite normalized FIT-only (time, feature) segments and return a JepaModel."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    horizons, steps, seed = _horizons(horizons), _count(steps, "steps", 0), _count(seed, "seed", 0)
    values = [_values(s) for s in segments]
    if not values or len({v.shape[1] for v in values}) != 1:
        raise ValueError("fit_jepa needs FIT segments with one common feature count")
    channels = values[0].shape[1]
    dimension = _count(dimension, "dimension", 1)
    if dimension > 2 * channels:
        raise ValueError("dimension cannot exceed the 2 * features width of the moment target")
    contexts, targets = pair_indices([len(v) for v in values], horizons)
    if not len(contexts):
        raise ValueError("no FIT segment holds a context window and every horizon target")
    windows = np.concatenate([lag_windows(v) for v in values])
    generator = torch.Generator().manual_seed(seed * 100 + dimension)
    online = _network(channels, dimension, generator)
    predictor = nn.Sequential(_linear(dimension, HIDDEN, generator), nn.GELU(),
                              _linear(HIDDEN, len(horizons) * dimension, generator))
    teacher = moment = bank = start = None
    if mode == "MOMENT_CROSS":
        moment = MomentProjection(windows, dimension, seed)
        bank = torch.as_tensor(moment(windows), dtype=torch.float32)
    else:
        teacher = copy.deepcopy(online).requires_grad_(False)
        start = _flat(teacher)
    if mode == "EMA_SHUFFLED":
        shuffle = np.random.default_rng(np.random.SeedSequence([seed, dimension, 1]))
        targets = targets[shuffle.permutation(len(targets))]
    batch_rng = np.random.default_rng(np.random.SeedSequence([seed, dimension, 3]))
    batches = torch.as_tensor(batch_rng.integers(0, len(contexts), (steps, BATCH)))
    x = torch.as_tensor(windows, dtype=torch.float32)
    context_index, target_index = torch.as_tensor(contexts), torch.as_tensor(targets)
    optimizer = torch.optim.Adam([*online.parameters(), *predictor.parameters()], lr=LR)
    losses = []
    clock = time.perf_counter()
    for batch in batches:
        state = online(x[context_index[batch]])
        prediction = predictor(state).view(len(batch), len(horizons), dimension)
        crops = target_index[batch]
        with torch.no_grad():
            goal = bank[crops] if teacher is None else teacher(x[crops.flatten()]).view_as(prediction)
        loss = (prediction - goal).square().mean() + variance_floor(state)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        if mode in EMA_MODES:
            ema_update(teacher, online)
        losses.append(loss.item())
    elapsed = time.perf_counter() - clock
    online.requires_grad_(False)
    predictor.requires_grad_(False)
    online_rank = fit_ranks(_embed(online, windows))
    teacher_rank = (np.nan, np.nan) if teacher is None else fit_ranks(_embed(teacher, windows))
    movement = np.nan if teacher is None else float((_flat(teacher) - start).norm() / start.norm())
    diagnostics = dict(
        mode=mode, target=TARGETS[mode], dimension=dimension, seed=seed, steps=steps, batch=BATCH, lr=LR,
        hidden=HIDDEN, decay=DECAY if mode in EMA_MODES else np.nan, horizons=",".join(map(str, horizons)),
        context=CONTEXT, target_length=TARGET, fit_segments=len(values), fit_windows=len(windows),
        fit_pairs=len(contexts), elapsed_s=elapsed, last_loss=float(np.mean(losses[-LAST:])) if losses else np.nan,
        teacher_movement=movement, online_effective_rank=online_rank[0], online_numerical_rank=online_rank[1],
        teacher_effective_rank=teacher_rank[0], teacher_numerical_rank=teacher_rank[1])
    contexts.setflags(write=False)
    targets.setflags(write=False)
    return JepaModel(mode, horizons, channels, online, predictor, teacher, moment, contexts, targets, diagnostics)

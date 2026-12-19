"""Compare predictable DEV-labelled coordinate selectors in two TRAIN-frozen frames."""
import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Callable

import numpy as np
import torch

from experiments.pca_info_online import masked_scan

from . import night_run as night
from .next_a import NAMESPACE
from .next_innovation import ALIGNED, ENCODERS, PANEL, PAST, SEED, _features, fit_projection
from .next_selector import SCENARIOS, selector_masks
from .night_geometry import MEMORY_BYTES, _scan
from .night_info import FULL, PC1, WINDOW, train_frame, whiten
from .night_source import NightSource, signed_alternatives
from .score import prior_variance
from .temporal import STATE


BLOCK, DEV_NAMESPACE, EVAL_NAMESPACE = 'L1_SELECTOR', 2026121961, 2026121962
COHORT, COUNTS = 'PILOT_L1', {'CAL': 256, 'HOLD': 256, 'ALT': 64, 'VOL': 64}
NORMAL_PATHS, SUB_BATCH = 128, 16
RANKS = (4, 8)
RAW, LATENT = 'RAW', 'LAT'
FRAMES = (RAW, LATENT)
SPREAD, TOPK, RIDGE, MLP, RANDOM, DEV_PRIOR = 'SPREAD', 'PAST_TOP', 'RIDGE', 'MLP', 'RANDOM', 'DEV_PRIOR'
POLICIES = (SPREAD, TOPK, RIDGE, MLP, RANDOM, DEV_PRIOR)
CHANNELS = ('SELECTION', FULL, PC1)
ORACLE, ORACLE_SUPPORTS, ORACLE_INTENSITY = 'ORACLE_SUPPORT', ('HEAD', 'TAIL', 'DIFFUSE'), .125
CLOCK = night.T - PAST
ONSET_INDEX = night.ONSET - 1 - PAST
DETECTION = slice(ONSET_INDEX, ONSET_INDEX + night.H)
DEV_BASES = {'FIT': 128, 'HELD': 64}
DEV_STREAMS = {'FIT': ('TRAIN', 1, 1), 'HELD': ('VALID', 1, 2)}
DEV_INTENSITIES = (.05, .125)
RIDGE_GRID = (1e-3, 1e-2, 1e-1, 1.)
MLP_GRID = ((8, 1e-4), (16, 1e-4), (16, 1e-2))
MLP_STEPS, MLP_LR = 300, 1e-2


def basis(frame, policy, rank):
    """Name the selection-only score of one frame, policy and exact rank."""
    return f'{frame}_{policy}{rank}'


def bank(name):
    """Name the VALID-q95 bank of one selection score and the raw FULL and PC1 guards."""
    return f'{name}_BANK'


def selections(rank):
    """Return every frame and policy selection score of one rank."""
    return tuple(basis(frame, policy, rank) for frame in FRAMES for policy in POLICIES)


def oracle_basis(support, rank):
    """Name the privileged fixed raw-frame mask on one true scenario support."""
    return f'{RAW}_ORACLE_{support}{rank}'


def priority(width, rank):
    """Return the fixed spread coordinates, then the rest: the tie-break order of next_selector."""
    if not 0 < rank <= width:
        raise ValueError('rank must fit the stable coordinate frame')
    spread = np.rint(np.linspace(0, width - 1, rank)).astype(int)
    return np.r_[spread, np.setdiff1d(np.arange(width), spread)]


def topk_mask(scores, rank):
    """Keep the rank largest scores of every path-day, breaking ties by the fixed spread priority."""
    s = np.asarray(scores, dtype=np.float64)
    if s.ndim != 3 or not np.isfinite(s).all():
        raise ValueError('top-k selection needs finite (paths, days, width) scores')
    order = priority(s.shape[-1], rank)
    chosen = np.argsort(-s[..., order], axis=-1, kind='stable')[..., :rank]
    mask = np.zeros(s.shape, dtype=bool)
    np.put_along_axis(mask, order[chosen], True, axis=-1)
    return mask


def random_masks(shape, rank, key):
    """Return a data-independent, hence predictable, exact-rank random schedule shared by every path."""
    n, horizon, width = shape
    rng = np.random.default_rng(np.random.SeedSequence([EVAL_NAMESPACE, *map(int, key)]))
    return np.broadcast_to(topk_mask(rng.random((1, horizon, width)), rank), (n, horizon, width))


def selector_inputs(values, window=WINDOW):
    """Observation-only inputs at day t from days t - window .. t - 1: trailing z, z squared and energy."""
    v = np.asarray(values, dtype=np.float64)
    if v.ndim != 3 or not np.isfinite(v).all() or window < 1:
        raise ValueError('selector inputs need finite (paths, days, width) observations and a positive window')
    end = np.arange(v.shape[1])
    start = np.maximum(end - window, 0)
    level = np.pad(np.cumsum(v, axis=1), ((0, 0), (1, 0), (0, 0)))
    power = np.pad(np.cumsum(v * v, axis=1), ((0, 0), (1, 0), (0, 0)))
    z = (level[:, end] - level[:, start]) / math.sqrt(window)
    return np.concatenate((z, z * z, (power[:, end] - power[:, start]) / window), axis=-1)


def dev_labels(values, onset):
    """Offline target: squared minus/plus odd response per coordinate, zero before the exact onset."""
    v = np.asarray(values, dtype=np.float64)
    if v.ndim != 3 or len(v) % 2 or not 0 < onset < v.shape[1] or not np.isfinite(v).all():
        raise ValueError('DEV labels need finite minus/plus pairs and an onset inside the clock')
    pair = v.reshape(-1, 2, *v.shape[1:])
    odd = (pair[:, 1] - pair[:, 0]) / 2
    if np.abs(odd[:, :onset]).max() > 1e-9 * max(1., float(np.abs(v).max())):
        raise ValueError('signed DEV pairs must agree before the exact onset')
    target = odd * odd
    target[:, :onset] = 0.
    return np.repeat(target, 2, axis=0)


def capture(mask, target, onset):
    """Mean post-onset share of each day's best same-rank drift energy that an exact-rank mask keeps."""
    m, y = np.asarray(mask), np.asarray(target, dtype=np.float64)
    if m.dtype != bool or m.shape != y.shape:
        raise ValueError('capture needs a Boolean mask matching its targets')
    counts = m.sum(-1)
    rank = int(counts.flat[0])
    if np.any(counts != rank):
        raise ValueError('capture compares exact-rank masks')
    best = np.sort(y, axis=-1)[..., y.shape[-1] - rank:].sum(-1)[:, onset:]
    kept = np.where(m, y, 0.).sum(-1)[:, onset:]
    signal = best > 0
    if not signal.any():
        raise ValueError('held-out DEV bases carry no post-onset signal')
    return float((kept[signal] / best[signal]).mean())


@dataclass(frozen=True, eq=False)
class Selector:
    """Observation-only coordinate utility; its mask at day t reads days before t only."""

    kind: str
    config: str
    center: torch.Tensor
    spread: torch.Tensor
    model: Callable

    @torch.no_grad()
    def utility(self, values):
        """Predict per-coordinate drift energy from trailing observations alone."""
        x = torch.as_tensor(selector_inputs(values), dtype=self.center.dtype, device=self.center.device)
        return self.model((x - self.center) / self.spread).cpu().numpy()

    def masks(self, values, rank):
        """Keep the rank coordinates of highest predicted utility each day."""
        return topk_mask(self.utility(values), rank)


def fit_ridge(x, y, penalty):
    """Closed-form ridge utility with an unpenalized intercept on the shared standardized inputs."""
    center, mean = x.mean(0), y.mean(0)
    centered = x - center
    identity = torch.eye(x.shape[-1], dtype=x.dtype, device=x.device)
    weight = torch.linalg.solve(centered.mT @ centered + penalty * len(x) * identity, centered.mT @ (y - mean))
    bias = mean - center @ weight
    return lambda inputs: inputs @ weight + bias


def fit_mlp(x, y, hidden, decay, seed, steps=MLP_STEPS):
    """Fit a one-hidden-layer tanh utility by full-batch AdamW on the same squared-error objective."""
    model = torch.nn.Sequential(torch.nn.Linear(x.shape[-1], hidden, device='meta', dtype=x.dtype),
                                torch.nn.Tanh(),
                                torch.nn.Linear(hidden, y.shape[-1], device='meta', dtype=x.dtype))
    model.to_empty(device=x.device)
    rng = torch.Generator(device=x.device).manual_seed(seed)
    with torch.no_grad():
        for layer in (model[0], model[2]):
            bound = layer.in_features ** -0.5
            layer.weight.uniform_(-bound, bound, generator=rng)
            layer.bias.uniform_(-bound, bound, generator=rng)
    optimizer = torch.optim.AdamW(model.parameters(), lr=MLP_LR, weight_decay=decay)
    with torch.enable_grad():
        for _ in range(steps):
            optimizer.zero_grad(set_to_none=True)
            loss = (model(x) - y).square().mean()
            if not torch.isfinite(loss):
                raise ValueError('nonfinite DEV selector loss')
            loss.backward()
            optimizer.step()
    return model.eval().requires_grad_(False)


def _seed(key, index):
    return int(np.random.SeedSequence([DEV_NAMESPACE, *map(int, key), index]).generate_state(1)[0])


def learn_selectors(fit_values, held_values, rank, *, onset=ONSET_INDEX, device='cpu', key=(PANEL, 0),
                    ridge_grid=RIDGE_GRID, mlp_grid=MLP_GRID, steps=MLP_STEPS):
    """Fit ridge and tiny-MLP utilities on one DEV recipe; pick each configuration on held-out DEV bases."""
    inputs, targets = selector_inputs(fit_values), dev_labels(fit_values, onset)
    held = dev_labels(held_values, onset)
    unit = float(targets[:, onset:].mean())
    if not (math.isfinite(unit) and unit > 0):
        raise ValueError('DEV perturbations must carry post-onset drift signal')
    rows = torch.as_tensor(inputs.reshape(-1, inputs.shape[-1]), dtype=torch.float64, device=device)
    center, spread = rows.mean(0), rows.std(0).clamp_min(1e-12)
    x = (rows - center) / spread
    y = torch.as_tensor(targets.reshape(-1, targets.shape[-1]) / unit, dtype=x.dtype, device=x.device)
    fits = [(RIDGE, f'ridge={p:g}', dict(ridge=p), lambda p=p: fit_ridge(x, y, p)) for p in ridge_grid]
    fits += [(MLP, f'hidden={h},decay={d:g}', dict(hidden=h, weight_decay=d),
              lambda h=h, d=d, i=i: fit_mlp(x, y, h, d, _seed(key, i), steps)) for i, (h, d) in enumerate(mlp_grid)]
    best, report = {}, []
    for kind, config, fields, fit in fits:
        started = perf_counter()
        model = fit()
        selector = Selector(kind, config, center, spread, model)
        with torch.no_grad():
            mse = float((model(x) - y).square().mean())
        score = capture(selector.masks(held_values, rank), held, onset)
        report.append(dict(policy=kind, config=config, **fields, train_mse=mse, heldout_capture=score,
                           fit_seconds=perf_counter() - started))
        if kind not in best or score > best[kind][1]:
            best[kind] = (selector, score)
    for row in report:
        row['selected'] = row['config'] == best[row['policy']][0].config
    fixed, top = selector_masks(held_values, rank, WINDOW)
    for policy, mask in ((SPREAD, fixed), (TOPK, top), (RANDOM, random_masks(held.shape, rank, (*key, rank)))):
        report.append(dict(policy=policy, config='NONE', heldout_capture=capture(mask, held, onset), selected=True))
    prior = y.mean(0)
    constant = Selector(DEV_PRIOR, 'DEV_MEAN_UTILITY', center, spread, lambda inputs: prior.expand(
        *inputs.shape[:-1], len(prior)))
    report.append(dict(policy=DEV_PRIOR, config=constant.config,
                       heldout_capture=capture(constant.masks(held_values, rank), held, onset), selected=True))
    return {kind: selector for kind, (selector, _) in best.items()} | {DEV_PRIOR: constant}, report


def policy_masks(values, rank, selectors, key):
    """Return every exact-rank policy mask on one frame; each day t reads days before t only."""
    fixed, top = selector_masks(values, rank, WINDOW)
    masks = {SPREAD: fixed, TOPK: top, RIDGE: selectors[RIDGE].masks(values, rank),
             MLP: selectors[MLP].masks(values, rank), RANDOM: random_masks(np.shape(values), rank, (*key, rank)),
             DEV_PRIOR: selectors[DEV_PRIOR].masks(values, rank)}
    for name, mask in masks.items():
        if mask.shape != np.shape(values) or mask.dtype != bool or np.any(mask.sum(-1) != rank):
            raise ValueError(f'{name}: every day must keep exactly {rank} coordinates')
    return masks


def dev_deltas(covariance, stream):
    """One DEV direction per base: dense, leading, trailing or sparse in the TRAIN-whitened PCA frame."""
    nu, axes = np.linalg.eigh(covariance)
    nu, axes = nu[::-1], axes[:, ::-1]
    n, width = DEV_BASES[stream], len(nu)
    rng = np.random.default_rng(np.random.SeedSequence([DEV_NAMESPACE, PANEL, SEED, DEV_STREAMS[stream][2]]))
    directions = rng.standard_normal((n, width))
    family = np.arange(n) % 4
    directions[family == 1, width // 2:] = 0.
    directions[family == 2, :width // 2] = 0.
    sparse = np.zeros((n, width), dtype=bool)
    np.put_along_axis(sparse, np.argsort(rng.random((n, width)), axis=1)[:, :3], True, axis=1)
    directions[family == 3] *= sparse[family == 3]
    j = np.asarray(DEV_INTENSITIES)[np.arange(n) // 4 % len(DEV_INTENSITIES)]
    directions *= (np.sqrt(2 * j) / np.linalg.norm(directions, axis=1))[:, None]
    return (directions * np.sqrt(nu)) @ axes.T


def dev_paths(panel, stream):
    """Draw independent DEV null bases and translate each in minus/plus order from the registered onset."""
    role, cell, _ = DEV_STREAMS[stream]
    common = panel.data.common
    raw = NightSource(night.F3, PANEL, DEV_NAMESPACE).draw(role, DEV_BASES[stream], night.T, 0, cell)
    deltas = dev_deltas(common.covariance, stream) * common.scale
    signed = np.concatenate([signed_alternatives(raw[i:i + 1], night.ONSET, delta) for i, delta in enumerate(deltas)])
    paths, first = signed.reshape(-1, *raw.shape[1:]), night.ONSET - 1
    if (not np.array_equal(paths[::2, :first], paths[1::2, :first])
            or np.all(paths[::2, first] == paths[1::2, first], axis=-1).any()):
        raise ValueError('DEV translations must start exactly on the registered onset day')
    return paths


def _trace(values):
    flat = values.flatten(0, 1)
    return float(torch.cov(flat.mT).trace() / flat.shape[-1])


def _pad(scores):
    return np.pad(scores, ((0, 0), (PAST, 0)), constant_values=-np.inf)


class Frames:
    """The frozen raw PCA residual and latent odd-response frames on one representation clock."""

    def __init__(self, panel, fixed_run, model, train):
        common = panel.data.common
        self.frame = torch.as_tensor(train_frame(common.covariance), dtype=torch.float64, device=panel.data.device)
        self.response = night._cached('L1_RESPONSE', dict(_features(panel, fixed_run))[model])
        self.project, fit = fit_projection(self.response(train), STATE)
        white = whiten(train.innovation, common.covariance, self.frame)[:, PAST:]
        latent = self.project(self.response(train))
        self.info = dict(raw_frame='TRAIN_STATIC_PCA_CHOLESKY_WHITE', raw_market='PC1_EXCLUDED',
                         latent_frame=f'{model}_ODD_RESPONSE_TRAIN_PCA_WHITE', latent_market='NONE_EXCLUDED',
                         raw_width=white.shape[-1] - 1, latent_width=latent.shape[-1],
                         latent_train_rows=fit['train_rows'], raw_train_trace=_trace(white[..., 1:]),
                         latent_train_trace=_trace(latent), full_train_trace=_trace(white))

    def __call__(self, batch, covariance):
        """Return the cached raw FULL tensor and both selection frames on days PAST + 1 .. T."""
        if 'L1_FRAMES' not in batch.cache:
            white = whiten(batch.innovation, covariance, self.frame)[:, PAST:].contiguous()
            latent = self.project(self.response(batch))
            if latent.shape[:2] != white.shape[:2]:
                raise ValueError('both frames must share one representation clock')
            batch.cache['L1_FRAMES'] = {FULL: white, RAW: white[..., 1:].cpu().numpy(),
                                        LATENT: latent.cpu().numpy()}
        return batch.cache['L1_FRAMES']


def component_scores(frames, selectors, rank, batch, covariance):
    """Score every frame and policy, then the raw FULL and PC1 guards, on the same eligible clock."""
    values = frames(batch, covariance)
    prior = prior_variance(values[RAW].shape[1], rank)
    scores, masks = {}, {}
    for index, frame in enumerate(FRAMES):
        masks[frame] = policy_masks(values[frame], rank, selectors[frame], (PANEL, index))
        for policy, mask in masks[frame].items():
            scores[basis(frame, policy, rank)] = _pad(masked_scan(values[frame], mask, prior)[0])
    full = values[FULL]
    identity = torch.eye(full.shape[-1], dtype=full.dtype, device=full.device)
    scores[FULL] = _pad(_scan(full, identity, MEMORY_BYTES))
    scores[PC1] = _pad(_scan(full[..., :1], full.new_ones((1, 1)), MEMORY_BYTES))
    return scores, masks


def with_banks(scores, scales, rank):
    """Add each selection's bank: the maximum of its own, FULL and PC1 scores in VALID-q95 units."""
    guards = [scores[FULL] / scales[FULL], scores[PC1] / scales[PC1]]
    return dict(scores, **{bank(name): np.maximum.reduce([scores[name] / scales[name], *guards])
                           for name in selections(rank)})


@torch.no_grad()
def bank_scales(panel, components):
    """Fit every bank component scale as the q95 of path maxima on separate normal VALID paths."""
    normal = panel.source.draw('VALID', NORMAL_PATHS, night.T)
    maxima = {}
    for block in np.split(normal, NORMAL_PATHS // SUB_BATCH):
        scores, _ = components(panel.batch(block), panel.static)
        for name, values in scores.items():
            maxima.setdefault(name, []).append(values.max(axis=1))
    scales = {name: float(np.quantile(np.concatenate(values), .95)) for name, values in maxima.items()}
    if any(not math.isfinite(scale) or scale <= 0 for scale in scales.values()):
        raise ValueError('normal VALID maxima must give positive finite bank scales')
    return scales


def oracle_arm(panel, frames, rank):
    """Privileged DIAGNOSTIC: fixed raw-frame masks on the true scenario support, calibrated like any basis."""
    masks = {}
    for support in ORACLE_SUPPORTS:
        delta = panel.static.new_tensor(panel.source.delta(ORACLE_INTENSITY, support) / panel.data.common.scale)
        white = whiten(delta[None, None], panel.static, frames.frame)[0, 0, 1:]
        masks[oracle_basis(support, rank)] = topk_mask(white.abs().cpu().numpy()[None, None], rank)[0, 0]

    def scan(batch, covariance):
        values = frames(batch, covariance)[RAW]
        prior = prior_variance(values.shape[1], rank)
        return {name: _pad(masked_scan(values, np.broadcast_to(mask, values.shape), prior)[0])
                for name, mask in masks.items()}

    axes = {f'{name.lower()}_axes': '|'.join(f'PC{j + 2}' for j in np.flatnonzero(mask))
            for name, mask in masks.items()}
    info = dict(oracle='PRIVILEGED_TRUE_SUPPORT_FIXED_MASK', oracle_frame=RAW, rank=rank, **axes)
    return night.Arm(ORACLE, night.NONE, tuple(masks), night.static_forecast(panel), access='DIAGNOSTIC',
                     info=info, scan=scan)


def comparisons(rank):
    """Learned versus equal-supervision ridge, unguided past top-k, spread, random and FULL; then frames."""
    pairs = []
    for frame in FRAMES:
        for suffix in ('', '_BANK'):
            mlp, ridge, top, spread, chance, prior = (basis(frame, policy, rank) + suffix
                                                     for policy in (MLP, RIDGE, TOPK, SPREAD, RANDOM, DEV_PRIOR))
            pairs += [(mlp, ridge), (mlp, prior), (ridge, prior), (mlp, top), (ridge, top), (mlp, spread),
                      (mlp, chance), (top, spread),
                      (mlp, FULL), (ridge, FULL), (top, FULL)]
    pairs += [(basis(LATENT, policy, rank) + suffix, basis(RAW, policy, rank) + suffix)
              for policy in (SPREAD, TOPK, RIDGE, MLP) for suffix in ('', '_BANK')]
    return [(night.STATIC, left, night.STATIC, right) for left, right in pairs]


def _gather(panel, components, paths):
    scores, masks = {}, {}
    for start in range(0, len(paths), 2 * SUB_BATCH):
        part, chosen = components(panel.batch(paths[start:start + 2 * SUB_BATCH]), panel.static)
        for name, values in part.items():
            scores.setdefault(name, []).append(values)
        for frame in FRAMES:
            for policy, mask in chosen[frame].items():
                masks.setdefault((frame, policy), []).append(np.asarray(mask))
    return ({name: np.concatenate(parts) for name, parts in scores.items()},
            {name: np.concatenate(parts) for name, parts in masks.items()})


@torch.no_grad()
def _diagnostics(panel, cell, store, components, scales, rank):
    """Report active count, axis inclusion, churn and first-alarm bank channel on HOLD and every scenario."""
    cal = night._read_stage(store.cell_dir(cell), 'CAL')
    if cal is None:
        raise ValueError('diagnostics need the completed CAL archive of this cell')
    rows = []
    for role, scenario in (('HOLD', None), *(('ALT', item) for item in SCENARIOS)):
        raw, states = panel.draw(role, 0, night.CELLS.get(scenario, 0))
        paths, _, signs = panel.alternative(raw, states, scenario, 0)
        scores, masks = _gather(panel, components, paths)
        base = dict(cell, scenario=role if scenario is None else scenario, paths=len(paths), signs=signs,
                    diagnostic_bases=len(raw), rank=rank)
        for frame in FRAMES:
            for policy in POLICIES:
                name, mask = basis(frame, policy, rank), masks[frame, policy]
                row = dict(base, frame=frame, policy=policy, basis=name)
                window = mask[:, DETECTION]
                churn = (mask[:, 1:] != mask[:, :-1]).sum(-1) / (2 * rank)
                rows += [dict(row, measure='ACTIVE_PER_DAY', item='CLOCK', value=float(mask.sum(-1).mean())),
                         dict(row, measure='ACTIVE_DISTINCT', item='WINDOW',
                              value=float(window.any(axis=1).sum(-1).mean())),
                         dict(row, measure='CHURN', item='CLOCK', value=float(churn.mean())),
                         dict(row, measure='CHURN', item='WINDOW',
                              value=float(churn[:, DETECTION.start - 1:DETECTION.stop - 1].mean()))]
                labels = [f'PC{j + 2}' if frame == RAW else f'Z{j + 1}' for j in range(mask.shape[-1])]
                rows += [dict(row, measure='AXIS_INCLUSION', item=label, value=float(share))
                         for label, share in zip(labels, window.mean(axis=(0, 1)), strict=True)]
                members = np.stack([scores[member] / scales[member] for member in (name, FULL, PC1)])
                cutoff, _ = night.rank_boundary(cal[night.STATIC, night.NONE, bank(name)], night.MAIN_ALPHA)
                hit = night.first_hits(members.max(axis=0), cutoff)
                alarmed = np.flatnonzero(hit > 0)
                winners = members[:, alarmed, hit[alarmed] - 1].argmax(axis=0)
                rows += [dict(row, measure='FIRST_ALARM_CHANNEL', item=channel,
                              value=int(np.count_nonzero(winners == index)))
                         for index, channel in enumerate(CHANNELS)]
                rows.append(dict(row, measure='FIRST_ALARM_CHANNEL', item='ALARMED', value=len(alarmed)))
    store.upsert('L1_DIAGNOSTICS.csv', rows,
                 ('block', 'namespace', 'panel', 'seed', 'scenario', 'basis', 'measure', 'item'))


def _outside(fixed_run, *targets):
    """Refuse a write location inside the read-only prior receipt or one whose writes could enter it."""
    fixed = Path(fixed_run).resolve()
    for target in (Path(path).resolve() for path in targets):
        if target == fixed or fixed in target.parents:
            raise ValueError(f'{target} lies inside the read-only --fixed-run receipt')
        if any(folder == fixed or folder in fixed.parents for folder in (target / 'receipts', target / 'locks')):
            raise ValueError(f'{target} could write into the read-only --fixed-run receipt')


def run(fixed_run, device, store, *, model=ALIGNED, rank=RANKS[0], oracle=False):
    """Fit both DEV selectors, then calibrate every frame, policy, bank and guard jointly on fresh F3 cohorts."""
    if model not in ENCODERS or rank not in RANKS:
        raise ValueError('unregistered frozen encoder or selector rank')
    _outside(fixed_run, store.output, store.root)
    night._configure(device)
    panel = night.Panel.build(night.F3, PANEL, device, namespace=NAMESPACE, historical=False)
    common = panel.data.common
    if np.any(common.coefficient):
        raise ValueError('L1 requires the fixed TRAIN mean of the frozen encoder frame')
    frames = Frames(panel, fixed_run, model, panel.batch(panel.data.raw))
    panel.source = NightSource(night.F3, PANEL, EVAL_NAMESPACE)
    cell = night._cell(night.Block(f'{BLOCK}_{model}_K{rank}', (night.F3,), (PANEL,), (SEED,)), COHORT, panel, SEED)
    dev = {stream: frames(panel.batch(dev_paths(panel, stream)), common.covariance) for stream in DEV_STREAMS}
    selectors, report, chosen = {}, [], {}
    for index, frame in enumerate(FRAMES):
        selectors[frame], rows = learn_selectors(dev['FIT'][frame], dev['HELD'][frame], rank,
                                                 device=panel.data.device, key=(PANEL, index))
        report += [dict(cell, frame=frame, rank=rank, dev_namespace=DEV_NAMESPACE, **row) for row in rows]
        chosen.update({f'{frame.lower()}_{kind.lower()}_config': item.config
                       for kind, item in selectors[frame].items()})
    store.upsert('L1_DEV_SELECTION.csv', report, ('block', 'namespace', 'panel', 'seed', 'frame', 'policy', 'config'))

    def components(batch, covariance):
        return component_scores(frames, selectors, rank, batch, covariance)

    scales = bank_scales(panel, components)

    def scan(batch, covariance):
        return with_banks(components(batch, covariance)[0], scales, rank)

    info = dict(frames.info, **chosen, model=model, rank=rank, eligible_days=CLOCK, onset_clock_index=ONSET_INDEX,
                selection_lookback=WINDOW, scan_rule='MASKED_SCAN_OBSERVED_COUNT',
                scan_prior='PRIOR_VARIANCE(CLOCK,RANK)', scan_prior_value=prior_variance(CLOCK, rank),
                guards='RAW_FULL_PC1_ELIGIBLE_CLOCK', bank_rule='MAX_OF_VALID_Q95_SCALED_SELECTION_FULL_PC1',
                normalization_paths=NORMAL_PATHS, fit_namespace=NAMESPACE, dev_namespace=DEV_NAMESPACE,
                dev_fit_bases=DEV_BASES['FIT'], dev_held_bases=DEV_BASES['HELD'], supervised_projection='NONE',
                dev_target='SQUARED_SIGNED_PAIR_ODD_RESPONSE_POST_ONSET', selector_inputs='TRAILING_Z_Z2_ENERGY',
                selector_rule='HELDOUT_DEV_TOPK_CAPTURE',
                **{f'q95_{name.lower()}': scale for name, scale in scales.items()})
    names = selections(rank)
    arms = [night.Arm(night.STATIC, night.NONE, (*names, *map(bank, names), FULL, PC1), night.static_forecast(panel),
                      info=info, scan=scan)]
    specs = comparisons(rank)
    if oracle:
        arms.append(oracle_arm(panel, frames, rank))
        specs += [(ORACLE, oracle_basis(support, rank), night.STATIC, basis(RAW, MLP, rank))
                  for support in ORACLE_SUPPORTS]
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, specs), COUNTS, store, sub_batch=SUB_BATCH)
    _diagnostics(panel, cell, store, components, scales, rank)


def main(argv=None):
    """Run the L1 learned stable-frame selector pilot from one absolute, read-only prior receipt."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--fixed-run', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', choices=ENCODERS, default=ALIGNED)
    parser.add_argument('--rank', type=int, choices=RANKS, default=RANKS[0])
    parser.add_argument('--oracle', action='store_true')
    args = parser.parse_args(argv)
    if not args.fixed_run.is_absolute() or not args.fixed_run.is_dir():
        parser.error('--fixed-run must be the absolute path of an existing prior receipt')
    try:
        _outside(args.fixed_run, args.output, args.root)
    except ValueError as error:
        parser.error(str(error))
    run(args.fixed_run, args.device, night.Store(args.output, args.root), model=args.model, rank=args.rank,
        oracle=args.oracle)


if __name__ == '__main__':
    main()

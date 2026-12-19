import argparse
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import torch
from torch import nn

from . import p3
from .p3 import BATCH, predict_windows
from .sources import F1, F2, GENERATORS
from .temporal import CONTEXT, TARGET, history, qml_loss, training_future


F3 = 'F3_SWITCH_COV'
GAUSSIAN_IID, STUDENT_IID = 'GAUSSIAN_IID', 'STUDENT_T7_IID'
F4_CONTINUOUS = 'F4_CONTINUOUS'
TEMP_800, TEMP_1600, TEMP_RESTART = 'TEMP_800', 'TEMP_1600', 'TEMP_RESTART_800_800'
ALIGNED, SHUFFLED, MOMENT = 'JEPA_ALIGNED_800_800', 'JEPA_SHUFFLED_800_800', 'MOMENT_800_800'
ARMS = (TEMP_800, TEMP_1600, TEMP_RESTART, ALIGNED, SHUFFLED, MOMENT)
LR, WEIGHT_DECAY = 3e-4, .01
EMA_LOW, EMA_HIGH = .996, .9995
ANCHOR_BATCH = 512
GENERATOR_KEYS = {F1: 0, F2: 1, F3: 2, GAUSSIAN_IID: 3, STUDENT_IID: 4, F4_CONTINUOUS: 5}
STREAM_KEYS = {'qml': 1, 'pretrain': 2, 'anchor': 3, 'warmup': 4, 'shuffle': 5, 'moment': 6}
V2_STREAMS = ('qml', 'pretrain', 'anchor')
DERANGEMENT = 'PATH_GROUPED_CIRCULAR_DERANGEMENT'
PAIRED = 'DISTINCT_PATH_PAIRED_UNIFORM'
PLANS = {
    TEMP_800: (('qml', 'qml', 'QML', True),),
    TEMP_1600: (('qml_warmup', 'warmup', 'QML', True), ('qml', 'qml', 'QML', False)),
    TEMP_RESTART: (('qml_warmup', 'warmup', 'QML', True), ('qml', 'qml', 'QML', True)),
    ALIGNED: (('pretrain', 'pretrain', 'ALIGNED', True), ('qml', 'qml', 'QML', True)),
    SHUFFLED: (('pretrain', 'pretrain', 'SHUFFLED', True), ('qml', 'qml', 'QML', True)),
    MOMENT: (('pretrain', 'pretrain', 'MOMENT', True), ('qml', 'qml', 'QML', True)),
}


@dataclass(frozen=True)
class MomentPretext:
    """MOMENT extension with a CPU-initialized predictor and a scalar loss closure."""

    predictor: nn.Module
    loss: Callable[[torch.Tensor, torch.Tensor], torch.Tensor]
    sequence_steps: int | None = None


@dataclass(frozen=True)
class Phase:
    """Every batch of one optimization phase, drawn before optimization."""

    name: str
    stream: str
    objective: str
    reset: bool
    ids: np.ndarray
    times: np.ndarray
    future_ids: np.ndarray | None = None
    future_times: np.ndarray | None = None
    policy: str | None = None

    @property
    def updates(self):
        """Return the number of updates in this phase."""
        return len(self.ids)


class _Clock:
    def __init__(self, device):
        self.device = torch.device(device)
        self.wall = self.cpu = 0.
        self._started = None

    def _sync(self):
        if self.device.type == 'cuda':
            torch.cuda.synchronize(self.device)

    def start(self):
        self._sync()
        self._started = (time.perf_counter(), time.process_time())

    def stop(self):
        if self._started is None:
            return 0., 0.
        self._sync()
        wall = time.perf_counter() - self._started[0]
        cpu = time.process_time() - self._started[1]
        self._started = None
        self.wall += wall
        self.cpu += cpu
        return wall, cpu


def stream_generator(source, seed, stream):
    """Return one named numpy stream, identical to p3._generator for the V2 F1/F2 streams."""
    if stream not in STREAM_KEYS:
        raise ValueError(f'unknown training stream: {stream}')
    if source.generator in GENERATORS and stream in V2_STREAMS:
        return p3._generator(source, seed, stream)
    if source.generator not in GENERATOR_KEYS:
        raise ValueError(f'no registered stream key for generator {source.generator}')
    return np.random.default_rng(np.random.SeedSequence([source.namespace, 5, GENERATOR_KEYS[source.generator],
                                                         source.panel, STREAM_KEYS[stream], seed]))


def draw_batches(rng, n_paths, days, steps, batch_size, target):
    """Draw (steps, batch) path and day indices with the exact call order of p3._sample."""
    if n_paths < 1 or steps < 1 or batch_size < 1 or days < CONTEXT + target:
        raise ValueError('batches require paths, updates and days covering context and target')
    ids = np.empty((steps, batch_size), dtype=np.int64)
    times = np.empty((steps, batch_size), dtype=np.int64)
    for step in range(steps):
        ids[step] = rng.integers(n_paths, size=batch_size)
        times[step] = rng.integers(CONTEXT, days - target + 1, size=batch_size)
    return ids, times


def trajectory_labels(raw):
    """Label paths by content so duplicated trajectories share one label."""
    raw = np.asarray(raw)
    flat = np.ascontiguousarray(raw.reshape(len(raw), -1))
    return np.unique(flat, axis=0, return_inverse=True)[1].reshape(-1).astype(np.int64)


def path_derangement(labels, rng):
    """Permute batch slots so each slot gets another trajectory's window, keeping the multiset."""
    labels = np.asarray(labels).reshape(-1)
    size = labels.size
    if size == 0:
        raise ValueError('empty batch')
    unique, inverse, counts = np.unique(labels, return_inverse=True, return_counts=True)
    largest = int(counts.max())
    if 2 * largest > size:
        raise ValueError('no cross-trajectory permutation exists when one path fills over half a batch')
    slots = rng.permutation(size)
    rank = rng.permutation(unique.size)[inverse.reshape(-1)[slots]]
    ring = slots[np.argsort(rank, kind='stable')]
    shift = int(rng.integers(largest, size - largest + 1))
    permutation = np.empty(size, dtype=np.int64)
    permutation[ring] = np.roll(ring, -shift)
    return permutation


def cross_path_futures(ids, times, labels, days, rng):
    """Give every context a future window from another TRAIN trajectory under one fit-wide policy.

    If every batch admits it, a path-grouped circular derangement permutes the batch's own futures
    (exact multiset); otherwise every slot draws a uniform day on a uniform other trajectory.
    """
    ids = np.asarray(ids, dtype=np.int64)
    times = np.asarray(times, dtype=np.int64)
    labels = np.asarray(labels).reshape(-1)
    if ids.ndim != 2 or ids.shape != times.shape or ids.shape[1] < 1 or np.unique(labels).size < 2:
        raise ValueError('cross-trajectory futures need (steps, batch) indices and two distinct trajectories')
    batch_labels = labels[ids]
    if all(2 * np.unique(row, return_counts=True)[1].max() <= row.size for row in batch_labels):
        permutations = np.stack([path_derangement(row, rng) for row in batch_labels])
        rows = np.arange(len(ids))[:, None]
        return ids[rows, permutations], times[rows, permutations], DERANGEMENT
    unique, inverse = np.unique(labels, return_inverse=True)
    inverse = inverse.reshape(-1)
    pools = [np.flatnonzero(inverse != k) for k in range(unique.size)]
    sizes = np.array([pool.size for pool in pools])
    table = np.zeros((unique.size, sizes.max()), dtype=np.int64)
    for k, pool in enumerate(pools):
        table[k, :pool.size] = pool
    future_ids, future_times = np.empty_like(ids), np.empty_like(times)
    for step, row in enumerate(inverse[ids]):
        future_ids[step] = table[row, rng.integers(sizes[row])]
        future_times[step] = rng.integers(CONTEXT, days - TARGET + 1, size=row.size)
    return future_ids, future_times, PAIRED


def batch_plan(source, seed, arm, labels, days, *, steps=800, batch_size=BATCH):
    """Draw every batch of one arm from its registered streams before any optimization."""
    if arm not in PLANS:
        raise ValueError(f'unknown NIGHT arm: {arm}')
    labels = np.asarray(labels).reshape(-1)
    phases = []
    for name, stream, objective, reset in PLANS[arm]:
        target = 1 if objective == 'QML' else TARGET
        ids, times = draw_batches(stream_generator(source, seed, stream), len(labels), days, steps, batch_size, target)
        future_ids = future_times = policy = None
        if objective in ('ALIGNED', 'MOMENT'):
            future_ids, future_times = ids, times
        elif objective == 'SHUFFLED':
            future_ids, future_times, policy = cross_path_futures(ids, times, labels, days,
                                                                  stream_generator(source, seed, 'shuffle'))
        phases.append(Phase(name, stream, objective, reset, ids, times, future_ids, future_times, policy))
    return tuple(phases)


def ema_decay(step, updates):
    """Return the V2 cosine EMA decay rising from .996 to .9995 over a pretext phase."""
    return EMA_HIGH - (EMA_HIGH - EMA_LOW) * .5 * (1 + math.cos(math.pi * step / max(1, updates - 1)))


@torch.no_grad()
def anchor_scale(model, paths, source, seed):
    """Compute the V2 fixed teacher scale from the registered anchor stream."""
    ids, times = draw_batches(stream_generator(source, seed, 'anchor'), len(paths), paths.shape[1], 1,
                              ANCHOR_BATCH, TARGET)
    future = training_future(paths, torch.as_tensor(ids[0], device=paths.device),
                             torch.as_tensor(times[0], device=paths.device), role='TRAIN')
    std = model.even_teacher(future).std(dim=0, unbiased=False)
    return std.clamp_min(std.median().clamp_min(1e-6) * .05)


@torch.no_grad()
def window_qml(model, tensors):
    """Return model and baseline QML over every day from index CONTEXT of normal paths."""
    x, innovation, baseline = tensors
    forecast = predict_windows(model, x, baseline)
    return (float(qml_loss(forecast[:, CONTEXT:], innovation[:, CONTEXT:])),
            float(qml_loss(baseline[:, CONTEXT:], innovation[:, CONTEXT:])))


def _stem(data, arm, seed, raw_train):
    source = data.source
    size = f'{len(raw_train)}x{raw_train.shape[1]}'
    return f'{source.namespace}_{source.generator}_panel{source.panel}_seed{int(seed)}_{arm}_train{size}'


def checkpoint_path(checkpoint_dir, data, arm, seed, raw_train, qml_step):
    """Return the deterministic snapshot file of one fit after qml_step cumulative QML updates."""
    return Path(checkpoint_dir) / f'{_stem(data, arm, seed, raw_train)}_qml{int(qml_step):04d}.pt'


def manifest_path(checkpoint_dir, data, arm, seed, raw_train):
    """Return the JSON file listing every diagnostic row of one fit."""
    return Path(checkpoint_dir) / f'{_stem(data, arm, seed, raw_train)}_rows.json'


def mark_selection(rows):
    """Flag the fixed final QML snapshot and the VALID-QML-selected snapshot in place."""
    candidates = [row for row in rows if row['selectable']]
    if not candidates:
        raise ValueError('no QML snapshot to select')
    final = max(row['qml_step'] for row in candidates)
    best = min(candidates, key=lambda row: (row['valid_qml'], row['qml_step']))
    for row in rows:
        row['fixed'] = row['selectable'] and row['qml_step'] == final
        row['valid_selected'] = row is best
        row['fixed_qml_step'], row['selected_qml_step'] = final, best['qml_step']
    return rows


def _positive_int(value):
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool) and value >= 1


def _check_inputs(data, raw_train, raw_valid, arm, steps, batch_size, snapshot_steps, moment):
    if arm not in ARMS:
        raise ValueError(f'unknown NIGHT arm: {arm}')
    if (arm == MOMENT) != (moment is not None):
        raise ValueError('MOMENT_800_800 requires a pretext builder and no other arm accepts one')
    if data.reference not in ('STATIC', p3.GROUPED_BASE):
        raise ValueError('NIGHT training requires its STATIC or fixed grouped EWMA reference')
    if not (_positive_int(steps) and _positive_int(batch_size) and all(_positive_int(s) for s in snapshot_steps)):
        raise ValueError('steps, batch size and snapshot steps must be positive integers')
    raw_train = np.asarray(raw_train, dtype=np.float64)
    raw_valid = np.asarray(raw_valid, dtype=np.float64)
    if (raw_train.ndim != 3 or not 1 <= len(raw_train) <= len(data.raw)
            or not CONTEXT + TARGET <= raw_train.shape[1] <= data.raw.shape[1]
            or raw_train.shape[2] != data.raw.shape[2] or not np.isfinite(raw_train).all()):
        raise ValueError('raw_train must have the dimensions of a finite TRAIN prefix')
    if (raw_valid.ndim != 3 or len(raw_valid) < 1 or raw_valid.shape[2] != raw_train.shape[2]
            or raw_valid.shape[1] <= CONTEXT or not np.isfinite(raw_valid).all()):
        raise ValueError('raw_valid must be finite trajectories longer than the context')
    if not np.array_equal(raw_train, data.raw[:len(raw_train), :raw_train.shape[1]]):
        raise ValueError('raw_train must be the full TRAIN sample or its leading path and day subset')
    return raw_train, raw_valid


def _clone(module):
    return {key: value.detach().clone() for key, value in module.state_dict().items()}


def _same(module, state):
    current = module.state_dict()
    return current.keys() == state.keys() and all(torch.equal(current[key], state[key]) for key in state)


def _build_moment(builder, model, source, seed, device):
    rng = stream_generator(source, seed, 'moment')
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(seed)
        pretext = builder(model, rng)
    if (not isinstance(pretext, MomentPretext) or not isinstance(pretext.predictor, nn.Module)
            or not callable(pretext.loss)):
        raise TypeError('the MOMENT builder must return a MomentPretext')
    head = {id(parameter) for parameter in model.head.parameters()}
    if any(id(parameter) in head for parameter in pretext.predictor.parameters()):
        raise ValueError('the MOMENT predictor must not share the QML head')
    pretext.predictor.to(device)
    return pretext


def _parameters(model, objective, pretext):
    extra = model.head if objective == 'QML' else pretext.predictor if objective == 'MOMENT' else model.predictor
    parameters, seen = [], set()
    for parameter in (*model.encoder.parameters(), *extra.parameters()):
        if parameter.requires_grad and id(parameter) not in seen:
            seen.add(id(parameter))
            parameters.append(parameter)
    return parameters


def _sequence_steps(objective, batch_size, pretext):
    if objective == 'QML':
        return batch_size * CONTEXT
    if objective == 'MOMENT':
        return None if pretext.sequence_steps is None else batch_size * pretext.sequence_steps
    return batch_size * (CONTEXT + 4 * TARGET)


def _optimizer_step(optimizer):
    state = optimizer.state.get(optimizer.param_groups[0]['params'][0], {})
    return int(state['step']) if 'step' in state else 0


def _update(model, optimizer, tensors, phase, step, anchor, pretext, qml_objective=None):
    paths, residual, baseline = tensors
    ids = torch.as_tensor(phase.ids[step], device=paths.device)
    times = torch.as_tensor(phase.times[step], device=paths.device)
    past = history(paths, ids, times)
    optimizer.zero_grad(set_to_none=True)
    if phase.objective == 'QML':
        base, target = baseline[ids, times], residual[ids, times]
        loss = qml_loss(model(past, base), target) if qml_objective is None else qml_objective(model, past, base, target)
    else:
        future = training_future(paths, torch.as_tensor(phase.future_ids[step], device=paths.device),
                                 torch.as_tensor(phase.future_times[step], device=paths.device), role='TRAIN')
        if phase.objective == 'MOMENT':
            loss = pretext.loss(past, future)
            if not isinstance(loss, torch.Tensor) or loss.ndim != 0:
                raise ValueError('the MOMENT loss must return a scalar tensor')
        else:
            loss = model.pretrain_loss(past, future, anchor)
    if not torch.isfinite(loss):
        raise FloatingPointError(f'nonfinite {phase.name} training loss at update {step + 1}')
    loss.backward()
    optimizer.step()
    if phase.objective in ('ALIGNED', 'SHUFFLED'):
        model.ema_update(ema_decay(step, phase.updates))
    return float(loss.detach())


def _atomic(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    write(temporary)
    temporary.replace(path)


def train_arm(data, raw_train, raw_valid, arm, seed, checkpoint_dir, *, steps=800, batch_size=BATCH,
              snapshot_steps=(100, 200, 400, 800, 1600), moment=None, model=None, pre_qml_checkpoint=None,
              wall_deadline=None, qml_objective=None):
    """Fit one NIGHT arm on raw_train and return the model with one diagnostic row per snapshot."""
    if wall_deadline is not None and (arm != TEMP_800 or not math.isfinite(wall_deadline)
                                      or wall_deadline <= time.perf_counter()):
        raise ValueError('a future wall deadline is supported for scratch TEMP only')
    raw_train, raw_valid = _check_inputs(data, raw_train, raw_valid, arm, steps, batch_size, snapshot_steps, moment)
    seed, steps, batch_size = int(seed), int(steps), int(batch_size)
    train, valid = data.batch_tensors(raw_train), data.batch_tensors(raw_valid)
    plan = batch_plan(data.source, seed, arm, trajectory_labels(raw_train), raw_train.shape[1],
                      steps=steps, batch_size=batch_size)
    model = data.model(seed) if model is None else model.to(data.device)
    initial, initial_head = _clone(model), _clone(model.head)
    anchor = anchor_scale(model, train[0], data.source, seed) if arm in (ALIGNED, SHUFFLED) else None
    pretext = _build_moment(moment, model, data.source, seed, data.device) if arm == MOMENT else None
    if not _same(model, initial):
        raise ValueError('pretext setup changed the shared initial weights')
    total_qml = sum(phase.updates for phase in plan if phase.objective == 'QML')
    marks = {int(s) for s in snapshot_steps if s <= total_qml} | {total_qml}
    fit = dict(arm=arm, seed=seed, generator=str(data.source.generator), panel=int(data.source.panel),
               n_train_paths=len(raw_train), n_train_days=raw_train.shape[1],
               n_valid_paths=len(raw_valid), n_valid_days=raw_valid.shape[1],
               batch_size=batch_size, phase_updates=steps, qml_window_start=CONTEXT, device=str(data.device),
               optimizer_reset_at_boundary=None if len(plan) == 1 else bool(plan[-1].reset),
               shuffle_policy=next((phase.policy for phase in plan if phase.policy), None))
    clock = _Clock(data.device)
    count = dict(updates=0, qml=0, pretext=0, sequence=0)
    rows, optimizer = [], None
    snapshot_wall = 0.
    for index, phase in enumerate(plan):
        if phase.objective == 'QML' and count['qml'] == 0:
            if not _same(model.head, initial_head):
                raise ValueError('the QML head must start from the shared initialization')
            if pre_qml_checkpoint is not None:
                encoder = {key: value.detach().cpu() for key, value in model.encoder.state_dict().items()}
                _atomic(Path(pre_qml_checkpoint), lambda path: torch.save(encoder, path))
        if phase.reset or optimizer is None:
            optimizer = torch.optim.AdamW(_parameters(model, phase.objective, pretext), lr=LR,
                                          weight_decay=WEIGHT_DECAY)
        per_update = _sequence_steps(phase.objective, batch_size, pretext)
        losses, phase_wall, phase_cpu = [], 0., 0.
        clock.start()
        for step in range(phase.updates):
            losses.append(_update(model, optimizer, train, phase, step, anchor, pretext, qml_objective))
            count['updates'] += 1
            count['qml' if phase.objective == 'QML' else 'pretext'] += 1
            count['sequence'] = None if count['sequence'] is None or per_update is None else count['sequence'] + per_update
            time_limit = wall_deadline is not None and time.perf_counter() + snapshot_wall >= wall_deadline
            final = step + 1 == phase.updates or time_limit
            if not ((count['qml'] in marks or time_limit) if phase.objective == 'QML' else final):
                continue
            wall, cpu = clock.stop()
            phase_wall, phase_cpu = phase_wall + wall, phase_cpu + cpu
            snapshot_start = time.perf_counter() if wall_deadline is not None else None
            train_qml, train_base = window_qml(model, train)
            valid_qml, valid_base = window_qml(model, valid)
            row = dict(fit, phase=phase.name, stream=phase.stream, objective=phase.objective, phase_index=index,
                       phase_update=step + 1, updates=count['updates'], qml_step=count['qml'],
                       pretext_updates=count['pretext'], examples=batch_size * count['updates'],
                       qml_examples=batch_size * count['qml'], pretext_examples=batch_size * count['pretext'],
                       encoder_sequence_steps=count['sequence'], loss=losses[-1], loss_mean=float(np.mean(losses)),
                       optimizer_state_step=_optimizer_step(optimizer), train_wall_seconds=clock.wall,
                       train_cpu_seconds=clock.cpu, phase_wall_seconds=phase_wall, phase_cpu_seconds=phase_cpu,
                       train_qml=train_qml, train_baseline_qml=train_base, valid_qml=valid_qml,
                       valid_baseline_qml=valid_base, selectable=phase.objective == 'QML', checkpoint=None,
                       fixed=False, valid_selected=False)
            if row['selectable']:
                path = checkpoint_path(checkpoint_dir, data, arm, seed, raw_train, count['qml'])
                row['checkpoint'] = str(path)
                payload = dict(state={key: value.detach().cpu() for key, value in model.state_dict().items()},
                               metrics=dict(row))
                _atomic(path, lambda target: torch.save(payload, target))
            rows.append(row)
            losses = []
            if wall_deadline is not None:
                now = time.perf_counter()
                snapshot_wall = max(snapshot_wall, now - snapshot_start)
                if time_limit or now >= wall_deadline:
                    break
            if not final:
                clock.start()
        clock.stop()
    mark_selection(rows)
    _atomic(manifest_path(checkpoint_dir, data, arm, seed, raw_train),
            lambda target: target.write_text(json.dumps(rows, indent=1)))
    return model, rows


def retrospective(output, checkpoint_dir):
    """Run N1A fits and score new and archived schedules on the same fresh normal paths."""
    import pandas as pd

    from jepadrift.pipelines import save_fair_csv

    from .fast_v2 import TEMP_MATCHED, checkpoint, fit_data
    from .p1 import _configure_device
    from .p3 import JEPA, LABEL, TEMP

    _configure_device('cuda')
    path = output / 'TRAINING.csv'
    published = pd.read_csv(path, float_precision='round_trip') if path.exists() else pd.DataFrame()
    if not published.empty:
        published = published.loc[published['block'] != 'N1A']
    rows = []
    for generator in GENERATORS:
        for panel in (0, 1):
            data = fit_data(generator, panel)
            valid = data.source.draw('P3_HOLD', 32, 256, cell=91)
            tensors = data.batch_tensors(valid)
            seed = 101
            base = dict(campaign='JEPA_COND_NIGHT_20261219', scientific_label=LABEL, final_status='FINAL_GO_ABSENT', block='N1A',
                        generator=generator, panel=panel, seed=seed, namespace=data.source.namespace,
                        validation_role='P3_HOLD_CELL_91', n_train_paths=len(data.raw), n_train_days=data.raw.shape[1],
                        n_valid_paths=len(valid), n_valid_days=valid.shape[1])
            model = data.model(seed)
            for arm in ('STATIC', TEMP, JEPA, TEMP_MATCHED):
                phases = ()
                if arm == 'STATIC':
                    _, quality = window_qml(model, tensors)
                else:
                    prior = torch.load(checkpoint(generator, panel, seed, arm), map_location='cpu', weights_only=True)
                    model.load_state_dict(prior['state'])
                    quality, _ = window_qml(model, tensors)
                    phases = prior['metrics']['phases']
                qml_steps = sum(phase['updates'] for phase in phases if phase['phase'] == 'qml')
                updates = sum(phase['updates'] for phase in phases)
                rows.append(dict(base, arm=arm, valid_qml=quality, qml_step=qml_steps, updates=updates,
                                 pretext_updates=updates - qml_steps, fixed=True, valid_selected=False,
                                 fit_origin='FAST_V2'))
            for arm in (TEMP_800, TEMP_RESTART, SHUFFLED):
                manifest = manifest_path(checkpoint_dir, data, arm, seed, data.raw)
                if manifest.exists():
                    diagnostics = json.loads(manifest.read_text())
                else:
                    _, diagnostics = train_arm(data, data.raw, valid, arm, seed, checkpoint_dir)
                for row in diagnostics:
                    rows.append(dict({k: v for k, v in row.items() if k != 'checkpoint'}, **base, fit_origin='NIGHT'))
                _atomic(path, lambda tmp: save_fair_csv(pd.concat([published, pd.DataFrame(rows)], ignore_index=True), tmp))
                print(generator, panel, arm, next(row['valid_qml'] for row in diagnostics if row['fixed']), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run the NIGHT retrospective covariance comparison')
    parser.add_argument('--output', type=Path, default=Path('results/jepa_cond/JEPA_COND_NIGHT_20261219'))
    parser.add_argument('--checkpoints', type=Path, default=Path('logs/jepa_cond/night/checkpoints/N1A'))
    args = parser.parse_args()
    retrospective(args.output, args.checkpoints)

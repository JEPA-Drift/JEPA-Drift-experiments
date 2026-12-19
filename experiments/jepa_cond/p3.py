import argparse
import json
import math
import resource
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from .forecasts import CommonFit, FactorGarch, ewma_covariance
from .p1 import ALT, CAL, HOLD, SUPPORTS, _configure_device
from .sources import GENERATORS, P, SyntheticSource
from .task_runner import CAMPAIGN, atomic_json, digest, read_json
from .temporal import CONTEXT, TARGET, TemporalCovariance, history, qml_loss, training_future


LABEL = 'EXPLORATORY_NOT_CONFIRMATORY'
BASELINES = ('STATIC', 'EWMA', 'FACTOR_GARCH')
TEMP, JEPA = 'TEMP_QML', 'JEPA_PRETRAIN_QML'
NEURAL = (TEMP, JEPA)
SEEDS = (101, 102)
BATCH = 128
SCHEDULE = {TEMP: (('qml', 1600),), JEPA: (('pretrain', 800), ('qml', 800))}
GROUPED_BASE, GROUPED_DECAY, GROUPED_WEIGHT = 'EWMA_GROUPED_FIXED_090_050', .90, .50


def select_references(records, informative):
    """Freeze the most accurate eligible conditional reference on informative DEV cells."""
    required = {}
    for cell in informative:
        required.setdefault(cell['generator'], set()).update((cell['support'], cell['intensity'], p) for p in (0, 1))
    picked = {}
    for generator, cells in sorted(required.items()):
        candidates = []
        for arm in BASELINES:
            rows = [r for r in records if r['generator'] == generator and r['arm'] == arm
                    and (r['support'], r['intensity'], r['panel']) in cells]
            if ({(r['support'], r['intensity'], r['panel']) for r in rows} == cells and len(rows) == len(cells)
                    and all(r['eligible'] and math.isfinite(r['capped_loss']) for r in rows)):
                candidates.append((float(np.mean([r['capped_loss'] for r in rows])), arm))
        if candidates:
            picked[generator] = min(candidates)[1]
    return picked


@torch.no_grad()
def predict_windows(model, standardized, baseline, batch=512):
    """Forecast every day from previous observations, keeping the baseline during startup."""
    if (standardized.ndim != 3 or baseline.shape != (*standardized.shape, standardized.shape[-1])
            or batch < 1):
        raise ValueError('prediction requires matching trajectories and baseline forecasts')
    result = baseline.clone()
    days = standardized.shape[1] - CONTEXT
    for start in range(0, len(standardized) * max(0, days), batch):
        flat = torch.arange(start, min(start + batch, len(standardized) * days), device=standardized.device)
        paths, times = flat // days, flat % days + CONTEXT
        result[paths, times] = model(history(standardized, paths, times), baseline[paths, times])
    return result


@dataclass
class TrainingData:
    source: SyntheticSource
    common: CommonFit
    factor: FactorGarch | None
    reference: str
    device: torch.device
    raw: np.ndarray

    @classmethod
    def fit(cls, source, reference, device):
        """Fit the shared non-neural objects on exactly the common TRAIN trajectories."""
        raw = source.draw('TRAIN', 16, 256)
        common = CommonFit.fit(raw, source.generator)
        try:
            factor = FactorGarch.fit(common.residual(raw))
        except (ValueError, np.linalg.LinAlgError):
            if reference == 'FACTOR_GARCH':
                raise
            factor = None
        return cls(source, common, factor, reference, torch.device(device), raw)

    def covariance(self, arm, innovation):
        """Compute one frozen non-neural covariance arm on observed past innovations."""
        if arm == 'STATIC':
            return np.broadcast_to(self.common.covariance, (*innovation.shape, P)).copy()
        if arm == 'EWMA':
            return ewma_covariance(innovation, self.common.covariance)
        if arm == 'FACTOR_GARCH' and self.factor is not None:
            return self.factor.forecast(innovation)
        if arm == GROUPED_BASE:
            from .night_forecasts import GROUPED, ewma_forecast

            return ewma_forecast(innovation, self.common.covariance, GROUPED, GROUPED_DECAY, GROUPED_WEIGHT)
        raise ValueError(f'no valid frozen covariance forecast for {arm}')

    def batch_tensors(self, raw):
        """Use the same standardized paths, innovation and selected baseline for both arms."""
        innovation = self.common.residual(raw)
        values = (raw / self.common.scale, innovation, self.covariance(self.reference, innovation))
        return tuple(torch.as_tensor(item, dtype=torch.float64, device=self.device) for item in values)

    def model(self, seed):
        """Build identically seeded matched architectures with fixed TRAIN axes."""
        v, axes = np.linalg.eigh(self.common.covariance)
        if np.any(v <= 0):
            raise ValueError('nonpositive TRAIN covariance spectrum')
        return TemporalCovariance(np.diag(self.common.covariance).copy(), axes[:, -5:].copy(), seed=seed).to(self.device)


def _generator(source, seed, phase):
    phase_id = {'qml': 1, 'pretrain': 2, 'anchor': 3}[phase]
    return np.random.default_rng(np.random.SeedSequence([source.namespace, 5, GENERATORS.index(source.generator),
                                                         source.panel, phase_id, seed]))


def _sample(paths, rng, count, phase):
    target = TARGET if phase in ('pretrain', 'anchor') else 1
    ids = torch.as_tensor(rng.integers(len(paths), size=count), device=paths.device)
    times = torch.as_tensor(rng.integers(CONTEXT, paths.shape[1] - target + 1, size=count), device=paths.device)
    return ids, times


def _anchor(model, paths, source, seed):
    ids, times = _sample(paths, _generator(source, seed, 'anchor'), 512, 'anchor')
    teacher = model.even_teacher(training_future(paths, ids, times, role='TRAIN'))
    std = teacher.std(dim=0, unbiased=False)
    return std.clamp_min(std.median().clamp_min(1e-6) * .05)


def _phase(model, arrays, source, seed, phase, steps, anchor=None):
    paths, residual, baseline = arrays
    params = list(model.encoder.parameters())
    params += list((model.predictor if phase == 'pretrain' else model.head).parameters())
    optimizer = torch.optim.AdamW(params, lr=3e-4, weight_decay=.01)
    rng = _generator(source, seed, phase)
    if paths.is_cuda:
        torch.cuda.synchronize(paths.device)
    start = time.perf_counter()
    losses = []
    for step in range(steps):
        ids, times = _sample(paths, rng, BATCH, phase)
        past = history(paths, ids, times)
        optimizer.zero_grad(set_to_none=True)
        if phase == 'pretrain':
            future = training_future(paths, ids, times, role='TRAIN')
            loss = model.pretrain_loss(past, future, anchor)
        else:
            loss = qml_loss(model(past, baseline[ids, times]), residual[ids, times])
        if not torch.isfinite(loss):
            raise FloatingPointError(f'nonfinite {phase} training loss at update {step + 1}')
        loss.backward()
        optimizer.step()
        if phase == 'pretrain':
            beta = .9995 - (.9995 - .996) * .5 * (1 + math.cos(math.pi * step / 799))
            model.ema_update(beta)
        if (step + 1) % 100 == 0 or step + 1 == steps:
            losses.append(dict(update=step + 1, value=float(loss.detach())))
    if paths.is_cuda:
        torch.cuda.synchronize(paths.device)
    return dict(phase=phase, updates=steps, examples=BATCH * steps,
                encoder_sequence_steps=BATCH * steps * (CONTEXT + 4 * TARGET if phase == 'pretrain' else CONTEXT),
                synchronized_wall_seconds=time.perf_counter() - start, losses=losses)


def _fit_arm(data, arrays, arm, seed, *, profile=False):
    model = data.model(seed)
    anchor = _anchor(model, arrays[0], data.source, seed) if arm == JEPA else None
    phases = []
    for phase, steps in SCHEDULE[arm]:
        if profile:
            _phase(model, arrays, data.source, seed, phase, 4, anchor)
        phases.append(_phase(model, arrays, data.source, seed, phase, 24 if profile else steps, anchor))
    return model, phases


def _verified_p1(output, design):
    gate = read_json(output / 'p1_gate.json')
    if gate['campaign'] != CAMPAIGN or gate['design_sha256'] != digest(design):
        raise ValueError('P3 requires the verified P1 gate from the frozen design')
    for name, checksum in gate['outputs'].items():
        if digest(output / name) != checksum:
            raise ValueError(f'P1 artifact changed: {name}')
    return gate


def _profile(references, gate):
    from .p3_eval import evaluation_profile

    trials = []
    evaluation = {}
    for generator, reference in references.items():
        started = time.perf_counter()
        data = TrainingData.fit(SyntheticSource(generator, 0), reference, 'cuda')
        arrays = data.batch_tensors(data.raw)
        fit_seconds = time.perf_counter() - started
        models = {}
        for arm in NEURAL:
            for repetition in range(3):
                models[arm], phases = _fit_arm(data, arrays, arm, 101, profile=True)
                elapsed = sum(p['synchronized_wall_seconds'] * expected / p['updates']
                              for p, (_, expected) in zip(phases, SCHEDULE[arm], strict=True))
                trials.append(dict(generator=generator, arm=arm, repetition=repetition, phases=phases,
                                   projected_seconds=elapsed))
        rate = evaluation_profile(data, models)
        cells = {(support, j) for support in SUPPORTS for j in (.002, .008, .125)}
        cells.update((r['support'], r['intensity']) for r in gate['informative_cells'] if r['generator'] == generator)
        evaluation[generator] = dict(fit_seconds=fit_seconds, seconds_per_path=rate,
                                     paths_per_panel_seed=CAL + HOLD + ALT + 2 * ALT * len(cells))
    ranges = {generator: {arm: [min(row['projected_seconds'] for row in trials if row['generator'] == generator and row['arm'] == arm),
                                max(row['projected_seconds'] for row in trials if row['generator'] == generator and row['arm'] == arm)]
                          for arm in NEURAL} for generator in references}
    compatible = all(max(interval[0] for interval in pair.values()) <= min(interval[1] for interval in pair.values())
                     for pair in ranges.values())
    compute_seconds = 4 * sum(evaluation[g]['fit_seconds']
                              + evaluation[g]['seconds_per_path'] * evaluation[g]['paths_per_panel_seed']
                              + sum(interval[1] for interval in pair.values()) for g, pair in ranges.items())
    report = dict(campaign=CAMPAIGN, scientific_label=LABEL, label='RESOURCE_PROFILE_ONLY_NO_DEV_FITS',
                  p1_design_sha256=gate['design_sha256'], selected_references=references, projected_ranges=ranges,
                  status='OVERLAPPING_COMPUTE_PROJECTIONS' if compatible else 'COMPUTE_MATCH_REQUIRES_DECISION',
                  evaluation=evaluation, projected_total_wall_seconds=compute_seconds,
                  peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                  peak_gpu_bytes=torch.cuda.max_memory_reserved(), trials=trials)
    return report


def _validation(model, data):
    raw = data.source.draw('VALID', 16, 256)
    x, e, baseline = data.batch_tensors(raw)
    with torch.no_grad():
        forecast = predict_windows(model, x, baseline)
        return float(qml_loss(forecast[:, CONTEXT:], e[:, CONTEXT:])), float(qml_loss(baseline[:, CONTEXT:], e[:, CONTEXT:]))


def main():
    parser = argparse.ArgumentParser(description='Conditional DEV runner gated by P1 and measured matched work')
    parser.add_argument('--design', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--paths', type=Path, required=True)
    parser.add_argument('--compute-profile', type=Path, required=True)
    parser.add_argument('--mode', choices=('profile', 'run'), required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    args.output, args.paths, args.compute_profile = (v.resolve() for v in (args.output, args.paths, args.compute_profile))
    if (args.output != root / 'results/jepa_cond' / CAMPAIGN or not args.paths.is_relative_to(root / 'logs/jepa_cond')
            or not args.compute_profile.is_relative_to(root / 'logs/jepa_cond')):
        parser.error('P3 output and local paths must stay inside the designated worktree directories')
    gate = _verified_p1(args.output, args.design)
    annex = args.output / 'p3_design.json'
    annex_sha = digest(annex)
    if read_json(annex)['parent_design_sha256'] != gate['design_sha256']:
        parser.error('P3 annex does not match the frozen P1 design')
    informative = gate['informative_cells']
    if not informative:
        parser.error('BENCHMARK_UNINFORMATIVE_FOR_THIS_BUDGET')
    records = pd.read_csv(args.output / 'p1_curves.csv', float_precision='round_trip').to_dict('records')
    references = select_references(records, informative)
    if references.keys() != {cell['generator'] for cell in informative}:
        parser.error('NO_RISK_ELIGIBLE_REFERENCE')
    _configure_device('cuda')
    if args.mode == 'profile':
        report = _profile(references, gate)
        report['p3_annex_sha256'] = annex_sha
        atomic_json(args.compute_profile, report)
        print(json.dumps({'type': 'result', 'result': report['status']}), flush=True)
        return
    qualification = read_json(args.compute_profile)
    if (qualification['status'] != 'OVERLAPPING_COMPUTE_PROJECTIONS' or qualification['selected_references'] != references
            or qualification['p1_design_sha256'] != gate['design_sha256'] or qualification.get('p3_annex_sha256') != annex_sha):
        parser.error('P3 requires a qualified matched-work comparison for these frozen references')
    from .p3_eval import run_development

    run_development(references, informative, args.output, args.paths)


if __name__ == '__main__':
    main()

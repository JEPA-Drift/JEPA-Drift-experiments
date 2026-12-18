import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments.jepa_fast import benchmark, financial_core
from experiments.jepa_fast.evaluate import FullScan
from jepadrift.pipelines import save_fair_csv

from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .p1 import ALT, CAL, D, GRID, HOLD, ONSET, PATH_BLOCK, REFERENCE, SUPPORTS, T, _null_risk
from .p3 import BASELINES, JEPA, LABEL, NEURAL, SEEDS, TEMP, TrainingData, _fit_arm, _validation, predict_windows
from .score import conditional_moments, prior_variance, scan
from .sources import P, SyntheticSource, signed_alternatives
from .task_runner import CAMPAIGN, atomic_json, digest


class Evaluation:
    def __init__(self, data, models):
        self.data, self.models = data, models
        self.static = FullScan(T, D, data.device)
        common = data.common
        raw_train = data.raw.reshape(-1, P)
        residual_map = benchmark.residual_map(*benchmark.preprocessor(raw_train))
        seed = int(np.random.SeedSequence([data.source.namespace, 3, data.source.panel]).generate_state(1)[0])
        raw_map = financial_core.baseline_maps(raw_train, residual_map, D, seed)['RANDOM_WHITE']
        matrix = raw_map * common.scale
        self.random = self.as_tensor(np.linalg.solve(np.linalg.cholesky(matrix @ common.covariance @ matrix.T), matrix).T)
        self.basis = self.as_tensor(common.basis)
        self.static_map = self.as_tensor(np.linalg.solve(common.covariance, common.basis))

    def as_tensor(self, values):
        return torch.as_tensor(values, dtype=torch.float64, device=self.data.device)

    @torch.no_grad()
    def score_paths(self, raw):
        innovation = self.data.common.residual(raw)
        e = self.as_tensor(innovation)
        scores = {REFERENCE: self.static(e @ self.random), 'STATIC': self.static(e @ self.static_map)}
        standard = self.as_tensor(raw / self.data.common.scale)
        base = self.as_tensor(self.data.covariance(self.data.reference, innovation))
        for arm in (*BASELINES[1:], *self.models):
            if arm == 'FACTOR_GARCH' and self.data.factor is None:
                continue
            if arm in self.models:
                covariance = predict_windows(self.models[arm], standard, base)
            elif arm == self.data.reference:
                covariance = base
            else:
                covariance = self.as_tensor(self.data.covariance(arm, innovation))
            s, j = conditional_moments(e, covariance, self.basis)
            scores[arm] = scan(s, j, prior_variance(T, D)).cpu().numpy()
        return scores


def evaluation_profile(data, models):
    """Measure one independent technical evaluation block with the complete scanner."""
    example = data.source.draw('PROFILE', 16, T, block=1)
    evaluator = Evaluation(data, models)
    start = time.perf_counter()
    evaluator.score_paths(example)
    torch.cuda.synchronize(data.device)
    return (time.perf_counter() - start) / len(example)


def _chunks(evaluator, source, role, count, boundaries=None, support=None, intensity=None):
    results = {}
    cell = 1 + SUPPORTS.index(support) * len(GRID) + GRID.index(intensity) if support else 0
    signs = 2 if support else 1
    for start in range(0, count, PATH_BLOCK):
        size = min(PATH_BLOCK, count - start)
        raw = source.draw(role, size, T, start // PATH_BLOCK, cell)
        if support is not None:
            raw = signed_alternatives(raw, ONSET, source.delta(intensity, support)).reshape(-1, T, P)
        elif role == 'P3_VOL':
            raw = financial_core.inject(raw, ONSET, variance_ratio=1.5)
        for offset in range(0, len(raw), 16 * signs):
            scores = evaluator.score_paths(raw[offset:offset + 16 * signs])
            for name, value in scores.items():
                if boundaries is None:
                    result = value.max(axis=-1)
                else:
                    result = first_hits(value, boundaries[name][0]).astype(np.int16)
                    if support is not None:
                        result = result.reshape(-1, signs)
                results.setdefault(name, []).append(result)
    return {name: np.concatenate(parts) for name, parts in results.items()}


def _pair(axes, risk, arm, reference, metric, x, y, **labels):
    fpr, fpr_ref = risk[arm]['fpr'], risk[reference]['fpr']
    return dict(axes, **labels, arm=arm, reference=reference, contrast=metric, fpr=fpr, fpr_ref=fpr_ref,
                eligible_pair=risk[arm]['eligible'] and risk[reference]['eligible'] and risk_eligible(fpr, fpr_ref),
                **paired_contrast(x, y, binary=metric.startswith('HOLD_')))


def _paired_references(name, fitted_baseline, available):
    possible = (REFERENCE, fitted_baseline, TEMP) if name == JEPA else (REFERENCE, fitted_baseline)
    return (arm for arm in dict.fromkeys(possible) if arm != name and arm in available)


def _evaluate(evaluator, informative, axes, paths):
    source = evaluator.data.source
    comparator = evaluator.data.reference
    maxima = _chunks(evaluator, source, 'P3_CAL', CAL)
    thresholds = {arm: rank_boundary(values) for arm, values in maxima.items()}
    hold = _chunks(evaluator, source, 'P3_HOLD', HOLD, thresholds)
    risk, pairs, rows = {}, [], []
    hold_events = {arm: event_outcomes(first) for arm, first in hold.items()}
    for name, hits in hold.items():
        event = hold_events[name]
        risk[name] = dict(_null_risk(hits), reference_fpr=(hold[REFERENCE] > 0).mean(),
                          eligible=risk_eligible((hits > 0).mean(), (hold[REFERENCE] > 0).mean()),
                          matched_hold_incidence=event['hit'].mean(), hold_survival=(~event['prealarm']).mean(),
                          boundary=thresholds[name][0], rank_bound=thresholds[name][1])
    for name, event in hold_events.items():
        for reference in _paired_references(name, comparator, hold):
            for metric, field in (('HOLD_FPR', 'alarm'), ('HOLD_INTERVAL', 'hit')):
                pairs.append(_pair(axes, risk, name, reference, metric, event[field], hold_events[reference][field]))
    archive = {f'{arm}__CAL_MAX': v for arm, v in maxima.items()}
    archive.update({f'{arm}__HOLD_FIRST': v for arm, v in hold.items()})
    archive.update(sign_order=np.array([-1, 1], dtype=np.int8), CAL_base=np.arange(CAL),
                   HOLD_base=np.arange(HOLD), ALT_base=np.arange(ALT))
    for code, intensity in informative + [('VOL', None)]:
        location = intensity is not None
        alternative = _chunks(evaluator, source, 'P3_ALT' if location else 'P3_VOL', ALT, thresholds,
                              code if location else None, intensity)
        scenario = f'{code}_{round(intensity * 1000):03d}' if location else 'VOL'
        archive.update({f'{arm}__ALT_FIRST__{scenario}': v for arm, v in alternative.items()})
        outcomes = {arm: event_outcomes(v) for arm, v in alternative.items()}
        for name, event in outcomes.items():
            lag = event['lag'][event['hit']]
            rows.append(dict(axes, arm=name, support=code, intensity=intensity, **risk[name],
                             recall=event['hit'].mean() if location else None,
                             nuisance_alert=None if location else event['hit'].mean(),
                             capped_loss=event['loss'].mean() if location else None,
                             conditional_lag=lag.mean() if len(lag) else None,
                             **{key: event[key].mean() for key in ('prealarm', 'late', 'no_alarm')}))
            for reference in _paired_references(name, comparator, outcomes):
                for metric, field in (('LOSS', 'loss'), ('RECALL', 'hit')) if location else (('NUISANCE', 'hit'),):
                    x, y = event[field], outcomes[reference][field]
                    if location:
                        x, y = x.mean(axis=1), y.mean(axis=1)
                    pairs.append(_pair(axes, risk, name, reference, metric, x, y, support=code, intensity=intensity))
    archive_path = paths / f'{source.generator}_panel{source.panel}_seed{axes["seed"]}.npz'
    tmp = archive_path.with_suffix('.tmp.npz')
    np.savez_compressed(tmp, **archive)
    tmp.replace(archive_path)
    reference = dict(axes, path=str(archive_path.relative_to(Path.cwd().resolve())), sha256=digest(archive_path))
    return rows, pairs, reference


def _fit_pair(data, seed, axes, paths):
    arrays = data.batch_tensors(data.raw)
    models, results = {}, []
    for arm in NEURAL:
        try:
            model, phases = _fit_arm(data, arrays, arm, seed)
            valid, baseline = _validation(model, data)
            if not np.isfinite(valid) or not np.isfinite(baseline):
                raise FloatingPointError('nonfinite validation QML')
            location = paths / f'{data.source.generator}_panel{data.source.panel}_seed{seed}_{arm}.pt'
            staging = location.with_suffix('.tmp')
            state = {key: value for key, value in model.state_dict().items() if not key.startswith(('teacher.', 'predictor.'))}
            torch.save(dict(state=state, phases=phases, reference=data.reference, exact_axes=axes), staging)
            staging.replace(location)
            models[arm] = model
            results.append(dict(axes, arm=arm, status='COMPLETE', validation_qml=valid, reference_validation_qml=baseline,
                                phases=phases, measured_training_seconds=sum(p['synchronized_wall_seconds'] for p in phases),
                                checkpoint_sha256=digest(location)))
        except (FloatingPointError, RuntimeError, ValueError) as exc:
            results.append(dict(axes, arm=arm, status='FAILED', reason=f'{type(exc).__name__}: {exc}'))
    return models, results


def _screen(references, informative, paired, fits):
    result = {}
    for generator, reference in references.items():
        cells = {(r['support'], r['intensity']) for r in informative if r['generator'] == generator}
        data = [r for r in fits if r['generator'] == generator and r['seed'] == 101 and r['status'] == 'COMPLETE']
        qualities = [r for r in data if r['arm'] == JEPA]
        reference_qml = np.mean([r['reference_validation_qml'] for r in qualities]) if qualities else None
        relative = (reference_qml - np.mean([r['validation_qml'] for r in qualities])) / abs(reference_qml) if reference_qml else None
        actual_work = {(r['panel'], r['arm']): r['measured_training_seconds'] for r in data}
        work_ok = len(actual_work) == 4 and all(actual_work[p, JEPA] <= actual_work[p, TEMP] for p in (0, 1))
        contrasts = {}
        for other in (TEMP, reference):
            rows = [r for r in paired if r['generator'] == generator and r['seed'] == 101 and r['arm'] == JEPA
                    and r['reference'] == other and r['contrast'] == 'LOSS' and (r['support'], r['intensity']) in cells]
            paired_cells = {(r['support'], r['intensity'], r['panel']) for r in rows}
            expected = {(support, j, panel) for support, j in cells for panel in (0, 1)}
            two_panel = ([float(np.mean([r['delta'] for r in rows if r['panel'] == panel])) for panel in (0, 1)]
                         if paired_cells == expected and len(rows) == len(expected) else [])
            contrasts[other] = dict(panel_loss_delta=two_panel, eligible=bool(rows) and all(r['eligible_pair'] for r in rows),
                                    pass_loss=bool(two_panel and max(two_panel) <= 2 and np.mean(two_panel) < 0))
        passed = work_ok and relative is not None and relative >= .02 and all(x['eligible'] and x['pass_loss'] for x in contrasts.values())
        result[generator] = dict(selected_reference=reference, matched_work_guard=work_ok,
                                 relative_validation_qml=float(relative) if relative is not None else None,
                                 contrasts=contrasts, proposed_final=bool(passed))
    return result


def run_development(references, informative, output, paths):
    """Execute only the gated, compute-qualified P3 grid and report disjoint endpoints."""
    paths.mkdir(parents=True, exist_ok=False)
    rows, pairs, fits, archives = [], [], [], []
    for generator, reference in references.items():
        cells = {(support, j) for support in SUPPORTS for j in (.002, .008, .125)}
        cells.update((r['support'], r['intensity']) for r in informative if r['generator'] == generator)
        for panel in (0, 1):
            data = TrainingData.fit(SyntheticSource(generator, panel), reference, 'cuda')
            for seed in SEEDS:
                axes = dict(campaign=CAMPAIGN, scientific_label=LABEL, generator=generator, panel=panel, seed=seed)
                models, fit_rows = _fit_pair(data, seed, axes, paths)
                evaluated, contrasts, archive = _evaluate(Evaluation(data, models), sorted(cells), axes, paths)
                rows.extend(evaluated)
                pairs.extend(contrasts)
                fits.extend(fit_rows)
                archives.append(archive)
                save_fair_csv(pd.DataFrame(rows), output / 'p3_curves.csv')
                save_fair_csv(pd.DataFrame(pairs), output / 'p3_paired.csv')
                atomic_json(output / 'p3_fits.json', fits)
                atomic_json(output / 'p3_first_hit_references.json', archives)
    results = _screen(references, informative, pairs, fits)
    hashes = {name: digest(output / name) for name in ('p3_curves.csv', 'p3_paired.csv', 'p3_fits.json', 'p3_first_hit_references.json')}
    atomic_json(output / 'p3_decision.json', dict(campaign=CAMPAIGN, scientific_label=LABEL, results=results,
                                                 outputs_sha256=hashes, final='FINAL_GO_ABSENT'))
    report = ['# P3 conditional DEV', '', f'`{CAMPAIGN}` · `{LABEL}` · `FINAL_GO_ABSENT`', '',
              '## Covariance QML prediction', '',
              'The held-out normal VALID forecasts used the same null mean and the frozen covariance reference selected on P1 DEV. QML compares conditional covariance forecasts. Each fit records its actual work and validation QML.',
              '', '[Fit and work records](p3_fits.json)', '', '## Volatility-only nuisance robustness', '',
              'VOL curves report the matched first-hit incidence under the registered variance multiplier 1.5. Null HOLD is a separate exposure.',
              '', '[Event and risk curves](p3_curves.csv)', '', '## Location detection', '',
              'The location curves pair both signed paths within a base. The gate uses seed 101 and reports both panels. Seed 102 is a separate replication.', '',
              '[Paired contrasts](p3_paired.csv) · [Local first-hit references](p3_first_hit_references.json)', '',
              '## Development disposition', '']
    report.extend(f'- {generator}, reference `{row["selected_reference"]}`. '
                  f'Eligible to propose FINAL under the DEV screen is `{row["proposed_final"]}`.'
                  for generator, row in results.items())
    report.extend(['', '[DEV decision and output hashes](p3_decision.json)'])
    (output / 'P3_CONDITIONAL_DEV.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    print(json.dumps({'type': 'result', 'result': 'P3_DEV_COMPLETE'}), flush=True)

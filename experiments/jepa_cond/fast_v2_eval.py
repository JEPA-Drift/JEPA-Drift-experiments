import argparse
import json
import time
from collections import defaultdict

import numpy as np
import pandas as pd
import torch

from experiments.jepa_fast.financial_core import inject
from experiments.jepa_fast.evaluate import FullScan
from jepadrift.pipelines import save_fair_csv

from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .fast_v2 import CAMPAIGN, OUTPUT, TEMP_MATCHED, checkpoint, fit_data
from .p1 import D, ONSET, PATH_BLOCK, REFERENCE, T, _configure_device
from .p3 import BASELINES, JEPA, LABEL, NEURAL, TEMP, predict_windows
from .p3_eval import Evaluation
from .score import conditional_moments, prior_variance, scan
from .sources import F1, F2, P, signed_alternatives
from .temporal import CONTEXT


CAL = HOLD = 2048
ALT = 512
SCENARIOS = {'TAIL_125': ('TAIL', .125, 1), 'DIFFUSE_125': ('DIFFUSE', .125, 2),
             'TAIL_050': ('TAIL', .05, 3), 'VOL': (None, None, 4)}
ORACLES = ('ORACLE_COV_DEPLOY_MEAN', 'ORACLE_MEAN_STATIC', 'ORACLE_MEAN_COV')


def _per_path_qml(errors, covariance):
    e = errors[:, CONTEXT:]
    c = covariance if covariance.ndim == 2 else covariance[:, CONTEXT:]
    chol, status = torch.linalg.cholesky_ex(c)
    if torch.any(status):
        raise FloatingPointError('QML received a non-SPD covariance')
    white = torch.linalg.solve_triangular(chol, e.unsqueeze(-1), upper=False).squeeze(-1)
    terms = chol.diagonal(dim1=-1, dim2=-2).log().sum(dim=-1) + .5 * white.square().sum(dim=-1)
    result = terms.mean(dim=-1).cpu().numpy()
    if not np.isfinite(result).all():
        raise FloatingPointError('nonfinite normal HOLD QML')
    return result


def _bottom_basis(data):
    c = data.common.covariance
    train = (data.raw / data.common.scale).reshape(-1, P)
    b = np.linalg.eigh(np.cov(train, rowvar=False))[1][:, :D]
    eigenvalues, axes = np.linalg.eigh(b.T @ np.linalg.solve(c, b))
    return b @ ((axes / np.sqrt(eigenvalues)) @ axes.T)


def _elapsed(cpu, wall):
    return np.array([time.process_time() - cpu, time.perf_counter() - wall])


@torch.inference_mode()
def _scores(engine, raw, mode, qml, privileged, full):
    data = engine.data
    common = data.common
    e_np = common.residual(raw)
    e = engine.as_tensor(e_np)
    static_cov = engine.as_tensor(common.covariance)
    standard = engine.as_tensor(raw / common.scale) if engine.models else None
    declared = sorted(engine.models)
    if mode == 'main':
        declared += [REFERENCE, 'FULL_INPUT', *BASELINES]
    elif mode == 'bottom':
        declared += ['STATIC']
    elif mode == 'oracle':
        declared = ['STATIC', *ORACLES]
    values, times = {}, {}
    for arm in declared:
        cpu, wall = time.process_time(), time.perf_counter()
        working_error, covariance, linear = e, static_cov, None
        if arm in engine.models:
            covariance = predict_windows(engine.models[arm], standard, static_cov.expand(*e.shape, P), batch=2048)
        elif arm in ('EWMA', 'FACTOR_GARCH'):
            if arm == 'FACTOR_GARCH' and data.factor is None:
                continue
            covariance = engine.as_tensor(data.covariance(arm, e_np))
        elif arm in ORACLES:
            oracle_mean, oracle_covariance = privileged
            if arm != 'ORACLE_COV_DEPLOY_MEAN':
                working_error = engine.as_tensor((raw - oracle_mean) / common.scale)
            if arm != 'ORACLE_MEAN_STATIC':
                covariance = engine.as_tensor(oracle_covariance / np.outer(common.scale, common.scale))
            else:
                linear = engine.static_map
        elif arm == 'STATIC':
            linear = engine.static_map
        elif arm == REFERENCE:
            linear = engine.random
        elif arm == 'FULL_INPUT':
            linear = torch.linalg.cholesky(static_cov)
        if arm == 'FULL_INPUT':
            transformed = torch.linalg.solve_triangular(linear, e.unsqueeze(-1), upper=False).squeeze(-1)
            score = full(transformed)
        elif linear is not None:
            score = engine.static(working_error @ linear)
        else:
            s, j = conditional_moments(working_error, covariance, engine.basis)
            score = scan(s, j, prior_variance(T, D)).cpu().numpy()
        quality = _per_path_qml(working_error, covariance) if qml else None
        values[arm] = score, quality
        times[arm] = _elapsed(cpu, wall)
    return values, times


def _collect(engine, mode, role, count, batch, thresholds=None, scenario=None):
    source = engine.data.source
    support, intensity, cell = SCENARIOS[scenario] if scenario else (None, None, int(mode == 'bottom' and role == 'P3_CAL'))
    signs = 2 if support else 1
    location = source.delta(intensity, support) if support else None
    cost = defaultdict(lambda: np.zeros(2))
    scores, quality = defaultdict(list), defaultdict(list)
    full = FullScan(T, P, engine.data.device) if mode == 'main' else None
    for block, offset in enumerate(range(0, count, PATH_BLOCK)):
        n = min(PATH_BLOCK, count - offset)
        privileged = None
        if mode == 'oracle':
            raw, *privileged = source.oracle_batch(role, n, T, block=block, cell=cell)
        else:
            raw = source.draw(role, n, T, block=block, cell=cell)
        if support:
            raw = signed_alternatives(raw, ONSET, location).reshape(n * signs, T, P)
        elif scenario == 'VOL':
            raw = inject(raw, ONSET, variance_ratio=1.5)
        for start in range(0, n, batch):
            stop = min(start + batch, n)
            window = slice(start * signs, stop * signs)
            oracle = (tuple(np.repeat(x[start:stop], signs, axis=0) for x in privileged) if privileged else None)
            values, elapsed = _scores(engine, raw[window], mode, role == 'P3_HOLD', oracle, full)
            for arm, (matrix, qml) in values.items():
                hit = (matrix.max(axis=1) if thresholds is None else first_hits(matrix, thresholds[arm]))
                scores[arm].append(hit.reshape(-1, signs) if signs == 2 else hit)
                cost[arm] += elapsed[arm]
                if qml is not None:
                    quality[arm].append(qml)
    return ({key: np.concatenate(parts) for key, parts in scores.items()},
            {key: np.concatenate(parts) for key, parts in quality.items()}, cost)


def _pairs(arms, mode):
    references = ((JEPA, (TEMP, 'STATIC', 'EWMA', 'FACTOR_GARCH', REFERENCE, 'FULL_INPUT')),
                  (TEMP, ('STATIC', 'EWMA', 'FACTOR_GARCH', REFERENCE, 'FULL_INPUT')))
    if mode == 'time':
        references = ((JEPA, (TEMP_MATCHED,)),)
    if mode == 'oracle':
        references = ((ORACLES[2], (*ORACLES[:2], 'STATIC')), *((arm, ('STATIC',)) for arm in ORACLES[:2]))
    return [(arm, ref) for arm, refs in references for ref in refs if arm in arms and ref in arms]


def _paired(axes, base, mode, fpr, **metrics):
    for arm, ref in _pairs(base, mode):
        for name, outcomes in metrics.items():
            a, b = outcomes[arm], outcomes[ref]
            binary = name in ('HOLD_FPR', 'HOLD_INTERVAL')
            if a.ndim == 2:
                a, b = a.mean(axis=1), b.mean(axis=1)
            yield dict(axes, arm=arm, reference=ref, metric=name, fpr=fpr[arm], fpr_ref=fpr[ref],
                       risk_comparable=risk_eligible(fpr[arm], fpr[ref]), **paired_contrast(a, b, binary=binary))


def _append(filename, rows, key):
    if not rows:
        return
    path = OUTPUT / filename
    incoming = pd.DataFrame(rows)
    if path.exists():
        current = pd.read_csv(path, float_precision='round_trip')
        incoming = pd.concat((current, incoming), ignore_index=True).drop_duplicates(key, keep='last')
    tmp = path.with_suffix('.tmp')
    save_fair_csv(incoming, tmp)
    tmp.replace(path)


def _publish(metrics, paired):
    key = ['generator', 'panel', 'seed', 'mode', 'scenario', 'arm']
    _append('METRICS.csv', metrics, key)
    _append('PAIRED.csv', paired, key + ['reference', 'metric'])


def evaluate_panel(generator, panel, seed, mode, scenarios, batch):
    data = fit_data(generator, panel)
    names = (JEPA, TEMP_MATCHED) if mode == 'time' else () if mode == 'oracle' else NEURAL
    models, fitted = {}, {}
    for arm in names:
        location = checkpoint(generator, panel, seed, arm)
        if not location.is_file():
            raise FileNotFoundError(f'missing V2 fit for {generator} panel {panel} seed {seed} {arm}')
        saved = torch.load(location, map_location='cpu', weights_only=True)
        models[arm] = data.model(seed)
        models[arm].load_state_dict(saved['state'], strict=True)
        models[arm].eval()
        fitted[arm] = {k: saved['metrics'][k] for k in ('train_cpu_seconds', 'train_gpu_seconds', 'train_examples')}
    engine = Evaluation(data, models)
    if mode == 'bottom':
        basis = _bottom_basis(data)
        engine.basis = engine.as_tensor(basis)
        engine.static_map = engine.as_tensor(np.linalg.solve(data.common.covariance, basis))
    axes = dict(campaign=CAMPAIGN, scientific_label=LABEL, generator=generator, panel=panel, seed=seed, mode=mode,
                basis='PCA_BOTTOM8' if mode == 'bottom' else 'RESIDUAL_SPREAD8')
    calib, _, cal_cost = _collect(engine, mode, 'P3_CAL', CAL, batch)
    bounds = {arm: rank_boundary(values) for arm, values in calib.items()}
    limits = {arm: value[0] for arm, value in bounds.items()}
    hold, qml, hold_cost = _collect(engine, mode, 'P3_HOLD', HOLD, batch, limits)
    hold_events = {name: event_outcomes(values) for name, values in hold.items()}
    fpr = {name: values['alarm'].mean() for name, values in hold_events.items()}
    common = {arm: dict(axes, arm=arm, qml=qml[arm].mean(), fpr_375=fpr[arm],
                        null_incidence=hold_events[arm]['hit'].mean(), n_cal=CAL, n_hold=HOLD,
                        cal_boundary=bounds[arm][0], cal_rank_bound=bounds[arm][1],
                        **fitted.get(arm, {})) for arm in hold}
    risk = list(_paired(dict(axes, scenario='HOLD'), hold, mode, fpr,
                        HOLD_FPR={arm: value['alarm'] for arm, value in hold_events.items()},
                        HOLD_INTERVAL={arm: value['hit'] for arm, value in hold_events.items()}, QML_HOLD=qml))
    hold_rows = [dict(row, scenario='HOLD', status='COMPLETE', eval_cpu_seconds=cal_cost[arm][0] + hold_cost[arm][0],
                      eval_gpu_seconds=cal_cost[arm][1] + hold_cost[arm][1]) for arm, row in common.items()]
    if mode == 'main' and 'FACTOR_GARCH' not in common:
        hold_rows.append(dict(axes, arm='FACTOR_GARCH', scenario='HOLD', status='TRAIN_FIT_FAILED'))
    _publish(hold_rows, risk)
    print(json.dumps(dict(axes, scenario='HOLD', arms=len(common))), flush=True)
    for scenario in scenarios:
        vol = scenario == 'VOL'
        hits, _, cost = _collect(engine, mode, 'P3_VOL' if vol else 'P3_ALT', ALT, batch, limits, scenario)
        outcomes = {arm: event_outcomes(value) for arm, value in hits.items()}
        rows = []
        for arm, event in outcomes.items():
            lag = event['lag'][event['hit']]
            rows.append(dict(common[arm], scenario=scenario, status='COMPLETE', n_bases=ALT,
                             signs=1 if vol else 2, recall=None if vol else event['hit'].mean(),
                             capped_loss=None if vol else event['loss'].mean(),
                             conditional_lag=lag.mean() if len(lag) else None, prealarm=event['prealarm'].mean(),
                             late=event['late'].mean(), no_alarm=event['no_alarm'].mean(),
                             nuisance_alert=event['hit'].mean() if vol else None,
                             eval_cpu_seconds=cost[arm][0], eval_gpu_seconds=cost[arm][1]))
        contrasts = dict(VOL_ALERT={arm: e['hit'] for arm, e in outcomes.items()}) if vol else dict(
            RECALL={arm: e['hit'] for arm, e in outcomes.items()}, LOSS={arm: e['loss'] for arm, e in outcomes.items()})
        _publish(rows, list(_paired(dict(axes, scenario=scenario), hits, mode, fpr, **contrasts)))
        print(json.dumps(dict(axes, scenario=scenario, arms=len(rows))), flush=True)


def main():
    parser = argparse.ArgumentParser(description='Evaluate the fresh FAST V2 conditional covariance comparison')
    parser.add_argument('--generator', choices=(F1, F2), required=True)
    parser.add_argument('--seed', choices=(101, 102), type=int, default=101)
    parser.add_argument('--mode', choices=('main', 'bottom', 'oracle', 'time'), default='main')
    parser.add_argument('--batch', type=int, choices=(8, 16, 32), default=16)
    parser.add_argument('--panel', type=int, choices=(0, 1))
    args = parser.parse_args()
    if args.generator == F1 and args.mode in ('oracle', 'bottom'):
        parser.error('the oracle decomposition and TAIL-informed basis are F2 diagnostics')
    _configure_device('cuda')
    if args.mode == 'main':
        scenarios = tuple(SCENARIOS) if args.generator == F2 else ('TAIL_125', 'VOL')
    elif args.mode == 'time':
        scenarios = ('TAIL_125',)
    else:
        scenarios = ('TAIL_125', 'DIFFUSE_125') if args.mode == 'bottom' else ('TAIL_125',)
    for panel in (0, 1) if args.panel is None else (args.panel,):
        evaluate_panel(args.generator, panel, args.seed, args.mode, scenarios, args.batch)


if __name__ == '__main__':
    main()

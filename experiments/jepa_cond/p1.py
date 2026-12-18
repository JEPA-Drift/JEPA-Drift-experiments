import argparse
import json
import math
import resource
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.stats import beta

from experiments.jepa_fast import benchmark, financial_core
from experiments.jepa_fast.evaluate import FullScan
from jepadrift.pipelines import save_fair_csv

from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary, risk_eligible
from .forecasts import CommonFit, FactorGarch, ewma_covariance
from .score import conditional_moments, prior_variance, scan
from .sources import F2, GENERATORS, NAMESPACE, P, SyntheticSource, signed_alternatives
from .task_runner import CAMPAIGN, atomic_json, digest, read_json


LABEL = 'EXPLORATORY_NOT_CONFIRMATORY'
T, ONSET, H, D = 375, 126, 125, 8
SUPPORTS = ('DIFFUSE', 'TAIL')
GRID = (.002, .008, .02, .05, .125)
CAL, HOLD, ALT, PATH_BLOCK = 1024, 2048, 512, 64
REFERENCE = 'RANDOM_WHITE_q'
DEPLOYABLE = ('PCA_TOP', 'PCA_SPREAD_q', REFERENCE, 'STATIC', 'EWMA', 'FACTOR_GARCH')


def informative_cells(records):
    """Apply the registered two-panel informative J rule before any P3 training."""
    data = defaultdict(dict)
    for row in records:
        if row['intensity'] in GRID[1:4] and row['support'] in SUPPORTS:
            data[row['generator'], row['support'], row['intensity'], row['arm']][row['panel']] = row
    output = []
    for generator in GENERATORS:
        for support in SUPPORTS:
            for j in GRID[1:4]:
                eligible = {}
                for (g, s, intensity, arm), panels in data.items():
                    if (g, s, intensity) == (generator, support, j) and panels.keys() == {0, 1} and all(
                            row['eligible'] for row in panels.values()):
                        eligible[arm] = (panels[0]['role'], np.mean([r['recall'] for r in panels.values()]),
                                         np.mean([r['capped_loss'] for r in panels.values()]))
                edges = []
                for baseline, (role, recall, loss) in sorted(eligible.items()):
                    if role != 'BASELINE' or not .10 <= recall <= .80:
                        continue
                    for diagnostic, (kind, oracle_recall, oracle_loss) in sorted(eligible.items()):
                        if kind != 'DIAGNOSTIC' or not all(risk_eligible(data[generator, support, j, baseline][p]['fpr'],
                                                                        data[generator, support, j, diagnostic][p]['fpr'])
                                                          for p in (0, 1)):
                            continue
                        if oracle_recall - recall >= .05 - 1e-14 or loss - oracle_loss >= 2 - 1e-14:
                            edges.append(dict(generator=generator, support=support, intensity=j, baseline=baseline,
                                              diagnostic=diagnostic, recall_headroom=float(oracle_recall - recall),
                                              capped_loss_headroom=float(loss - oracle_loss)))
                if edges:
                    output.extend(edges)
                    break
    return output


class Panel:
    def __init__(self, source, device):
        self.source = source
        self.device = torch.device(device)
        train = source.draw('TRAIN', 16, 256)
        self.common = CommonFit.fit(train, source.generator)
        self.map_seed = int(np.random.SeedSequence([NAMESPACE, 3, source.panel]).generate_state(1)[0])
        self.factor = None
        self.factor_failure = None
        try:
            self.factor = FactorGarch.fit(self.common.residual(train))
        except (ValueError, np.linalg.LinAlgError) as exc:
            self.factor_failure = f'{type(exc).__name__}: {exc}'
        raw = train.reshape(-1, P)
        residual_map = benchmark.residual_map(*benchmark.preprocessor(raw))
        old_maps = financial_core.baseline_maps(raw, residual_map, D, self.map_seed)
        covariance = self.common.covariance
        self.transforms = {}
        for arm, name in (('PCA_TOP', 'PCA_TOP'), ('PCA_SPREAD_q', 'PCA_SPREAD'), (REFERENCE, 'RANDOM_WHITE')):
            matrix = old_maps[name] * self.common.scale
            self.transforms[arm] = np.linalg.solve(np.linalg.cholesky(matrix @ covariance @ matrix.T), matrix).T
        self.transforms['FULL_INPUT'] = np.linalg.solve(np.linalg.cholesky(covariance), np.eye(P)).T
        self.transforms['STATIC'] = np.linalg.solve(covariance, self.common.basis)
        self.transforms['MARKET_DIRECTION'] = np.linalg.solve(covariance, self.common.market)
        if source.generator == F2:
            self.transforms['F2_ZERO_MEAN'] = self.transforms['STATIC']
        self.direction = {}
        for support in SUPPORTS:
            delta = source.delta(1., support) / self.common.scale
            unit = delta / math.sqrt(delta @ np.linalg.solve(covariance, delta))
            self.direction[support] = np.linalg.solve(covariance, unit[:, None])
        self.fixed_scans = {d: FullScan(T, d, self.device) for d in (1, D, P)}

    def as_tensor(self, values):
        return torch.as_tensor(values, dtype=torch.float64, device=self.device)

    @torch.inference_mode()
    def scores(self, raw, oracle_mean, oracle_cov, chosen_support=None):
        innovation = self.common.residual(raw)
        e = self.as_tensor(innovation)
        scores = {}
        for arm, transform in self.transforms.items():
            centered = self.as_tensor(raw / self.common.scale) if arm == 'F2_ZERO_MEAN' else e
            values = centered @ self.as_tensor(transform)
            scores[arm] = self.fixed_scans[values.shape[-1]](values)
            if arm == 'STATIC':
                v = prior_variance(T, D)
                identity = torch.eye(D, dtype=values.dtype, device=self.device)
                scores['STATIC_MULTISCALE'] = scan(values, identity, (v / 4, v, v * 4)).cpu().numpy()
        for support, direction in self.direction.items():
            if chosen_support is not None and support != chosen_support:
                continue
            values = e @ self.as_tensor(direction)
            scores[f'KNOWN_DIRECTION_{support}'] = self.fixed_scans[1](values)
            identity = torch.ones((1, 1), dtype=e.dtype, device=self.device)
            scores[f'KNOWN_ONSET_{support}'] = scan(values, identity, prior_variance(T, 1), known_onset=ONSET).cpu().numpy()
        forecasts = {'EWMA': (e, ewma_covariance(innovation, self.common.covariance)),
                     'ORACLE_STATE': (self.as_tensor((raw - oracle_mean) / self.common.scale),
                                      oracle_cov / np.outer(self.common.scale, self.common.scale))}
        if self.factor is not None:
            forecasts['FACTOR_GARCH'] = e, self.factor.forecast(innovation)
        basis = self.as_tensor(self.common.basis)
        for arm, (errors, covariance) in forecasts.items():
            s, j = conditional_moments(errors, covariance, basis)
            scores[arm] = scan(s, j, prior_variance(T, D)).cpu().numpy()
        return scores


def _chunks(panel, role, count, batch, *, boundaries=None, support=None, intensity=None):
    arrays = defaultdict(list)
    cell = 1 + SUPPORTS.index(support) * len(GRID) + GRID.index(intensity) if support else 0
    signs = 2 if support is not None else 1
    for start in range(0, count, PATH_BLOCK):
        n = min(PATH_BLOCK, count - start)
        paths, mean, covariance = panel.source.oracle_batch(role, n, T, start // PATH_BLOCK, cell)
        if support is not None:
            delta = panel.source.delta(intensity, support)
            paths = signed_alternatives(paths, ONSET, delta).reshape(n * 2, T, P)
            mean, covariance = np.repeat(mean, 2, axis=0), np.repeat(covariance, 2, axis=0)
        elif role == 'P1_VOL':
            paths = financial_core.inject(paths, ONSET, variance_ratio=1.5)
        for offset in range(0, n, batch):
            window = slice(signs * offset, signs * min(offset + batch, n))
            for arm, scores in panel.scores(paths[window], mean[window], covariance[window], support).items():
                if boundaries is None:
                    values = np.max(scores, axis=-1)
                else:
                    values = first_hits(scores, boundaries[arm][0]).astype(np.int16)
                    if support is not None:
                        values = values.reshape(-1, signs)
                arrays[arm].append(values)
    return {arm: np.concatenate(parts) for arm, parts in arrays.items()}


def _arm_label(arm):
    if arm in DEPLOYABLE:
        return 'BASELINE', 'OBSERVED_PAST_AND_FROZEN_TRAIN'
    if arm.startswith('KNOWN_DIRECTION_'):
        return 'DIAGNOSTIC', 'PRIVILEGED_RAW_SHIFT_SPAN_UNKNOWN_ONSET'
    if arm == 'ORACLE_STATE':
        return 'DIAGNOSTIC', 'PRIVILEGED_NULL_SIMULATOR_STATE_AND_MOMENTS'
    if arm.startswith('KNOWN_ONSET_'):
        return 'OPTIMISTIC_CONTROL', 'PRIVILEGED_SHIFT_SPAN_AND_ONSET'
    return 'CONTROL', 'OBSERVED_PAST_AND_FROZEN_TRAIN'


def _null_risk(first):
    n = len(first)
    k = int(np.count_nonzero(first > 0))
    return dict(fpr=k / n, fpr_hits=k, risk_upper95=1. if k == n else float(beta.ppf(.95, k + 1, n - k)))


def _event_row(first, dataset, arm, risk, code, j):
    values = event_outcomes(first)
    role, access = _arm_label(arm)
    lag = values['lag'][values['hit']]
    return dict(dataset, arm=arm, role=role, oracle_access=access, support=code, intensity=j,
                n_bases=len(first), signs=first.shape[1] if first.ndim == 2 else 1,
                recall=values['hit'].mean() if code != 'VOL' else None,
                nuisance_alert=values['hit'].mean() if code == 'VOL' else None,
                capped_loss=values['loss'].mean() if code != 'VOL' else None,
                conditional_lag=lag.mean() if len(lag) else None,
                **{k: values[k].mean() for k in ('prealarm', 'late', 'no_alarm')}, **risk)


def _save_panel(paths, dataset, maxima, hold, alternatives):
    name = f'{dataset["generator"]}_panel{dataset["panel"]}.npz'
    path = paths / name
    if path.exists():
        raise FileExistsError(f'P1 archive already exists for {name}')
    data = {'sign_order': np.array([-1, 1], dtype=np.int8), 'CAL_base': np.arange(CAL), 'HOLD_base': np.arange(HOLD),
            'ALT_base': np.arange(ALT)}
    data.update({f'{arm}__CAL_MAX': v for arm, v in maxima.items()})
    data.update({f'{arm}__HOLD_FIRST': v for arm, v in hold.items()})
    for scenario, arms in alternatives.items():
        data.update({f'{arm}__ALT_FIRST__{scenario}': v for arm, v in arms.items()})
    temporary = path.with_suffix('.tmp.npz')
    np.savez_compressed(temporary, **data)
    temporary.replace(path)
    return dict(dataset, path=str(path.relative_to(Path.cwd().resolve())), sha256=digest(path))


def _contrast_row(dataset, risk, metric, arm, reference, support, intensity, x, y, binary=False):
    fpr, fpr_ref = risk[arm]['fpr'], risk[reference]['fpr']
    return dict(dataset, contrast=metric, arm=arm, reference=reference, support=support, intensity=intensity,
                fpr=fpr, fpr_ref=fpr_ref, paired_risk_eligible=risk_eligible(fpr, fpr_ref),
                **paired_contrast(x, y, binary=binary))


def _references(arm, available):
    refs = DEPLOYABLE if _arm_label(arm)[0] == 'DIAGNOSTIC' else (REFERENCE,)
    return (ref for ref in refs if ref in available and ref != arm)


def _panel_trial(panel, batch, paths):
    dataset = dict(campaign=CAMPAIGN, scientific_label=LABEL, generator=panel.source.generator, panel=panel.source.panel)
    maxima = _chunks(panel, 'P1_CAL', CAL, batch)
    boundaries = {arm: rank_boundary(values) for arm, values in maxima.items()}
    hold = _chunks(panel, 'P1_HOLD', HOLD, batch, boundaries=boundaries)
    contrasts, risk, rows, alternatives = [], {}, [], {}
    ref = hold[REFERENCE]
    for arm, hits in hold.items():
        event = event_outcomes(hits)
        reference_fpr = (ref > 0).mean()
        risk[arm] = dict(_null_risk(hits), reference_fpr=reference_fpr,
                         eligible=risk_eligible((hits > 0).mean(), reference_fpr), hold_interval=event['hit'].mean(),
                         hold_survival=(~event['prealarm']).mean(), cal_boundary=boundaries[arm][0],
                         rank_bound=boundaries[arm][1])
    for arm, hits in hold.items():
        event = event_outcomes(hits)
        for reference in _references(arm, hold):
            ref_hits = hold[reference]
            ref_events = event_outcomes(ref_hits)
            for metric, x, y in (('HOLD_FPR', hits > 0, ref_hits > 0),
                                 ('HOLD_INTERVAL', event['hit'], ref_events['hit'])):
                contrasts.append(_contrast_row(dataset, risk, metric, arm, reference, None, None, x, y, binary=True))
    scenarios = [(support, j) for support in SUPPORTS for j in GRID] + [('VOL', None)]
    for code, j in scenarios:
        fields = dict(boundaries=boundaries, support=code, intensity=j) if j is not None else dict(boundaries=boundaries)
        alternate = _chunks(panel, 'P1_ALT' if j is not None else 'P1_VOL', ALT, batch, **fields)
        scenario = f'{code}_{round(j * 1000):03d}' if j is not None else code
        alternatives[scenario] = alternate
        for arm, first in alternate.items():
            rows.append(_event_row(first, dataset, arm, risk[arm], code, j))
            values = event_outcomes(first)
            for reference in _references(arm, alternate):
                alt_ref = event_outcomes(alternate[reference])
                for metric, field in (('RECALL', 'hit'), ('LOSS', 'loss')) if j is not None else (('NUISANCE', 'hit'),):
                    x, y = values[field], alt_ref[field]
                    if x.ndim > 1:
                        x, y = x.mean(axis=1), y.mean(axis=1)
                    contrasts.append(_contrast_row(dataset, risk, metric, arm, reference, code, j, x, y))
    fit = dict(dataset, common_ridge=panel.common.ridge, fixed_map_seed=panel.map_seed,
               factor_garch_status='FAILED' if panel.factor is None else 'FIT', factor_failure=panel.factor_failure,
               factor_parameters=panel.factor.parameters.tolist() if panel.factor is not None else None)
    archive = _save_panel(paths, dataset, maxima, hold, alternatives)
    return rows, contrasts, fit, archive


def _configure_device(device):
    torch.set_num_threads(1)
    if device == 'cuda':
        free, total = torch.cuda.mem_get_info(0)
        allowed = min(18 * 2**30, free - 1024**3)
        if allowed < 1024**3:
            raise RuntimeError('insufficient free L4 capacity for bounded P1')
        torch.cuda.set_per_process_memory_fraction(allowed / total, 0)


def _profile(args):
    timings = []
    for generator in GENERATORS:
        start = time.perf_counter()
        panel = Panel(SyntheticSource(generator, 0), args.device)
        fit_seconds = time.perf_counter() - start
        start = time.perf_counter()
        _chunks(panel, 'PROFILE', args.batch, args.batch)
        if args.device == 'cuda':
            torch.cuda.synchronize()
        timings.append(dict(generator=generator, batch=args.batch, fit_seconds=fit_seconds,
                            batch_seconds=time.perf_counter() - start, garch_failure=panel.factor_failure))
    report = dict(campaign=CAMPAIGN, label='DETERMINISTIC_RESOURCE_PROFILE_ONLY', device=args.device, batch=args.batch,
                  peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                  peak_gpu_bytes=torch.cuda.max_memory_reserved() if args.device == 'cuda' else 0, timings=timings)
    atomic_json(args.profile, report)
    print(json.dumps(report), flush=True)


def main():
    parser = argparse.ArgumentParser(description='Bounded causal P1 power and oracle diagnostics')
    parser.add_argument('--design', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--paths', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), required=True)
    parser.add_argument('--batch', type=int, default=16)
    parser.add_argument('--profile', type=Path)
    args = parser.parse_args()
    design = read_json(args.design)
    registered = dict(CAL=CAL, HOLD=HOLD, ALT_bases_per_cell=ALT, trajectory_days=T, onset=ONSET, horizon=H,
                      support=list(SUPPORTS), intensity=list(GRID), fixed_reference=REFERENCE)
    if (design['campaign'] != CAMPAIGN or design['P1']['cohorts'] != registered or not 1 <= args.batch <= 32
            or PATH_BLOCK % args.batch or design['P1']['path_block_size'] != PATH_BLOCK):
        parser.error('campaign or batch divisor outside the registered P1 design')
    root = Path.cwd().resolve()
    args.paths, args.output = args.paths.resolve(), args.output.resolve()
    if not args.paths.is_relative_to(root / 'logs/jepa_cond') or args.output != root / 'results/jepa_cond' / CAMPAIGN:
        parser.error('paths and results must remain in the designated worktree directories')
    if args.profile is not None and not args.profile.resolve().is_relative_to(root / 'logs/jepa_cond'):
        parser.error('technical profile must remain inside local logs')
    _configure_device(args.device)
    if args.profile is not None:
        _profile(args)
        return
    args.paths.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    all_events, all_pairs, fits, references = [], [], [], []
    for generator in GENERATORS:
        for outer in (0, 1):
            panel = Panel(SyntheticSource(generator, outer), args.device)
            events, paired, fit, archive = _panel_trial(panel, args.batch, args.paths)
            all_events.extend(events)
            all_pairs.extend(paired)
            fits.append(fit)
            references.append(archive)
            save_fair_csv(pd.DataFrame(all_events), args.output / 'p1_curves.csv')
            save_fair_csv(pd.DataFrame(all_pairs), args.output / 'p1_paired.csv')
            atomic_json(args.output / 'p1_first_hit_references.json', references)
            atomic_json(args.output / 'p1_fits.json', fits)
    gate = informative_cells(all_events)
    result = dict(campaign=CAMPAIGN, scientific_label=LABEL, design_sha256=digest(args.design),
                  status='INFORMATIVE_DEV_CELLS' if gate else 'BENCHMARK_UNINFORMATIVE_FOR_THIS_BUDGET',
                  informative_cells=gate, final='FINAL_GO_ABSENT',
                  outputs={name: digest(args.output / name) for name in ('p1_curves.csv', 'p1_paired.csv', 'p1_first_hit_references.json', 'p1_fits.json')})
    atomic_json(args.output / 'p1_gate.json', result)
    print(json.dumps({'type': 'result', 'result': result['status']}), flush=True)


if __name__ == '__main__':
    main()

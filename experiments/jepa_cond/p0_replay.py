import argparse
import csv
import math
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from jepadrift.pipelines import save_fair_csv

from .task_runner import BASE_SHA, CAMPAIGN, atomic_json, digest, read_json


LABEL = 'EXPLORATORY_NOT_CONFIRMATORY'
PUBLIC = Path('results/jepa_fast/l4')
LOCAL = Path('logs/jepa_fast/l4')


class ReplayMismatch(ValueError):
    pass


def require(condition, evidence):
    if not condition:
        raise ReplayMismatch(str(evidence))


def compare(actual, archived, label):
    if isinstance(actual, str):
        match = actual == archived
    elif actual is None:
        match = archived in ('', 'NaN')
    else:
        match = math.isclose(float(actual), float(archived), rel_tol=1e-12, abs_tol=1e-12)
    require(match, (label, actual, archived))


def rows(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def scope(row):
    return row['wave'], row['generator_id'], int(row['panel'])


def arm(row):
    return row['config_id'], row['policy'], row['sensor']


def scenario(row):
    if row['generator_id'] == 'G':
        return row.get('family') or row['support']
    return 'VOL' if row['support'] == 'VOL' else f'{row["support"]}_{round(float(row["J_ref"]) * 1000):03d}'


def alarm_categories(first, onset, horizon):
    pre = (first > 0) & (first < onset)
    hit = (first >= onset) & (first < onset + horizon)
    late = first >= onset + horizon
    absent = first == -1
    require(np.all(pre.astype(np.int8) + hit + late + absent == 1), ('disjoint events', onset, horizon))
    return pre, hit, late, absent


def capped_loss(first, onset, horizon, hit):
    return np.where(hit, first - onset, horizon)


def validate_hits(first, shape, trajectory_days, identity):
    require(first.shape == shape and first.dtype.kind == 'i', (identity, first.shape, shape, str(first.dtype)))
    require(np.all((first == -1) | ((first >= 1) & (first <= trajectory_days))), (identity, 'first-hit bounds'))


def rank_calibration(maxima, n, alpha):
    require(maxima.shape == (n,) and maxima.dtype == np.float64 and np.isfinite(maxima).all(),
            ('calibration maxima', maxima.shape, maxima.dtype, n))
    k = math.floor(alpha * (n + 1))
    require(1 <= k <= n, ('calibration rank', k, n))
    boundary = np.partition(maxima, n - k)[n - k]
    threshold = np.nextafter(boundary, math.inf)
    require(np.count_nonzero(maxima >= threshold) <= k - 1, ('strict rank boundary', n, k))
    return threshold, k / (n + 1)


def pairs(values, reference, risk=False):
    require(values.shape == reference.shape and values.ndim == 1 and len(values) >= 2,
            ('paired path count', values.shape, reference.shape))
    diff = values.astype(float) - reference
    n = len(diff)
    delta = diff.mean()
    se = diff.std(ddof=1) / math.sqrt(n)
    if se:
        low, high = delta - 1.96 * se, delta + 1.96 * se
    elif risk and delta == 0:
        high = 1 - .025**(1 / n)
        low = -high
    else:
        low = high = None
    return dict(n_pairs=n, delta=delta, se=se or None, paired_lo95=low, paired_hi95=high,
                discordant_up=np.count_nonzero(diff > 0), discordant_down=np.count_nonzero(diff < 0))


def risk_status(fpr, fpr_ref, paired, stage):
    margin = .02 if stage == 'DEV' else .01
    if max(abs(fpr - .05), abs(fpr_ref - .05), abs(fpr - fpr_ref)) > margin + 1e-14:
        return 'FPR_ALERT'
    if stage == 'FINAL' and (paired['paired_lo95'] is None or paired['paired_lo95'] < -margin
                             or paired['paired_hi95'] > margin):
        return 'RISK_INCONCLUSIVE'
    return 'COMMON_NOMINAL_ALPHA_ONLY'


def risk_summary(first):
    n = len(first)
    hits = np.count_nonzero(first > 0)
    fpr = hits / n
    z = 1.959963984540054
    a = z * z / n
    middle = (fpr + a / 2) / (1 + a)
    half = math.sqrt(a * (fpr * (1 - fpr) + a / 4)) / (1 + a)
    return dict(fpr_hits=hits, fpr=fpr, lo95=max(middle - half, 0), hi95=min(middle + half, 1))


def checkpoints(old, fits, settings, hashes):
    from experiments.jepa_fast.train import FitSpec, make_model

    loaded, missing = {}, []
    for row in fits:
        if row['status'] != 'COMPLETE':
            continue
        key = row['config_id']
        path = old / LOCAL / 'checkpoints' / f'{key}.pt'
        if not path.is_file():
            missing.append(key)
            continue
        require(path.resolve() == path and row['checkpoint_path'] == f'checkpoints/{key}.pt', (key, 'checkpoint path'))
        if key not in loaded:
            saved = torch.load(path, weights_only=True, map_location='cpu')
            spec = FitSpec(**saved['spec'])
            require(spec.key == key and saved['metadata']['config_id'] == key, (key, 'checkpoint identity'))
            require(set(saved['anchors']) == {'full', 'target', 'context'}, (key, 'anchor keys'))
            model = make_model(spec)
            widths = {'full': spec.d, 'context': spec.d,
                      'target': model.predictor[-1].out_features if spec.recipe.startswith('T_') else spec.d}
            for name, anchor in saved['anchors'].items():
                require(anchor.shape == (widths[name],) and torch.all(torch.isfinite(anchor) & (anchor > 0)).item(),
                        (key, name, tuple(anchor.shape), widths[name]))
            require(all(torch.isfinite(value).all().item() for value in saved['model'].values()), (key, 'model tensor values'))
            model.load_state_dict(saved['model'], strict=True)
            hashes[str(path.relative_to(old))] = digest(path)
            loaded[key] = (saved['spec'], saved['metadata'])
        spec_fields, metadata = loaded[key]
        require(spec_fields in settings[row['wave']]['specs'], (key, row['wave'], 'unregistered checkpoint'))
        for field in (*spec_fields, 'status', 'precision', 'params', 'prediction_loss', 'regularization'):
            compare(metadata[field], row[field], (key, field))
    return dict(unique_verified=len(loaded), missing=sorted(set(missing)), archived_fit_status=dict(Counter(r['status'] for r in fits)))


def reference_scan(values):
    horizon, dimension = values.shape[1:]
    variance = 2 * math.log(horizon / .05) / (horizon * dimension)
    scores = []
    for time in range(horizon):
        total = np.cumsum(values[:, time::-1], axis=1)
        scale = 1 + variance * np.arange(1, time + 2)
        scores.append((variance * (total ** 2).sum(axis=-1) / (2 * scale)
                       - dimension / 2 * np.log(scale)).max(axis=1))
    return np.column_stack(scores)


def replay_scan(old, g_rows, archived, gpu):
    from experiments.jepa_fast import benchmark as bm
    from experiments.jepa_fast.evaluate import Arm, FrozenArm, FullScan, as_tensor, baseline_arms
    from experiments.jepa_fast.train import FitSpec, load_model

    if gpu and not torch.cuda.is_available():
        raise RuntimeError('The selected archived scan replay requires CUDA')
    if gpu:
        torch.cuda.set_per_process_memory_fraction(.10, 0)
    checks = Counter()
    max_error = 0.
    for panel in (0, 1):
        selected = [r for r in g_rows if scope(r) == ('g-final', 'G', panel) and r['family'] == 'F1'
                    and r['recipe'] in ('PCA_TOP', 'L_ADD')]
        train = bm.rows(panel, 'TRAIN', 1000)
        baseline = next(a for a in baseline_arms(train, 239, 8, panel, 'G') if a.recipe == 'PCA_TOP')
        for row in selected:
            if row['recipe'] == 'PCA_TOP':
                current = baseline
            else:
                spec = FitSpec('G', panel, 'L_ADD', 239, 1000, int(row['seed']), steps=3200)
                if not (old / LOCAL / 'checkpoints' / f'{spec.key}.pt').is_file():
                    continue
                model, saved = load_model(old / LOCAL, spec, 'cpu')
                current = Arm('L_ADD', spec.key, spec.seed, 0, bm.residual_map(*bm.preprocessor(train)), model,
                              saved['metadata']['precision'])
            require(current.key == row['config_id'], (current.key, row['config_id']))
            frozen = FrozenArm(current, train, 'cpu')
            prefix = '__'.join(arm(row))
            data = archived(*scope(row))
            for role, count, field, alternate in (
                    ('CAL', 'n_cal', 'CAL_MAX', None), ('HOLD', 'n_hold', 'HOLD_FIRST', None),
                    ('ALT', 'n_alt', 'ALT_FIRST__F1', 'F1')):
                _, raw = next(bm.path_batches(panel, f'FINAL_{role}', int(row[count]), alternate))
                values = frozen.features(as_tensor(raw, 'cpu'))
                scores = reference_scan(values.numpy())
                cpu = FullScan(250, 8, 'cpu')(values)
                require(np.allclose(cpu, scores, atol=2e-10, rtol=2e-12), (prefix, role, 'CPU scan mismatch'))
                if gpu:
                    cuda = FullScan(250, 8, 'cuda')(values.to('cuda'))
                    max_error = max(max_error, float(np.max(np.abs(cuda - cpu))))
                    require(np.allclose(cuda, scores, atol=2e-10, rtol=2e-12), (prefix, role, 'GPU scan mismatch'))
                expected = data[f'{prefix}__{field}'][:len(raw)]
                if role == 'CAL':
                    require(np.allclose(scores.max(axis=1), expected, atol=2e-10, rtol=2e-12),
                            (prefix, role, 'archived maximum mismatch', float(np.max(np.abs(scores.max(axis=1) - expected)))))
                else:
                    crossed = scores >= float(row['threshold'])
                    first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
                    require(np.array_equal(first, expected), (prefix, role, 'archived path-order first-hit mismatch'))
                checks[role] += len(raw)
    return dict(path_checks=dict(checks), gpu=gpu, max_cpu_gpu_score_error=max_error if gpu else None)


def replay(old, review, output, report, gpu):
    check = report['checks']
    hashes = report['historical_sha256']
    public = old / PUBLIC
    local = old / LOCAL
    source_files = ('detection.csv', 'paired.csv', 'fits.csv', 'financial/risk.csv', 'financial/events_metrics.csv',
                    'financial/paired.csv', 'financial/fits.csv', 'financial/generator_manifest.json')
    for file in source_files:
        hashes[str(PUBLIC / file)] = digest(public / file)
    g, gp, gf, fr, fe, fp, ff = (rows(public / file) for file in source_files[:-1])
    waves = set(r['wave'] for r in g + fr)
    settings = {}
    for wave in sorted(waves):
        file = local / 'stages' / wave / 'STATUS.json'
        meta = read_json(file)
        require(meta['settings']['wave'] == wave, (wave, 'stage settings'))
        settings[wave] = meta['settings']
        hashes[str(file.relative_to(old))] = digest(file)

    @cache
    def archived(wave, generator, panel):
        file = local / 'stages' / wave / f'first_hits_{generator}_panel{panel}.npz'
        if not file.is_file():
            raise FileNotFoundError(str(file.relative_to(old)))
        require(file.resolve() == file, (wave, generator, panel, 'archive escaped read-only tree'))
        hashes[str(file.relative_to(old))] = digest(file)
        with np.load(file, allow_pickle=False) as data:
            return {key: data[key] for key in data.files}

    @cache
    def trace(loc, key, kind):
        field = '__'.join((*key, kind))
        data = archived(*loc)
        require(field in data, (loc, field, 'missing registered archive key'))
        return data[field]

    arms = defaultdict(dict)
    final_g = defaultdict(list)
    available = set()
    missing = set()
    for row in g + fr:
        loc = scope(row)
        key = arm(row)
        if key in arms[loc]:
            continue
        arms[loc][key] = row
        try:
            hold = trace(loc, key, 'HOLD_FIRST')
        except FileNotFoundError as exc:
            missing.add(str(exc))
            continue
        available.add(loc)
        n_cal, n_hold, n_alt = settings[loc[0]]['cohort_sizes']
        require(n_cal == int(row['n_cal']) and n_hold == int(row['n_hold']), (loc, key, 'cohort counts'))
        expected = f'{loc[1]}_p{row["p"]}_{row["extension"]}_panel{loc[2]}_{row["stage"]}'
        compare(expected, row['cohort_id'], (*loc, key, 'cohort ID'))
        validate_hits(hold, (n_hold,), 250 if loc[1] == 'G' else 375, (loc, key, 'HOLD'))
        maxima = trace(loc, key, 'CAL_MAX')
        threshold, bound = rank_calibration(maxima, n_cal, float(row['alpha']))
        for field, value in dict(risk_summary(hold), rank_bound=bound).items():
            compare(value, row[field], (*loc, key, field))
        require(threshold == float(row['threshold']), (loc, key, 'strict threshold', threshold, row['threshold']))
    check['archive_and_rank_calibration'] = dict(status='NOT_REPLAYED' if missing else 'PASS',
                                                 archives=len(available), missing=sorted(missing),
                                                 arms=sum(len(arms[loc]) for loc in available))

    @cache
    def event(loc, key, code, horizon):
        first = trace(loc, key, f'ALT_FIRST__{code}')
        n_base = settings[loc[0]]['cohort_sizes'][2]
        shape = (n_base,) if loc[1] == 'G' else (n_base, 1 if code == 'VOL' else 2)
        days, onset = (250, 1) if loc[1] == 'G' else (375, 126)
        validate_hits(first, shape, days, (loc, key, code))
        flags = alarm_categories(first, onset, horizon)
        loss = capped_loss(first, onset, horizon, flags[1])
        return first, flags, loss + (flags[1] if loc[1] == 'G' else 0)

    events = []
    for row in g + fe:
        loc, key, code = scope(row), arm(row), scenario(row)
        if loc not in available:
            continue
        gaussian = loc[1] == 'G'
        horizon = int(row['horizon' if gaussian else 'H'])
        first, flags, loss = event(loc, key, code, horizon)
        pre, hit, late, absent = flags
        if gaussian:
            compare(len(first), row['n_alt'], (*loc, key, code, 'n_alt'))
            values = dict(rmst=loss.mean(), power=hit.mean(), early_fraction=pre.mean(), censor_fraction=(~hit).mean())
            if loc[0] == 'g-final':
                final_g[(row['recipe'], loc[2], code)].append((loss.mean(), hit.mean()))
        else:
            compare(len(first), row['n_base'], (*loc, key, code, 'n_base'))
            compare(first.shape[1], row['n_signs'], (*loc, key, code, 'n_signs'))
            values = dict(prealarm=pre.mean(), recall=hit.mean() if code != 'VOL' else None,
                          nuisance_alert=hit.mean() if code == 'VOL' else None,
                          loss_H0=loss.mean() if code != 'VOL' else None, censor_fraction=(~hit).mean(),
                          conditional_lag=(first[hit] - 126).mean() if hit.any() else None)
            hold = trace(loc, key, 'HOLD_FIRST')
            held_flags = alarm_categories(hold, 126, horizon)
            categories = dict(zip(('prealarm', 'in_window', 'late', 'no_alarm'), (f.mean() for f in flags), strict=True))
            events.append(dict(campaign=CAMPAIGN, scientific_label=LABEL, wave=loc[0], generator=loc[1], panel=loc[2],
                               config_id=key[0], policy=key[1], sensor=key[2], scenario=code, horizon=horizon,
                               n_base=len(first), n_signs=first.shape[1], **categories,
                               non_detection_by_H=1 - categories['in_window'], capped_loss=values['loss_H0'],
                               hold_fpr=(hold > 0).mean(), hold_in_window=held_flags[1].mean(),
                               hold_survival_to_onset=(~held_flags[0]).mean()))
        for field, value in values.items():
            compare(value, row[field], (*loc, key, code, horizon, field))
    check['gaussian_and_financial_event_summaries'] = dict(status='NOT_REPLAYED' if missing else 'PASS',
                                                          gaussian_records=sum(map(len, final_g.values())),
                                                          financial_records=len(events))

    old_audit = read_json(review / 'audit_recomputations.json')
    require(old_audit['commit'] == BASE_SHA, ('independent audit commit', old_audit['commit']))
    gaussian_means = {recipe: float(np.mean([np.mean(group, axis=0)[0] for (r, _, _), group in final_g.items() if r == recipe]))
                      for recipe in sorted({key[0] for key in final_g})}
    tail_power = {recipe: float(np.mean([np.mean(group, axis=0)[1] for (r, _, code), group in final_g.items()
                                        if r == recipe and code == 'F1'])) for recipe in gaussian_means}
    if all(('g-final', 'G', panel) in available for panel in (0, 1)):
        for metric, reconstructed in [('rmst_equal_panel_equal_family', gaussian_means), ('gaussian_F1_tail_power', tail_power)]:
            require(old_audit[metric].keys() <= reconstructed.keys(), (metric, tuple(reconstructed)))
            for recipe, value in old_audit[metric].items():
                compare(reconstructed[recipe], value, (metric, recipe))
        compare(gaussian_means['RMLP_GATE_SIG'] - gaussian_means['RANDOM_WHITE20'],
                old_audit['delta_rmlp_minus_random_white'], 'historical Gaussian loss difference')
        for expected in old_audit['gaussian_risk_difference']:
            loc = 'g-final', 'G', expected['panel']
            baseline = next(key for key, row in arms[loc].items() if row['recipe'] == 'RMLP_GATE_SIG')
            random = sorted(key for key, row in arms[loc].items() if row['recipe'] == 'RANDOM_WHITE20')
            first = trace(loc, baseline, 'HOLD_FIRST')
            counts = [np.count_nonzero(trace(loc, key, 'HOLD_FIRST') > 0) for key in random]
            require(len(first) == expected['n_hold'] and counts == expected['reference_draw_hits'], (loc, counts))
            compare(np.count_nonzero(first > 0), expected['candidate_hits'], (loc, 'candidate HOLD hits'))
            compare((np.count_nonzero(first > 0) - np.mean(counts)) / len(first),
                    expected['delta_probability'], (loc, 'independent audit risk contrast'))
        check['independent_gaussian_aggregate'] = dict(status='PASS', rmst=gaussian_means, tail_power=tail_power)
    else:
        check['independent_gaussian_aggregate'] = dict(status='NOT_REPLAYED', reason='Gaussian FINAL archive missing')

    @cache
    def references(loc, reference):
        recipes = arms[loc]
        if loc[0] == 'f-policy':
            return [k for k, row in recipes.items() if k[1] == 'FULL' and reference == f'{row["recipe"]}_FULL']
        if loc[0] == 'f-causal':
            return [k for k, row in recipes.items() if reference == f'{row["recipe"]}_{k[2]}']
        return [k for k, row in recipes.items() if reference == row['recipe']]

    @cache
    def outcome(loc, key, contrast, code, horizon):
        if contrast == 'HOLD_FPR':
            return (trace(loc, key, 'HOLD_FIRST') > 0).astype(float)
        _, flags, loss = event(loc, key, code, horizon)
        values = loss if contrast in ('RMST', 'LOSS_H0', 'NESTED_LOSS_H0') else flags[1]
        return values if values.ndim == 1 else values.mean(axis=1)

    contrast_rows = []
    risk_count = Counter()
    for row in gp + fp:
        loc = scope(row)
        if loc not in available:
            continue
        kind = row['contrast']
        horizon = int(row['H'])
        risk = kind == 'HOLD_FPR'
        code = '' if risk else scenario(row)
        nested = kind.startswith('NESTED_')
        if nested:
            reference_loc = ('f-dev', *loc[1:])
            if reference_loc not in available:
                continue
            key = row['config_id_97'], row['policy'], row['sensor']
            refs = [(row['config_id_20'], row['policy'], row['sensor'])]
        else:
            reference_loc = loc
            key = arm(row)
            refs = references(loc, row['reference'])
        require(bool(refs) and (reference_loc != loc or key not in refs), (loc, key, row['reference']))
        left = outcome(loc, key, kind, code, horizon)
        right = np.mean([outcome(reference_loc, ref, kind, code, horizon) for ref in refs], axis=0)
        paired = pairs(left, right, risk)
        left_hold = outcome(loc, key, 'HOLD_FPR', '', horizon)
        right_hold = np.mean([outcome(reference_loc, ref, 'HOLD_FPR', '', horizon) for ref in refs], axis=0)
        fpr, fpr_ref = left_hold.mean(), right_hold.mean()
        status = risk_status(fpr, fpr_ref, pairs(left_hold, right_hold, True), row['stage'])
        if nested:
            status = ('FPR_ALERT' if max(abs(fpr - .05), abs(fpr_ref - .05), abs(fpr - fpr_ref)) > .02
                      else 'COMMON_NOMINAL_ALPHA_ONLY')
        for field, value in dict(paired, fpr=fpr, fpr_ref=fpr_ref, risk_status=status).items():
            compare(value, row[field], (*loc, key, row['reference'], kind, code, horizon, field))
        if not (risk or nested):
            compare(left.mean(), row['mean'], (*loc, key, kind, 'mean'))
            compare(right.mean(), row['mean_ref'], (*loc, key, kind, 'mean_ref'))
        risk_count[kind] += 1
        if row['stage'] != 'FINAL' or row['recipe'] != 'RMLP_GATE_SIG' or not row['reference'].startswith('RANDOM_WHITE'):
            continue
        fixed, = [ref for ref in refs if arms[loc][ref]['draw'] == '0']
        for estimand, comparator in [('HISTORICAL_FIXED_MAP_DRAW_0', [fixed]), ('HISTORICAL_FOUR_MAP_MEAN', refs)]:
            chosen = np.mean([outcome(loc, ref, kind, code, horizon) for ref in comparator], axis=0)
            hold = np.mean([outcome(loc, ref, 'HOLD_FPR', '', horizon) for ref in comparator], axis=0)
            contrast_rows.append(dict(campaign=CAMPAIGN, scientific_label=LABEL, wave=loc[0], generator=loc[1],
                                      panel=loc[2], config_id=key[0], reference=row['reference'], estimand=estimand,
                                      contrast=kind, scenario=code, horizon=horizon, mean=left.mean(), mean_ref=chosen.mean(),
                                      **pairs(left, chosen, risk), fpr=fpr, fpr_ref=hold.mean(),
                                      risk_status=risk_status(fpr, hold.mean(), pairs(left_hold, hold, True), row['stage'])))
    check['paired_published_contrasts'] = dict(status='NOT_REPLAYED' if missing else 'PASS', rows=dict(risk_count),
                                              interval='Historical paired Wald/zero-discordance interval, conditional on fitted objects and banks')

    fits = checkpoints(old, gf + ff, settings, hashes)
    check['checkpoint_identity_and_dimensions'] = dict(status='NOT_REPLAYED' if fits['missing'] else 'PASS', **fits)
    scan = replay_scan(old, g, archived, gpu) if all(('g-final', 'G', p) in available for p in (0, 1)) else None
    check['archived_gaussian_scan_sample'] = dict(status='PASS', **scan) if scan else dict(status='NOT_REPLAYED')
    check['full_financial_trajectory_scores'] = dict(status='NOT_REPLAYED', reason='Financial scores were not archived. The archived maxima, first hits and all event summaries were checked.')
    check['serialized_path_identifiers'] = dict(status='NOT_REPLAYED', reason='Archives store ordering only. Source key, shape/count, paired summary and sampled Gaussian path-order checks were used.')
    check['prior_checkpoint_and_trace_checksums'] = dict(status='NOT_REPLAYED', reason='No prior per-file checksum manifest found. Current local read-only bytes are hashed here.')
    check['prediction_losses_and_information_proxies'] = dict(status='NOT_REPLAYED', reason='P0 replay covers detection, calibration, pairing and checkpoint identity. Training and proxy fitting were not run.')
    for name, data in [('p0_event_categories.csv', events), ('p0_final_random_contrasts.csv', contrast_rows)]:
        path = output / name
        save_fair_csv(pd.DataFrame(data), path)
        report['outputs_sha256'][name] = digest(path)


def main():
    parser = argparse.ArgumentParser(description='Read-only replay of archived synthetic JEPA Fast outputs')
    parser.add_argument('--old', type=Path, required=True)
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--gpu', action='store_true')
    args = parser.parse_args()
    old = args.old.resolve(strict=True)
    output = args.output.resolve()
    if not output.is_relative_to(Path.cwd().resolve()) or output.is_relative_to(old):
        parser.error('Output must remain inside the new worktree')
    output.mkdir(parents=True, exist_ok=True)
    report = dict(campaign=CAMPAIGN, scientific_label=LABEL, base_sha=BASE_SHA, checks={},
                  historical_sha256={}, outputs_sha256={})
    try:
        torch.set_num_threads(1)
        replay(old, args.review, output, report, args.gpu)
    except ReplayMismatch as exc:
        report['checks']['critical_replay_consistency'] = dict(status='FAIL', reason=str(exc))
        raise
    else:
        report['checks']['critical_replay_consistency'] = dict(status='PASS')
    finally:
        atomic_json(output / 'audit_checks.json', report)


if __name__ == '__main__':
    main()

import numpy as np

from experiments import jepa_gaussian_data as history
from experiments import jr03_kernels as kernels
from experiments import jr04_training as train
from experiments import jr_gaussian_data as data
from experiments import jr_gaussian_diagnostics as diag
from experiments import jr_gaussian_eval as readout
from jepadrift.jepa import jr_gaussian as model


def lower(values, words):
    n = len(values)
    random = train.rng(words)
    replicates = np.empty(10_000)
    for start in range(0, len(replicates), 128):
        stop = min(start + 128, len(replicates))
        replicates[start:stop] = values[random.integers(n, size=(stop - start, n))].mean(axis=1)
    return float(np.quantile(replicates, .05, method='inverted_cdf'))


def _residual(rows, prep, mask=None):
    visible = np.ones_like(rows, dtype=bool) if mask is None else ~mask
    u = rows / prep[0]
    return data._residual(u, prep[1], visible)[0]


def _masks(rows, bank, stage, role, fit):
    key = train.seed_words(stage, role, fit, 0, 'NONE', 0, 'mask_eval')
    slots = np.empty(len(rows), dtype=np.int64)
    slots[train.rng(key).permutation(len(rows))] = np.arange(len(rows)) % len(bank)
    return bank[slots], slots


def _gain(prediction, baseline):
    denominator = baseline.mean()
    return float(1 - prediction.mean() / denominator) if denominator > 1e-12 else None


def probe(network, prep, train_rows, options, stage, fit, network_seed, role):
    fit_rows, test_rows = (train.panel(stage, label, fit) for label in ('PROBE_FIT', role))
    bank = train.bank(239, len(train_rows), options)
    train_mask = bank.masks[bank.train_slots]
    fit_mask, _ = _masks(fit_rows, bank.masks, stage, 'PROBE_FIT', fit)
    test_mask, _ = _masks(test_rows, bank.masks, stage, role, fit)
    masked_fit, masked_test = [model.extract(network, rows, prep, mode='context', mask=mask)['z']
                               for rows, mask in ((fit_rows, fit_mask), (test_rows, test_mask))]
    anchor = data._anchor(_residual(train_rows, prep, train_mask), train_mask)
    yfit, ytest = [(_residual(rows, prep, mask) - anchor['mu']) / anchor['D']
                   for rows, mask in ((fit_rows, fit_mask), (test_rows, test_mask))]
    fitted = diag.fit_probe(masked_fit, yfit, fit_mask)
    if any(status != 'OK' for status in fitted['status']):
        return {'status': 'NOT_EVALUABLE', 'reason': 'masked probe has inadequate PROBE_FIT coverage'}
    masked_risk = data.daily_risk(masked_test @ fitted['coef'] + fitted['intercept'], ytest, test_mask)
    id_risk = data.daily_risk(np.zeros_like(ytest), ytest, test_mask)

    zfit, ztest = [model.extract(network, rows, prep, mode='full')['odd'] for rows in (fit_rows, test_rows)]
    yfit, ytest = [_residual(rows, prep) / anchor['D'] for rows in (fit_rows, test_rows)]
    centered = zfit - zfit.mean(0)
    gram = centered.T @ centered
    ridge = .001 * np.trace(gram) / gram.shape[0]
    if ridge <= 1e-12:
        return {'status': 'NOT_EVALUABLE', 'reason': 'full probe basis is degenerate'}
    beta = np.linalg.solve(gram + ridge * np.eye(len(gram)), centered.T @ (yfit - yfit.mean(0)))
    predicted = (ztest - zfit.mean(0)) @ beta + yfit.mean(0)
    full_risk = np.square(predicted - ytest).mean(1)
    constant = _residual(train_rows, prep).mean(0) / anchor['D']
    constant_risk = np.square(ytest - float(constant.mean())).mean(1)
    differences = [id_risk - masked_risk, constant_risk - full_risk]
    lo_masked, lo_full = [lower(diff, train.seed_words(stage, role, fit, network_seed, 'NONE', i, 'probe_bootstrap'))
                          for i, diff in enumerate(differences)]

    raw_train = _residual(train_rows, prep)
    _, _, axes = np.linalg.svd(raw_train - raw_train.mean(0), full_matrices=False)
    scores = (_residual(fit_rows, prep) - raw_train.mean(0)) @ axes[:8].T
    frame, sigma_values = history.population(239)
    sigma = (frame * sigma_values) @ frame.T

    def information(values, shifts):
        z, x = values - values.mean(0), fit_rows - fit_rows.mean(0)
        return diag.sensitivity(z.T @ x / (len(x) - 1), np.cov(values, rowvar=False), sigma, shifts)

    ratios, diagnostics = {}, []
    for family in train.FAMILIES:
        shifts = np.column_stack([train.direction(stage, role, fit, 0, family, i) for i in range(16)])
        primary, comparator = information(zfit, shifts), information(scores, shifts)
        ratios[family] = diag.sensitivity_ratio(primary, comparator)
        for label, measured in (('JEPA', primary), ('PCA_COMMON8', comparator)):
            for index, value in enumerate(measured['information']):
                diagnostics.append({'role': 'PROBE_FIT', 'family': family, 'direction_id': index,
                                    'kind': 'LOCAL_GAUSSIAN_MEAN', 'metric': label, 'value': value,
                                    'status': measured['status'][index], 'rank': measured['rank']})
        if stage == 'REPLICATION':
            base = test_rows[:64]
            for index, shift in enumerate(shifts.T):
                for scale in (.05, .1, 1.):
                    plus, minus = [model.extract(network, base + sign * scale * shift, prep, mode='full')['odd']
                                   for sign in (1, -1)]
                    derivative = (plus - minus).mean(0) / (2 * scale)
                    for coord, value in enumerate(derivative):
                        diagnostics.append({'role': role, 'family': family, 'direction_id': index, 'scale': scale,
                                            'kind': 'CENTRAL_DIFFERENCE', 'metric': 'JEPA', 'coord': coord,
                                            'value': value, 'status': 'MEASURED'})
                for coord, value in enumerate((plus - ztest[:64]).mean(0)):
                    diagnostics.append({'role': role, 'family': family, 'direction_id': index, 'scale': 1.,
                                        'kind': 'FINITE_SHIFT', 'metric': 'JEPA', 'coord': coord,
                                        'value': value, 'status': 'MEASURED'})
                diagnostics.append({'role': role, 'family': family, 'direction_id': index, 'scale': 1.,
                                    'kind': 'ORACLE_GAUSSIAN_KL', 'metric': 'return_space',
                                    'value': float(.5 * shift @ np.linalg.solve(sigma, shift)), 'status': 'MEASURED'})
    gains = (_gain(masked_risk, id_risk), _gain(full_risk, constant_risk))
    gate = diag.utility_gate(*gains, lo_masked, lo_full, ratios)
    return kernels.plain({'status': gate, 'masked_gain_id': gains[0], 'full_gain_constant': gains[1],
                          'masked_lower95': lo_masked, 'full_lower95': lo_full, 'information_ratios': ratios,
                          'n_days': len(test_rows), 'shifts': diagnostics})


def replication_health(network, prep, train_rows, options, fit, network_seed):
    stage = 'REPLICATION'
    rows = train.panel(stage, 'REP_TEST', fit)
    reference = train.bank(239, len(train_rows), options)
    initial = model.build(options['recipe'], 239, options['seeds']['init'], device='cpu')
    anchors = model.fit_anchors(initial, train_rows, reference, prep)._replace(bank=reference)
    t, v = (model._inputs(network, panel, prep) for panel in (train_rows, rows))
    mask, slots = _masks(rows, reference.masks, stage, 'REP_TEST', fit)
    metrics, detail = model._risk_controls(network, t, v, anchors, model._masks(reference.masks[reference.train_slots], t[0].shape),
                                           model._masks(mask, v[0].shape), slots)
    precision = model.precision_check(network, prep, train_rows, rows, batches=(1, 64))
    integrity = all(not p.requires_grad and p.grad is None for p in network.target.parameters())
    geometry = model._epoch_geometry(network, v, reference.masks)
    g3 = 'PASS' if geometry['odd'] == 'PASS' and geometry['z_v'] == ['PASS'] * 8 else 'FAIL'
    risks = metrics['risk']
    bounds = {}
    g2, gain = 'NOT_EVALUABLE', None
    if all(risks.get(key) is not None for key in ('model', 'id', 'constant', 'latent_zero', 'shuffle')):
        actual = risks['model']
        gain = _gain(actual, risks['id'])
        bounds = {key: lower(risks[key] - actual, train.seed_words(stage, 'REP_TEST', fit, network_seed, 'NONE', i,
                                                                 'health_bootstrap'))
                  for i, key in enumerate(('id', 'shuffle'))}
        if gain is not None and all(risks[key].mean() > 1e-12 for key in ('constant', 'latent_zero', 'shuffle')):
            positive = (gain >= .10 and actual.mean() < min(risks['constant'].mean(), risks['latent_zero'].mean()))
            g2 = ('PASS' if positive and min(bounds.values()) > 0 else 'INCONCLUSIVE' if positive else 'FAIL')
    return kernels.plain({'G0': 'PASS' if integrity else 'FAIL', 'G1': model._target_gate(metrics), 'G2': g2, 'G3': g3,
                          'geometry': geometry, 'precision': precision, 'gain': gain, 'lower95': bounds, 'controls': detail})


def readout_candidates(network, prep, fit):
    train_rows, fit_rows, check_rows = [train.panel('REPLICATION', role, fit)
                                        for role in ('REP_TRAIN', 'READOUT_FIT', 'READOUT_CHECK')]
    reference = _residual(train_rows, prep)
    mean = reference.mean(0)
    _, _, axes = np.linalg.svd(reference - mean, full_matrices=False)
    axes = axes[:8].T
    random = train.rng(train.seed_words('REPLICATION', 'READOUT_FIT', fit, 0, 'NONE', 0, 'random_axes'))
    direction = prep[1]
    vectors = random.standard_normal((len(direction), 8))
    norm = direction @ direction
    if norm:
        vectors -= direction[:, None] * (direction @ vectors) / norm
    random_axes, triangular = np.linalg.qr(vectors)
    random_axes *= np.where(np.diag(triangular) < 0, -1, 1)
    historical = train.pio.fit_record(train_rows, 20)
    historical_axes = historical['V'][:, 1:21]

    def project(rows):
        residual = _residual(rows, prep) - mean
        return {'primary': model.extract(network, rows, prep, mode='full')['odd'],
                'PCA_COMMON8': residual @ axes, 'RANDOM_RES8': residual @ random_axes,
                'PCA_HIST20': (rows - historical['mean']) @ historical_axes}

    fitted, checked = map(project, (fit_rows, check_rows))
    pool, checks = {}, {}
    for name in fitted:
        floor = max(1e-8, float((4 * 2.**-24) * np.abs(fitted[name]).max()))
        pool[name], checks[name] = kernels.transforms(fitted[name], checked[name], floor)
    checks['PCA_COMMON8']['projection'] = {'center': mean, 'axes': axes}
    checks['RANDOM_RES8']['projection'] = {'center': mean, 'axes': random_axes}
    checks['PCA_HIST20']['projection'] = {'center': historical['mean'], 'axes': historical_axes,
                                         'market_axis': historical['V'][:, 0]}
    for kind in ('D1', 'D2_001', 'D2_010', 'D0'):
        if all(checks[name].get(kind, {}).get('status') == 'PASS' for name in ('primary', 'PCA_COMMON8')):
            return kind, {name: pool[name][kind] for name in pool if kind in pool[name]}, checks, project
    return None, {}, checks, project


def dev_readout(network, prep):
    kind, cells, checks, project = readout_candidates(network, prep, 200)
    if kind is None:
        return {'status': 'NUMERIC_READOUT_UNSAFE', 'checks': kernels.plain(checks)}
    maxima, paths = {name: [] for name in cells}, []
    counts = train.ROLES['DEV_READOUT']

    def scan(role, family, ordinal, thresholds):
        source = train.path_rows(role, family, ordinal)
        input_digest = readout._arr_sha(source)
        for name, rows in project(source).items():
            if name not in cells:
                continue
            threshold = None if thresholds is None else thresholds[name]['threshold']
            result = kernels.scores(rows, cells[name], 'FULL', threshold)
            maximum = float(result['maxima'][0])
            first = None if threshold is None else int(result['first'][0])
            paths.append({'role': role, 'family': family, 'path_id': ordinal, 'cell': name,
                          'row_input_sha256': input_digest, 'maximum': maximum, 'first': first,
                          'censored': None if first is None else first == -1})
            yield name, maximum, first

    for ordinal in range(counts['DEV_CAL']):
        for name, maximum, _ in scan('DEV_CAL', 'NONE', ordinal, None):
            maxima[name].append(maximum)
    thresholds = {name: readout.calibrate(np.asarray(values), .05) for name, values in maxima.items()}
    metrics, comparisons = {}, {}
    for family in ('NONE', *train.FAMILIES):
        first = {name: [] for name in cells}
        role = 'DEV_NULL' if family == 'NONE' else 'DEV_ALT'
        for ordinal in range(counts[role]):
            for name, _, day in scan(role, family, ordinal, thresholds):
                first[name].append(day)
        metrics[family] = {name: readout._alt_cell(np.asarray(values, dtype=np.int64), 250) for name, values in first.items()}
        primary = np.asarray(first['primary'], dtype=np.int64)
        p_times, p_hits = readout._t_h(primary, 250)
        comparisons[family] = {}
        for name in sorted(cells.keys() - {'primary'}):
            c_times, c_hits = readout._t_h(np.asarray(first[name], dtype=np.int64), 250)
            comparisons[family][name] = {'n_paths': len(primary), 'rmst_difference': float((p_times - c_times).mean()),
                                         'crossing_rate_difference': float(p_hits.mean() - c_hits.mean())}
    exclusions = {name: 'UNSAFE_FIT' for name in checks if name not in cells}
    descriptive = [name for name in cells if checks[name].get(kind, {}).get('status') != 'PASS']
    return kernels.plain({'status': 'PASS', 'readout_class': kind, 'policy': 'FULL', 'checks': checks,
                          'cells': cells, 'thresholds': thresholds, 'dev_metrics': metrics, 'paths': paths, 'cohorts': counts,
                          'prior_by_cell': {name: readout.S2 for name in cells}, 'comparisons': comparisons,
                          'excluded_cells': exclusions, 'descriptive_only_cells': descriptive})

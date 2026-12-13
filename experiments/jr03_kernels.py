import copy
import hashlib
import json
import os
import struct

import numpy as np
import torch

from experiments import jepa_gaussian_data as history
from experiments import jr_gaussian_data as data
from experiments import jr_gaussian_diagnostics as diagnostics
from experiments import jr_gaussian_eval as readout
from experiments import jr_gaussian_state as state
from experiments import pca_info_online as pio
from jepadrift.jepa import ca_tjepa, gaussian_adapter as adapter, jr_gaussian


A_ROLES = ('DIAG_FROZEN_FIT', 'DIAG_FROZEN_CHECK', 'DIAG_CAL_DEV', 'DIAG_FROZEN_DEV')
B_ROLES = ('DIAG_TRAIN', 'DIAG_VALID', 'DIAG_TEST')
REGIMES = ('primary', 'coupled_paired', 'no_coupling', 'strict', 'diagonal_neutralized', 'historical_bridge')
RIDGE = (.0001, .001, .01)


class HistoricalCheckpointIntegrity(state.StageCorrupt):
    pass


def seed_plan(root=2026121002):
    """Describe every permitted diagnostic seed coordinate without drawing any rows."""
    return {'schema': 'jepa_gaussian_repair/jr03_seed_plan/1', 'tag': data.TAG, 'namespace': data.NAMESPACE,
            'root': root, 'stages': {'DIAG_A': {'fit': 1, 'roles': list(A_ROLES)},
                                     'DIAG_B': {'fit': 2, 'roles': list(B_ROLES)}},
            'network': 0, 'families': ['NONE', *history.FAMILIES],
            'purposes': ['rows', 'shift', 'mask_eval', 'mask_bank', 'random_axes', 'shuffle', 'probe_bootstrap'],
            'ordinals': {'B_ROWS': {'primary': 0, 'market': 1, 'coupled': 2, 'independent': 3, 'strict': 4},
                         'A_ROWS': 'zero for day blocks and path_id for trajectory blocks',
                         'A_SHIFT': 'path_id for trajectories; 0 through 15 for independent CHECK directions',
                         'MASKS': 'zero for each role; shared bank on DIAG_TRAIN',
                         'BOOTSTRAP': '0 through 5 by B regime, or 0 through 11 by A comparator and policy'}}


def fixture_inputs():
    return ({'n': 32, 'horizon': 12, 'tau': 1, 'batch_days': 64, 'root': 2026121099, 'bootstrap_reps': 32,
             'allocations': {A_ROLES[0]: 96, A_ROLES[1]: 96, A_ROLES[2]: 31,
                             A_ROLES[3]: {'null': 4, 'per_family': 2, 'families': 4},
                             B_ROLES[0]: 96, B_ROLES[1]: 64, B_ROLES[2]: 96}}, seed_plan(2026121099))


def words(plan, stage, role, purpose, ordinal=0, family='NONE'):
    info = plan['stages'][stage]
    if role not in info['roles'] or purpose not in plan['purposes'] or family not in plan['families']:
        raise state.AuthorityRefused('unregistered diagnostic seed coordinate')
    if type(ordinal) is not int or not 0 <= ordinal < 2**32:
        raise state.AuthorityRefused('unregistered diagnostic seed ordinal')
    key = [plan['tag'], plan['root'], stage, role, info['fit'], plan['network'], family, ordinal, purpose]
    raw = state.dumps(key).rstrip(b'\n')
    return [plan['namespace'], plan['root'], *struct.unpack('<8I', hashlib.sha256(raw).digest())]


def generator(plan, stage, role, purpose, ordinal=0, family='NONE'):
    return np.random.default_rng(np.random.SeedSequence(words(plan, stage, role, purpose, ordinal, family)))


def plain(value):
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    if isinstance(value, (np.ndarray, np.generic)):
        return plain(value.tolist())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def b_rows(config, plan, role):
    n, days = config['n'], config['allocations'][role]
    frame, spectrum = history.population(n)
    draws = [generator(plan, 'DIAG_B', role, 'rows', index).standard_normal((days, 1 if index == 1 else n))
             for index in range(5)]
    coupled = draws[2].copy()
    coupled[:, :1] = draws[1]
    primary = (draws[0] * np.sqrt(spectrum)) @ frame.T
    paired = (coupled * np.sqrt(spectrum)) @ frame.T
    uncoupled = data.market_rows((frame, spectrum), draws[1], draws[3])
    covariance = (frame * spectrum) @ frame.T
    market = spectrum[0] * np.outer(frame[:, 0], frame[:, 0])
    independent = market + np.diag(np.diag(covariance - market))
    identity = np.eye(n)
    return ((primary, covariance), (paired, covariance), (uncoupled, independent), (draws[4], identity),
            (draws[4], identity), (uncoupled, independent))


def b_masks(config, plan, role):
    n, days = config['n'], config['allocations'][role]
    order = generator(plan, 'DIAG_B', B_ROLES[0], 'mask_bank').permutation(n)
    indices = ((np.arange(8) * n // 8)[:, None] + np.arange(2 * n // 5)) % n
    bank = np.zeros((8, n), dtype=bool)
    np.put_along_axis(bank, order[indices], True, axis=1)
    slots = np.empty(days, dtype=np.int64)
    slots[generator(plan, 'DIAG_B', role, 'mask_eval').permutation(days)] = np.arange(days) % 8
    return bank, slots


def masked_residual(rows, s, b, masks):
    u = rows / s
    if b is None:
        return u, u
    return u, data._residual(u, b, ~masks)[0]


def fit_b_model(rows, masks, s, b):
    u, residual = masked_residual(rows, s, b, masks)
    anchor = data._anchor(residual, masks)
    y = (residual - anchor['mu']) / anchor['D']
    visible = np.where(masks, 0., residual)
    _, singular, axes = np.linalg.svd(visible - visible.mean(axis=0), full_matrices=False)
    if singular[7] <= 1e-12 * singular[0]:
        raise data.NumericUnsafe('TRAIN visible residual rank does not support d=8')
    axes = axes[:8]
    sign = np.where(axes[np.arange(8), np.abs(axes).argmax(axis=1)] < 0, -1., 1.)
    basis = (axes * sign[:, None]).T
    latent = visible @ basis
    intercept, slope, status = zip(*(data._probe(latent[m], target[m])
                                    for m, target in zip(masks.T, y.T, strict=True)), strict=True)
    return {'s': s, 'b': b, 'mu': u.mean(axis=0), 'cov': np.cov(u, rowvar=False),
            'axes': basis, 'anchor': anchor, 'intercept': np.asarray(intercept), 'slope': np.asarray(slope),
            'coverage': status, 'constant': float(residual[masks].mean())}


def b_fit(config, plan):
    rows = b_rows(config, plan, B_ROLES[0])
    bank, slots = b_masks(config, plan, B_ROLES[0])
    primary = adapter.fit_preprocessor(rows[0][0])
    s, b = primary
    prep = (primary, primary, primary, (np.ones_like(s), None), (np.ones_like(s), b),
            adapter.fit_preprocessor(rows[-1][0]))
    return {name: fit_b_model(x, bank[slots], *params)
            for name, (x, _sigma), params in zip(REGIMES, rows, prep, strict=True)}


def b_predict(model, rows, covariance, bank, slots, eta, shuffle):
    s = np.asarray(model['s'])
    b = None if model['b'] is None else np.asarray(model['b'])
    anchor = model['anchor']
    mu, sd = np.asarray(anchor['mu']), np.asarray(anchor['D'])
    masks = bank[slots]
    u, residual = masked_residual(rows, s, b, masks)
    y = (residual - mu) / sd
    shifts = np.asarray(model['intercept'])
    slopes = np.asarray(model['slope'])
    latent = np.where(masks, 0., residual) @ np.asarray(model['axes'])
    perm = np.arange(len(y))
    for group in range(len(bank)):
        idx = shuffle.permutation(np.flatnonzero(slots == group))
        if len(idx) < 2:
            raise state.StageGap('mask group is too small for a fixed-point-free shuffle')
        perm[idx] = np.roll(idx, -1)
    pred = {'constant': np.broadcast_to((model['constant'] - mu) / sd, y.shape), 'id': np.zeros_like(y),
            'shared': shifts + latent @ slopes.T, 'shuffle': shifts + latent[perm] @ slopes.T,
            'latent_zero': np.broadcast_to(shifts, y.shape), 'exact': np.zeros_like(y), 'oracle': np.zeros_like(y)}
    bounds = []
    for group, mask in enumerate(bank):
        use, visible = slots == group, ~mask
        if not use.any():
            raise state.StageGap('a diagnostic mask is missing from this role')
        maps = data.witness_maps(model['cov'], b, visible, eta)
        exact, _, _ = data.witness_mean(maps, np.asarray(model['mu']), u[use])
        blocks = data.conditional_blocks(covariance, b, visible, s)
        oracle = u[np.ix_(use, visible)] @ blocks['K'].T
        pred['exact'][np.ix_(use, mask)] = (exact - mu[mask]) / sd[mask]
        pred['oracle'][np.ix_(use, mask)] = (oracle - mu[mask]) / sd[mask]
        bounds.append(data.rank_bound(blocks, sd[mask]))
    poisoned = np.where(masks, rows + 100., rows)
    rebuilt = np.where(masks, 0., masked_residual(poisoned, s, b, masks)[1]) @ np.asarray(model['axes'])
    if not np.array_equal(rebuilt, latent):
        raise state.StageCorrupt('masked-return poison reached the shared witness')
    return {key: data.daily_risk(y_hat, y, masks) for key, y_hat in pred.items()}, bounds


def b_grid(config, plan, models):
    bank, slots = b_masks(config, plan, B_ROLES[1])
    chosen = {}
    for name, (rows, sigma) in zip(REGIMES, b_rows(config, plan, B_ROLES[1]), strict=True):
        scores = []
        for eta in RIDGE:
            rng = generator(plan, 'DIAG_B', B_ROLES[1], 'shuffle')
            losses, _ = b_predict(models[name], rows, sigma, bank, slots, eta, rng)
            scores.append(float(losses['exact'].mean()))
        index = max(i for i, score in enumerate(scores) if score <= min(scores) + 1e-12)
        chosen[name] = {'eta': RIDGE[index], 'grid': list(zip(RIDGE, scores, strict=True))}
    return chosen


def b_test(config, plan, models, chosen):
    bank, slots = b_masks(config, plan, B_ROLES[2])
    tests, daily = {}, {}
    for index, (name, (rows, sigma)) in enumerate(zip(REGIMES, b_rows(config, plan, B_ROLES[2]), strict=True)):
        rng = generator(plan, 'DIAG_B', B_ROLES[2], 'shuffle')
        daily[name], bounds = b_predict(models[name], rows, sigma, bank, slots, chosen[name]['eta'], rng)
        losses = daily[name]
        risk = {key: float(loss.mean()) for key, loss in losses.items()}
        rng = generator(plan, 'DIAG_B', B_ROLES[2], 'probe_bootstrap', index)
        difference = np.stack([losses[ref] - losses['shared'] for ref in ('id', 'constant', 'shuffle')], axis=1)
        reps = np.empty((config['bootstrap_reps'], 4))
        for j in range(len(reps)):
            sampled = rng.integers(len(rows), size=len(rows))
            reps[j, :3] = difference[sampled].mean(axis=0)
            den = losses['constant'][sampled].mean()
            reps[j, 3] = 1 - losses['shared'][sampled].mean() / den if den > 1e-12 else np.nan
        lower = np.quantile(reps[:, :3], .05, axis=0, method='inverted_cdf')
        equivalence = (np.quantile(reps[:, 3], [.05, .95], method='inverted_cdf').tolist()
                       if np.isfinite(reps[:, 3]).all() else None)
        gain = {model: {reference: 1 - risk[model] / risk[reference] if risk[reference] > 1e-12 else None
                        for reference in ('id', 'constant')} for model in ('shared', 'exact', 'oracle')}
        tests[name] = {'risk': risk, 'gain': gain, 'lower95': dict(zip(('id', 'constant', 'shuffle'), lower, strict=True)),
                       'gain_const_ci90': equivalence, 'rank_bounds': bounds, 'n_days': len(rows),
                       'probe_coverage_ok': all(code == 'OK' for code in models[name]['coverage'])}
    primary, strict = tests['primary'], tests['strict']
    gains = [primary['gain'][model]['id'] for model in ('oracle', 'exact', 'shared')]
    equivalence = strict['gain_const_ci90']
    if (None in gains or not primary['probe_coverage_ok'] or equivalence is None
            or not -.02 < equivalence[0] <= equivalence[1] < .02):
        status = 'B_INCONCLUSIVE'
    elif gains[0] < .10:
        status = 'PRETEXT_LIMIT_IDENTIFIED'
    elif gains[1] < .10:
        status = 'ESTIMATION_OR_INPUT_UNIDENTIFIED'
    elif gains[2] < .10 or min(primary['lower95'].values()) <= 0:
        status = 'BOTTLENECK_LIMIT_OR_TRAINING_UNIDENTIFIED'
    else:
        status = 'PRETEXT_FEASIBLE'
    return {'status': status, 'n_days': primary['n_days'], 'risk': primary['risk'], 'regimes': plain(tests)}, daily


def a_rows(config, plan, role, days, ordinal=0, family='NONE'):
    frame, spectrum = history.population(config['n'])
    rng = generator(plan, 'DIAG_A', role, 'rows', ordinal, family)
    rows = (rng.standard_normal((days, config['n'])) * np.sqrt(spectrum)) @ frame.T
    if family == 'NONE':
        return rows
    return history.inject(rows, a_shift(config, plan, role, ordinal, family), config['tau'])


def a_shift(config, plan, role, ordinal, family):
    frame, spectrum = history.population(config['n'])
    rng = generator(plan, 'DIAG_A', role, 'shift', ordinal, family)
    support = pio.DRIFT_FAMILIES[family][1]
    samples = (rng.standard_normal((1, len(history.ELIGIBLE))) if support is None else
               rng.choice((-1., 1.), size=(1, len(support))))
    return pio.population_drift(frame, spectrum, history.APPLICATION, list(history.ELIGIBLE), family,
                                history.I_STAR, samples)['delta'][0]


def checkpoint(desc, scratch):
    meta = desc['historical_checkpoint']
    try:
        fd = state.open_root(meta['stage_root'])
    except FileNotFoundError:
        return None
    try:
        try:
            train = state.read_regular(fd, 'TRAIN/manifest.json', 4 * 2**20)
            reader = state.read_regular(fd, 'READOUT/manifest.json', 4 * 2**20)
            config = state.read_regular(fd, 'TRAIN/primary.config.json', 4 * 2**20)
            weights = state.read_regular(fd, 'TRAIN/primary.weights.npy', 32 * 2**20)
        except FileNotFoundError:
            return None
        except state.StageCorrupt as error:
            raise HistoricalCheckpointIntegrity('historical checkpoint changed while reading') from error
        sha = lambda raw: hashlib.sha256(raw).hexdigest()
        checks = ((train, 'train_manifest_sha256'), (reader, 'readout_manifest_sha256'),
                  (config, 'primary_config_sha256'), (weights, 'primary_weights_sha256'),
                  (config + weights, 'primary_checkpoint_sha256'))
        if any(sha(raw) != meta[key] for raw, key in checks):
            raise HistoricalCheckpointIntegrity('historical checkpoint or TRAIN/READOUT digest diverged')
        try:
            train_files = json.loads(train)['files']
            links = (json.loads(reader)['previous'], train_files['primary.config.json'],
                     train_files['primary.weights.npy'])
        except (ValueError, KeyError, TypeError) as error:
            raise HistoricalCheckpointIntegrity('historical TRAIN/READOUT schema diverged') from error
        if links != (sha(train), sha(config), sha(weights)):
            raise HistoricalCheckpointIntegrity('historical TRAIN/READOUT lineage diverged')
        name = f'checkpoint/{meta["primary_checkpoint_sha256"]}'
        path = scratch.write(name + '/config.json', config)
        scratch.write(name + '/weights.npy', weights)
        try:
            net, record = ca_tjepa.load_checkpoint(path.parent)
            frozen = record['frozen']
            np.asarray(frozen['s'], dtype=np.float64)
            np.asarray(frozen['b'], dtype=np.float64)
        except (ValueError, KeyError, TypeError, EOFError) as error:
            raise HistoricalCheckpointIntegrity('historical checkpoint payload schema diverged') from error
        return net, record
    finally:
        os.close(fd)


@torch.no_grad()
def features(net, rows, prep, batch, dtype=torch.float32):
    s, b = prep
    u = adapter.standardize(rows, s, b)
    ids = torch.from_numpy(adapter.id4(rows.shape[1]).copy()).to(dtype)
    load = torch.from_numpy(b).to(dtype)
    odd, even, factor = [], [], []
    for part in np.array_split(u, (len(u) + batch - 1) // batch):
        x = torch.from_numpy(part).to(dtype)
        keep = torch.ones(x.shape, dtype=torch.bool)
        attrs = ids.expand(len(x), *ids.shape)
        plus, f = ca_tjepa.features(x, attrs, load, keep, data.LAMBDA_F)
        minus = ca_tjepa.features(-x, attrs, load, keep, data.LAMBDA_F)[0]
        gp = net.summary(plus, keep)[1].double()
        gm = net.summary(minus, keep)[1].double()
        odd.append(((gp - gm) * .5).numpy())
        even.append(((gp + gm) * .5).numpy())
        factor.append(f.double().numpy())
    return np.concatenate(odd), np.concatenate(even), np.concatenate(factor)


def a_masks(plan, role, n, days):
    order = generator(plan, 'DIAG_A', A_ROLES[0], 'mask_bank').permutation(n)
    indices = ((np.arange(8) * n // 8)[:, None] + np.arange(2 * n // 5)) % n
    bank = np.zeros((8, n), dtype=bool)
    np.put_along_axis(bank, order[indices], True, axis=1)
    slots = np.empty(days, dtype=np.int64)
    slots[generator(plan, 'DIAG_A', role, 'mask_eval').permutation(days)] = np.arange(days) % 8
    return bank[slots], slots


@torch.no_grad()
def a_masked(net, rows, prep, masks, slots, plan, role, batch):
    u, ids, b, present = adapter.as_tensors(adapter.standardize(rows, *prep), prep[1])
    perm = np.arange(len(rows))
    rng = generator(plan, 'DIAG_A', role, 'shuffle')
    for group in range(8):
        idx = rng.permutation(np.flatnonzero(slots == group))
        perm[idx] = np.roll(idx, -1)
    latents, targets = [], []
    for first in range(0, len(rows), batch):
        part = slice(first, first + batch)
        visible = torch.from_numpy(~masks[part])
        features, _ = ca_tjepa.features(u[part], ids[part], b, visible, data.LAMBDA_F)
        latents.append(net.summary(features, visible)[1])
        targets.append(net.target(features, present[part]).double().numpy())
    z, y = torch.cat(latents), np.concatenate(targets)
    errors = {name: [] for name in ('observed', 'zero', 'shuffle')}
    for first in range(0, len(rows), batch):
        part = slice(first, first + batch)
        for name, latent in (('observed', z[part]), ('zero', torch.zeros_like(z[part])), ('shuffle', z[perm[part]])):
            delta = net.predict(latent, ids[part]).double().numpy() - y[part]
            errors[name].extend(data.daily_risk(np.mean(delta**2, axis=2)**.5, np.zeros(delta.shape[:2]), masks[part]))
    per_asset = np.asarray([y[masks[:, i], i].mean(axis=0) for i in range(y.shape[1])])
    return z.double().numpy(), {'masked_latent': plain(diagnostics.shape_stats(diagnostics.central_block(z.numpy()))),
                                 'target_intra_id_variance': float(np.var((y - per_asset)[masks], axis=0).mean()),
                                 'target_inter_id_variance': float(np.var(per_asset, axis=0).mean()),
                                 'target_norm': float(np.linalg.norm(y[masks], axis=-1).mean()),
                                 'predictor_risk': {name: float(np.mean(values)) for name, values in errors.items()}}


def a_probes(config, plan, net, prep, fit, check, zfit, zcheck):
    fmask, fslot = a_masks(plan, A_ROLES[0], config['n'], len(fit))
    cmask, cslot = a_masks(plan, A_ROLES[1], config['n'], len(check))
    fz, fstats = a_masked(net, fit, prep, fmask, fslot, plan, A_ROLES[0], config['batch_days'])
    cz, cstats = a_masked(net, check, prep, cmask, cslot, plan, A_ROLES[1], config['batch_days'])
    _, fy = masked_residual(fit, *prep, fmask)
    _, cy = masked_residual(check, *prep, cmask)
    anchor = data._anchor(fy, fmask)
    masked_fit = np.where(fmask, 0., fy)
    masked_check = np.where(cmask, 0., cy)
    rng = generator(plan, 'DIAG_A', A_ROLES[0], 'random_axes')
    sampled = rng.standard_normal((fit.shape[1], 8))
    sampled -= prep[1][:, None] * (prep[1] @ sampled)
    random_axes = np.linalg.qr(sampled)[0]
    _, _, axes = np.linalg.svd(masked_fit - masked_fit.mean(axis=0), full_matrices=False)
    variants = {'JEPA': (fz, cz), 'PCA8': (masked_fit @ axes[:8].T, masked_check @ axes[:8].T),
                'RANDOM8': (masked_fit @ random_axes, masked_check @ random_axes)}
    reports = {}
    for name, (left, right) in variants.items():
        measured = diagnostics.fit_probe(left, (fy - anchor['mu']) / anchor['D'], fmask)
        target = (cy - anchor['mu']) / anchor['D']
        pred = measured['intercept'] + right @ measured['coef']
        reports[name] = {'coverage': measured['counts'], 'status': measured['status'],
                         'risk': float(data.daily_risk(pred, target, cmask).mean())}
    full_mask = np.ones_like(fmask)
    full_fit = data.neutralize(fit, *prep, full_mask)[0]
    full_check = data.neutralize(check, *prep, np.ones_like(cmask))[0]
    full_scale = np.maximum(full_fit.std(axis=0, ddof=1), 1e-6)
    _, _, full_axes = np.linalg.svd(full_fit - full_fit.mean(axis=0), full_matrices=False)
    full = {}
    for name, left, right in (('JEPA', zfit, zcheck), ('PCA8', full_fit @ full_axes[:8].T, full_check @ full_axes[:8].T),
                              ('RANDOM8', full_fit @ random_axes, full_check @ random_axes)):
        fitted = diagnostics.fit_probe(left, full_fit / full_scale, full_mask)
        pred = fitted['intercept'] + right @ fitted['coef']
        full[name] = float(np.mean((pred - full_check / full_scale)**2))
    return {'masked': reports, 'full': full,
            'fit_masked_diagnostics': fstats, 'check_masked_diagnostics': cstats}


def a_sensitivity(config, plan, extract, fit, check, zfit, zcheck):
    frame, spectrum = history.population(config['n'])
    sigma = (frame * spectrum) @ frame.T
    joint = np.cov(zfit.T, fit.T)
    d = zfit.shape[1]
    result = {}
    for family in history.FAMILIES:
        delta = np.stack([a_shift(config, plan, A_ROLES[1], index, family) for index in range(16)], axis=1)
        local = diagnostics.sensitivity(joint[:d, d:], joint[:d, :d], sigma, delta)
        finite = []
        for direction in delta.T:
            probe = check[:64]
            shifts = {str(c): ((extract(probe + c * direction)[0] - extract(probe - c * direction)[0]).mean(axis=0)
                               / (2 * c)) for c in (.05, .1, 1.)}
            shifts['finite'] = (extract(probe + direction)[0] - zcheck[:64]).mean(axis=0)
            finite.append(shifts)
        result[family] = {'local': local, 'finite_differences': finite}
    return result


def transforms(fit, check, floor):
    variants, checks = {}, {}
    for name, kind in (('D0', 'D0'), ('D1', 'D1'), ('D2_001', 'D2'), ('D2_010', 'D2')):
        try:
            params = readout.fit_readout(fit, kind, floor=floor)
        except readout.NumericUnsafe as error:
            checks[name] = {'status': error.code, 'reason': str(error), 'report': error.report}
            continue
        if name.startswith('D2'):
            eta = .01 if name == 'D2_001' else .10
            cov, sd = params['fit_cov'], params['fit_sd']
            lam, axes = readout._eigen(cov / sd[:, None] / sd)
            reg = (1 - eta) * lam + eta
            if not readout._invertible(reg):
                checks[name] = {'status': 'NUMERIC_READOUT_UNSAFE', 'reason': 'regularized condition exceeds cap'}
                continue
            w = ((axes * reg**-.5) @ axes.T) / sd
            w.setflags(write=False)
            params = {**params, 'W': w, 'eta': eta}
            params['readout_id'] = readout._readout_id(params)
        variants[name] = params
        checks[name] = readout.check_readout(params, check)
    if not any(name != 'D0' for name in variants):
        try:
            params = readout.fit_readout(fit, 'D3', floor=floor)
        except (readout.NumericUnsafe, state.AuthorityRefused) as error:
            checks['D3'] = {'status': 'NUMERIC_READOUT_UNSAFE', 'reason': str(error)}
        else:
            variants['D3'] = params
            checks['D3'] = readout.check_readout(params, check)
    return variants, checks


def scores(rows, params, policy, threshold=None):
    return readout.scan(rows[None], params, policy, threshold=threshold)


def a_scans(config, plan, extract, variants):
    specs = [(name, policy, params) for name, params in variants.items() for policy in ('FULL', 'INFO')]
    maxima = {f'{name}_{policy}': [] for name, policy, _ in specs}
    for path in range(config['allocations'][A_ROLES[2]]):
        y = extract(a_rows(config, plan, A_ROLES[2], config['horizon'], path))[0]
        for name, policy, params in specs:
            maxima[f'{name}_{policy}'].append(float(scores(y, params, policy)['maxima'][0]))
    thresholds = {key: readout.calibrate(np.array(values, dtype=np.float64), .05) for key, values in maxima.items()}
    dev = {}
    for family in ('NONE', *history.FAMILIES):
        count = config['allocations'][A_ROLES[3]]['null' if family == 'NONE' else 'per_family']
        first = {key: [] for key in maxima}
        for path in range(count):
            y = extract(a_rows(config, plan, A_ROLES[3], config['horizon'], path, family))[0]
            for name, policy, params in specs:
                key = f'{name}_{policy}'
                first[key].append(int(scores(y, params, policy, thresholds[key]['threshold'])['first'][0]))
        dev[family] = first
    return {'calibration': thresholds, 'maxima': maxima, 'first': dev}


def a_phase(config, plan, desc, scratch, missing_a):
    fixture = config['n'] == 32
    if missing_a:
        return {'status': 'HISTORICAL_CHECKPOINT_UNAVAILABLE'}, {}
    if fixture:
        def extract(x):
            return x[:, :8].copy(), np.square(x[:, :8]), x[:, 0]
        precision = {'status': 'FIXTURE_CHECKPOINT'}
    else:
        try:
            loaded = checkpoint(desc, scratch)
        except HistoricalCheckpointIntegrity as error:
            return {'status': 'BLOCKED_HISTORICAL_INTEGRITY', 'reason': str(error)}, {}
        if loaded is None:
            return {'status': 'HISTORICAL_CHECKPOINT_UNAVAILABLE'}, {}
        net, record = loaded
        prep = tuple(np.asarray(record['frozen'][key], dtype=np.float64) for key in ('s', 'b'))

        def extract(x):
            return features(net, x, prep, config['batch_days'])

    fit, check = (a_rows(config, plan, role, config['allocations'][role]) for role in A_ROLES[:2])
    z_fit, even_fit, market_fit = extract(fit)
    z_check, even_check, market_check = extract(check)
    head_scale = np.maximum(np.abs(even_fit + z_fit), np.abs(even_fit - z_fit))
    floor = jr_gaussian._raw_floor(head_scale)
    if not fixture:
        reference = features(copy.deepcopy(net).double(), check, prep, config['batch_days'], torch.float64)[0]
        single = features(net, check, prep, 1)[0]
        absolute = np.sqrt(np.mean(np.square(z_check - reference), axis=0))
        batch_rms = np.sqrt(np.mean(np.square(z_check - single), axis=0))
        fit_sd = z_fit.std(axis=0, ddof=1)
        live = fit_sd > floor
        parity_rms = np.sqrt(np.mean(np.square(z_check + extract(-check)[0]), axis=0))
        parity = np.divide(parity_rms, fit_sd, out=np.zeros_like(fit_sd), where=live)
        limit = np.maximum(1e-8, .01 * fit_sd[live])
        okay = bool(np.isfinite(fit_sd).all() and np.all(absolute[live] <= limit)
                    and np.all(batch_rms[live] <= limit) and np.all(parity[live] <= 1e-6))
        precision = {'status': 'PASS' if okay else 'NUMERIC_READOUT_UNSAFE', 'rms64': absolute.tolist(),
                     'batch_rms': batch_rms.tolist(), 'parity': parity.tolist(), 'degenerate': (~live).tolist()}
    variants, checks = transforms(z_fit, z_check, float(floor.max()))
    report = {'status': 'FIXTURE_CHECKPOINT' if fixture else precision['status'], 'precision': precision,
              'variants': list(variants), 'check': checks}
    if fixture:
        return plain(report), {}
    eligible = {name: value for name, value in variants.items()
                if name == 'D0' or checks[name]['status'] == 'PASS'}
    for name in ('D0', 'D1'):
        if name in eligible:
            center = np.zeros_like(eligible[name]['center'])
            center.setflags(write=False)
            params = {**eligible[name], 'center': center}
            params['readout_id'] = readout._readout_id(params)
            eligible[name + '_ZERO'] = params
    geometry = {}
    for section, channels in (('FIT', (z_fit, even_fit, market_fit)), ('CHECK', (z_check, even_check, market_check))):
        geometry[section] = {label: diagnostics.shape_stats(diagnostics.central_block(values.reshape(len(values), -1)))
                             for label, values in zip(('odd', 'even', 'market'), channels, strict=True)}
    payloads = {'geometry.json': state.dumps(plain(geometry)), 'readouts.json': state.dumps(plain(variants))}
    if precision['status'] != 'PASS' or 'D0' not in eligible:
        report['status'] = 'NUMERIC_READOUT_UNSAFE'
        return plain(report), payloads
    scans = a_scans(config, plan, extract, eligible)
    f2 = scans['first']['F2_STRUCTURED_RESIDUAL']
    contrasts = {}
    for index, name in enumerate(name for name in ('D1', 'D2_001', 'D2_010') if name in eligible):
        value = readout._paired_bootstrap(np.asarray(f2[name + '_FULL']), np.asarray(f2['D0_FULL']),
                                          config['horizon'], words(plan, 'DIAG_A', A_ROLES[3], 'probe_bootstrap', index),
                                          B=config['bootstrap_reps'])
        contrasts[name] = {key: value[key] for key in ('estimate', 'upper95')}
    report['status'] = ('READOUT_MISMATCH_SUPPORTED' if any(r['upper95'] < 0 for r in contrasts.values())
                        else 'NO_READOUT_RESCUE_IN_DEV')
    report['f2_full_rmst'] = contrasts
    probes = a_probes(config, plan, net, prep, fit, check, z_fit, z_check)
    sensitivity = a_sensitivity(config, plan, extract, fit, check, z_fit, z_check)
    return plain(report), {**payloads, 'scan.json': state.dumps(plain(scans)),
                           'probes.json': state.dumps(plain(probes)), 'sensitivity.json': state.dumps(plain(sensitivity))}


def phase_payloads(phase, config, plan, stage_fd, desc, scratch, *, missing_a=False):
    """Run one diagnostic phase using the fixed roles and earlier sealed payloads."""
    if plan != seed_plan(config['root']) or config['root'] != (2026121099 if config['n'] == 32 else 2026121002):
        raise state.AuthorityRefused('diagnostic seed plan conflicts with the exact role registry')
    if phase == 'PRE_DIAG':
        return {'status': 'SEALED', 'n': config['n'], 'seed_plan_sha256': state.digest(plan)}, {}
    if phase == 'A':
        return a_phase(config, plan, desc, scratch, missing_a)
    if phase == 'B_TRAIN':
        return {'status': 'TRAIN_FROZEN'}, {'witnesses.json': state.dumps(plain(b_fit(config, plan)))}
    models = state.loads(state.read_regular(stage_fd, 'B_TRAIN/witnesses.json', state.PARTITION_CAP))
    if phase == 'B_VALID':
        chosen = b_grid(config, plan, models)
        return {'status': 'WITNESSES_FROZEN', 'grid': plain(chosen)}, {'ridge.json': state.dumps(plain(chosen))}
    if phase == 'B_TEST':
        chosen = state.loads(state.read_regular(stage_fd, 'B_VALID/ridge.json', 4 * 2**20))
        report, daily = b_test(config, plan, models, chosen)
        return report, {'daily-losses.json': state.dumps(plain(daily))}
    raise state.AuthorityRefused('unregistered diagnostic phase')

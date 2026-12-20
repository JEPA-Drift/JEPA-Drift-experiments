"""C10c: support-blind residual pair banks scanned by causal rolling windows on FIT eigen coordinates.

Geometry is read from FIT only. Axis PC1 is excluded from every pair and reported as its own channel axis
(own_channel_axis), so residual-pair coverage is never coverage of a change involving PC1: every row carries
pc1_involved=False. Banks are fixed before any target is drawn; a target pair known at design time (inside
C8) is a labelled diagnostic only. Declared rho values are mixing weights, not realised correlations.
JOINT = MAX / scale_max + L2 / scale_l2, both scales from NORM trajectory maxima, one cutoff on its own CAL maxima.
EQUAL_INFORMATION_PROXY puts rho_k = sqrt(1 - (1 - rho^2)^(1/k)) on k disjoint residual pairs; this equates the
Gaussian proxy of the pair KL with one pair at rho and is not the exact KL under GARCH-t or under the bootstrap
source, and both laws stay in the output. DENSE puts rho_k on all overlapping residual pairs, so only the summed
pair proxies match; gaussian_target_kl is the exact Gaussian KL of each declared target and shows that gap.
"""
import argparse
import itertools
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

if not __package__ and str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jepadrift.pipelines import save_fair_csv


ALPHA, FIT, CAL, HOLD, ALT, NORM = .05, 600, 256, 256, 96, 128
T, MONITOR, BURN, WINDOW, CHUNK, BATCH = 375, 126, 32, 32, 256, 16
PAIR_CHUNK, PROXY_PAIRS = 256, 8
RHOS, SIGNS, NUISANCE = (.3, .6), (1, -1), 2.
GARCH_A, GARCH_B, T_DF = .05, .90, 7.
SOURCES = {'gaussian': 'GAUSSIAN', 'garch': 'GARCH11_T7'}
STREAM = {'GAUSSIAN': 0, 'GARCH11_T7': 1}
ROLE = {'FIT': 1, 'CAL': 2, 'HOLD': 3, 'ALT': 4, 'NORM': 5, 'BANK': 6, 'TARGET': 7}
STATS, CHANNELS, STRATA = ('SIGN', 'ANGULAR'), ('MAX', 'L2', 'JOINT'), ('CLEAN', 'SCALE_NUISANCE')
CALIBRATION = 'CAL_MAXIMA_STRICT_RANK_MAX_OVER_STRATA'
INFORMATION = ('PAIR_KL_GAUSSIAN', 'EQUAL_INFORMATION_DIFFUSE')
OUTPUT = Path('results/jepa_task_extension_20261220/c10_pair_scan.csv')


def draw(source, role, replicate, rows, width):
    """One (rows, width) daily panel seeded by SeedSequence((stream, role, replicate)) only."""
    rng = np.random.default_rng(np.random.SeedSequence((STREAM[source], ROLE[role], int(replicate))))
    if source == 'GAUSSIAN':
        return rng.standard_normal((rows, width))
    eps = rng.standard_t(T_DF, (rows + BURN, width)) * np.sqrt((T_DF - 2) / T_DF)
    var, out = np.ones(width), np.empty_like(eps)
    for t in range(rows + BURN):
        out[t] = np.sqrt(var) * eps[t]
        var = 1 - GARCH_A - GARCH_B + GARCH_A * out[t] ** 2 + GARCH_B * var
    return out[BURN:]


def geometry(fit):
    """FIT centre, eigenvectors by decreasing eigenvalue and the eigenvalues."""
    values, vectors = np.linalg.eigh(np.cov(fit, rowvar=False))
    order = np.argsort(values)[::-1]
    return fit.mean(0), vectors[:, order], values[order]


def coords(x, geom):
    """FIT-standardised eigen coordinates."""
    centre, basis, values = geom
    return (x - centre) @ basis / np.sqrt(values)


def residual_pairs(width):
    """Every pair of residual axes; PC1 (axis 0) is never included."""
    return tuple(itertools.combinations(range(1, int(width)), 2))


def make_bank(name, width, source='GAUSSIAN'):
    """C8, FIT4 or ALL, fixed from the width and a FIT-only seed; overlapping pairs are never pruned."""
    pairs = residual_pairs(width)
    if name == 'C8':
        return tuple((a, a + 1) for a in range(1, int(width) - 1, 2))
    if name == 'FIT4':
        rng = np.random.default_rng(np.random.SeedSequence((STREAM[source], ROLE['FIT'], ROLE['BANK'])))
        return tuple(pairs[int(i)] for i in rng.choice(len(pairs), 4, replace=False))
    if name == 'ALL':
        return pairs
    raise ValueError(f'unknown bank {name}')


def targets(width, source, proxy_pairs=PROXY_PAIRS):
    """Target supports on an independent seed: random, inside C8 (diagnostic), outside C8, dense, disjoint proxy."""
    rng = np.random.default_rng(np.random.SeedSequence((STREAM[source], ROLE['TARGET'], 0)))
    pairs, c8 = residual_pairs(width), make_bank('C8', width)
    outside = tuple(p for p in pairs if p not in set(c8))
    pick = [(pool[int(rng.integers(len(pool)))],) for pool in (pairs, c8, outside)]
    k = min(int(proxy_pairs), (int(width) - 1) // 2)
    axes = rng.permutation(np.arange(1, int(width)))[:2 * k].reshape(k, 2)
    disjoint = tuple(sorted((int(min(p)), int(max(p))) for p in axes))
    one, diffuse = INFORMATION
    return {'RANDOM_PAIR': (pick[0], 'UNCONDITIONED', one), 'INSIDE_C8': (pick[1], 'KNOWN_IN_C8_DIAGNOSTIC', one),
            'OUTSIDE_C8': (pick[2], 'KNOWN_OUTSIDE_C8', one), 'DENSE': (pairs, 'UNCONDITIONED', diffuse),
            'EQUAL_INFORMATION_PROXY': (disjoint, 'UNCONDITIONED', diffuse)}


def equal_information_rho(rho, k):
    """Per-pair rho_k so that k disjoint pairs carry the Gaussian pair KL of one pair at rho."""
    if int(k) == 1:
        return float(rho)
    return float(np.sign(rho) * np.sqrt(1 - (1 - rho ** 2) ** (1 / int(k))))


def gaussian_target(width, pairs, rho):
    """SPD eigen-coordinate target with unit diagonal and exactly rho on every selected pair."""
    target = np.eye(int(width))
    for a, b in pairs:
        target[a, b] = target[b, a] = rho
    if np.linalg.eigvalsh(target).min() <= 0:
        raise ValueError('declared target is not positive definite')
    return target


def inject(x, source, geom, pairs, rho):
    """From the monitored day: exact Gaussian control covariance or GARCH donor mixing in FIT coordinates."""
    centre, basis, values = geom
    x, post = x.copy(), x[:, MONITOR:]
    if source == 'GAUSSIAN':
        chol = np.linalg.cholesky(gaussian_target(x.shape[-1], pairs, rho))
        x[:, MONITOR:] = post @ basis @ chol.T @ basis.T
        return x
    z = coords(post, geom)
    for a, b in pairs:
        z[..., b] = np.sqrt(1 - rho ** 2) * z[..., b] + rho * z[..., a]
    x[:, MONITOR:] = centre + (z * np.sqrt(values)) @ basis.T
    return x


def nuisance(x, geom):
    """SCALE_NUISANCE stratum: the last FIT eigen axis is scaled by NUISANCE from the monitored day."""
    centre, basis, _ = geom
    x, axis = x.copy(), basis[:, -1]
    x[:, MONITOR:] += (NUISANCE - 1) * ((x[:, MONITOR:] - centre) @ axis)[..., None] * axis
    return x


def pair_stats(z, pairs):
    """Per-pair sign product and angular product, nothing else."""
    first, second = np.array(pairs).T
    x, y = z[..., first], z[..., second]
    return {'SIGN': np.sign(x) * np.sign(y), 'ANGULAR': 2 * x * y / (x * x + y * y)}


def rolling_scores(z, window=WINDOW, chunk=CHUNK):
    """Window sums over days n-L+1..n by prefix subtraction in chunks of at most 256 days, over sqrt(L)."""
    z, step = np.asarray(z, dtype=float), min(int(chunk), 256)
    prefix = np.concatenate([np.zeros_like(z[..., :1, :]), np.cumsum(z, axis=-2)], axis=-2)
    out = np.full(z.shape, np.nan)
    for start in range(window - 1, z.shape[-2], step):
        stop = min(start + step, z.shape[-2])
        head, tail = prefix[..., start + 1:stop + 1, :], prefix[..., start + 1 - window:stop + 1 - window, :]
        out[..., start:stop, :] = head - tail
    return out / np.sqrt(window)


def daily_channels(paths, geom, pairs, norm, window, batch=BATCH, pair_chunk=PAIR_CHUNK, chunk=CHUNK):
    """Daily MAX = max_p |z_p| and L2 = sum_p z_p^2 per statistic in trajectory batches and pair chunks, NaN pre-monitor."""
    out = {s: (np.full(paths.shape[:2], np.nan), np.full(paths.shape[:2], np.nan)) for s in STATS}
    for lo in range(0, len(paths), batch):
        z = coords(paths[lo:lo + batch], geom)
        for s in STATS:
            out[s][0][lo:lo + batch, MONITOR:] = out[s][1][lo:lo + batch, MONITOR:] = 0.
        for p in range(0, len(pairs), pair_chunk):
            stats = pair_stats(z, pairs[p:p + pair_chunk])
            for s in STATS:
                score = (stats[s] - norm[s][0][p:p + pair_chunk]) / norm[s][1][p:p + pair_chunk]
                score = rolling_scores(score, window, chunk)[:, MONITOR:]
                peak, l2 = out[s][0][lo:lo + batch, MONITOR:], out[s][1][lo:lo + batch, MONITOR:]
                np.maximum(peak, np.abs(score).max(-1), out=peak)
                l2 += (score ** 2).sum(-1)
    return out


def maxima(daily, scales=None):
    """Per-trajectory maxima of MAX, L2 and, given NORM scales, of the daily JOINT statistic."""
    peak, l2 = daily
    out = {'MAX': np.nanmax(peak, 1), 'L2': np.nanmax(l2, 1)}
    if scales is not None:
        out['JOINT'] = np.nanmax(peak / scales[0] + l2 / scales[1], 1)
    return out


def rank_cutoff(values, alpha=ALPHA):
    """Strict rank boundary on CAL maxima along the last axis; alarm iff statistic > cutoff."""
    values = np.sort(np.asarray(values, dtype=float), axis=-1)
    rank = int(np.ceil((values.shape[-1] + 1) * (1 - alpha)))
    return values[..., rank - 1] if rank <= values.shape[-1] else np.full(values.shape[:-1], np.inf)


def calibrate(cal):
    """One cutoff per (channel, stratum) from cal[stratum][channel]; composite = max over strata."""
    return {c: max(float(rank_cutoff(cal[s][c])) for s in STRATA) for c in cal[STRATA[0]]}


def run(width, bank, window, source, batch=BATCH, pair_chunk=PAIR_CHUNK, chunk=CHUNK, proxy_pairs=PROXY_PAIRS):
    """Rows per (statistic, channel, target_case, declared_rho, sign) and one timing row for one source and bank."""
    clock = {'generation_seconds': 0., 'scan_seconds': 0., 'trajectories': 0}

    def timed(key, fn, *args):
        tic = time.perf_counter()
        out = fn(*args)
        clock[key] += time.perf_counter() - tic
        return out

    def generate(fn, *args):
        return timed('generation_seconds', fn, *args)

    fit = generate(draw, source, 'FIT', 0, FIT, width)
    geom, pairs, cases = geometry(fit), make_bank(bank, width, source), targets(width, source, proxy_pairs)
    norm = {s: (v.mean(0), v.std(0)) for s, v in pair_stats(coords(fit, geom), pairs).items()}

    def stack(role, count, offset=0):
        return np.stack([generate(draw, source, role, offset + r, T, width) for r in range(count)])

    def scan(x):
        clock['trajectories'] += len(x)
        return timed('scan_seconds', daily_channels, x, geom, pairs, norm, window, batch, pair_chunk, chunk)

    norm_daily = scan(stack('NORM', NORM))
    scales = {s: tuple(np.median(v) for v in maxima(norm_daily[s]).values()) for s in STATS}
    null = {r: {STRATA[0]: scan(stack(r, n)), STRATA[1]: scan(generate(nuisance, stack(r, n, n), geom))}
            for r, n in (('CAL', CAL), ('HOLD', HOLD))}
    peaks = {r: {s: {st: maxima(null[r][st][s], scales[s]) for st in STRATA} for s in STATS} for r in null}
    cut = {s: calibrate(peaks['CAL'][s]) for s in STATS}
    base, rows, residual, bank_set = stack('ALT', ALT), [], residual_pairs(width), set(pairs)
    for (case, (support, conditioned, proxy)), declared, sign in itertools.product(cases.items(), RHOS, SIGNS):
        rho_k = equal_information_rho(sign * declared, len(support))
        kl = -.5 * np.linalg.slogdet(gaussian_target(width, support, rho_k))[1]
        alt = generate(inject, base, source, geom, support, rho_k)
        daily = scan(alt)
        corr = np.corrcoef(coords(alt[:, MONITOR:], geom).reshape(-1, width), rowvar=False)
        realised = ';'.join(f'{corr[a, b]:.3f}' for a, b in support)
        for s, c in itertools.product(STATS, CHANNELS):
            hit = maxima(daily[s], scales[s])[c] > cut[s][c]
            rows.append({
                'source': source, 'width': width, 'bank': bank, 'bank_pairs': len(pairs),
                'residual_pairs': len(residual), 'coverage_fraction': len(bank_set) / len(residual),
                'target_in_bank_fraction': float(np.mean([p in bank_set for p in support])),
                'own_channel_axis': 'PC1', 'pc1_involved': False, 'scan_window': window, 'statistic': s,
                'channel': c, 'target_case': case, 'conditioned': conditioned,
                'perturbed_pairs': ';'.join(f'PC{a + 1}_PC{b + 1}' for a, b in support),
                'perturbed_pair_count': len(support), 'declared_rho': declared, 'sign': sign,
                'calibration': CALIBRATION, 'cutoff': cut[s][c],
                'clean_risk': float(np.mean(peaks['HOLD'][s]['CLEAN'][c] > cut[s][c])),
                'scale_nuisance_risk': float(np.mean(peaks['HOLD'][s]['SCALE_NUISANCE'][c] > cut[s][c])),
                'recall': float(np.mean(hit)), 'realised_correlation': realised, 'information_proxy': proxy,
                'pairs_in_proxy': len(support), 'rho_k': rho_k, 'gaussian_target_kl': float(kl)})
    frame, per_trajectory = pd.DataFrame(rows), 1e3 * clock['scan_seconds'] / max(clock['trajectories'], 1)
    frame.insert(frame.columns.get_loc('realised_correlation') + 1, 'runtime_scan_ms_per_trajectory', per_trajectory)
    if frame.duplicated(['source', 'bank', 'statistic', 'channel', 'target_case', 'declared_rho', 'sign']).any():
        raise RuntimeError('a (bank, channel, case, rho, sign) row was written twice')
    timing = pd.DataFrame([{
        'source': source, 'width': width, 'bank': bank, 'bank_pairs': len(pairs), 'scan_window': window,
        'batch': batch, 'pair_chunk': pair_chunk, 'chunk': chunk, 'trajectories_scanned': clock['trajectories'],
        'generation_seconds': clock['generation_seconds'], 'scan_seconds': clock['scan_seconds'],
        'scan_ms_per_trajectory': per_trajectory}])
    return frame, timing


def main(argv=None):
    """Parse the CLI and write the result CSV and its timing CSV with save_fair_csv."""
    parser = argparse.ArgumentParser(description='C10c support-blind pair-bank scan (reduced pilot).')
    parser.add_argument('--width', type=int, default=20)
    parser.add_argument('--bank', choices=('C8', 'FIT4', 'ALL'), default='ALL')
    parser.add_argument('--window', type=int, default=WINDOW)
    parser.add_argument('--path', choices=tuple(SOURCES), default='gaussian')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--batch', type=int, default=BATCH)
    parser.add_argument('--pair-chunk', type=int, default=PAIR_CHUNK)
    parser.add_argument('--chunk', type=int, default=CHUNK)
    parser.add_argument('--proxy-pairs', type=int, default=PROXY_PAIRS)
    args = parser.parse_args(argv)
    if not (2 <= args.window <= MONITOR + 1 and args.width >= 5):
        parser.error('need --width >= 5 and --window in [2, 127] so every monitored day has a full window')
    if min(args.batch, args.pair_chunk, args.chunk, args.proxy_pairs) < 1:
        parser.error('--batch, --pair-chunk, --chunk and --proxy-pairs must be positive')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame, timing = run(args.width, args.bank, args.window, SOURCES[args.path], args.batch, args.pair_chunk,
                        args.chunk, args.proxy_pairs)
    save_fair_csv(frame, args.output)
    save_fair_csv(timing, args.output.with_name(args.output.stem + '_timing.csv'))


if __name__ == '__main__':
    main()

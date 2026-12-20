"""C8: a blind FIT eigenvector pair bank for weak shape (pairwise correlation) drift.

The bank is predetermined from FIT geometry alone. PC1 stays out of the bank as its own channel and the
residual eigenvectors are cut, in eigen order, into fixed disjoint adjacent pairs (PC2, PC3), (PC4, PC5),
... up to the last complete pair. The bank never reads CAL, HOLD or the injected alternative. Each pair
carries a sign-product and an angular-product channel, each normalized by its own FIT-sample mean and
variance. The bank statistic is the daily maximum over the bank's channel scans; one rank boundary is set
on the per-draw maximum of that statistic over separate CAL draws, clean and under the registered
axis-scale nuisance, and never per pair or per alternative.

Limitation: linear correlation identifiability is not claimed on general non-elliptical laws. A bank built
from a Gaussian (second-moment) FIT basis is support blind with respect to the alternative, not law blind.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, pca_scores
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.robust_finance import HORIZON, _outcomes, _summarize
from experiments.task_robust_bank_maxima import FIT_ROWS
from experiments.task_robust_covariance_bank import (
    WEAK_NAMESPACE, WEAK_RHO, angular_cross_product, tail_axis_break, weak_correlation_target,
)
from jepadrift.pipelines import save_fair_csv


ALPHA, CAL, HOLD, NORM, ALT = .05, 400, 600, 128, 128
STRONG_RHO, NUISANCE_MULTIPLIER, CHUNK = .60, 4., 64
SIGN_BANK, ANGULAR_BANK = 'SIGN_BANK', 'ANGULAR_BANK'
SIGN_SINGLE, ANGULAR_SINGLE = 'SIGN_SINGLE_PAIR', 'ANGULAR_SINGLE_PAIR'
ARMS = (SIGN_BANK, ANGULAR_BANK, SIGN_SINGLE, ANGULAR_SINGLE)
BANK_ARMS = (SIGN_BANK, ANGULAR_BANK)
CHANNEL = {SIGN_BANK: 'SIGN', SIGN_SINGLE: 'SIGN', ANGULAR_BANK: 'ANGULAR', ANGULAR_SINGLE: 'ANGULAR'}
SPARSE, DIFFUSE = 'SPARSE_UNKNOWN_PAIR', 'DIFFUSE_CORRELATION'
STRATA = ('CLEAN', 'SCALE_NUISANCE')


def pair_bank(width):
    """Fixed disjoint adjacent eigen-order pairs (1, 2), (3, 4), ... after PC1; the FIT width is all it reads."""
    if isinstance(width, (bool, np.bool_)) or int(width) != width or width < 3:
        raise ValueError('the pair bank needs an integer FIT width of at least three')
    return tuple((a, a + 1) for a in range(1, int(width) - 1, 2))


def pair_name(pair):
    """Stable one-based name computed from the eigenvector indices only."""
    return f'PC{pair[0] + 1}_PC{pair[1] + 1}'


def sparse_pair(pairs):
    """The predetermined sparse target: the middle bank pair, never the first (diagnostic) pair."""
    if len(pairs) < 2:
        raise ValueError('a sparse non-diagnostic target needs at least two bank pairs')
    return pairs[len(pairs) // 2]


def _checked_pairs(pairs, width):
    axes = [axis for pair in pairs for axis in pair]
    if not axes or len(set(axes)) != len(axes) or min(axes) < 1 or max(axes) >= width:
        raise ValueError('pairs must be disjoint residual eigen axes inside the FIT width')
    return np.array([a for a, _ in pairs]), np.array([b for _, b in pairs])


def pair_streams(paths, basis, variance, pairs):
    """Sign and angular products (..., pairs) of the FIT-standardized two-axis projections."""
    first, second = _checked_pairs(pairs, len(variance))
    x = np.asarray(paths, dtype=float)
    z = np.stack(((x @ basis[:, first]) / np.sqrt(variance[first]),
                  (x @ basis[:, second]) / np.sqrt(variance[second])), axis=-1)
    return np.sign(z[..., 0]) * np.sign(z[..., 1]), angular_cross_product(z)


def declared_mixing(paths, basis, variance, pairs, rho):
    """Apply the declared weak_correlation_target mixing to each listed pair's second axis from onset.

    Pairs are disjoint orthogonal FIT axes, so the updates commute. This is a declared transform on
    FIT-standardized coordinates, not a realized correlation.
    """
    _checked_pairs(pairs, len(variance))
    changed = np.array(paths, dtype=float)
    for a, b in pairs:
        changed = weak_correlation_target(changed, basis[:, [a, b]], variance[[a, b]], rho)
    return changed


def scale_nuisance(paths, basis, pairs):
    """Registered axis-scale nuisance: double every bank pair's second FIT axis from the first changed day."""
    changed = np.array(paths, dtype=float)
    for _, b in pairs:
        changed = tail_axis_break(changed, basis[:, b])
    return changed


def bank_statistic(per_pair):
    """Daily maximum over a bank's channel scans: (pairs, draws, days) -> (draws, days)."""
    return np.asarray(per_pair, dtype=float).max(axis=0)


def joint_boundary(statistic, alpha=ALPHA):
    """One rank boundary over each draw's maximum of the bank statistic on supported days."""
    values = np.asarray(statistic, dtype=float)
    if values.ndim != 2 or values.shape[1] <= CONTEXT:
        raise ValueError('the bank statistic must be (draws, days) with supported days after CONTEXT')
    return rank_boundary(values[:, CONTEXT:].max(axis=1), alpha)


def bank_scorer(centered_fit, basis, variance, pairs):
    """Map FIT-centred paths to the four arms; channel moments come from the FIT sample only."""
    moments = {name: (values.mean(axis=0), values.var(axis=0)) for name, values in
               zip(('SIGN', 'ANGULAR'), pair_streams(centered_fit, basis, variance, pairs), strict=True)}
    if any(not np.isfinite(var).all() or not (var > 0).all() for _, var in moments.values()):
        raise ValueError('every FIT channel needs a positive finite FIT variance')

    def scans(values, mean, var):
        return np.stack([pca_scores((values[..., j] - mean[j])[..., None], np.eye(1), var[j:j + 1],
                                    arms=('FULL',))['FULL'] for j in range(values.shape[-1])])

    def score(paths):
        paths = np.asarray(paths, dtype=float)
        if paths.ndim != 3 or paths.shape[1:] != (LENGTH, len(variance)):
            raise ValueError('paths must be FIT-centred (draws, LENGTH, width)')
        out = {arm: [] for arm in ARMS}
        for start in range(0, len(paths), CHUNK):
            streams = pair_streams(paths[start:start + CHUNK], basis, variance, pairs)
            per_pair = {name: scans(values, *moments[name])
                        for name, values in zip(('SIGN', 'ANGULAR'), streams, strict=True)}
            for arm in ARMS:
                channels = per_pair[CHANNEL[arm]]
                out[arm].append(bank_statistic(channels if arm in BANK_ARMS else channels[:1]))
        levels = {arm: np.concatenate(chunks) for arm, chunks in out.items()}
        for values in levels.values():
            values[:, :CONTEXT] = -np.inf
        return levels

    return score


def fit_scales(width):
    """Declared distinct FIT axis scales spanning the historical .012 to .003 range."""
    return .012 * np.geomspace(1., .25, width)


def student_fit(width, df, rows=FIT_ROWS, *, namespace=WEAK_NAMESPACE):
    """Public unit-covariance multivariate Student-t FIT with declared scales under a seeded rotation."""
    if not df > 2:
        raise ValueError('the Student-t FIT needs df > 2 for a finite unit covariance')
    rng = np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=(len(SOURCES), width)))
    rotation = np.linalg.qr(rng.standard_normal((width, width)))[0]
    mixing = np.sqrt(rng.chisquare(df, size=(rows, 1)) / (df - 2))
    return (rng.standard_normal((rows, width)) / mixing * fit_scales(width)) @ rotation.T


def run(output, *, width=50, df=3., namespace=WEAK_NAMESPACE):
    """Calibrate the joint pair-bank maximum once per arm and score sparse and diffuse declared pair mixing."""
    fit = student_fit(width, df, namespace=namespace)
    center, basis, variance = fit_geometry(fit)
    pairs = pair_bank(len(variance))
    families = {SPARSE: (sparse_pair(pairs),), DIFFUSE: pairs}
    score = bank_scorer(fit - center, basis, variance, pairs)

    def nuisance(paths):
        return scale_nuisance(paths, basis, pairs)

    declared = dict(namespace=namespace, nuisance_namespace=namespace + 1, width=width,
                    fit_law=f'UNIT_COVARIANCE_STUDENT_T{df:g}', fit_rows=FIT_ROWS, onset=ONSET,
                    own_channel_axis='PC1', bank_pairs=len(pairs), bank_first=pair_name(pairs[0]),
                    bank_last=pair_name(pairs[-1]), unpaired_axes=len(variance) - 1 - 2 * len(pairs),
                    diagnostic_pair=pair_name(pairs[0]), normalization='FIT_SAMPLE_MEAN_VARIANCE',
                    nuisance='AXIS_SCALE_EVERY_PAIR_SECOND_AXIS', nuisance_variance_multiplier=NUISANCE_MULTIPLIER,
                    transform='SQRT(1-RHO^2)*B+RHO*A_FIT_STANDARDIZED', alpha=ALPHA, cal_per_stratum=CAL,
                    hold_per_stratum=HOLD, alt_bases=ALT, norm_paths_unused=NORM, horizon_days=HORIZON,
                    monitored_days=LENGTH - CONTEXT)
    rows = []
    for source in SOURCES:
        draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
        nuisance_draw = portable_draw(source, fit - center, basis, variance, namespace=namespace + 1)
        cal = dict(zip(STRATA, (score(draw('CAL', CAL)), score(nuisance(nuisance_draw('CAL', CAL))))))
        hold = dict(zip(STRATA, (score(draw('HOLD', HOLD)), score(nuisance(nuisance_draw('HOLD', HOLD))))))
        base = draw('ALT', ALT)
        alternatives = {(family, rho): score(declared_mixing(base, basis, variance, targets, rho))
                        for family, targets in families.items() for rho in (WEAK_RHO, STRONG_RHO)}
        for arm in ARMS:
            clean, size = joint_boundary(cal['CLEAN'][arm])
            composite = max(clean, joint_boundary(cal['SCALE_NUISANCE'][arm])[0])
            for mode, cutoff in (('CLEAN_CAL', clean), ('COMPOSITE_CAL', composite)):
                risk = {stratum: float((values[arm].max(axis=1) > cutoff).mean()) for stratum, values in hold.items()}
                for (family, rho), values in alternatives.items():
                    event = _outcomes(values[arm], cutoff, 1)
                    targets = families[family]
                    rows.append(dict(source=source, **declared, arm=arm,
                                     scored_pairs=len(pairs) if arm in BANK_ARMS else 1, case=family,
                                     declared_rho=rho, strength='WEAK' if rho == WEAK_RHO else 'STRONG_CONTROL',
                                     perturbed_pairs=';'.join(map(pair_name, targets)),
                                     perturbed_pair_count=len(targets), calibration=mode, cutoff=cutoff,
                                     rank_size_bound=size, clean_risk=risk['CLEAN'],
                                     scale_nuisance_risk=risk['SCALE_NUISANCE'], **_summarize(event, True)))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output / f'c8_pair_bank_w{width}_t{df:g}.csv')


def main(argv=None):
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--width', type=int, default=50, help='FIT width; the sparse arm needs at least five')
    parser.add_argument('--df', type=float, default=3., help='Student-t FIT degrees of freedom, above two')
    args = parser.parse_args(argv)
    run(args.output, width=args.width, df=args.df)


if __name__ == '__main__':
    main()

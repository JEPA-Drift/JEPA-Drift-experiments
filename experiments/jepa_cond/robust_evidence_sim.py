"""Matched factor and accumulator comparisons on fresh role-isolated simulations."""
import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as continuous
from . import night_run as night
from .audit_metrics import paired_contrast, rank_boundary
from .next_l3_nuisance import CLEAN, NUISANCES, ROTATE, nuisance
from .night_info import train_frame
from .night_source import NightSource, signed_alternatives
from .robust_evidence import (ACCUMULATORS, CUSUM, FACTORS, FIXED, MIX, PROJECTIONS, RANK_STAKE, SIGN, SIGN_STAKE,
                              SOFT, SOFT_SLOPE, STUDENT, STUDENT_DELTA, STUDENT_NU, family_log_factors, projections,
                              student_shift_log_factors, unit_weights)
from .robust_location import _events, _summarize
from .temporal import CONTEXT


NAMESPACE, PANEL, BATCH = 2026122051, 16, 64
LAWS = {'f4t7': 'F4_ELLIPTICAL_T7', 'f3': night.F3, 'f4t3': 'F4_ELLIPTICAL_T3'}
ALPHAS = (.01, .05, .10)
CLEAN_CAL, COMPOSITE_CAL, VILLE = 'CLEAN_CAL', 'COMPOSITE_CAL', 'VILLE_CCS'
STRATA = (CLEAN, *NUISANCES)
SCENARIOS = (('TAIL', .05, CLEAN), ('TAIL', .05, ROTATE), ('RANDOM', .125, CLEAN))
ARMS = tuple((projection, accumulator, factor) for projection in PROJECTIONS for factor in FACTORS
             for accumulator in ACCUMULATORS)
STUDENT_T3 = 'STUDENT_KNOWN_T3'


def _setup(law):
    """Return FIT-only maps (FIT is the TRAIN role) and fresh role-isolated CAL/HOLD/ALT draws."""
    if law in ('f4t7', 'f4t3'):
        heavy = law == 'f4t3'

        def innovations(role, n, days, cell):
            namespace = continuous.NAMESPACE if role == 'TRAIN' else NAMESPACE * 100 + 100 * heavy + cell
            values = continuous.draw(role, n, days, 'gaussian' if heavy else 't7', namespace)
            if heavy:
                rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, 3, continuous.ROLES.index(role), cell]))
                values *= np.sqrt(1. / rng.chisquare(3, size=(n, days, 1)))
            return values

        train = innovations('TRAIN', 64, 512, 0)
        static = np.cov(train.reshape(-1, continuous.P), rowvar=False)
        axes = train_frame(static)

        def draw(role, n, cell):
            return innovations(role, n, night.T, cell)

        def shift(support, strength, direction):
            vector = axes[:, -1] if support == 'TAIL' else direction
            return math.sqrt(2 * strength) * vector / math.sqrt(vector @ np.linalg.solve(static, vector))

        return dict(fit=train, residual=lambda paths: paths, static=static, axes=axes, draw=draw, shift=shift,
                    basis=axes[:, np.linspace(0, continuous.P - 1, continuous.RANK, dtype=int)])
    night._configure('cpu')
    source = NightSource(night.F3, PANEL, NAMESPACE)
    train = source.draw('TRAIN', 64, 512)
    panel = night.Panel(source, train, source.draw('VALID', 32, 512), 'cpu', historical=False)

    def draw(role, n, cell):
        return source.draw(role, n, night.T, cell=cell)

    def shift(support, strength, direction):
        return source.delta(strength, support) if support == 'TAIL' else source.scale_direction(direction, strength)

    return dict(fit=train, residual=panel.data.common.residual, static=panel.data.common.covariance,
                axes=train_frame(np.cov(train.reshape(-1, train.shape[-1]), rowvar=False)), draw=draw,
                shift=shift, basis=panel.bases[night.SPREAD8])


def _name(arm):
    return '_'.join(arm)


def _label(arm):
    projection, accumulator, factor = arm
    return dict(arm=_name(arm), projection=projection, accumulator=accumulator, factor=factor)


def _references(arm):
    """FACTOR contrasts fix projection and accumulator; ACCUMULATOR contrasts fix projection and factor."""
    projection, accumulator, factor = arm
    if factor != SIGN:
        yield 'FACTOR', (projection, accumulator, SIGN)
    if accumulator == CUSUM:
        yield 'ACCUMULATOR', (projection, MIX, factor)


def run(output, law='f4t7', null_paths=256, alt_bases=64):
    """Compare fixed factor families under mixture and CUSUM accumulation on fresh paired draws."""
    if law not in LAWS or null_paths < 99 or alt_bases < 2:
        raise ValueError('need a registered law, at least 99 CAL/HOLD paths per stratum and two ALT bases')
    setup = _setup(law)
    heavy = law == 'f4t3'
    active_projections = (FIXED,) if heavy else PROJECTIONS
    active_factors = (SIGN, SOFT, STUDENT, STUDENT_T3) if heavy else FACTORS
    active_accumulators = {MIX: ACCUMULATORS[MIX]} if heavy else ACCUMULATORS
    arms = tuple((projection, accumulator, factor) for projection in active_projections
                 for factor in active_factors for accumulator in active_accumulators) if heavy else ARMS
    residual, axes = setup['residual'], setup['axes']
    weights = unit_weights(setup['static'], setup['basis'])
    fit = {name: values[:, CONTEXT:] for name, values in projections(residual(setup['fit']), weights).items()}

    def score(paths):
        parts = []
        for offset in range(0, len(paths), BATCH):
            chunk = {}
            views = projections(residual(paths[offset:offset + BATCH]), weights)
            for projection in active_projections:
                values = views[projection][:, CONTEXT:]
                for factor in active_factors:
                    b = (student_shift_log_factors(values, nu=3.) if factor == STUDENT_T3
                         else family_log_factors(factor, values, fit[projection]))
                    chunk.update({(projection, name, factor): fun(b) for name, fun in active_accumulators.items()})
            parts.append(chunk)
        return {arm: np.concatenate([part[arm] for part in parts]) for arm in arms}

    def strata(role):
        return {case: score(nuisance(setup['draw'](role, null_paths, cell), case, axes))
                for cell, case in enumerate(STRATA)}

    identity = dict(law=LAWS[law], namespace=NAMESPACE, panel=PANEL if law == 'f3' else None, epoch=night.T,
                    burn=CONTEXT, onset=night.ONSET, horizon=night.H, cal_paths=null_paths, hold_paths=null_paths,
                    alt_bases=alt_bases, fit_paths=len(setup['fit']), sign_stake=SIGN_STAKE, soft_slope=SOFT_SLOPE,
                    student_nu=STUDENT_NU, student_delta=STUDENT_DELTA, rank_stake=RANK_STAKE)
    if heavy:
        identity.update(law_degrees_of_freedom=3, matched_student_degrees_of_freedom=3)
    cal, hold = strata('CAL'), strata('HOLD')
    thresholds, boundaries = {}, []
    for arm in arms:
        for alpha in ALPHAS:
            bounds = {case: rank_boundary(cal[case][arm].max(axis=1), alpha) for case in STRATA}
            boundaries.extend(dict(identity, **_label(arm), alpha=alpha, stratum=case, boundary=cut, rank_size=size)
                              for case, (cut, size) in bounds.items())
            limiting = max(STRATA, key=lambda case: bounds[case][0])
            thresholds[arm, CLEAN_CAL, alpha] = bounds[CLEAN][0], CLEAN
            thresholds[arm, COMPOSITE_CAL, alpha] = bounds[limiting][0], limiting
            if arm[1] == MIX:
                thresholds[arm, VILLE, alpha] = -math.log(alpha), 'FIXED_EPOCH_CCS'

    base = setup['draw']('ALT', alt_bases, len(STRATA))
    rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, 4, tuple(LAWS).index(law)]))
    direction = rng.standard_normal(base.shape[-1])
    alt = {}
    for support, strength, condition in (SCENARIOS[:2] if heavy else SCENARIOS):
        shift = setup['shift'](support, strength, direction)
        shifted = signed_alternatives(nuisance(base, condition, axes), night.ONSET, shift)
        alt[support, strength, condition] = score(shifted.reshape(-1, *base.shape[1:]))

    hold_events = {key: {case: _events(values[key[0]], cut, 1) for case, values in hold.items()}
                   for key, (cut, _) in thresholds.items()}
    alt_events = {key: {scenario: _events(values[key[0]], cut, 2) for scenario, values in alt.items()}
                  for key, (cut, _) in thresholds.items()}
    metrics, pairs = [], []
    for key, (cutoff, limiting) in thresholds.items():
        arm, mode, alpha = key
        risks = {case: event['alarm'].mean() for case, event in hold_events[key].items()}
        row = dict(identity, **_label(arm), calibration=mode, alpha=alpha, cutoff=cutoff, limiting=limiting,
                   clean_risk=risks[CLEAN], worst_nuisance_risk=max(risks[case] for case in NUISANCES))
        for case, event in hold_events[key].items():
            metrics.append(dict(row, role='HOLD', case=case, signs=1, paths=null_paths,
                                **_summarize(event, delay=False)))
        for (support, strength, condition), event in alt_events[key].items():
            metrics.append(dict(row, role='ALT', case=condition, support=support, gaussian_j_proxy=strength,
                                signs=2, paths=alt_bases, **_summarize(event, delay=True)))
        for effect, reference in _references(arm):
            peer_key = reference, mode, alpha
            contrast = dict(row, effect=effect, reference_arm=_name(reference),
                            reference_cutoff=thresholds[peer_key][0])
            for case, event in hold_events[key].items():
                peer = hold_events[peer_key][case]
                pairs.append(dict(contrast, metric='HOLD_RISK', role='HOLD', case=case, value=risks[case],
                                  reference_value=peer['alarm'].mean(),
                                  **paired_contrast(event['alarm'][:, 0], peer['alarm'][:, 0], binary=True)))
            for scenario, event in alt_events[key].items():
                loss = event['loss'].mean(axis=1)
                peer_loss = alt_events[peer_key][scenario]['loss'].mean(axis=1)
                pairs.append(dict(contrast, metric='CAPPED_LOSS', role='ALT', case=scenario[2], support=scenario[0],
                                  gaussian_j_proxy=scenario[1], value=loss.mean(), reference_value=peer_loss.mean(),
                                  **paired_contrast(loss, peer_loss)))

    output.mkdir(parents=True, exist_ok=True)
    for table, records in (('metrics', metrics), ('pairs', pairs), ('boundaries', boundaries)):
        save_fair_csv(pd.DataFrame(records), output / f'c1_{law}_{table}.csv')


def main(argv=None):
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--law', choices=tuple(LAWS), default='f4t7')
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    args = parser.parse_args(argv)
    run(args.output, args.law, args.null_paths, args.alt_bases)


if __name__ == '__main__':
    main()

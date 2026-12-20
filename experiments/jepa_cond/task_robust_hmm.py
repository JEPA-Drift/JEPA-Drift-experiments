import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import rank_boundary
from .next_emissions import full_emission_covariances, full_emission_filter, full_emission_log_density
from .next_hmm import _forward, fit_hmm
from .next_l3_nuisance import CLEAN, ROTATE, nuisance
from .night_forecasts import valid_qml
from .night_geometry import basis_scores
from .night_source import signed_alternatives
from .robust_tails import outcomes


NAMESPACE, N_NULL, N_ALT = 2026122053, 256, 96
CASES, ALPHAS = (CLEAN, ROTATE), (.01, .05, .10)


def run(output):
    """Compare only the HMM filtering likelihood with fixed Gaussian-fitted states and transitions."""
    law._configure('cpu')
    train = law.draw('TRAIN', 64, 512, 't7')
    static = np.cov(train.reshape(-1, law.P), rowvar=False)
    fitted = fit_hmm(train, static)
    states = full_emission_covariances(train, fitted)
    filters = {name: full_emission_filter(fitted, states, nu=nu)
               for name, nu in (('GAUSSIAN', None), ('STUDENT_T7', 7.))}
    eigenvalues, vectors = np.linalg.eigh(static)
    axes = vectors[:, ::-1].copy()
    basis = axes[:, np.linspace(0, law.P - 1, law.RANK, dtype=int)]
    tail = axes[:, -1]

    def draw(role, n, offset=0):
        return law.draw(role, n, law.T, 't7', NAMESPACE + offset)

    def evaluate(paths):
        scores, quality, realized = defaultdict(list), defaultdict(list), defaultdict(list)
        for offset in range(0, len(paths), law.BATCH):
            x = paths[offset:offset + law.BATCH]
            tail_observed = np.square(x[:, law.CONTEXT:] @ tail)
            for name, predictive in filters.items():
                cov = np.einsum('ntk,kij->ntij', predictive(x), states)
                scored = basis_scores(x[:, law.CONTEXT:], cov[:, law.CONTEXT:], {'location': basis}, device='cpu')
                scores[name].append(np.pad(scored['location'], ((0, 0), (law.CONTEXT, 0)), constant_values=-np.inf))
                quality[name].append(valid_qml(x, cov))
                predicted_variance = np.einsum('i,ntij,j->nt', tail, cov[:, law.CONTEXT:], tail)
                realized[name].append(float((tail_observed / predicted_variance).mean()))
        return {name: (np.concatenate(scores[name]), np.mean(quality[name]), np.mean(realized[name])) for name in filters}

    cal = {case: evaluate(nuisance(draw('CAL', N_NULL, j), case, axes)) for j, case in enumerate(CASES)}
    hold = {case: evaluate(nuisance(draw('HOLD', N_NULL, j), case, axes)) for j, case in enumerate(CASES)}
    base = draw('ALT', N_ALT)
    shift = np.sqrt(.25 * eigenvalues[0]) * tail
    alternative = {case: evaluate(signed_alternatives(nuisance(base, case, axes), law.ONSET, shift)
                                  .reshape(-1, law.T, law.P)) for case in CASES}
    reference = draw('HOLD', 32, 2)
    shocked = reference.copy()
    day = law.ONSET - 1
    shocked[:, day] *= 12.
    posterior = []
    for name, predictive in filters.items():
        ordinary, perturbed = predictive(reference), predictive(shocked)
        if not np.array_equal(ordinary[:, :day + 1], perturbed[:, :day + 1]):
            raise RuntimeError(f'{name} forecast changed before the shock was observed')
        posterior.append(dict(filter=name, shock_day=day + 1, paths=len(reference), multiplier=12,
                              mean_next_high_state_change=np.abs(perturbed[:, day + 1, 1]
                                                                  - ordinary[:, day + 1, 1]).mean()))

    rows = []
    for name in filters:
        for alpha in ALPHAS:
            threshold = max(rank_boundary(cal[case][name][0].max(axis=1), alpha)[0] for case in CASES)
            risks = {case: outcomes(hold[case][name][0], threshold, N_NULL, 1)['alarm'].mean() for case in CASES}
            for case in CASES:
                _, qml, variance = hold[case][name]
                event = outcomes(alternative[case][name][0], threshold, N_ALT, 2)
                rows.append(dict(filter=name, nuisance=case, alpha=alpha, cutoff=threshold, cal_per_case=N_NULL,
                                 hold_per_case=N_NULL, alt_bases=N_ALT, horizon_days=law.H, gaussian_j_proxy=.125,
                                 quiet_horizon_risk=risks[CLEAN], rotation_horizon_risk=risks[ROTATE],
                                 recall=event['hit'].mean(), capped_days=event['loss'].mean(),
                                 hold_gaussian_qml=qml, hold_tail_realized_over_predicted_variance=variance))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output / 'hmm_emission_detection.csv')
    save_fair_csv(pd.DataFrame(posterior), output / 'hmm_emission_prior_response.csv')


def run_density(output):
    """Compare predictive log scores with inference and scoring emissions crossed."""
    train = law.draw('TRAIN', 64, 512, 't7')
    static = np.cov(train.reshape(-1, law.P), rowvar=False)
    fitted = fit_hmm(train, static)
    states = full_emission_covariances(train, fitted)
    density = {name: full_emission_log_density(states, nu=nu)
               for name, nu in (('GAUSSIAN', None), ('STUDENT_T7', 7.))}
    _, axes = np.linalg.eigh(static)
    namespace, paths_per_case = 2026122068, 128
    gaussian = law.draw('HOLD', paths_per_case, law.T, 'gaussian', namespace)
    student = law.draw('HOLD', paths_per_case, law.T, 't7', namespace + 1)
    cases = {'GAUSSIAN': gaussian, 'STUDENT_T7': student,
             'STUDENT_T7_ROTATION': nuisance(student, ROTATE, axes[:, ::-1])}
    rows = []
    days = slice(law.ONSET - 1, law.ONSET - 1 + law.H)
    for case, values in cases.items():
        log_emissions = {name: evaluate(values) for name, evaluate in density.items()}
        for filter_name, emissions in log_emissions.items():
            prior = _forward(emissions, fitted.initial, fitted.transition)[0][:, days]
            with np.errstate(divide='ignore'):
                log_prior = np.log(prior)
            for scoring_name, log_density in log_emissions.items():
                nll = -np.logaddexp.reduce(log_prior + log_density[:, days], axis=-1)
                rows.append(dict(case=case, filter=filter_name, scoring_density=scoring_name, paths=paths_per_case,
                                 horizon_days=law.H, first_scored_day=law.ONSET, dimension=law.P,
                                 predictive_nll_nats_per_axis=nll.mean() / law.P))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output / 'hmm_predictive_density.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--predictive-density', action='store_true')
    args = parser.parse_args()
    (run_density if args.predictive_density else run)(args.output)

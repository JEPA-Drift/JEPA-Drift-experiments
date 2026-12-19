from dataclasses import dataclass

import numpy as np

from .night_forecasts import GROUPED, SCALE_FLOOR, _cholesky, _groups, _inputs


PSEUDOCOUNT, MAX_ITER, TOL = .5, 200, 1e-9
INITS = ('TOTAL_MEDIAN', 'TOTAL_Q80', 'CONTRAST_MEDIAN')


def _features(innovation, static):
    e, c, chol = _inputs(innovation, static)
    energy, sizes, loadings = _groups(e, c, chol, GROUPED)
    return energy, sizes, loadings, 2 * np.log(np.diag(chol)).sum()


def _log_emission(energy, sizes, scales, logdet):
    with np.errstate(over='raise', invalid='raise', divide='raise'):
        terms = sizes * (np.log(2 * np.pi * scales) + energy[..., None, :] / scales)
        return -.5 * (terms.sum(axis=-1) + logdet)


def _forward(log_b, initial, transition):
    peak = log_b.max(axis=-1, keepdims=True)
    emissions = np.exp(log_b - peak)
    predicted, filtered = np.empty_like(emissions), np.empty_like(emissions)
    norm = np.empty(emissions.shape[:2])
    prior = np.broadcast_to(initial, (len(emissions), 2))
    for day in range(emissions.shape[1]):
        predicted[:, day] = prior
        joint = prior * emissions[:, day]
        norm[:, day] = joint.sum(axis=-1)
        filtered[:, day] = joint / norm[:, day, None]
        prior = filtered[:, day] @ transition
    return predicted, filtered, emissions, norm, float((np.log(norm) + peak[..., 0]).sum())


def _posterior(emissions, filtered, norm, transition):
    beta = np.ones_like(emissions)
    for day in range(emissions.shape[1] - 2, -1, -1):
        nxt = emissions[:, day + 1] * beta[:, day + 1]
        beta[:, day] = nxt @ transition.T / norm[:, day + 1, None]
    smoothed = filtered * beta
    smoothed /= smoothed.sum(axis=-1, keepdims=True)
    ahead = emissions[:, 1:] * beta[:, 1:] / norm[:, 1:, None]
    pairs = (filtered[:, :-1, :, None] * transition * ahead[..., None, :]).sum(axis=(0, 1))
    return smoothed, pairs


def _m_step(smoothed, pairs, energy):
    k = PSEUDOCOUNT
    initial = (smoothed[:, 0].sum(axis=0) + k) / (len(smoothed) + 2 * k)
    transition = (pairs + k) / (pairs.sum(axis=1, keepdims=True) + 2 * k)
    scales = (np.einsum('ntk,ntg->kg', smoothed, energy) + k) / (smoothed.sum(axis=(0, 1))[:, None] + k)
    return initial, transition, np.maximum(scales, SCALE_FLOOR)


def _start(energy, sizes, name):
    if name == 'CONTRAST_MEDIAN':
        logs = np.log(np.maximum(energy, SCALE_FLOOR))
        score = logs[..., 0] - logs[..., 1]
    else:
        score = energy @ sizes / sizes.sum()
    high = score > np.quantile(score, .8 if name == 'TOTAL_Q80' else .5)
    proxy = np.eye(2)[high.astype(int)]
    return _m_step(proxy, np.einsum('nti,ntj->ij', proxy[:, :-1], proxy[:, 1:]), energy)


def _em(energy, sizes, logdet, parameters):
    best_nll, previous = np.inf, np.inf
    for iteration in range(1, MAX_ITER + 1):
        initial, transition, scales = parameters
        _, filtered, emissions, norm, loglik = _forward(_log_emission(energy, sizes, scales, logdet), initial, transition)
        nll = -loglik / (energy.shape[0] * energy.shape[1])
        if not np.isfinite(nll):
            raise FloatingPointError('nonfinite TRAIN HMM likelihood')
        if nll < best_nll:
            best_nll, best_parameters = nll, parameters
        if abs(nll - previous) <= TOL * max(1., abs(nll)):
            break
        previous = nll
        parameters = _m_step(*_posterior(emissions, filtered, norm, transition), energy)
    return best_nll, best_parameters, iteration


@dataclass(frozen=True, eq=False)
class HmmBaseline:
    static: np.ndarray
    initial: np.ndarray
    transition: np.ndarray
    scales: np.ndarray
    init: str
    nll_by_init: dict
    iterations_by_init: dict

    def __post_init__(self):
        for name in ('static', 'initial', 'transition', 'scales'):
            value = np.array(getattr(self, name), dtype=np.float64)
            value.setflags(write=False)
            object.__setattr__(self, name, value)
        if ((self.initial.shape, self.transition.shape, self.scales.shape) != ((2,), (2, 2), (2, 2))
                or not all((np.isfinite(x) & (x > 0)).all() for x in (self.initial, self.transition, self.scales))
                or not np.isclose(self.initial.sum(), 1.) or not np.allclose(self.transition.sum(axis=1), 1.)):
            raise ValueError('HMM needs positive stochastic probabilities and two positive group scales per state')

    def _pass(self, innovation):
        energy, sizes, loadings, logdet = _features(innovation, self.static)
        log_emissions = _log_emission(energy, sizes, self.scales, logdet)
        return _forward(log_emissions, self.initial, self.transition)[0], loadings

    def predictive(self, innovation):
        """Return predictive state probabilities before observing each current innovation."""
        return self._pass(innovation)[0]

    def forecast(self, innovation):
        """Return the SPD mixture of learned state covariances using predictive probabilities."""
        predicted, loadings = self._pass(innovation)
        states = np.einsum('kg,gij->kij', self.scales, loadings)
        _cholesky(states)
        covariance = np.einsum('ntk,kij->ntij', predicted, states)
        if not np.isfinite(covariance).all():
            raise FloatingPointError('nonfinite HMM covariance forecast')
        return covariance


def fit_hmm(innovation_train, static_train):
    """Fit three deterministic TRAIN starts and select the best observed Gaussian likelihood."""
    energy, sizes, _, logdet = _features(innovation_train, static_train)
    if energy.shape[1] < 2:
        raise ValueError('HMM fit needs at least two TRAIN days per path')
    fits = {name: _em(energy, sizes, logdet, _start(energy, sizes, name)) for name in INITS}
    nll = {name: result[0] for name, result in fits.items()}
    winner = min(nll, key=nll.get)
    initial, transition, scales = fits[winner][1]
    order = np.argsort(scales @ sizes, kind='stable')
    return HmmBaseline(static_train, initial[order], transition[np.ix_(order, order)], scales[order], winner,
                       nll, {name: result[2] for name, result in fits.items()})

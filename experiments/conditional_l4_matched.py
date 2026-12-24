"""Model-matched TRAIN-only comparator for the C1 nonlinear law: r(c) = A*tanh(w1.c)*tanh(w2.c), |A| <= R_MAX.

The start uses the extreme eigenvectors e+ and e- of mean[p*(cc^T-I)], p = y1*y2: (e+ + e-)/sqrt(2) and
(e+ - e-)/sqrt(2). Eigenvector signs leave the product of the two projections unchanged; exchanging e+ with e-
negates it, so the eigenvector of the largest eigenvalue always comes first.
One deterministic start, no DEV, CAL, HOLD or ALT input, and no access to the generator.
"""
import math
import time

import numpy as np
from scipy.optimize import minimize

from experiments import conditional_l4_context as C

ARM = 'MATCHED_PRODUCT'
START_SLOPE, START_LIMIT, WEIGHT_LIMIT, MAX_ITERATIONS = 2., .9, 30., 500
PARAMETER_COUNT = 1 + 2 * C.WIDTH
DEFINITIONS = dict(
    forecast=f'A*tanh(w1.c)*tanh(w2.c), axes w/|w|, slopes |w|, |A| <= {C.R_MAX}, coordinates |w_j| <= {WEIGHT_LIMIT}',
    start=f'spectral axes of mean[y1*y2*(cc^T-I)] on all TRAIN rows, slope {START_SLOPE}, least-squares amplitude',
    objective=f'mean Gaussian QML of all TRAIN rows, analytic gradient, one L-BFGS-B run, {MAX_ITERATIONS} iterations',
    fallback='a finite iterate no worse than the start is kept even if unconverged; otherwise the start is used')


def correlation(theta, x):
    """Forecast r for contexts of shape (..., p) from the packed amplitude and two weight vectors."""
    return theta[0] * np.tanh(x @ theta[1:].reshape(2, C.WIDTH).T).prod(-1)


def objective(theta, x, y):
    """Mean Gaussian QML and its analytic gradient."""
    factors = np.tanh(x @ theta[1:].reshape(2, C.WIDTH).T)
    guide, p = factors.prod(-1), y.prod(-1)
    r = theta[0] * guide
    slack = 1 - r * r
    slope = (r * ((y * y).sum(-1) - slack) - p * (1 + r * r)) / (slack * slack * len(x))
    inner = theta[0] * slope[:, None] * factors[:, ::-1] * (1 - factors * factors)
    return float(C.qml(y, r).mean()), np.concatenate([[slope @ guide], (inner.T @ x).ravel()])


def spectral_start(x, y):
    """Packed start from the extreme eigenvectors of the TRAIN product moment."""
    p = y.prod(-1)
    vectors = np.linalg.eigh((x * p[:, None]).T @ x / len(x) - p.mean() * np.eye(C.WIDTH))[1]
    top, bottom = vectors[:, -1], vectors[:, 0]
    weights = START_SLOPE * np.stack([top + bottom, top - bottom]) / math.sqrt(2)
    guide = np.tanh(x @ weights.T).prod(-1)
    amplitude = np.clip(p @ guide / (guide @ guide), -START_LIMIT, START_LIMIT)
    return np.concatenate([[amplitude], weights.ravel()])


def fit_matched(x, y):
    """Fit on TRAIN rows only; returns the bounded predictor, internal weights and a coefficient-free record."""
    begin = time.perf_counter()
    if x.shape != (len(y), C.WIDTH) or y.shape != (len(x), 2) or not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError('the matched fit needs finite paired TRAIN contexts and outcomes')
    start = spectral_start(x, y)
    initial = objective(start, x, y)[0]
    if not math.isfinite(initial):
        raise ValueError('the spectral start is not finite')
    limit = np.array([C.R_MAX, *[WEIGHT_LIMIT] * (2 * C.WIDTH)])
    result = minimize(objective, start, args=(x, y), jac=True, method='L-BFGS-B', bounds=list(zip(-limit, limit)),
                      options=dict(maxiter=MAX_ITERATIONS, ftol=1e-10, gtol=1e-6))
    usable = bool(np.isfinite(result.x).all() and float(result.fun) <= initial)
    theta = np.clip(result.x, -limit, limit) if usable else start
    converged = usable and bool(result.success)
    status = 'CONVERGED' if converged else 'UNCONVERGED_FINITE_ITERATE' if usable else 'SPECTRAL_START_FALLBACK'
    record = dict(rows=len(x), objective='MEAN_TRAIN_GAUSSIAN_QML', parameter_count=PARAMETER_COUNT, status=status,
                  converged=converged, iterations=int(result.nit), evaluations=int(result.nfev),
                  at_bound=int((np.abs(theta) >= limit).sum()), start_objective=initial,
                  final_objective=float(result.fun) if usable else initial)
    weights = {name: value[1:].reshape(2, C.WIDTH) for name, value in (('start', start), ('fitted', theta))}
    record['fit_seconds'] = time.perf_counter() - begin
    return (lambda query, _=None: correlation(theta, query)), weights, record

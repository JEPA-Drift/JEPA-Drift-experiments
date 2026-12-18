from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.signal import lfilter

from experiments.jepa_fast.causal_features import DECAY, past_weights

from .sources import F1, F2, P


VAR_RIDGES = (1e-4, .01, 1.)
VAR_RADIUS = .99
VAR_NORM = 2.
GARCH_PERSISTENCE = .995


def _ridge_var(paths, ridge):
    lag = paths[:, :-1].reshape(-1, P)
    target = paths[:, 1:].reshape(-1, P)
    x_mean, y_mean = lag.mean(axis=0), target.mean(axis=0)
    x, y = lag - x_mean, target - y_mean
    coefficient = np.linalg.solve(x.T @ x / len(x) + ridge * np.eye(P), x.T @ y / len(x))
    radius = np.max(np.abs(np.linalg.eigvals(coefficient)))
    coefficient /= max(1., radius / VAR_RADIUS, np.linalg.norm(coefficient, ord=2) / VAR_NORM)
    return coefficient, y_mean - x_mean @ coefficient


@dataclass(frozen=True)
class CommonFit:
    scale: np.ndarray
    coefficient: np.ndarray
    intercept: np.ndarray
    covariance: np.ndarray
    basis: np.ndarray
    market: np.ndarray
    ridge: float | None

    @classmethod
    def fit(cls, raw, generator):
        """Fit TRAIN standardization, mean and the registered static-metric drift basis."""
        if (raw.ndim != 3 or raw.shape[-1] != P or raw.shape[0] < 4 or raw.shape[1] < 2
                or not np.isfinite(raw).all() or generator not in (F1, F2)):
            raise ValueError('fit requires finite synthetic TRAIN trajectories')
        scale = np.std(raw.reshape(-1, P), axis=0, ddof=1)
        if np.any(scale <= 0):
            raise ValueError('nonpositive TRAIN standardizer')
        x = raw / scale
        if generator == F1:
            coefficient, intercept, ridge = np.zeros((P, P)), np.zeros(P), None
        else:
            fold = np.arange(len(raw)) % 4
            error = []
            for penalty in VAR_RIDGES:
                loss = 0.
                for k in range(4):
                    a, b = _ridge_var(x[fold != k], penalty)
                    test = x[fold == k]
                    loss += np.sum((test[:, 1:] - test[:, :-1] @ a - b) ** 2)
                error.append(loss)
            ridge = VAR_RIDGES[int(np.argmin(error))]
            coefficient, intercept = _ridge_var(x, ridge)
        innovation = x[:, 1:] - x[:, :-1] @ coefficient - intercept
        covariance = np.cov(innovation.reshape(-1, P), rowvar=False)
        np.linalg.cholesky(covariance)
        axes = np.linalg.eigh(np.cov(x.reshape(-1, P), rowvar=False))[1][:, ::-1]
        b0 = axes[:, 1 + np.rint(np.linspace(0, P - 2, 8)).astype(int)]
        eigenvalues, vectors = np.linalg.eigh(b0.T @ np.linalg.solve(covariance, b0))
        basis = b0 @ ((vectors / np.sqrt(eigenvalues)) @ vectors.T)
        market = axes[:, :1]
        market = market / np.sqrt((market.T @ np.linalg.solve(covariance, market)).item())
        return cls(scale, coefficient, intercept, covariance, basis, market, ridge)

    def residual(self, raw):
        """Evaluate the frozen null mean from observed lags within each trajectory."""
        x = raw / self.scale
        centered = x - self.intercept
        centered[:, 1:] -= x[:, :-1] @ self.coefficient
        return centered


def ewma_covariance(innovation, static):
    """Forecast full covariance with 0.94 decay from a TRAIN-only initial state."""
    n, days, p = innovation.shape
    forecast = np.empty((n, days, p, p))
    forecast[:, 0] = static
    for day in range(1, days):
        last = innovation[:, day - 1]
        forecast[:, day] = DECAY * forecast[:, day - 1] + (1 - DECAY) * last[..., None] * last[:, None]
    return forecast


def _gjr_variance(x, target, alpha, gamma, beta):
    omega = target * (1 - alpha - gamma / 2 - beta)
    update = np.empty_like(x)
    update[:, 0] = target
    previous = x[:, :-1]
    update[:, 1:] = omega + (alpha + gamma * (previous < 0)) * previous**2
    return lfilter([1.], [1., -beta], update, axis=1)


def _fit_gjr(x, target):
    def loss(parameters):
        variance = _gjr_variance(x, target, *parameters)
        if np.any(variance <= 0):
            return 1e10
        return float(np.mean(np.log(variance) + x**2 / variance))

    fitted = minimize(loss, (.05, .06, .88), method='SLSQP', bounds=[(0., 1.), (0., 2.), (0., GARCH_PERSISTENCE)],
                      constraints=[{'type': 'ineq', 'fun': lambda p: GARCH_PERSISTENCE - p @ (1., .5, 1.)}],
                      options={'maxiter': 100, 'ftol': 1e-9})
    if not fitted.success or not np.isfinite(fitted.fun) or fitted.x @ (1., .5, 1.) > GARCH_PERSISTENCE + 1e-8:
        raise ValueError(f'TRAIN GJR-QML failed: {fitted.message}')
    return fitted.x


@dataclass(frozen=True)
class FactorGarch:
    loadings: np.ndarray
    correlation: np.ndarray
    factor_variance: np.ndarray
    residual_variance: np.ndarray
    parameters: np.ndarray

    @classmethod
    def fit(cls, train):
        """Fit rank-five PCA and variance-targeted GJR on TRAIN innovations only."""
        axes = np.linalg.eigh(np.cov(train.reshape(-1, train.shape[-1]), rowvar=False))[1][:, -5:]
        factors = train @ axes
        residual = train - factors @ axes.T
        target = (factors**2).mean(axis=(0, 1))
        residue = (residual**2).mean(axis=(0, 1))
        if np.any(target <= 0) or np.any(residue <= 0) or not np.isfinite(target).all() or not np.isfinite(residue).all():
            raise ValueError('TRAIN factor and residual variances must be finite and positive')
        corr = np.corrcoef(factors.reshape(-1, 5), rowvar=False)
        np.linalg.cholesky(corr)
        parameters = np.stack([_fit_gjr(factors[:, :, k], target[k]) for k in range(5)])
        return cls(axes, corr, target, residue, parameters)

    def forecast(self, innovation):
        """Forecast common-factor GJR and diagonal residual EWMA variance causally."""
        factor = innovation @ self.loadings
        variance = np.stack([_gjr_variance(factor[:, :, k], self.factor_variance[k], *self.parameters[k])
                             for k in range(5)], axis=-1)
        loading = self.loadings * np.sqrt(variance)[..., None, :]
        forecast = (loading @ self.correlation) @ loading.swapaxes(-1, -2)
        residual = innovation - factor @ self.loadings.T
        idx = np.arange(forecast.shape[-1])
        forecast[..., idx, idx] += self.residual_variance / past_weights(residual, self.residual_variance)**2
        return forecast

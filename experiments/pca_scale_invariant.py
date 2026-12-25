"""Predictable spatial location evidence for whitened centered PCA score arrays (days one-based)."""
from math import exp, lgamma

import numpy as np

from experiments.pca_info_direction import (
    SCORE_START, _finite, _position, gaussian_increments, page_path, predictable_direction)

WINDOWS = (16, 32, 64, 128)
RMS_WINDOW = 32
ARMS = ("SPATIAL_JS_GAUSS", "SPATIAL_MEAN_GAUSS", "SPATIAL_JS_SYM", "SPATIAL_SIGN_BET")


def spatial_rows(Y):
    """(B, H, K) rows sqrt(K) y / ||y||, zero rows kept at zero; invariant to positive row scaling about zero only."""
    Y = _finite(Y, "Y", (3,))
    peak = np.abs(Y).max(axis=-1, keepdims=True)
    unit = Y / np.where(peak > 0.0, peak, 1.0)
    radius = np.sqrt(np.sum(unit * unit, axis=-1, keepdims=True))
    return np.sqrt(Y.shape[2]) * (unit / np.maximum(radius, 1.0))


def rolling_rms_rows(Y, fit_mean_square, *, floor, window=RMS_WINDOW):
    """(rows, scale) with scale_t^2 the mean of ||y||^2 / K over window earlier days, FIT-padded, at least floor."""
    Y, window = _finite(Y, "Y", (3,)), _position(window, "window")
    fit, floor = _finite(fit_mean_square, "fit_mean_square", (0, 1)), float(_finite(floor, "floor", (0,)))
    B = Y.shape[0]
    if fit.shape not in ((), (B,)) or (fit <= 0.0).any() or floor <= 0.0:
        raise ValueError(f"fit_mean_square must be a positive scalar or ({B},) and floor positive, got {fit}, {floor}")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        energy = np.mean(Y[:, :-1] * Y[:, :-1], axis=-1)
        padded = np.concatenate([np.broadcast_to(fit.reshape(-1, 1), (B, window)), energy], axis=1)
        mean_square = np.lib.stride_tricks.sliding_window_view(padded, window, axis=1).mean(axis=-1)
        scale = np.sqrt(np.maximum(mean_square, floor))
        return Y / scale[:, :, None], scale


def symmetric_increments(u):
    """log(2) - log(1 + exp(-2u)), saturating at the float range; exp has unit mean if u is symmetric given the past."""
    half = 0.5 * np.finfo(np.float64).max
    return np.log(2.0) - np.logaddexp(0.0, -2.0 * np.clip(_finite(u, "u", (1, 2)), -half, half))


def sign_increments(u):
    """log(1 + sign(u) / 2), zero at u = 0; exp has unit mean if P(u > 0) = P(u < 0) given the past."""
    return np.log1p(0.5 * np.sign(_finite(u, "u", (1, 2))))


def _window(Z, window):
    js, mean = (predictable_direction(Z, window, name) for name in ("JS", "MEAN"))
    u = np.sum(js * Z, axis=-1)
    increments = {
        "SPATIAL_JS_GAUSS": gaussian_increments(Z, js),
        "SPATIAL_MEAN_GAUSS": gaussian_increments(Z, mean),
        "SPATIAL_JS_SYM": symmetric_increments(u),
        "SPATIAL_SIGN_BET": sign_increments(u),
    }
    return {"JS": js, "MEAN": mean}, increments


def spatial_window(Y, window):
    """({JS, MEAN: (B, H, K)}, {arm: (B, H)}) directions and increments; Gaussian arms are working scores only."""
    return _window(spatial_rows(Y), window)


def spatial_bank(Y, windows=WINDOWS):
    """{arm: (W, B, H)} increments in the order of windows, with one JS direction per window shared by its arms."""
    Z = spatial_rows(Y)
    members = [_window(Z, window)[1] for window in windows]
    return {arm: np.stack([member[arm] for member in members]) for arm in ARMS}


def bank_paths(increments, score_start=SCORE_START):
    """{arm: (W, B, H)} Page paths of a spatial_bank result, whose thresholds require empirical calibration."""
    return {arm: np.stack([page_path(member, score_start) for member in members])
            for arm, members in increments.items()}


def local_information_ratio(K):
    """Spatial to raw squared local drift, (2 / K) (Gamma((K + 1) / 2) / Gamma(K / 2))^2, for N(delta, I_K) rows."""
    K = _position(K, "K")
    return 2.0 / K * exp(2.0 * (lgamma(0.5 * (K + 1)) - lgamma(0.5 * K)))


"""IA-R1A deployable causal bivariate statistics and privileged diagnostics; the runner owns cutoffs and endpoints."""
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from experiments import audit_shape_transport as ia1
from experiments.audit_shape_runner import scan
from experiments.pca_ia_extension_f9 import angular_cross_product

INIT_DAYS = ia1.INIT_DAYS
ROBUST_WINDOW = 32
RESIDUAL_FLOOR_QUANTILE = .01
KENDALL_SHORT_WINDOWS = (16, 32)
SIGN_LR_OFFSETS = (.10, .20)
SIGN_LR_CLIP = .01
HISTORICAL_ARMS = ia1.DEPLOYABLE_ARMS
SCAN_ARMS = ("ROBUST_SIGN32", "ROBUST_ANGULAR32", "ROBUST_PRODUCT32", "EWMA_PRODUCT")
KENDALL_BANK, PEARSON, PAIRS, SIGN_LR = "KENDALL_BANK", "ROBUST_PEARSON32", "PAIR_CONCORDANCE2", "SIGN_LR_BANK"
ARMS = HISTORICAL_ARMS + SCAN_ARMS + (KENDALL_BANK, PEARSON, PAIRS, SIGN_LR)
DIAGNOSTIC_ARMS = (ia1.ORACLE, "ORACLE_UNDO", "SIGN_ZERO_DIAG")


@dataclass(frozen=True)
class RobustFit:
    """Historical FIT reference, per-axis residual scale floor, stream moments and smoothed concordance probability."""

    reference: ia1.FitReference
    residual_floor: np.ndarray
    moments: dict
    sign_null: float


def trailing_state(values):
    """Per-axis median and MAD about it over the previous ROBUST_WINDOW days, excluding today; NaN before that."""
    past = sliding_window_view(values, ROBUST_WINDOW, axis=1)[:, :-1]
    center, scale = np.full(values.shape, np.nan), np.full(values.shape, np.nan)
    center[:, ROBUST_WINDOW:] = np.median(past, axis=-1)
    scale[:, ROBUST_WINDOW:] = np.median(np.abs(past - center[:, ROBUST_WINDOW:, :, None]), axis=-1)
    return center, scale


def robust_residuals(values, floor):
    """Values minus the past-only median, over the past-only MAD floored per axis by the FIT residual floor."""
    center, scale = trailing_state(values)
    return (values - center) / np.maximum(scale, floor)


def rolling_pearson(pair, window=ROBUST_WINDOW):
    """Pearson correlation of each full trailing window; a window with a zero-variance axis gives zero."""
    windows = sliding_window_view(pair, window, axis=1)
    windows = windows - windows[..., :1]
    windows = windows - windows.mean(axis=-1, keepdims=True)
    norm = np.sqrt(np.square(windows).sum(axis=-1)).prod(axis=-1)
    cross = windows.prod(axis=-2).sum(axis=-1)
    return np.divide(cross, norm, where=norm > 0, out=np.zeros_like(cross)).clip(-1, 1)


def pair_concordance(values):
    """Concordance sign of the disjoint day pairs 64/65, 66/67, ..., one column per complete pair."""
    ends = np.arange(INIT_DAYS, values.shape[1], 2)
    return ia1.sign_product(values[:, ends] - values[:, ends - 1])


def sign_lr_bank(concordant, null):
    """Maximum of four Bernoulli CUSUMs with alternatives null +/- SIGN_LR_OFFSETS, clipped by SIGN_LR_CLIP."""
    bank = []
    for shift in SIGN_LR_OFFSETS + tuple(-offset for offset in SIGN_LR_OFFSETS):
        alternative = np.clip(null + shift, SIGN_LR_CLIP, 1 - SIGN_LR_CLIP)
        walk = np.cumsum(np.where(concordant, np.log(alternative / null),
                                  np.log((1 - alternative) / (1 - null))), axis=1)
        bank.append(walk - np.minimum(np.minimum.accumulate(walk, axis=1), 0))
    return np.max(bank, axis=0)


def _active_streams(values, reference, floor):
    residual = robust_residuals(values, floor)
    active = residual[:, INIT_DAYS:]
    pair = (values - reference.center) / reference.scale
    streams = {"ROBUST_SIGN32": ia1.sign_product(active), "ROBUST_ANGULAR32": angular_cross_product(active),
               "ROBUST_PRODUCT32": active.prod(axis=-1),
               "EWMA_PRODUCT": ia1.ewma_scaled(pair, reference.ewma_floor)[:, INIT_DAYS:].prod(axis=-1),
               PEARSON: rolling_pearson(residual[:, INIT_DAYS + 1 - ROBUST_WINDOW:]), PAIRS: pair_concordance(values)}
    for window in KENDALL_SHORT_WINDOWS:
        streams[f"KENDALL{window}"] = ia1.rolling_kendall_tau_a(pair, window)[:, INIT_DAYS:]
    return streams


def _concordant(values, reference):
    return ia1.sign_product(values - reference.center)[:, INIT_DAYS:] > 0


def _padded(active):
    out = np.full((active.shape[0], INIT_DAYS + active.shape[1]), np.nan)
    out[:, INIT_DAYS:] = active
    return out


def _scaled(stream, moments):
    return (stream - moments[0]) / moments[1]


def fit(fit_paths):
    """Frozen RobustFit from one clean synthetic FIT path; floors, moments and the sign null use days 65 onward."""
    reference, values = ia1.fit_reference(fit_paths), np.asarray(fit_paths.latent, dtype=float)
    floor = np.quantile(trailing_state(values)[1][0, INIT_DAYS:], RESIDUAL_FLOOR_QUANTILE, axis=0)
    if not (floor > 0).all():
        raise ValueError("the FIT residual scale floor must be positive")
    floor.setflags(write=False)
    raw = _active_streams(values, reference, floor)
    raw["SIGN_ZERO_DIAG"] = ia1.sign_product(values)[:, INIT_DAYS:]
    moments = {name: (float(stream.mean()), float(stream.std())) for name, stream in raw.items()}
    if not all(np.isfinite(m).all() and m[1] > 0 for m in moments.values()):
        raise ValueError("a FIT stream has no finite non-degenerate standardization")
    concordant = _concordant(values, reference)
    sign_null = float((concordant.sum() + 1) / (concordant.size + 2))
    if not SIGN_LR_CLIP < sign_null < 1 - SIGN_LR_CLIP:
        raise ValueError("the smoothed FIT concordance probability is degenerate")
    return RobustFit(reference, floor, moments, sign_null)


def statistics(delivered, fitted):
    """Deployable (base, day) statistics by arm; days 1..64 and the inactive days of PAIRS are NaN."""
    if np.ndim(delivered) != 3 or np.shape(delivered)[1] <= INIT_DAYS:
        raise ValueError("delivered must be a (base, day, 2) array reaching at least day 65")
    delivered = np.asarray(delivered, dtype=float)
    historical = ia1.deployable_streams(delivered, fitted.reference)
    raw = _active_streams(delivered, fitted.reference, fitted.residual_floor)
    z = {name: _scaled(stream, fitted.moments[name]) for name, stream in raw.items()}
    bank = [z[f"KENDALL{window}"] for window in KENDALL_SHORT_WINDOWS] + [historical["KENDALL64"][:, INIT_DAYS:]]
    out = {arm: scan(historical[arm]) for arm in HISTORICAL_ARMS}
    out.update({arm: scan(_padded(z[arm])) for arm in SCAN_ARMS})
    out[KENDALL_BANK] = _padded(np.abs(bank).max(axis=0))
    out[PEARSON] = _padded(np.abs(z[PEARSON]))
    out[PAIRS] = np.full(delivered.shape[:2], np.nan)
    out[PAIRS][:, INIT_DAYS::2] = scan(_padded(z[PAIRS]))[:, INIT_DAYS:]
    out[SIGN_LR] = _padded(sign_lr_bank(_concordant(delivered, fitted.reference), fitted.sign_null))
    return out


def diagnostics(delivered, paths, fitted):
    """Privileged scans by DIAGNOSTIC_ARMS name, using generator state or the true zero center; never selectable."""
    delivered = np.asarray(delivered, dtype=float)
    state = ia1.oracle_state_stream(delivered, paths, fitted.reference)
    undone = ia1.oracle_state_stream(paths.latent, paths, fitted.reference)
    sign = _scaled(ia1.sign_product(delivered)[:, INIT_DAYS:], fitted.moments["SIGN_ZERO_DIAG"])
    return dict(zip(DIAGNOSTIC_ARMS, (scan(state), scan(undone), scan(_padded(sign)))))

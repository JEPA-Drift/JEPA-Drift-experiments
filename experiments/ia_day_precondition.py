"""IA-day P1 kernel: physical RMS x geometry arms on canonical rows under one frozen LR-JS bank; no runner.

Units: rows are v = (x - m0) / d0 with the frozen FIT mean m0 and scales d0, and both maps are fitted in these units.
Maps: G0 whitens the static FIT rows; G1 whitens the FIT rows replayed through their own relative RMS.
Divisors: RMS of the strictly earlier rows of one window. Missing rows are padded with the mean square of the whole
FIT panel, in the replay as in monitoring, so the first replayed rows use later FIT days but no monitored day.
Center: the transformed FIT mean is reported and never subtracted.
J: given the past, every arm is an invertible map, so the exact Gaussian J is common to all arms; working_j is not.
"""
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from experiments.ia_day_design import CanonicalFit, read_only
from experiments.pca_info_direction_run import LENGTH, ONSET
from experiments.pca_info_direction_transfer import fit_map, retained_kl
from experiments.pca_scale_invariant import rolling_rms_rows
from experiments.pca_scale_invariant_run import KERNELS, RMS_FLOOR

STATIC, DYNAMIC, POST_COORDINATE, POST_GLOBAL = "STATIC", "DYNAMIC", "POST_COORDINATE", "POST_GLOBAL"
ARMS = MappingProxyType({
    "STATIC_G0": ("G0", STATIC), "STATIC_G1": ("G1", STATIC),
    "DYNAMIC_G0": ("G0", DYNAMIC), "DYNAMIC_G1": ("G1", DYNAMIC),
    "POST_COORDINATE_G0": ("G0", POST_COORDINATE), "POST_GLOBAL_G0": ("G0", POST_GLOBAL)})


def rms_divisors(rows, mean_square):
    """(B, H, K) divisors from strictly earlier rows, or pooled (B, H, 1) divisors if mean_square is a scalar."""
    if np.ndim(mean_square) == 0:
        return rolling_rms_rows(rows, mean_square, floor=RMS_FLOOR)[1][:, :, None]
    B, H, K = rows.shape
    flat = rows.transpose(0, 2, 1).reshape(B * K, H, 1)
    scale = rolling_rms_rows(flat, np.tile(mean_square, B), floor=RMS_FLOOR)[1]
    return scale.reshape(B, K, H).transpose(0, 2, 1)


@dataclass(frozen=True)
class Operators:
    """Frozen maps G0 and G1 of one canonical FIT and the FIT mean squares that initialize each normalizer."""
    fit: CanonicalFit
    fitted: MappingProxyType
    initial: MappingProxyType

    def transform(self, arm, rows):
        """(arm rows (B, H, K), divisors (B, H, K or 1)) of canonical rows; no mean is estimated or removed."""
        geometry, normalizer = ARMS[arm]
        whitener = self.fitted[geometry].whitener
        if normalizer == DYNAMIC:
            divisors = rms_divisors(rows, self.initial[DYNAMIC])
            return (rows / divisors) @ whitener.T, divisors
        projected = rows @ whitener.T
        if normalizer == STATIC:
            return projected, np.ones((*rows.shape[:2], 1))
        divisors = rms_divisors(projected, self.initial[normalizer])
        return projected / divisors, divisors

    def path(self, arm, rows, fit):
        """(B, H) frozen RAW_LR_JS path of one arm; partial(path, arm) is a design method of (rows, fit)."""
        if fit is not self.fit:
            raise ValueError("operators were fitted on another FIT")
        return KERNELS["RAW_LR_JS"](self.transform(arm, rows)[0])


def fit_operators(fit):
    """Operators of one canonical FIT: G0 from its static rows, G1 from its relative RMS replay."""
    rows = fit.rows
    physical = np.mean(rows * rows, axis=0)
    replay = rows / rms_divisors(rows[None], physical)[0]
    fitted = {"G0": fit_map(rows), "G1": fit_map(replay)}
    energy = np.mean((rows @ fitted["G0"].whitener.T) ** 2, axis=0)
    initial = {DYNAMIC: physical, POST_COORDINATE: energy, POST_GLOBAL: np.asarray(energy.mean())}
    for array in (*(item.whitener for item in fitted.values()), *initial.values()):
        read_only(array)
    return Operators(fit, MappingProxyType(fitted), MappingProxyType(initial))


def fit_table(operators):
    """One FIT replay row per arm: fitted and replayed covariance conditions and the unsubtracted output mean."""
    table = []
    for arm, (geometry, normalizer) in ARMS.items():
        fitted, replay = operators.fitted[geometry], operators.transform(arm, operators.fit.rows[None])[0][0]
        table.append(dict(
            arm=arm, geometry=geometry, normalizer=normalizer, lw_shrinkage=float(fitted.shrinkage),
            fitted_condition=float(np.linalg.cond(fitted.whitener) ** 2),
            replay_condition=float(np.linalg.cond(np.cov(replay, rowvar=False))),
            transformed_fit_mean=replay.mean(axis=0).tolist()))
    return table


def target_rows(operators, arm, observed, truth, sigma, day):
    """Offline rows per plus then minus path; variance_only uses privileged divisors of rows without the shift."""
    if observed.fit is not operators.fit or not ONSET <= day <= LENGTH or not truth.delta.any(axis=1).all():
        raise ValueError("need ALT paths of the same FIT and a one-based target day")
    geometry, normalizer = ARMS[arm]
    whitener, unit = operators.fitted[geometry].whitener, operators.fit.scale
    shifts, unshifted = np.concatenate([truth.delta, -truth.delta]) / unit, observed.rows.copy()
    unshifted[:, ONSET - 1:] -= shifts[:, None]
    own, clean = (operators.transform(arm, rows)[1][:, day - 1] for rows in (observed.rows, unshifted))
    noise, table = np.tile(truth.scale[:, day - 1], (2, 1)) / unit, []
    for shift, scale, *divisors in zip(shifts, noise, own, clean):
        A, privileged = (whitener / (d if normalizer == DYNAMIC else d[:, None]) for d in divisors)
        covariance, reference = scale[:, None] * sigma * scale, np.linalg.norm(whitener @ shift)
        size = np.linalg.norm(A @ shift)
        table.append(dict(
            arm=arm, day=day, exact_j=float(retained_kl(A, covariance, shift[:, None])[0]),
            working_j=float(0.5 * size ** 2), covariance_condition=float(np.linalg.cond(A @ covariance @ A.T)),
            attenuation=float(size / reference),
            variance_only_attenuation=float(np.linalg.norm(privileged @ shift) / reference)))
    return table

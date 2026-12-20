"""F1 public angular finance pilot with separate LOCATION, SHAPE, GLOBAL_SCALE and ANY_CHANGE endpoints.

Exploratory and public-only. Every score is a per-path causal function of fixed FIT-centred,
FIT-whitened residuals z_t = (x_t @ basis) / sqrt(variance); nothing is re-estimated from the scored
batch. The angular direction u_t = z_t / ||z_t|| (u_t = 0 when z_t = 0) is unchanged by any positive
rescaling of a fixed centred row, so ANGULAR_SHAPE ignores common scale changes; location changes
still move u_t and can raise ANGULAR_SHAPE. Strict rank cutoffs are fitted on CAL path maxima per
stratum. HOLD risks, recall and channel records are finite-sample readings on simulated public
sources: they are not anytime-valid, and the channel record is not a guaranteed change-type label.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_financial_risk import SOURCES, financial_scenarios, financial_scorer, portable_draw
from experiments.pca_ia_matched_transfer import (
    ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs, paired_paths, pca_scores,
)
from experiments.pca_ia_risk_transport import _geometry, fit_geometry
from experiments.pca_ia_robust_financial import ALPHAS, CAP, STRENGTHS, _nuisance
from experiments.pca_ia_robust_next import FINANCIAL_JOINT, JointNormalizer
from experiments.pca_info_online import masked_scan
from jepadrift.pipelines import save_fair_csv

NAMESPACE = 2026122002
QUICK = dict(n_norm=128, n_cal=256, n_hold=512, n_alt=64)
LOCATION, SHAPE, SCALE, ANY, D0 = "HUBER_FULL", "ANGULAR_SHAPE", "GLOBAL_SCALE", "ANY_CHANGE", "D0_JOINT"
CHANNELS = {"LOCATION": LOCATION, "SHAPE": SHAPE, "GLOBAL_SCALE": SCALE}
D0_CHANNELS = dict(zip(("HUBER", "MOMENTS"), FINANCIAL_JOINT))
ARMS = (LOCATION, SHAPE, SCALE, ANY, "STATIC_TAIL_MOMENTS", "HYBRID", D0)
CAL_STRATA = ("CLEAN", "NUISANCE_VOL", "NUISANCE_SHAPE")
HOLD_READINGS = (*CAL_STRATA, "NUISANCE_VOL_DOWN", "NUISANCE_CORRELATION")
ENDPOINTS = {
    "LOCATION": (LOCATION, ("CLEAN", "NUISANCE_VOL", "NUISANCE_SHAPE")),
    "SHAPE": (SHAPE, ("CLEAN", "NUISANCE_VOL")),
    "GLOBAL_SCALE": (SCALE, ("CLEAN",)),
    "ANY_CHANGE": (ANY, ("CLEAN",)),
    "D0_LOCATION": (None, ("CLEAN", "NUISANCE_VOL")),
}
SHAPE_FEATURES = ("tail_energy_penultimate", "tail_energy_last", "tail_correlation")
SCALE_CLIP = 8.0
ZERO_RADIUS_Z = -SCALE_CLIP
SCALE_S2 = 2 * np.log(LENGTH / ALPHA) / LENGTH
VOL_FACTOR = np.sqrt(1.5)
J_HEADLINE = 0.05
CONTAMINATION_Z = 8.0
CONTAMINATION_EVERY = 10
PAIRED_BASE_DEFF = 1.0


def _prescaled(z):
    z = np.asarray(z, dtype=float)
    if z.ndim < 1 or z.shape[-1] < 1 or not np.isfinite(z).all():
        raise ValueError("residuals must be finite with a non-empty trailing channel axis")
    peak = np.abs(z).max(axis=-1, keepdims=True)
    nonzero = peak > 0
    return np.divide(z, peak, out=np.zeros_like(z), where=nonzero), peak[..., 0], nonzero[..., 0]


def angular_direction(z):
    """Unit direction u = z / ||z|| per row, with the explicit policy u = 0 for z = 0.

    The norm is taken after max-absolute prescaling w = z / max|z|, so ||w|| lies in [1, sqrt(p)]:
    the squared norm stays between 1 and p without an epsilon or clipping. Positive rescaling
    of a fixed nonzero row preserves its direction up to floating-point rounding.
    """
    w, _, nonzero = _prescaled(z)
    norm = np.sqrt((w * w).sum(axis=-1, keepdims=True))
    return np.divide(w, norm, out=np.zeros_like(w), where=nonzero[..., None])


def log_radius(z):
    """(log ||z|| per row, nonzero mask), prescaled like angular_direction; zero rows give -inf."""
    w, peak, nonzero = _prescaled(z)
    out = np.full(peak.shape, -np.inf)
    out[nonzero] = np.log(peak[nonzero]) + 0.5 * np.log((w[nonzero] ** 2).sum(axis=-1))
    return out, nonzero


def angular_features(z):
    """Relative tail angular energies u_{p-1}^2, u_p^2 and tail angular correlation u_{p-1} u_p."""
    u = angular_direction(z)
    if u.shape[-1] < 3:
        raise ValueError("angular tail features need at least three FIT axes")
    tail = u[..., -2:]
    return np.concatenate((tail ** 2, tail[..., :1] * tail[..., 1:]), axis=-1)


def _whiten(paths, basis, variance):
    return (paths @ basis) / np.sqrt(variance)


@dataclass(frozen=True, eq=False)
class AngularScorer:
    """Causal ANGULAR_SHAPE and GLOBAL_SCALE scan arms frozen on centred FIT rows.

    ANGULAR_SHAPE scans angular_features centred at their FIT mean and whitened by their FIT
    covariance. GLOBAL_SCALE scans log ||z|| standardized by nonzero FIT rows and clipped to
    +-SCALE_CLIP (deliberately not scale invariant); zero-radius rows take ZERO_RADIUS_Z. Both
    reuse the existing causal mixture scan.
    """
    basis: np.ndarray
    variance: np.ndarray
    shape_mean: np.ndarray
    shape_basis: np.ndarray
    shape_variance: np.ndarray
    scale_mean: float
    scale_sd: float

    @classmethod
    def fit(cls, basis, variance, centred_fit):
        basis, variance = _geometry(basis, variance)
        fit = np.asarray(centred_fit, dtype=float)
        if fit.ndim != 2 or fit.shape[1] != len(variance) or not np.isfinite(fit).all():
            raise ValueError("centred FIT must be a finite (rows, channels) array on the FIT geometry")
        z = _whiten(fit, basis, variance)
        shape_mean, shape_basis, shape_variance = fit_geometry(angular_features(z))
        radius, nonzero = log_radius(z)
        if nonzero.sum() < 2:
            raise ValueError("GLOBAL_SCALE needs at least two nonzero FIT rows")
        scale_mean, scale_sd = float(radius[nonzero].mean()), float(radius[nonzero].std(ddof=1))
        if not scale_sd > 0:
            raise ValueError("FIT log radius has no spread")
        return cls(basis, variance, shape_mean, shape_basis, shape_variance, scale_mean, scale_sd)

    def shape_feature(self, z):
        return angular_features(z) - self.shape_mean

    def scale_feature(self, z):
        radius, nonzero = log_radius(z)
        standard = np.clip((radius - self.scale_mean) / self.scale_sd, -SCALE_CLIP, SCALE_CLIP)
        return np.where(nonzero, standard, ZERO_RADIUS_Z)

    def __call__(self, paths):
        paths = np.asarray(paths, dtype=float)
        if (paths.ndim != 3 or paths.shape[-1] != len(self.variance) or 0 in paths.shape
                or not np.isfinite(paths).all()):
            raise ValueError("paths must be finite FIT-centred (base, time, channels) with the FIT channel count")
        z = _whiten(paths, self.basis, self.variance)
        shape = pca_scores(self.shape_feature(z), self.shape_basis, self.shape_variance, arms=("FULL",))
        scale = self.scale_feature(z)[..., None]
        return {SHAPE: shape["FULL"], SCALE: masked_scan(scale, np.ones(scale.shape, dtype=bool), SCALE_S2)[0]}


def angular_bank(basis, variance, centred_fit, draw, n_norm):
    """(score, d0, any_change, angular) with D0 JOINT unchanged and a separate ANY_CHANGE maximum.

    D0 is the public financial_joint_normalizer bank. ANY_CHANGE independently divides LOCATION
    (clipped EWMA FULL), ANGULAR_SHAPE and GLOBAL_SCALE by the 0.95 quantile of their NORM path
    maxima and takes the maximum; both banks see only the NORM role.
    """
    financial = financial_scorer(basis, variance)
    angular = AngularScorer.fit(basis, variance, centred_fit)

    def components(paths):
        return {**financial(paths), **angular(paths)}

    norm = draw("NORM", n_norm)
    financial_norm = financial(norm)
    norm_scores = {**financial_norm, **angular(norm)}
    d0 = JointNormalizer.fit(lambda _: financial_norm, norm, FINANCIAL_JOINT)
    any_change = JointNormalizer.fit(lambda _: norm_scores, norm, tuple(CHANNELS.values()))

    def score(paths):
        raw = components(paths)
        joint = d0.score(lambda _: {arm: raw[arm] for arm in d0.arms}, paths)["JOINT"]
        return {**raw, D0: joint, ANY: any_change.score(lambda _: raw, paths)["JOINT"]}

    return score, d0, any_change, angular


def _rescale(paths, factor):
    changed = paths.copy()
    changed[:, ONSET - 1:] *= factor
    return changed


def _financial_reading(base, basis, variance, kind):
    return next(paths[0] for name, _, _, _, paths in financial_scenarios(base, basis, variance) if name == kind)


def null_reading(base, basis, variance, name):
    """Clean or prespecified nuisance version of common CAL/HOLD base paths, changed from the onset."""
    if name == "CLEAN":
        return base
    if name == "NUISANCE_VOL":
        return _nuisance(base)
    if name == "NUISANCE_VOL_DOWN":
        return _rescale(base, 1 / VOL_FACTOR)
    if name in ("NUISANCE_SHAPE", "NUISANCE_CORRELATION"):
        kind = "TARGET_VOL" if name == "NUISANCE_SHAPE" else "TARGET_CORRELATION"
        return _financial_reading(base, basis, variance, kind)
    raise ValueError(f"unknown null reading {name!r}")


def _paired_offset(base, offset):
    pair = np.repeat(base[None], 2, axis=0)
    pair[0][:, ONSET - 1:] += offset
    pair[1][:, ONSET - 1:] -= offset
    return pair


def _contamination(base, basis, variance):
    """Signed pair of sparse alternating-sign spikes of CONTAMINATION_Z FIT sd on the leading axis."""
    days = np.arange(ONSET - 1, base.shape[1], CONTAMINATION_EVERY)
    spikes = np.zeros(base.shape[1:])
    spikes[days] = np.where(np.arange(len(days)) % 2, -1.0, 1.0)[:, None] * basis[:, 0]
    return _paired_offset(base, CONTAMINATION_Z * np.sqrt(variance[0]) * spikes[ONSET - 1:])


def stress_readings(base, basis, variance):
    """Yield (reading, support, J proxy, signs, (sign, base, time, channel)) on common ALT bases."""
    renamed = {"TARGET_VOL": "TAIL_VARIANCE", "TARGET_CORRELATION": "TAIL_CORRELATION"}
    for kind, support, strength, signs, paths in financial_scenarios(base, basis, variance):
        if kind == "MEAN" and strength in STRENGTHS:
            yield "LOCATION", support, strength, signs, paths
        elif kind in renamed:
            yield renamed[kind], support, strength, signs, paths
    yield "GLOBAL_VAR_UP", "DIFFUSE", np.nan, (0,), _nuisance(base)[None]
    yield "GLOBAL_VAR_DOWN", "DIFFUSE", np.nan, (0,), _rescale(base, 1 / VOL_FACTOR)[None]
    shaped = _financial_reading(base, basis, variance, "TARGET_VOL")
    for kind, support, strength, signs, paths in paired_paths(shaped, basis, variance):
        if kind == "MEAN" and support == "DIFFUSE" and strength == J_HEADLINE:
            yield "LOCATION_PLUS_TAIL_VARIANCE", support, strength, signs, paths
    yield "SPARSE_CONTAMINATION", "LEADING_AXIS", np.nan, (1, -1), _contamination(base, basis, variance)
    offset = np.sqrt(2 * J_HEADLINE * variance[-1]) * basis[:, -1]
    yield "SPARSE_OFFSET", "LAST_AXIS", J_HEADLINE, (1, -1), _paired_offset(base, offset)


def stratified_cutoff(maxima, strata, alpha):
    """Strict rank cutoff per CAL stratum and the maximum over ``strata`` with its binding stratum.

    Every stratum in ``maxima`` is reported as cutoff_<stratum>; the binding stratum is the first of
    ``strata`` attaining the maximum and binding_ties counts the strata that attain it.
    """
    if not strata or len(set(strata)) != len(strata) or not set(strata) <= set(maxima):
        raise ValueError("strata must be distinct CAL strata with maxima")
    fitted = {name: strict_cutoff(values, alpha) for name, values in maxima.items()}
    cut = max(fitted[name][0] for name in strata)
    binding = [name for name in strata if fitted[name][0] == cut]
    return dict(threshold=cut, binding_stratum=binding[0], binding_ties=len(binding), rank_k=fitted[strata[0]][1],
                **{f"cutoff_{name.lower()}": value for name, (value, _) in fitted.items()})


def channel_labels(scores, scales, channels, cut, first):
    """Channels whose NORM-scaled score is strictly above ``cut`` on each path's first alarm day.

    ``channels`` maps a label to a component arm; simultaneous exceedances are joined by '+' and paths
    without an alarm are 'NONE'. This records the composite threshold crossing, not a change type.
    """
    first = np.asarray(first)
    labels = np.full(first.shape, "NONE", dtype=object)
    for index in zip(*np.nonzero(first > 0)):
        at = (*index, first[index] - 1)
        over = [label for label, arm in channels.items() if scores[arm][at] / scales[arm] > cut]
        if not over:
            raise ArithmeticError("composite alarm without an exceeding component")
        labels[index] = "+".join(over)
    return labels


def alarm_window(first):
    """NONE, PREALARM (before the onset), TARGET (inside the loss cap) or LATE per first alarm day."""
    first = np.asarray(first)
    late = np.where(first < ONSET + CAP, "TARGET", "LATE")
    return np.where(first <= 0, "NONE", np.where(first < ONSET, "PREALARM", late))


def _sign_cells(signs):
    if len(signs) == 1:
        yield "NA", slice(None)
        return
    yield "POOLED", slice(None)
    for k, sign in enumerate(signs):
        yield f"{sign:+d}", slice(k, k + 1)


def pilot(source, fit, n_norm=128, n_cal=256, n_hold=512, n_alt=64, *, namespace=NAMESPACE):
    """Quick public pilot of separate endpoints on common CAL, HOLD and ALT base paths for one source."""
    center, basis, variance = fit_geometry(fit)
    centred = np.asarray(fit, dtype=float) - center
    draw = portable_draw(source, centred, basis, variance, namespace=namespace)
    score, d0, any_change, angular = angular_bank(basis, variance, centred, draw, n_norm)
    attributed = {"ANY_CHANGE": ((ANY, CHANNELS, any_change.scales), (D0, D0_CHANNELS, d0.scales)),
                  "D0_LOCATION": ((D0, D0_CHANNELS, d0.scales),)}
    cal = draw("CAL", n_cal)
    _checked_adapter(score, cal[:2])

    def scored(paths):
        out = score(paths.reshape(-1, *paths.shape[-2:]))
        return {arm: out[arm].reshape(paths.shape[:-1]) for arm in ARMS}

    calibration = {name: scored(null_reading(cal, basis, variance, name)) for name in CAL_STRATA}
    thresholds, threshold_rows = {}, []
    for alpha in ALPHAS:
        for endpoint, (primary, strata) in ENDPOINTS.items():
            thresholds[alpha, endpoint] = {}
            for arm in ARMS:
                maxima = {name: calibration[name][arm].max(axis=1) for name in CAL_STRATA}
                fitted = stratified_cutoff(maxima, strata, alpha)
                thresholds[alpha, endpoint][arm] = fitted["threshold"]
                row = dict(source=source, alpha=alpha, endpoint=endpoint, strata="+".join(strata), arm=arm,
                           primary=arm == primary, n_cal=n_cal, **fitted)
                bank = {D0: d0, ANY: any_change}.get(arm)
                if bank is not None:
                    row.update({f"effective_{c.lower()}": row["threshold"] * s for c, s in bank.scales.items()})
                threshold_rows.append(row)
    results, attribution = [], []

    def record(cell, stacked, signs, alt):
        for (alpha, endpoint), cuts in thresholds.items():
            primary, strata = ENDPOINTS[endpoint]
            first = {arm: _first(stacked[arm], cuts[arm], strict=True) for arm in ARMS}
            for sign, pick in _sign_cells(signs):
                common = dict(**cell, sign=sign, alpha=alpha, endpoint=endpoint, calibrated=cell["scenario"] in strata)
                days = {arm: first[arm][pick] for arm in ARMS}
                found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
                loss = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
                for arm, day in days.items():
                    row = dict(**common, arm=arm, primary=arm == primary, threshold=cuts[arm], n_paths=day.size,
                               alarm_rate=(day > 0).mean(), prealarm_rate=((day > 0) & (day < ONSET)).mean(),
                               post_onset_rate=(day >= ONSET).mean())
                    if alt:
                        paired = (loss[arm] - loss[D0]).mean(axis=0)
                        sem = (paired.std(ddof=1) * np.sqrt(PAIRED_BASE_DEFF / len(paired))
                               if len(paired) > 1 else np.nan)
                        row.update(recall=found[arm].mean(), late_rate=(day >= ONSET + CAP).mean(),
                                   capped_loss_days=loss[arm].mean(), loss_diff_vs_d0_joint=paired.mean(),
                                   paired_base_sem=sem)
                    results.append(row)
                for arm, channels, scales in attributed.get(endpoint, ()):
                    scores = {component: stacked[component][pick] for component in channels.values()}
                    labels = channel_labels(scores, scales, channels, cuts[arm], days[arm])
                    tally = Counter(zip(alarm_window(days[arm]).ravel().tolist(), labels.ravel().tolist()))
                    for (window, label), count in sorted(tally.items()):
                        attribution.append(dict(**common, arm=arm, threshold=cuts[arm], window=window,
                                                channels=label, simultaneous="+" in label, count=count,
                                                n_paths=labels.size, rate=count / labels.size))

    for role, base, names in (("CAL", cal, CAL_STRATA), ("HOLD", draw("HOLD", n_hold), HOLD_READINGS)):
        for name in names:
            values = calibration[name] if role == "CAL" else scored(null_reading(base, basis, variance, name))
            cell = dict(source=source, role=role, scenario=name, support="NA", j_proxy=np.nan, n_base=len(base))
            record(cell, {arm: v[None] for arm, v in values.items()}, (0,), alt=False)
    for reading, support, strength, signs, paths in stress_readings(draw("ALT", n_alt), basis, variance):
        cell = dict(source=source, role="ALT", scenario=reading, support=support, j_proxy=strength, n_base=n_alt)
        record(cell, scored(paths), signs, alt=True)
    spec = dict(source=source, namespace=namespace, length=LENGTH, onset=ONSET, loss_cap_days=CAP,
                n_norm=n_norm, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, scale_clip=SCALE_CLIP,
                paired_base_deff=PAIRED_BASE_DEFF,
                zero_radius_z=ZERO_RADIUS_Z, fit_log_radius_mean=angular.scale_mean,
                fit_log_radius_sd=angular.scale_sd,
                **{f"fit_mean_{k}": float(v) for k, v in zip(SHAPE_FEATURES, angular.shape_mean)},
                **{f"d0_scale_{k.lower()}": v for k, v in d0.scales.items()},
                **{f"any_scale_{k.lower()}": v for k, v in any_change.scales.items()})
    return dict(results=pd.DataFrame(results), thresholds=pd.DataFrame(threshold_rows),
                attribution=pd.DataFrame(attribution)), spec


def main():
    parser = argparse.ArgumentParser(description="Public F1 angular finance pilot with separate endpoints.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args()
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    specs = []
    for source in SOURCES:
        tables, spec = pilot(source, fit, **QUICK)
        for name, frame in tables.items():
            save_fair_csv(frame, args.out / f"f1_{name}_{source.lower()}.csv")
        specs.append(spec)
        print(f"{source}: {len(tables['results'])} endpoint rows", flush=True)
    save_fair_csv(pd.DataFrame(specs), args.out / "f1_contract.csv")


if __name__ == "__main__":
    main()

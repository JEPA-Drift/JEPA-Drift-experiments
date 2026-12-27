"""B-PARITY-1: retrospective parity diagnostic of the four frozen B01 views, on the CPU.

CLI: python -m experiments.dec27_l4_parity --cache-root DIR [--seal JSON]
     --output results/dec27_l4_parity/parity.csv --receipt results/dec27_l4_parity/parity.json
Exit status is 0 for two published files. Any mismatch raises and publishes nothing. The parent
directory must exist, and both files hold aggregates only. --seal is the B03 seal. With it the
NORM and CAL identities and every raw DIAGONAL_LR_JS cutoff must be the sealed ones.

Inputs: the READY B01 directories norm, cal-clean, cal-x2, alt-mean-clean and alt-mean-x2, and no
HOLD. B03 checks manifests, lineage, pairing and code digests. The raw rows of every base are
drawn again from world 101 and must give both raw digests, the pair x, -x after the stratum, and
the same base and tick in both conditions. No raw row is stored.

Orientation: sign +1 holds g(x) and sign -1 holds g(-x) for the observed row x after its stratum.
odd = (g(x) - g(-x)) / 2 and even = (g(x) + g(-x)) / 2, so +1 is even + odd and -1 is even - odd.
A witness ties codes to rows: the odd part of every base must align with the linear map from rows
to odd codes fitted on NORM. A swap of all cohorts at once, NORM included and with new manifests,
shows only against --seal.

Fits: NORM only. RAW is the historical B02 reference. ODD has the same scale rule and a center of
exactly zero, known here from the synthetic reflection. EVEN keeps its NORM center. A component
that is constant in NORM or too narrow for the kernel keeps a row with that status.

Table: one statistic per row, with the base as the unit. Ticks, signs and rows are dependent.
MOMENT and RESPONSE rows are in RAW NORM scales, so odd and even add up to raw. SCORE and CUTOFF
rows use the scale of their own component. noise_floor is the root sum of squared standard errors,
about the size of a norm whose true value is zero. EFFECTIVE_RANK_ENTROPY is exp of the entropy of
the normalized eigenvalues of the centered covariance, EFFECTIVE_RANK_PARTICIPATION the inverse
sum of their squares. CENTRAL_FOURTH_MOMENT keeps the fourth power of the scale. KURTOSIS divides
it by the squared variance and is 3 for a Gaussian.

Score: the accepted B03 increment is affine in the current row, l(y) = tilt'y - penalty. Its values
at y = 0 and at the unit rows give the penalty and the direction theta = V tilt, from strictly
earlier rows. LOCATION_MATCH is tilt'y, of mean zero for a null without a location shift. A change
of scatter or tails alone therefore acts through V, the penalty and the spread, not this mean.

PRIVILEGED rows use the generator: s = mu' S^-1 x is the Gaussian location score of the observed
MEAN target after its stratum. c = Cov(code, s) is the local mean response by Stein's identity,
and c' C^-1 c the linear-accessible information per row, out of mu' S^-1 mu. The diagonal version
is the squared signal to noise ratio of the weights c / diag C. The moments are CAL samples,
without regularization. Nothing privileged reaches a fit, a score or a cutoff.

Reading: one world, retrospective and exploratory. A cutoff ratio is no detection result.
"""
import argparse
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, MEAN, NORM, OBS_DIM, ONSET, PRIVATE_SCALE_X2, TICKS, make_target, make_world,
    sample_pair, target_moments)
from experiments.masked_night_monitor import STRATA
from experiments.masked_night_train import COMPLETE

SCHEMA = "B_PARITY_1_V1"
RAW, ODD, EVEN = COMPONENTS = ("RAW", "ODD", "EVEN")
PREFIX, POST = "PREFIX", "POST"
SEGMENTS = {PREFIX: slice(0, ONSET), POST: slice(ONSET, TICKS)}
SCORED = {PREFIX: slice(0, ONSET - kernels.BURN), POST: slice(ONSET - kernels.BURN, None)}
PAIRED, WITHIN = "X2_MINUS_CLEAN_SAME_BASE_SAME_TICK", "POST_MINUS_OWN_PREFIX"
MATCHED, SINGLE = "ALT_MINUS_MATCHED_NULL", "SINGLE_SEGMENT"
UNAVAILABLE, UNDEFINED, BELOW_DIM = "UNAVAILABLE", "UNDEFINED", "BELOW_KERNEL_DIM"
RAW_UNIT, OWN_UNIT = "RAW_NORM_SD", "COMPONENT_NORM_SD"
WITHIN_SCOPE = {CLEAN: "WITHIN_PATH_TARGET_AND_SAMPLING",
                PRIVATE_SCALE_X2: "WITHIN_PATH_TARGET_NUISANCE_AND_SAMPLING"}
PRIVILEGED_SCOPE = "GENERATOR_SCORE_POPULATION_WEIGHTS_CAL_SAMPLE_MOMENTS_NO_REGULARIZATION"
AFFINE_RTOL, ZERO_ATOL, VARIANCE_FLOOR, RANK_RTOL = 1e-9, 1e-9, 1e-12, 1e-10
WITNESS_FLOOR, WITNESS_FRACTION = 0.01, 0.25
BOOT, BOOT_SEED, Z95 = 999, 20261227, 1.959963984540054
LEVELS = ("INCREMENT_MEAN", "LOCATION_MATCH_MEAN", "PENALTY_MEAN")
RANKS = ("EFFECTIVE_RANK_ENTROPY", "EFFECTIVE_RANK_PARTICIPATION")
INFORMATION = ("LINEAR_ACCESSIBLE_INFORMATION", "LINEAR_ACCESSIBLE_FRACTION",
               "DIAGONAL_ACCESSIBLE_FRACTION")
COLUMNS = (
    "schema", "world_id", "init_id", "record", "view", "component", "sign", "role", "condition",
    "segment", "contrast", "window", "alpha", "metric", "coordinate", "code_scale", "scope",
    "status", "reason", "n_base", "estimate", "se", "lo95", "hi95", "noise_floor", "interval")


class LinearMap(NamedTuple):
    """NORM map from rows to codes of one view; share is the odd energy that it explains."""
    center: np.ndarray
    slope: np.ndarray
    share: float
    affine: bool


class LocationScore(NamedTuple):
    """Privileged weights and total information of one stratum, or the reason for none."""
    weights: Optional[np.ndarray]
    information: Optional[float]
    reason: Optional[str]


class Measured(NamedTuple):
    """Base moments {(component, segment): orders 1 to 4} and {segment: odd-even products}."""
    moments: dict
    cross: dict


class Trace(NamedTuple):
    """LR-JS diagnostics (base, sign, ...): maxima, then means by window and segment."""
    maxima: np.ndarray
    level: np.ndarray
    direction: np.ndarray
    variance: np.ndarray


def components(codes):
    """{component: (base, sign, tick, dim)} of paired codes, each oriented by its sign."""
    plus, minus = codes[:, 0], codes[:, 1]
    odd, even = (plus - minus) / 2.0, (plus + minus) / 2.0
    return {RAW: codes, ODD: np.stack([odd, -odd], axis=1), EVEN: np.stack([even, even], axis=1)}


def _cohort(manifest):
    return b01.Cohort(*(manifest[name] for name in ("role", "stratum", "target")))


def check_finite(caches):
    """Raise if any cached code is not finite, even under a matching digest."""
    for cache, (view, codes) in ((c, item) for c in caches for item in c.arrays.items()):
        if not np.isfinite(codes).all():
            raise ValueError(f"{cache.manifest['role']} {view} codes must be finite")


def linear_maps(world, norm):
    """{view: LinearMap} by least squares on the NORM rows, whose signs separate odd and even."""
    cohort, maps = _cohort(norm.manifest), {}
    rows = np.concatenate([b01.draw_base(world, cohort, None, base)[0]
                           for base in range(*norm.manifest["base_range"])])
    for view, codes in norm.arrays.items():
        parts = components(np.asarray(codes))
        odd, even = (parts[name][:, 0].reshape(len(rows), -1) for name in (ODD, EVEN))
        slope = np.linalg.solve(rows.T @ rows, rows.T @ odd)
        gap, center, energy = odd - rows @ slope, even.mean(axis=0), np.sum(odd * odd)
        share = 1.0 - float(np.sum(gap * gap) / energy) if energy > 0.0 else 0.0
        if not share > WITNESS_FLOOR:
            raise ValueError(f"{view} orientation cannot be verified, linear share {share:.3g}")
        size = max(np.abs(gap).max(), np.abs(even - center).max())
        affine = bool(size <= AFFINE_RTOL * np.abs(codes).max())
        maps[view] = LinearMap(center, slope, share, affine)
    return maps


def location_score(world, target, stratum):
    """Privileged LocationScore of a MEAN target, with the scaling that the generator applies."""
    if world.nonlinear or target.kind != MEAN:
        return LocationScore(None, None, "OBSERVED_LOCATION_SCORE_NOT_LINEAR_GAUSSIAN")
    gain = r0.apply_stratum(np.ones((1, TICKS, OBS_DIM)), stratum, world.nonlinear)[0, -1]
    shift, covariance = target_moments(world, target)
    shift, covariance = gain * shift, covariance * np.outer(gain, gain)
    weights = np.linalg.solve(covariance, shift)
    information = float(shift @ weights)
    if not np.isclose(information, 2.0 * target.kl_alt_null, rtol=1e-9, atol=0.0):
        return LocationScore(None, None, "SCALED_INFORMATION_DIFFERS_FROM_TARGET_KL")
    return LocationScore(weights, information, None)


def reproduce(world, target, caches, maps, scores=None):
    """Draw every base of one role again and check rows, digests and orientation.

    caches is {stratum: Cache}, CLEAN first. Returns the verified identity of every cohort, and
    with privileged scores {stratum: (base, post tick) location score of sign +1}.
    """
    key, report = _cohort(caches[CLEAN].manifest).key, {}
    paths, scores = (key.n_base, len(b01.SIGNS)), scores or {}
    digests = {stratum: {"input_sha256": b01._stream_digest((*paths, TICKS, OBS_DIM)),
                         "prefix_sha256": b01._stream_digest((*paths, ONSET, OBS_DIM))}
               for stratum in caches}
    lowest = {stratum: dict.fromkeys(maps, 1.0) for stratum in caches}
    projected = {stratum: np.zeros((key.n_base, TICKS - ONSET)) for stratum, score
                 in scores.items() if score.weights is not None}
    for index, base in enumerate(range(key.first, key.first + key.n_base)):
        clean = None
        for stratum, cache in caches.items():
            block = b01.draw_base(world, _cohort(cache.manifest), target, base)
            clean = block if clean is None else clean
            expected = r0.apply_stratum(clean[:1], stratum, world.nonlinear)[0]
            if not (np.array_equal(block[0], expected) and np.array_equal(block[1], -expected)):
                raise ValueError(f"base {base} {stratum} is not the reflected pair of one path")
            digests[stratum]["input_sha256"].update(block.tobytes())
            digests[stratum]["prefix_sha256"].update(block[:, :ONSET].tobytes())
            if stratum in projected:
                projected[stratum][index] = block[0, ONSET:] @ scores[stratum].weights
            for view, found in maps.items():
                cosine = witness(found, block, cache.arrays[view][index])
                if not cosine > WITNESS_FRACTION * found.share ** 0.5:
                    raise ValueError(f"base {base} {stratum} {view} codes fail the orientation "
                                     f"witness, cosine {cosine:.3g}")
                lowest[stratum][view] = min(lowest[stratum][view], cosine)
    for stratum, cache in caches.items():
        for name, digest in digests[stratum].items():
            l12._match(f"{stratum} raw {name}", digest.hexdigest(), cache.manifest[name])
        report[stratum] = {
            **b03.cohort_identity(cache.manifest), "generator": cache.manifest["generator"],
            "prefix_codes_sha256": {view: fields["prefix_codes_sha256"]
                                    for view, fields in cache.manifest["views"].items()},
            "raw_digests_reproduced": True, "reflected_pairs": key.n_base,
            "same_base_and_tick_as": CLEAN, "lowest_witness_cosine": lowest[stratum]}
    return report, projected


def witness(found, block, codes):
    """Smallest cosine over both segments between odd codes and their NORM linear map.

    For an affine view the codes of both signs must also equal the map.
    """
    if found.affine:
        gap = np.abs(found.center + block @ found.slope - codes).max()
        if not gap <= AFFINE_RTOL * np.abs(codes).max():
            raise ValueError(f"codes differ from the affine map of NORM by {gap:.3g}")
    odd, fitted, cosines = (codes[0] - codes[1]) / 2.0, block[0] @ found.slope, []
    for part in SEGMENTS.values():
        left, right = odd[part], fitted[part]
        size = np.sqrt(np.sum(left * left) * np.sum(right * right))
        cosines.append(float(np.sum(left * right) / size) if size > 0.0 else 0.0)
    return min(cosines)


def fit_parts(codes):
    """{component: Fit} of one view from its NORM codes (base, sign, tick, dim) alone."""
    codes, fits = np.asarray(codes), {}
    floor = monitor.CONSTANT_RTOL * np.abs(codes).max(axis=(0, 1, 2))
    for name, part in components(codes).items():
        rows = part.reshape(-1, part.shape[-1])
        if name != RAW:
            # Rounding residue of an absent part is no signal, so it counts as constant.
            rows = np.where(rows.std(axis=0) > floor, rows, 0.0)
        fit = b02.fit_geometry(rows, role=NORM)
        if name == ODD and fit.status == COMPLETE:
            reference = fit.reference
            if not np.abs(reference.center / reference.scale).max() <= ZERO_ATOL:
                raise ValueError("odd NORM codes are not centered at zero")
            center = np.zeros_like(reference.center)
            center.setflags(write=False)
            fit = replace(fit, reference=replace(reference, center=center))
        fits[name] = fit
    return fits


def scoring_status(fit):
    """COMPLETE if the kernel can score the active columns of this fit."""
    if fit.status == COMPLETE and fit.reference.active.sum() < kernels.MIN_DIM[kernels.DIAGONAL]:
        return BELOW_DIM
    return fit.status


def in_units(fit, parts):
    """Components in RAW NORM scales, where the center belongs to raw and even."""
    reference = fit.reference
    return {RAW: b02.diagonal(fit, parts[RAW]), EVEN: b02.diagonal(fit, parts[EVEN]),
            ODD: parts[ODD][..., reference.active] / reference.scale}


def measure(fit, codes):
    """Measured moments of paired codes, in batches of bases."""
    parts = {key: [] for key in product(COMPONENTS, SEGMENTS)}
    cross = {segment: [] for segment in SEGMENTS}
    for start in range(0, len(codes), b03.CHUNK):
        found = in_units(fit, components(codes[start:start + b03.CHUNK]))
        for (name, segment), kept in parts.items():
            z = found[name][:, :, SEGMENTS[segment]]
            second = z.swapaxes(-1, -2) @ z / z.shape[2]
            kept.append((z.mean(axis=2), second, (z ** 3).mean(axis=2), (z ** 4).mean(axis=2)))
        for segment, kept in cross.items():
            odd, even = (found[name][:, 0, SEGMENTS[segment]] for name in (ODD, EVEN))
            kept.append(odd.swapaxes(-1, -2) @ even / odd.shape[1])
    return Measured({key: tuple(map(np.concatenate, zip(*kept))) for key, kept in parts.items()},
                    {segment: np.concatenate(kept) for segment, kept in cross.items()})


def _segments(values):
    """(paths, segment, k) means of (paths, scored tick, k) values."""
    return np.stack([values[:, part].mean(axis=1) for part in SCORED.values()], axis=1)


def trace_paths(paths):
    """Trace of (paths, tick, dim) mapped codes, with every value from the accepted kernel."""
    rows = kernels._checked(kernels.DIAGONAL, paths)
    (_, _, dim), prefix = rows.shape, np.zeros_like(rows)
    np.cumsum(rows[:, :-1], axis=1, out=prefix[:, 1:])
    variance = np.stack([kernels._past_variance(one) for one in rows])
    maxima, level, direction = np.zeros(len(rows)), [], []
    for window in kernels.WINDOWS:
        fixed = {"prefix": prefix, "variance": variance, "window": window}
        increments = kernels._increments(rows, **fixed)
        offset, *units = (kernels._increments(np.broadcast_to(row, rows.shape), **fixed)
                          for row in np.vstack([np.zeros(dim), np.eye(dim)]))
        tilt = np.stack(units, axis=-1) - offset[..., None]
        maxima = np.maximum(maxima, kernels._page(increments).max(axis=1))
        level.append(_segments(np.stack([increments, increments - offset, -offset], axis=-1)))
        direction.append(_segments(tilt * variance))
    found = Trace(maxima, np.stack(level, axis=1), np.stack(direction, axis=1),
                  _segments(variance))
    if not all(np.isfinite(part).all() for part in found):
        raise ValueError("LR-JS diagnostics must be finite")
    return found


def trace(name, fit, codes):
    """Trace (base, sign, ...) of one component of paired codes.

    A reflection leaves the score of odd codes as it is, and even codes do not change at all, so
    both are scored once. The first base checks that, and the maxima against the B03 score.
    """
    part, parts, signs = components(codes)[name], [], 2 if name == RAW else 1
    for start in range(0, len(part), b03.CHUNK):
        found = trace_paths(b03.map_paths(fit, part[start:start + b03.CHUNK, :signs]))
        parts.append([values.reshape(-1, signs, *values.shape[1:]) for values in found])
    merged = [np.concatenate(values) for values in zip(*parts)]
    if name != RAW:
        merged = [np.repeat(values, 2, axis=1) for values in merged]
    result = Trace(*merged)
    if name == ODD:
        result.direction[:, 1] *= -1.0
    paths = b03.map_paths(fit, part[:1])
    again = trace_paths(paths)
    same = all(np.allclose(left[0], right, rtol=1e-9, atol=1e-12)
               for left, right in zip(result, again))
    accepted = b03.score(kernels.DIAGONAL, fit, paths).max(axis=1)
    if not (same and np.array_equal(accepted, again.maxima)):
        raise ValueError(f"{name} diagnostics differ from the accepted B03 score")
    return result


def base_mean(values):
    """Mean over bases and its standard error."""
    return values.mean(axis=0), values.std(axis=0, ddof=1) / len(values) ** 0.5


def jackknife(function, *moments):
    """function of the base means of moments, and its leave-one-base-out standard error."""
    n, totals = len(moments[0]), [part.sum(axis=0) for part in moments]
    with np.errstate(divide="ignore", invalid="ignore"):
        estimate = function(*(total[None] / n for total in totals))[0]
        left = function(*((total - part) / (n - 1) for total, part in zip(totals, moments)))
        return estimate, np.sqrt((n - 1) / n * np.sum((left - left.mean(axis=0)) ** 2, axis=0))


def _positive(values):
    """The values above the scatter floor, else NaN, so that no ratio reads rounding residue."""
    return np.where(values > VARIANCE_FLOOR, values, np.nan)


def _covariance(first, second, *_):
    return second - first[:, :, None] * first[:, None]


def _variance(*moments):
    return np.diagonal(_covariance(*moments), axis1=1, axis2=2)


def _delta(*pair):
    """Covariance of the first four moments minus that of the last four."""
    return _covariance(*pair[:4]) - _covariance(*pair[4:])


def _relative(*pair):
    sizes = [np.sqrt(np.sum(part ** 2, axis=(1, 2)))
             for part in (_delta(*pair), _covariance(*pair[4:]))]
    return sizes[0] / _positive(sizes[1])


def _sd_ratio(*pair):
    return np.sqrt(np.maximum(_variance(*pair[:4]), 0.0) / _positive(_variance(*pair[4:])))


def _fourth(first, second, third, fourth):
    square = np.diagonal(second, axis1=1, axis2=2)
    return fourth - 4.0 * first * third + 6.0 * first ** 2 * square - 3.0 * first ** 4


def _kurtosis(*moments):
    return _fourth(*moments) / _positive(_variance(*moments)) ** 2


def _ranks(*moments):
    values = np.clip(np.linalg.eigvalsh(_covariance(*moments)), 0.0, None)
    share = values / _positive(values.sum(axis=1))[:, None]
    entropy = -np.sum(share * np.log(np.where(share > 0.0, share, 1.0)), axis=1)
    return np.stack([np.exp(entropy), 1.0 / np.sum(share ** 2, axis=1)], axis=1)


def _cross(odd, even, joint):
    return joint - odd[:, :, None] * even[:, None]


def _information(first, second, response, *, total):
    """INFORMATION of one component, NaN if its covariance is numerically singular."""
    covariance = _covariance(first, second)
    values, basis = np.linalg.eigh(covariance)
    regular = values[:, 0] > np.maximum(RANK_RTOL * values[:, -1], VARIANCE_FLOOR)
    rotated = np.sum(basis * response[:, :, None], axis=1)
    full = np.sum(rotated ** 2 / np.where(regular[:, None], values, np.nan), axis=1)
    weights = response / np.where(regular[:, None], _variance(first, second), np.nan)
    signal = np.sum(weights * response, axis=1)
    noise = np.sum(weights * np.sum(covariance * weights[:, None], axis=2), axis=1)
    diagonal = np.divide(signal ** 2, noise, out=np.zeros_like(noise), where=noise != 0.0)
    return np.stack([full, full / total, diagonal / total], axis=1)


def entry(place, metric, estimate, se=None, **extra):
    """One table row; an undefined estimate keeps its row with a status and a reason."""
    row = {"coordinate": "ALL", "status": COMPLETE, **place, "metric": metric, **extra}
    if not np.isfinite(estimate):
        return {**row, "status": UNDEFINED, "reason": "ZERO_OR_SINGULAR_SCATTER"}
    row["estimate"] = float(estimate)
    if se is not None and np.isfinite(se):
        row.update(se=float(se), interval="DEGENERATE_NO_INTERVAL")
        if se > 0.0:
            row.update(lo95=float(estimate - Z95 * se), hi95=float(estimate + Z95 * se),
                       interval="WALD_OVER_BASES")
    return row


def vector(place, metric, values, errors, labels):
    """One row per coordinate, labeled by its code column."""
    return [entry(place, metric, value, error, coordinate=str(label))
            for value, error, label in zip(values, errors, labels)]


def magnitude(place, metric, values, errors):
    """Euclidean or Frobenius norm beside the norm expected from sampling error alone."""
    return entry(place, metric, np.sqrt(np.sum(values ** 2)),
                 noise_floor=float(np.sqrt(np.sum(errors ** 2))))


def moment_rows(place, labels, measured):
    """Location, covariance, tail and rank rows of the paired CAL conditions."""
    rows, upper = [], np.triu_indices(len(labels))
    names = [f"{labels[i]}:{labels[j]}" for i, j in zip(*upper)]
    place = {**place, "record": "MOMENT", "role": CAL, "code_scale": RAW_UNIT}
    for name, (column, side) in product(COMPONENTS, enumerate(b03.SIDES)):
        clean, scaled = ({segment: [part[:, column] for part in
                                    measured[stratum].moments[name, segment]]
                          for segment in SEGMENTS} for stratum in STRATA)
        own = {**place, "component": name, "sign": side}
        both = {**own, "condition": PRIVATE_SCALE_X2, "contrast": PAIRED}
        for segment in SEGMENTS:
            shift = base_mean(scaled[segment][0] - clean[segment][0])
            rows.append(magnitude({**both, "segment": segment}, "LOCATION_SHIFT_NORM", *shift))
        both["segment"] = POST
        rows += vector(both, "LOCATION_SHIFT", *shift, labels)
        drift = base_mean(clean[POST][0] - clean[PREFIX][0])
        rows.append(magnitude({**own, "condition": CLEAN, "segment": POST, "contrast": WITHIN},
                              "LOCATION_SHIFT_NORM", *drift))
        pair = scaled[POST] + clean[POST]
        delta, error = jackknife(_delta, *pair)
        if name == RAW or column == 0:
            rows += vector(both, "COVARIANCE_DELTA", delta[upper], error[upper], names)
        rows.append(magnitude(both, "COVARIANCE_DELTA_FROBENIUS", delta, error))
        rows.append(entry(both, "COVARIANCE_DELTA_RELATIVE", *jackknife(_relative, *pair)))
        rows += vector(both, "SD_RATIO", *jackknife(_sd_ratio, *pair), labels)
        for condition, segment, found in (
                (CLEAN, PREFIX, clean), (CLEAN, POST, clean), (PRIVATE_SCALE_X2, POST, scaled)):
            at = {**own, "condition": condition, "segment": segment, "contrast": SINGLE}
            for metric, value, error in zip(RANKS, *jackknife(_ranks, *found[segment])):
                rows.append(entry(at, metric, value, error))
            if segment == POST:
                for metric, function in (("CENTRAL_FOURTH_MOMENT", _fourth),
                                         ("KURTOSIS", _kurtosis)):
                    rows += vector(at, metric, *jackknife(function, *found[segment]), labels)
    for stratum, segment in product(STRATA, SEGMENTS):
        odd, even = (measured[stratum].moments[name, segment][0][:, 0] for name in (ODD, EVEN))
        joint = jackknife(_cross, odd, even, measured[stratum].cross[segment])
        at = {**place, "component": "ODD_BY_EVEN", "sign": b03.SIDES[0], "condition": stratum,
              "segment": segment, "contrast": SINGLE}
        rows.append(magnitude(at, "CROSS_COVARIANCE_FROBENIUS", *joint))
    return rows


def information_rows(place, fit, codes, measured, projected, scores):
    """PRIVILEGED local response and linear-accessible information of both strata."""
    rows = []
    for stratum, name in product(STRATA, COMPONENTS):
        at = {**place, "record": "PRIVILEGED", "component": name, "sign": "BOTH", "role": CAL,
              "condition": stratum, "segment": POST, "contrast": SINGLE, "code_scale": RAW_UNIT,
              "scope": PRIVILEGED_SCOPE}
        score = scores[stratum]
        if score.weights is None:
            rows += [{**at, "metric": metric, "status": UNAVAILABLE, "reason": score.reason}
                     for metric in INFORMATION]
            continue
        # Both signs average to odd * s for raw and odd codes, and to zero for even codes.
        odd = in_units(fit, components(codes[stratum][:, :, ONSET:]))[ODD][:, 0]
        response = np.einsum("btd,bt->bd", odd, projected[stratum]) / odd.shape[1]
        response = response * (name != EVEN)
        rows.append(magnitude(at, "LOCAL_RESPONSE_NORM", *base_mean(response)))
        first, second = (part.mean(axis=1) for part in measured[stratum].moments[name, POST][:2])
        found = jackknife(partial(_information, total=score.information), first, second, response)
        rows += [entry(at, *values) for values in zip(INFORMATION, *found)]
    return rows


def score_rows(place, traces):
    """Predictable variance, direction and unreset increment rows of one scored component."""
    rows, (clean, scaled) = [], (traces[stratum] for stratum in STRATA)
    if not (np.array_equal(clean.level[:, :, :, 0], scaled.level[:, :, :, 0])
            and np.array_equal(clean.direction[:, :, :, 0], scaled.direction[:, :, :, 0])):
        raise ValueError("diagnostics of the common prefix differ between conditions")
    for (stratum, found), (column, side), (part, segment) in product(
            traces.items(), enumerate(b03.SIDES), enumerate(SCORED)):
        if segment == PREFIX and stratum != CLEAN:
            continue
        at = {**place, "record": "SCORE", "sign": side, "condition": stratum, "segment": segment,
              "contrast": SINGLE, "code_scale": OWN_UNIT}
        variance = found.variance[:, column, part].mean(axis=1)
        rows.append(entry(at, "PREDICTABLE_VARIANCE_MEAN", *base_mean(variance)))
        for number, window in enumerate(kernels.WINDOWS):
            here, level = {**at, "window": window}, found.level[:, column, number, part]
            rows += [entry(here, *values) for values in zip(LEVELS, *base_mean(level))]
            direction = base_mean(found.direction[:, column, number, part])
            rows.append(magnitude(here, "DIRECTION_NORM", *direction))
    return rows


def cutoff_rows(place, traces, bases, sealed):
    """CAL cutoffs and their ratio to CLEAN, for base maxima over windows, ticks and signs."""
    maxima, rows, n = {name: found.maxima for name, found in traces.items()}, [], len(bases)
    draws = np.random.default_rng(BOOT_SEED).integers(n, size=(BOOT, n))
    place = {**place, "record": "CUTOFF", "sign": "BOTH", "segment": "ALL",
             "code_scale": OWN_UNIT}
    for alpha, cut in b03.cutoffs(maxima, bases).items():
        if sealed is not None and place["component"] == RAW:
            expected = sealed.cuts[place["view"], kernels.DIAGONAL, alpha]
            l12._match(f"sealed {place['view']} cutoff at {alpha}", cut, expected)
        at, rank = {**place, "alpha": alpha}, round(cut.rank_level * (n + 1))
        found = {**cut.stratum_boundaries, "COMPOSITE": cut.boundary}
        rows += [entry({**at, "condition": name}, "CUTOFF", value)
                 for name, value in found.items()]
        clean, scaled = (np.partition(maxima[name].max(axis=1)[draws], n - rank)[:, n - rank]
                         for name in STRATA)
        drawn = {PRIVATE_SCALE_X2: scaled, "COMPOSITE": np.maximum(clean, scaled)}
        for name, values in drawn.items():
            low, high = np.percentile(values / _positive(clean), (2.5, 97.5))
            rows.append(entry(
                {**at, "condition": name}, "CUTOFF_OVER_CLEAN",
                found[name] / _positive(found[CLEAN]), lo95=low, hi95=high,
                interval="BASE_BOOTSTRAP_PERCENTILE"))
    return rows


def null_rows(view, fits, codes, projected, scores, bases, sealed):
    """Every CAL row of one view; the privileged rows come last and feed nothing."""
    place, raw = {"view": view, "n_base": len(bases)}, fits[RAW]
    measured = {stratum: measure(raw, part) for stratum, part in codes.items()}
    rows = moment_rows(place, np.flatnonzero(raw.reference.active), measured)
    for name, fit in fits.items():
        at, status = {**place, "component": name, "role": CAL}, scoring_status(fit)
        own = {**at, "record": "FIT", "role": NORM, "n_base": b01.KEYS[NORM].n_base}
        sizes = {"N_ACTIVE": fit.reference.active.sum(),
                 "NORM_RANK": fit.spectrum.get("raw_rank", 0)}
        rows += [entry(own, metric, size, status=status) for metric, size in sizes.items()]
        if status != COMPLETE:
            rows.append({**at, "record": "CUTOFF", "metric": "CUTOFF", "status": status,
                         "reason": "COMPONENT_NOT_SCORED"})
            continue
        traces = {stratum: trace(name, fit, part) for stratum, part in codes.items()}
        rows += score_rows(at, traces) + cutoff_rows(at, traces, bases, sealed)
    return rows + information_rows(place, raw, codes, measured, projected, scores)


def null_twins(world, target, manifest, found, codes):
    """Codes of the null twins of an affine view, which must repeat the cached prefix."""
    twins = []
    for base in range(*manifest["base_range"]):
        path = sample_pair(world, target, replicate=base)[0]
        path = r0.apply_stratum(path[None], manifest["stratum"], world.nonlinear)[0]
        twins.append([found.center + (sign * path) @ found.slope for sign in b01.SIGNS])
    twins = np.array(twins)
    gap = np.abs(twins[:, :, :ONSET] - codes[:, :, :ONSET]).max()
    if not gap <= AFFINE_RTOL * np.abs(codes).max():
        raise ValueError(f"null twins miss the cached ALT prefix by {gap:.3g}")
    return twins


def alt_rows(view, fits, alt, found, world, target):
    """Signed mean responses and score diagnostics of one view on the MEAN ALT bases."""
    raw, rows = fits[RAW], []
    labels = np.flatnonzero(raw.reference.active)
    codes = {stratum: np.asarray(cache.arrays[view]) for stratum, cache in alt.items()}
    place = {"view": view, "role": ALT, "n_base": len(codes[CLEAN])}
    for stratum, part in codes.items():
        moments, twin = measure(raw, part).moments, None
        if found.affine:
            twins = null_twins(world, target, alt[stratum].manifest, found, part)
            twin = measure(raw, twins).moments
        for name, (column, side) in product(COMPONENTS, enumerate(b03.SIDES)):
            at = {**place, "record": "RESPONSE", "component": name, "sign": side,
                  "condition": stratum, "segment": POST, "code_scale": RAW_UNIT}
            after, before = (moments[name, segment][0][:, column] for segment in (POST, PREFIX))
            shifts = {WITHIN: (after - before, WITHIN_SCOPE[stratum])}
            if twin is None:
                rows.append({**at, "contrast": MATCHED, "metric": "LOCATION_SHIFT_NORM",
                             "status": UNAVAILABLE,
                             "reason": "VIEW_NOT_AFFINE_AND_NULL_TWIN_CODES_NOT_CACHED"})
            else:
                shifts[MATCHED] = (after - twin[name, POST][0][:, column],
                                   "SAME_BASE_SAME_INNOVATIONS")
            for contrast, (values, scope) in shifts.items():
                here, shift = {**at, "contrast": contrast, "scope": scope}, base_mean(values)
                rows += vector(here, "LOCATION_SHIFT", *shift, labels)
                rows.append(magnitude(here, "LOCATION_SHIFT_NORM", *shift))
    for name, fit in fits.items():
        if scoring_status(fit) == COMPLETE:
            traces = {stratum: trace(name, fit, part) for stratum, part in codes.items()}
            rows += score_rows({**place, "component": name}, traces)
    return rows


def check_seal(sealed, norm, cal, fits):
    """Raise unless NORM, CAL and every raw transform are those of the B03 seal."""
    expected = {
        "lineage": b03.lineage(norm.manifest), "norm": b03.cohort_identity(norm.manifest),
        "cal": {stratum: b03.cohort_identity(cache.manifest) for stratum, cache in cal.items()}}
    for name, value in expected.items():
        l12._match(f"sealed {name}", sealed.body.get(name), b03._plain(value))
    for view, parts in fits.items():
        found = sealed.body["transforms"][view]["transform_sha256"]
        l12._match(f"sealed {view} transform", found,
                   b02.transform_sha256(parts[RAW], b02.DIAGONAL))


def describe(fit):
    """Receipt fields of one component fit."""
    usable = fit.status == COMPLETE
    return {"status": scoring_status(fit), "n_active": int(fit.reference.active.sum()),
            "norm_rank": fit.spectrum.get("raw_rank", 0), "norm_rows_sha256": fit.rows_sha256,
            "transform_sha256": b02.transform_sha256(fit, b02.DIAGONAL) if usable else None}


def run(root, seal=None):
    """(table, receipt) from the NORM, CAL and MEAN ALT caches, opened in that order."""
    sealed = None if seal is None else b03.read_seal(seal)
    world = make_world(e0.SEED, b01.UNIT.world_id)
    target = make_target(world, MEAN, b01.KL)
    norm = b03.open_arrays(root, "norm", b03.read_manifest(root, "norm"))
    check_finite([norm])
    maps, lineage = linear_maps(world, norm), b03.lineage(norm.manifest)
    cohorts = {NORM: reproduce(world, None, {CLEAN: norm}, maps)[0]}
    fits = {view: fit_parts(codes) for view, codes in norm.arrays.items()}
    cal = b03.load_pair(root, CAL, lineage)
    check_finite(cal.values())
    if sealed is not None:
        check_seal(sealed, norm, cal, fits)
    scores = {stratum: location_score(world, target, stratum) for stratum in STRATA}
    cohorts[CAL], projected = reproduce(world, None, cal, maps, scores)
    bases, rows = np.arange(*cal[CLEAN].manifest["base_range"]), []
    for view in b03.VIEWS:
        codes = {stratum: np.asarray(cache.arrays[view]) for stratum, cache in cal.items()}
        rows += null_rows(view, fits[view], codes, projected, scores, bases, sealed)
    alt = b03.load_pair(root, ALT, lineage)
    check_finite(alt.values())
    digest = risk._json_sha256(asdict(target))
    l12._match("ALT target_sha256", alt[CLEAN].manifest["target_sha256"], digest)
    cohorts[ALT] = reproduce(world, target, alt, maps)[0]
    for view in b03.VIEWS:
        rows += alt_rows(view, fits[view], alt, maps[view], world, target)
    shared = {"schema": SCHEMA, "world_id": b01.UNIT.world_id, "init_id": b01.UNIT.init_id}
    table = pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))
    sources = dict(b03.design()["sources"])
    sources[Path(__file__).name] = e0._sha256(Path(__file__).read_bytes())
    receipt = {
        **shared, "scope": "RETROSPECTIVE_EXPLORATORY_ONE_WORLD", "rows": len(table),
        "orientation": "SIGN_PLUS_IS_EVEN_PLUS_ODD_SIGN_MINUS_IS_EVEN_MINUS_ODD",
        "odd_center": "SYNTHETIC_KNOWN_ZERO", "cohorts": cohorts, "lineage": lineage,
        "seal_sha256": None if sealed is None else sealed.sha256,
        "linear_maps": {view: {"norm_odd_share": found.share, "affine": found.affine}
                        for view, found in maps.items()},
        "fits": {view: {name: describe(fit) for name, fit in parts.items()}
                 for view, parts in fits.items()},
        "privileged": {stratum: {"total_information": score.information, "reason": score.reason}
                       for stratum, score in scores.items()},
        "kernel": {"arm": kernels.DIAGONAL, "ia_commit": kernels.IA_COMMIT,
                   "windows": kernels.WINDOWS, "first_tick": kernels.FIRST_TICK},
        "bootstrap": {"draws": BOOT, "seed": BOOT_SEED}, "sources": sources,
        "numpy": np.__version__}
    return table, receipt


def main(argv=None):
    """Publish the table and its receipt from the command line and return the exit status."""
    parser = argparse.ArgumentParser(description="B-PARITY-1 frozen parity diagnostic")
    parser.add_argument("--cache-root", type=Path, required=True,
                        help="local directory of the B01 cohort directories")
    parser.add_argument("--seal", type=Path, help="B03 seal that NORM, CAL and raw must match")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--receipt", type=Path, required=True, help="new JSON receipt path")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.output.resolve() == args.receipt.resolve():
        parser.error("--output and --receipt must differ")
    for path in (args.output, args.receipt):
        e0._check_new(path)
    table, receipt = run(args.cache_root, args.seal)
    digest = e0.publish(table, args.output)
    receipt.update(csv=args.output.name, csv_sha256=digest)
    b03.write_seal(receipt, args.receipt)
    for role, strata in receipt["cohorts"].items():
        for stratum, found in strata.items():
            print(f"{role} {stratum} base_range={found['base_range']} raw digests reproduced "
                  f"input_sha256={found['input_sha256']}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    print(f"{args.receipt} numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

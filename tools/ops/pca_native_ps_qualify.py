import time

import numpy as np
from scipy.optimize import linear_sum_assignment

from experiments.pca_info_online import cp_bounds
from experiments.pca_native_ps_reference import date_mean_mosum


ENTROPY = 2026120901
AXES = 20
PC17, PC21 = 15, 19
NULL_CODES = range(6)
ALT_CODES = range(6, 14)
ROLE_PATH, ROLE_SURR, ROLE_PROFILE = 0, 1, 2
CASE_NAMES = ("iid_gaussian", "elliptic_t7", "garch_t7", "ar_correlated", "scale_change", "covariance_rotation",
              "dense_permanent", "pc17_positive", "pc21_negative", "dense_weak", "pc21_transient",
              "left_boundary", "right_boundary", "opposing_pc17")


def _integer(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"expected an integer: {value!r}")
    return int(value)


def _seed(*key):
    return np.random.SeedSequence(ENTROPY, spawn_key=key)


def generate_case(length, code, seed):
    """Generate one frozen 20-axis synthetic trajectory and its true onsets."""
    length, code = _integer(length), _integer(code)
    if length < 126 or code not in range(len(CASE_NAMES)) or not isinstance(seed, np.random.SeedSequence):
        raise ValueError("unsupported length, model or seed for qualification")
    rng = np.random.Generator(np.random.PCG64(seed))
    midpoint, truth = length // 2, ()
    if code == 2:
        innovations = rng.standard_t(7, (length, AXES)) * np.sqrt(5 / 7)
        z, variance = np.empty_like(innovations), np.ones(AXES)
        for day, innovation in enumerate(innovations):
            z[day] = np.sqrt(variance) * innovation
            variance = 0.04 + 0.08 * z[day] ** 2 + 0.88 * variance
    elif code == 3:
        axis = np.arange(AXES)
        chol = np.linalg.cholesky(0.4 ** np.abs(axis[:, None] - axis[None, :]))
        noise = rng.standard_normal((length, AXES)) @ chol.T
        z = np.empty_like(noise)
        z[0] = noise[0]
        scale = np.sqrt(1 - 0.3 ** 2)
        for day in range(1, length):
            z[day] = 0.3 * z[day - 1] + scale * noise[day]
    else:
        z = rng.standard_normal((length, AXES))
        if code == 1:
            z *= np.sqrt(5 / rng.chisquare(7, length))[:, None]
        elif code == 4:
            z[midpoint:] *= 2
        elif code == 5:
            scale = np.sqrt(np.linspace(0.5, 1.5, AXES))
            z[:midpoint] *= scale
            z[midpoint:] *= scale[::-1]
        elif code in (6, 9):
            z[midpoint:] += (2 if code == 6 else 0.5) / np.sqrt(AXES)
            truth = (midpoint,)
        elif code in (7, 8, 11, 12):
            onset = 21 if code == 11 else length - 21 if code == 12 else midpoint
            positive = code in (7, 11)
            z[onset:, PC17 if positive else PC21] += 2 if positive else -2
            truth = (onset,)
        elif code in (10, 13):
            stop = midpoint + (42 if code == 10 else 20)
            z[midpoint:stop, PC21 if code == 10 else PC17] += 2
            truth = (midpoint, stop)
    if not np.isfinite(z).all():
        raise ValueError("nonfinite qualification trajectory")
    return z, truth


def reduce_null(count, size):
    """Use the registered two-sided Clopper-Pearson decision for one null model."""
    count, size = _integer(count), _integer(size)
    lower, upper = cp_bounds(count, size, 0.025)
    status = "FAIL" if lower > 0.10 else "PASS" if upper <= 0.10 else "INCONCLUSIVE"
    return {"count": count, "size": size, "lower": lower, "upper": upper, "status": status}


def _onsets(values):
    out = np.array([_integer(value) for value in values], dtype=np.int64)
    if np.any(out < 0) or np.any(out[1:] <= out[:-1]):
        raise ValueError("change onsets must be nonnegative and strictly increasing")
    return out


def match_changes(truth, estimates, tolerance):
    """Maximize recovered changes, then minimize total error within the fixed tolerance."""
    truth, estimates, tolerance = _onsets(truth), _onsets(estimates), _integer(tolerance)
    if tolerance < 0:
        raise ValueError("localization tolerance must be nonnegative")
    distances = np.abs(truth[:, None] - estimates)
    penalty = (len(truth) + 1) * (tolerance + 1)
    truth_match, est_match = linear_sum_assignment(np.where(distances <= tolerance, distances, penalty))
    chosen = distances[truth_match, est_match]
    errors = chosen[chosen <= tolerance].tolist()
    return {"errors": errors, "recovered": len(errors), "false_events": len(estimates) - len(errors)}


def _recipe(cfg):
    q, reference = cfg["qualification"], cfg["reference"]
    paths = q["null_paths_per_model"]
    given = (q["seed"], q["null_models"], q["alt_models"], q["alt_paths_per_model"], q["false_event_limit"],
             q["exact_ci_coverage"], q["exact_ci_method"], q["on_fail"], q["on_inconclusive"], paths,
             tuple(reference["mosum_bandwidths"]), reference["variance_floor"], reference["surrogates"],
             reference["block"], reference["strict_sorted_index"], reference["exclusion_radius"])
    required = (ENTROPY, 6, 8, 12, 0.10, 0.95, "clopper_pearson", "CLOSED", "CLOSED", {941: 320, 2495: 320},
                (21, 42, 63), 0.1, 399, 10, 389, 20)
    if given != required or cfg["allow_real_input"] is not False or cfg["latest_date"] != "2019-12-31":
        raise ValueError("configuration differs from the frozen qualification")
    return q, reference, paths


def _dates(length):
    return np.busday_offset(np.datetime64("2019-12-31"), np.arange(1 - length, 1))


def run_cohort(cfg, length, code):
    """Yield the registered per-path rows for exactly one complete cohort."""
    q, reference, paths = _recipe(cfg)
    length, code = _integer(length), _integer(code)
    if length not in paths or code not in range(len(CASE_NAMES)):
        raise ValueError("cohort outside the frozen qualification")
    dates = _dates(length)
    size = paths[length] if code in NULL_CODES else q["alt_paths_per_model"]
    for replicate in range(size):
        z, truth = generate_case(length, code, _seed(ROLE_PATH, length, code, replicate))
        result = date_mean_mosum(z, dates, reference, _seed(ROLE_SURR, length, code, replicate))
        found = tuple(event["index"] for event in result["events"])
        row = {"length": length, "code": code, "replicate": replicate, "n_events": len(found),
               "onsets": list(found), "n_truth": len(truth), "truth": list(truth)}
        if code in ALT_CODES:
            row.update(match_changes(truth, found, reference["exclusion_radius"]))
        yield row


def reduce_cohort(cfg, length, code, rows):
    """Summarize a complete cohort with fixed denominators and descriptive localization."""
    q, _, paths = _recipe(cfg)
    size = paths[length] if code in NULL_CODES else q["alt_paths_per_model"]
    if [row["replicate"] for row in rows] != list(range(size)) or any(
            (row["length"], row["code"]) != (length, code) for row in rows):
        raise ValueError("incomplete or foreign cohort")
    result = {"length": length, "code": code, "model": CASE_NAMES[code]}
    if code in NULL_CODES:
        return {**result, **reduce_null(sum(row["n_events"] > 0 for row in rows), size)}
    errors = [value for row in rows for value in row["errors"]]
    truth, recovered = sum(row["n_truth"] for row in rows), sum(row["recovered"] for row in rows)
    return {**result, "status": "DESCRIPTIVE", "size": size, "truth_events": truth, "recovered": recovered,
            "recovery_rate": recovered / truth, "median_abs_error": float(np.median(errors)) if errors else None,
            "p90_abs_error": float(np.quantile(errors, 0.9)) if errors else None,
            "false_events": sum(row["false_events"] for row in rows)}


def profile_campaign(cfg):
    """Time one complete surrogate calculation per length in the disjoint profile namespace."""
    q, reference, paths = _recipe(cfg)
    rows = []
    for length, count in sorted(paths.items()):
        cpu, wall = time.process_time(), time.perf_counter()
        z, _ = generate_case(length, 0, _seed(ROLE_PROFILE, length, 0, 0))
        fitted = date_mean_mosum(z, _dates(length), reference, _seed(ROLE_PROFILE, length, 0, 1))
        paths_count = q["null_models"] * count + q["alt_models"] * q["alt_paths_per_model"]
        rows.append({"length": length, "path_cpu_s": time.process_time() - cpu,
                     "path_wall_s": time.perf_counter() - wall, "campaign_paths": paths_count,
                     "onsets": [event["index"] for event in fitted["events"]]})
    projected_cpu = sum(row["path_cpu_s"] * row["campaign_paths"] for row in rows)
    projected_wall = sum(row["path_wall_s"] * row["campaign_paths"] for row in rows)
    return {"per_length": rows, "projected_cpu_s": projected_cpu, "projected_wall_s": projected_wall,
            "projected_cpu_with_margin_s": 1.5 * projected_cpu, "projected_wall_with_margin_s": 1.5 * projected_wall}

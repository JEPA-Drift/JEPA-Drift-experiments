"""DEC28 IA F28-I01: empirical epoch operating points of the accepted C08 kernel beside one Page moment control.

Source: independent N(0, I8) rows; coordinate zero alone changes on days 126..189, in mean or in variance.
Arms: the unchanged C08 author maximum, and one bilateral Page maximum over standardized values and squares minus one.
Clock: 375 calendar days; every arm reads monitor rows from day 65, and path index i is calendar day i + 1.
Order: DEV profile, review, FIT, CAL cutoffs, HOLD risk, then ALT. Each table is saved before the next role is drawn.
Scope: empirical epoch risk given one realized FIT under independent rows; no run-length or dependence claim.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import inspect
import json
import math
import platform
import subprocess
import sys
import time
import tracemalloc
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec27_ia_c17 as c17
from experiments.audit_shape_runner import mean_interval
from experiments.dec26_ia_i09 import rate
from experiments.dec27_ia_c16 import peak_rss_mib, write_json
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START, first_hit
from experiments.pca_info_direction_run import LENGTH, ONSET, day_counts, path_maxima, strict_first_hit
from jepadrift.monitors.cusum import cusum_trajectory_vec
from jepadrift.monitors.online_kernel_cusum import KernelCusumFit, fit_kernel_cusum, score_kernel_cusum
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

TASK, SEED, NAMESPACE = "F28-I01", 2026122801, 0x463238
C08_COMMIT = "c4917839d50863d80a2a514235211bbc5f2095e4"
C08_FILES = ("jepadrift/monitors/online_kernel_cusum.py", "jepadrift/monitors/online_kernel_cusum.LICENSE")
REPO = Path(__file__).resolve().parents[1]
ROLES = MappingProxyType({
    "DEV_FIT": 1, "DEV_NULL": 2, "DEV_ALT": 3, "FIT": 4, "CAL": 5, "HOLD": 6, "ALT": 7})
SIZES = MappingProxyType({"DEV": 16, "CAL": 512, "HOLD": 1024, "ALT": 128})
WORKLOADS = MappingProxyType({"CAL": "DEV_NULL", "HOLD": "DEV_NULL", "ALT": "DEV_ALT"})
K, FIT_ROWS, AXIS, ALPHA, BATCH_BASES, REPEATS = 8, 128, 0, 0.05, 16, 3
LAST_STEP_DAY, CAP = c17.LAST_STEP_DAY, c17.EPISODE_DAYS
BLOCK_SIZES, REFERENCE_BLOCKS, FALLBACK_BLOCKS = (4, 8, 16), 3, 1
RAW_DRIFT, SQUARE_DRIFT, STORAGE_ROWS = 0.125, 0.25, (128, 256, 512)
LOCATION, SHAPE, BOTH = "LOCATION", "SHAPE", "BOTH"
CELLS = MappingProxyType({
    (LOCATION, "PLUS"): (0.5, 1.0), (LOCATION, "MINUS"): (-0.5, 1.0),
    (SHAPE, "PLUS"): (0.0, 2.0), (SHAPE, "MINUS"): (0.0, 0.5)})
KERNEL, MOMENT = "C08_AUTHOR_MAXIMUM", "PAGE_MOMENT_MAXIMUM"
UNITS = MappingProxyType({
    KERNEL: "RBF U-STATISTIC OVER ITS AUTHOR STANDARD DEVIATION, MAXIMUM OVER BLOCK SIZES; DIMENSIONLESS",
    MOMENT: "CUMULATED FIT-STANDARDIZED VALUE OR SQUARE MINUS ONE, LESS ITS DAILY DRIFT; UNWEIGHTED MAXIMUM"})
VARIANCE_REFUSAL = "the author variance estimate is not strictly positive on this FIT"
ACCEPTED, REFUSED = "ACCEPTED", "REFUSED"
FALLBACK_WITNESS, FAILED_WITNESS = "THREE_BLOCKS_INVALID_ONE_BLOCK_VALID", "BOTH_BLOCK_BUDGETS_INVALID"
WITNESS_RUNS = (10, 10, 21, 44, 21, 9, 12, 1)
PROFILE_COMPLETE, PILOT_COMPLETE, MATCH = "PROFILE_COMPLETE", "PILOT_COMPLETE", "MATCH"
SCOPE = "EMPIRICAL_EPOCH_CONDITIONAL_ON_THE_REALIZED_FIT"
REUSED = (fit_kernel_cusum, cusum_trajectory_vec, strict_cutoff, strict_first_hit, first_hit, c17.base_values,
          mean_interval, rate, wilson, save_fair_csv, peak_rss_mib)


@dataclass(frozen=True, eq=False)
class Frozen:
    """State fixed on one FIT before any monitored row: the C08 fit and the (K,) moment centers and scales."""
    kernel: KernelCusumFit
    center: np.ndarray
    scale: np.ndarray


def digest(data):
    """SHA-256 hex digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def generator(role, base):
    """Generator of one role and base; no target, sign, arm or batch enters the key."""
    return np.random.default_rng(np.random.SeedSequence([SEED, NAMESPACE], spawn_key=(ROLES[role], base)))


def fit_rows(role, n=FIT_ROWS):
    """(n, K) standard normal FIT rows of one FIT role, always base 0; performance never selects them."""
    return generator(role, 0).standard_normal((n, K))


def draw(role, bases):
    """(cells, B, LENGTH, K) rows: one null cell, or every ALT cell built from the same innovations of its base."""
    noise = np.stack([generator(role, base).standard_normal((LENGTH, K)) for base in bases])
    if not role.endswith("ALT"):
        return noise[None]
    rows = np.stack([noise] * len(CELLS))
    for path, (mean, variance) in zip(rows, CELLS.values()):
        step = path[:, ONSET - 1:LAST_STEP_DAY, AXIS]
        step[...] = mean + math.sqrt(variance) * step
    return rows


def state_columns(kernel, n):
    """Frozen scales, reference rows, active memory and FIT pair storage of one accepted C08 state on n rows."""
    count, width, dimension = kernel.blocks.shape
    pairs = n * (n - 1) // 2
    return dict(
        bandwidth=kernel.bandwidth, bandwidth_source=kernel.bandwidth_source,
        **{f"variance_b{size}": float(value) for size, value in zip(kernel.block_sizes, kernel.variance)},
        reference_rows=count * width, warm_start_rows=len(kernel.warm_start), active_memory_days=width,
        active_state_floats=(count + 1) * width * dimension + (2 * count + 1) * width * width,
        first_day_without_warm_start=SCORE_START + width - 1, fit_pairs=pairs, fit_pair_bytes=8 * pairs,
        fit_peak_bytes_estimate=24 * pairs)


def fit_kernel(rows):
    """(C08 state or None, attempts): three blocks, then one block on the same rows only after a variance refusal."""
    attempts = []
    for blocks in (REFERENCE_BLOCKS, FALLBACK_BLOCKS):
        attempt = dict(attempt=len(attempts) + 1, n_fit=len(rows), reference_blocks=blocks)
        try:
            kernel = fit_kernel_cusum(rows, block_sizes=BLOCK_SIZES, reference_blocks=blocks)
        except ValueError as error:
            attempts.append(dict(attempt, disposition=REFUSED, reason=str(error)))
            if str(error) != VARIANCE_REFUSAL:
                break
        else:
            attempts.append(dict(attempt, disposition=ACCEPTED, reason="NONE", **state_columns(kernel, len(rows))))
            return kernel, attempts
    return None, attempts


def freeze(role):
    """(Frozen or None, FIT table) of the single FIT of one role, with its row digest and process peak memory."""
    before, rows = peak_rss_mib(), fit_rows(role)
    kernel, attempts = fit_kernel(rows)
    shared = dict(role=role, fit_sha256=digest(rows.tobytes()), peak_rss_mib_before=before,
                  peak_rss_mib_after=peak_rss_mib())
    frozen = None if kernel is None else Frozen(kernel, rows.mean(axis=0), rows.std(axis=0))
    return frozen, [dict(shared, **attempt) for attempt in attempts]


def kernel_path(frozen, rows):
    """(B, LENGTH) unchanged C08 author maxima of rows (B, LENGTH, K) read from day 65; zero before that day."""
    path = np.zeros(rows.shape[:2])
    for scores, monitor in zip(path, rows[:, SCORE_START - 1:]):
        scores[SCORE_START - 1:] = score_kernel_cusum(frozen.kernel, monitor)[0]
    return path


def moment_path(frozen, rows):
    """(B, LENGTH) largest one-sided Page state over both signs, both moments and all coordinates from day 65."""
    value = np.moveaxis((rows[:, SCORE_START - 1:] - frozen.center) / frozen.scale, 1, 2)
    streams = ((value, RAW_DRIFT), (value * value - 1.0, SQUARE_DRIFT))
    states = [cusum_trajectory_vec(sign * stream, drift) for stream, drift in streams for sign in (1.0, -1.0)]
    path = np.zeros(rows.shape[:2])
    path[:, SCORE_START - 1:] = np.maximum.reduce(states).max(axis=1)
    return path


ARMS = MappingProxyType({KERNEL: kernel_path, MOMENT: moment_path})


def maxima(arm, path):
    """CAL reading: (B,) complete-path maxima over days 65..375."""
    return path_maxima(path)


def hits_at(cuts):
    """HOLD and ALT reading: (B,) first day strictly above the frozen cutoff of the arm, else -1."""
    return lambda arm, path: strict_first_hit(path, cuts[arm])


def cohort(role, n, frozen, read):
    """({arm: (cells, n) values of read(arm, path)}, cost row); all arms and cells share the rows of each base."""
    begun, parts = time.perf_counter(), {arm: [] for arm in ARMS}
    seconds = dict.fromkeys(("DRAW", *ARMS), 0.0)
    for start in range(0, n, BATCH_BASES):
        mark = time.perf_counter()
        cells = draw(role, range(start, min(start + BATCH_BASES, n)))
        seconds["DRAW"] += time.perf_counter() - mark
        for arm, score in ARMS.items():
            mark = time.perf_counter()
            parts[arm].append(np.stack([read(arm, score(frozen, rows)) for rows in cells]))
            seconds[arm] += time.perf_counter() - mark
    values = {arm: np.concatenate(blocks, axis=1) for arm, blocks in parts.items()}
    return values, dict(
        role=role, n_base=n, n_paths=n * len(cells), seconds=time.perf_counter() - begun,
        **{f"{name.lower()}_seconds": value for name, value in seconds.items()}, process_peak_rss_mib=peak_rss_mib())


def identity(arm, cuts):
    """Arm, score unit, alarm rule and frozen cutoff carried by every result row."""
    return dict(arm=arm, score_unit=UNITS[arm], nominal_alpha=ALPHA, alarm="FIRST_STRICT_GT", cutoff=cuts[arm])


def calibration_rows(fitted, peaks):
    """One CAL row per arm: strict rank cutoff of its complete-path maxima and the maxima above or at it."""
    rows, cuts = [], {arm: cutoff for arm, (cutoff, _) in fitted.items()}
    for arm, (cutoff, rank) in fitted.items():
        values = peaks[arm][0]
        rows.append(dict(
            identity(arm, cuts), n_cal=values.size, rank_k=rank, attainable=rank <= values.size,
            cal_events=int((values > cutoff).sum()), cal_at_cutoff=int((values == cutoff).sum()),
            cal_median=float(np.median(values)), cal_largest=float(values.max()), scope=SCOPE))
    return rows


def hold_rows(cuts, hold):
    """One HOLD row per arm: attained risk over days 65..375, prealarms and the first-hit partition."""
    rows = []
    for arm, (days,) in hold.items():
        category, _ = c17.episode_endpoint(days)
        rows.append(dict(
            identity(arm, cuts), n_base=days.size, **rate("hold_risk", (days > 0).sum(), days.size),
            **rate("prealarm", (category == "PRE_ONSET").sum(), days.size), **day_counts(category), scope=SCOPE))
    return rows


def attained(table):
    """{arm: its own HOLD events, denominator, risk and Wilson limits}."""
    return {row["arm"]: {name: value for name, value in row.items() if name.startswith("hold_risk_")} for row in table}


def groups(hits):
    """[(target, sign, change, (signs, n) days)]: the null cell, or each target by sign and over both signs."""
    if len(hits) == 1:
        return [(c17.NO_STEP, c17.NO_STEP, "NONE", hits)]
    cells = [(target, sign, f"MEAN {mean:+g}, VARIANCE {variance:g}", hits[i:i + 1])
             for i, ((target, sign), (mean, variance)) in enumerate(CELLS.items())]
    return cells + [(target, BOTH, "BOTH SIGNS, AVERAGED WITHIN BASE", hits[i:i + 2])
                    for i, target in ((0, LOCATION), (2, SHAPE))]


def outcome_rows(cuts, alt, risk):
    """One ALT row per arm, target and sign group; capped loss and useful-conditional delay stay separate."""
    rows = []
    for arm, hits in alt.items():
        for target, sign, change, days in groups(hits):
            category, loss = c17.episode_endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                identity(arm, cuts), **risk[arm], target=target, sign=sign, change=change, n_base=days.shape[1],
                n_paths=days.size, **day_counts(category), **{
                    f"{outcome.lower()}_{name}": value for outcome, values in c17.base_values(target, days).items()
                    for name, value in mean_interval(values).items()},
                conditional_delay_n=int(useful.sum()),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan, scope=SCOPE))
    return rows


def paired_rows(role, hits, risk):
    """Per-base kernel minus moment differences by target and sign group, beside the HOLD risk of each arm."""
    rows = []
    for (target, sign, change, own), (*_, other) in zip(groups(hits[KERNEL]), groups(hits[MOMENT])):
        left, right = c17.base_values(target, own), c17.base_values(target, other)
        for outcome in left:
            difference = left[outcome] - right[outcome]
            rows.append(dict(
                role=role, arm=KERNEL, reference_arm=MOMENT, target=target, sign=sign, change=change, outcome=outcome,
                n_base=difference.size, n_arm_larger=int((difference > 0).sum()),
                n_reference_larger=int((difference < 0).sum()), **mean_interval(difference),
                **{f"arm_{name}": value for name, value in risk[KERNEL].items()},
                **{f"reference_{name}": value for name, value in risk[MOMENT].items()},
                interval="NORMAL_95_OVER_BASES_GIVEN_FIT_AND_CUTOFFS", comparison="NOT_MATCHED_RISK", scope=SCOPE))
    return rows


def run_pilot(save):
    """(result, READY body or None): freeze FIT, save CAL and HOLD, and only then draw the paired ALT bases."""
    frozen, table = freeze("FIT")
    save("FIT", table)
    if frozen is None:
        return dict(status="PILOT_FAILED_CLOSED_INVALID_FIT", reason=table[-1]["reason"]), None
    peaks, cal_cost = cohort("CAL", SIZES["CAL"], frozen, maxima)
    fitted = {arm: strict_cutoff(values[0], ALPHA) for arm, values in peaks.items()}
    cuts = MappingProxyType({arm: cutoff for arm, (cutoff, _) in fitted.items()})
    save("CALIBRATION", calibration_rows(fitted, peaks))
    hold, hold_cost = cohort("HOLD", SIZES["HOLD"], frozen, hits_at(cuts))
    hold_table = hold_rows(cuts, hold)
    risk = attained(hold_table)
    save("HOLD", hold_table)
    save("HOLD_PAIRED", paired_rows("HOLD", hold, risk))
    alt, alt_cost = cohort("ALT", SIZES["ALT"], frozen, hits_at(cuts))
    save("OUTCOMES", outcome_rows(cuts, alt, risk))
    save("PAIRED", paired_rows("ALT", alt, risk))
    save("COST", [cal_cost, hold_cost, alt_cost])
    body = ready_body(frozen, cuts, risk, table[0]["fit_sha256"])
    return dict(status=PILOT_COMPLETE, reference_blocks=len(frozen.kernel.blocks)), body


def ready_body(frozen, cuts, risk, fit_sha256):
    """Typed consumption record for L4: calls, arrays, preprocessing, clock, frozen values and limits."""
    kernel, module = frozen.kernel, fit_kernel_cusum.__module__
    array = dict(type="numpy.ndarray", dtype="float64")
    return dict(
        status="READY", task=TASK, consumer="L4", data="SYNTHETIC_ONLY", scope=SCOPE,
        calls=dict(
            fit=f"{module}.fit_kernel_cusum", score=f"{module}.score_kernel_cusum",
            fit_arguments=dict(block_sizes=BLOCK_SIZES, reference_blocks=len(kernel.blocks), bandwidth=None)),
        inputs=dict(
            fit=dict(array, shape=[FIT_ROWS, K], rows="INDEPENDENT CLEAN FIT ROWS IN TIME ORDER"),
            monitor=dict(array, shape=["T", K], rows=f"ONE ROW PER DAY FROM DAY {SCORE_START}, WITHOUT GAPS")),
        outputs=[
            dict(array, index=0, name="author_maximum", shape=["T"], unit=UNITS[KERNEL], use="ALARM SCORE HERE"),
            dict(array, index=1, name="last_block_size_statistic", shape=["T"], use="NOT USED HERE")],
        preprocessing={
            KERNEL: "NONE; FIT AND MONITOR ROWS SHARE THE SAME RAW UNITS",
            MOMENT: "(X - MOMENT_CENTER) / MOMENT_SCALE, AND ITS SQUARE MINUS ONE"},
        clock=dict(
            output_index_0_is_day=SCORE_START, horizon=LENGTH, access="FIT AND MONITOR ROWS THROUGH THE SCORED DAY",
            warm_start=f"SCORES BEFORE DAY {SCORE_START + max(BLOCK_SIZES) - 1} STILL READ CLEAN FIT ROWS",
            alarm="FIRST DAY WITH SCORE STRICTLY ABOVE THE CUTOFF", reset="NONE"),
        frozen=dict(
            bandwidth=kernel.bandwidth, bandwidth_source=kernel.bandwidth_source, variance=kernel.variance.tolist(),
            moment_center=frozen.center.tolist(), moment_scale=frozen.scale.tolist(), cutoffs=dict(cuts),
            moment_drifts=dict(raw=RAW_DRIFT, square=SQUARE_DRIFT),
            fit_key=dict(entropy=[SEED, NAMESPACE], spawn_key=[ROLES["FIT"], 0]), fit_sha256=fit_sha256),
        hold_risk=risk,
        limits="CUTOFFS HOLD FOR THIS FIT, K, HORIZON AND INDEPENDENT NULL; ANOTHER STREAM NEEDS ITS OWN FIT AND CAL")


def witnesses():
    """{name: (FIT_ROWS, K) deterministic DEV rows} on two points of coordinate zero; no random row is used."""
    points = {FALLBACK_WITNESS: np.repeat([0, 1] * 4, WITNESS_RUNS), FAILED_WITNESS: np.arange(FIT_ROWS) % 2}
    return {name: point[:, None] * np.eye(1, K, AXIS) for name, point in points.items()}


def witness_rows():
    """Every fit attempt on the prespecified invalid-variance witnesses, with the final disposition of each."""
    rows = []
    for name, points in witnesses().items():
        kernel, attempts = fit_kernel(points)
        final = REFUSED if kernel is None else ACCEPTED
        rows += [dict(source="DEV_ONLY_DETERMINISTIC", witness=name, final=final, **attempt) for attempt in attempts]
    return rows


def storage_rows():
    """Traced peak allocation of DEV fits at growing FIT sizes beside the quadratic estimate and process memory."""
    rows = []
    for n in STORAGE_ROWS:
        values, before, pairs = fit_rows("DEV_FIT", n), peak_rss_mib(), n * (n - 1) // 2
        tracemalloc.start()
        _, attempts = fit_kernel(values)
        traced = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        rows.append(dict(
            role="DEV_FIT", n_fit=n, used_by_design=n == FIT_ROWS, disposition=attempts[-1]["disposition"],
            fit_pairs=pairs, fit_pair_bytes=8 * pairs, fit_peak_bytes_estimate=24 * pairs, traced_peak_bytes=traced,
            peak_rss_mib_before=before, peak_rss_mib_after=peak_rss_mib()))
    return rows


def profile(save):
    """Witnesses, storage and timed CAL, HOLD and ALT workloads on DEV roles only; every DEV score is discarded."""
    save("WITNESS", witness_rows())
    frozen, table = freeze("DEV_FIT")
    save("DEV_FIT", table)
    if frozen is None:
        return dict(status="PROFILE_FAILED_CLOSED_INVALID_DEV_FIT", reason=table[-1]["reason"])
    peaks, _ = cohort("DEV_NULL", SIZES["DEV"], frozen, maxima)
    hits = hits_at({arm: float(values.max()) for arm, values in peaks.items()})
    readers = dict(CAL=maxima, HOLD=hits, ALT=hits)
    timings = [dict(cohort(role, SIZES["DEV"], frozen, readers[workload])[1], workload=workload, repeat=repeat)
               for repeat, (workload, role) in product(range(REPEATS), WORKLOADS.items())]
    projected = projection(timings)
    save("PROFILE", timings)
    save("PROJECTION", projected)
    save("STORAGE", storage_rows())
    seconds = {row["workload"]: row["projected_seconds"] for row in projected}
    return dict(status=PROFILE_COMPLETE, projected_seconds_by_workload=seconds, projected_seconds=sum(seconds.values()))


def projection(timings):
    """Separate projected seconds of CAL, HOLD and ALT, each at its own slowest DEV cost per base."""
    rows = []
    for workload, role in WORKLOADS.items():
        own, n = [row for row in timings if row["workload"] == workload], SIZES[workload]
        cost = max(row["seconds"] / row["n_base"] for row in own)
        rows.append(dict(
            workload=workload, probe_role=role, n_base=n, n_paths=n * own[0]["n_paths"] // own[0]["n_base"],
            dev_seconds_per_base=cost, projected_seconds=cost * n,
            largest_process_peak_rss_mib=max(row["process_peak_rss_mib"] or math.nan for row in own)))
    return rows


def committed_sources():
    """MATCH if the C08 module and notice equal the pinned commit byte for byte, else MISMATCH or UNAVAILABLE."""
    for name in C08_FILES:
        try:
            found = subprocess.run(["git", "-C", str(REPO), "show", f"{C08_COMMIT}:{name}"], capture_output=True)
        except OSError:
            return "UNAVAILABLE"
        if found.returncode:
            return "UNAVAILABLE"
        if found.stdout != (REPO / name).read_bytes():
            return "MISMATCH"
    return MATCH


def source_digests():
    """{repository path: SHA-256} of this module, the C08 module and notice, and the files of the reused helpers."""
    paths = {Path(__file__).resolve(), *(REPO / name for name in C08_FILES)}
    paths |= {Path(inspect.getsourcefile(helper)).resolve() for helper in REUSED}
    return {path.relative_to(REPO).as_posix(): digest(path.read_bytes()) for path in sorted(paths)}


def design():
    """JSON-ready plan fixed before any draw; its digest, sources included, must match between DEV and the pilot."""
    return dict(
        task=TASK, seed=SEED, namespace=NAMESPACE, roles=dict(ROLES), sizes=dict(SIZES), batch_bases=BATCH_BASES,
        repeats=REPEATS, key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, BASE)); ROLE CODES FROM 1",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        c08=dict(commit=C08_COMMIT, files=C08_FILES), source_sha256=source_digests(),
        data=dict(source="SYNTHETIC_ONLY", null=f"INDEPENDENT N(0, I{K}) ROWS", fit_rows=FIT_ROWS, coordinate=AXIS),
        cells=[dict(target=target, sign=sign, mean=mean, variance=variance, days=(ONSET, LAST_STEP_DAY))
               for (target, sign), (mean, variance) in CELLS.items()],
        pairing="ALL CELLS AND ARMS OF A BASE SHARE ITS INNOVATIONS; ITS CELLS SHARE THEIR PREALARMS",
        access="A SCORE READS THE FROZEN FIT STATE AND ROWS FROM DAY 65; NO TARGET, SIGN, ONSET OR OFFSET",
        kernel=dict(
            arm=KERNEL, block_sizes=BLOCK_SIZES, reference_blocks=REFERENCE_BLOCKS, fallback_blocks=FALLBACK_BLOCKS,
            bandwidth="FIT MEDIAN", fallback="AFTER A VARIANCE REFUSAL ONLY, SAME ROWS, BEFORE CAL; ELSE FAIL CLOSED",
            storage="FIT MEDIAN HOLDS N(N - 1) / 2 DISTANCES; PEAK ESTIMATE IS THREE FLOAT64 COPIES"),
        moment=dict(
            arm=MOMENT, center="FIT MEAN", scale="FIT SD, DIVISOR N", raw_drift=RAW_DRIFT, square_drift=SQUARE_DRIFT,
            state_floats=4 * K, memory="PAGE STATES SINCE DAY 65, NO FIXED WINDOW",
            reduction="UNWEIGHTED MAXIMUM OVER SIGNS, MOMENTS AND COORDINATES"),
        units=dict(UNITS), witnesses=dict(names=(FALLBACK_WITNESS, FAILED_WITNESS), runs=WITNESS_RUNS),
        clock=dict(horizon=LENGTH, first_input=SCORE_START, useful=(ONSET, LAST_STEP_DAY), cap=CAP,
                   loss="DAY - 125 FOR A USEFUL FIRST HIT, ELSE THE CAP", onset_reset=False),
        calibration=dict(alpha=ALPHA, rule="STRICT CUTOFF AT RANK CEIL((N + 1)(1 - ALPHA)) OF COMPLETE-PATH MAXIMA"),
        uncertainty="WILSON 95 FOR HOLD RATES; NORMAL 95 OVER BASES AFTER AVERAGING SIGNS; NO MULTIPLICITY CORRECTION",
        order=("DESIGN", "DEV", "REVIEW", "FIT", "CAL", "HOLD", "ALT"), scope=SCOPE)


def fingerprint():
    """SHA-256 of the canonical design, which already holds the digests of its sources."""
    return digest(json.dumps(design(), sort_keys=True).encode())


def file_digests(directory):
    """{file name: SHA-256} of the files of one output directory."""
    return {path.name: digest(path.read_bytes()) for path in sorted(directory.iterdir()) if path.is_file()}


def profile_refusal(path, reviewed_sha256, elapsed, ceiling):
    """Reason to refuse the pilot before any draw, or None for the reviewed, intact, matching and affordable profile."""
    data = path.read_bytes() if path.is_file() else b""
    if digest(data) != reviewed_sha256:
        return "NOT_THE_REVIEWED_DEV_PROFILE"
    record = json.loads(data)
    if record.get("status") != PROFILE_COMPLETE:
        return "NO_COMPLETE_DEV_PROFILE"
    if record["fingerprint"] != fingerprint():
        return "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE"
    found = file_digests(path.parent)
    if any(found.get(name) != value for name, value in record["files"].items()):
        return "DEV_PROFILE_TABLES_ALTERED"
    if committed_sources() != MATCH:
        return "C08_FILES_NOT_VERIFIED_AT_THE_PINNED_COMMIT"
    return None if elapsed + record["projected_seconds"] <= ceiling else "PROJECTION_ABOVE_CEILING"


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when a stage is refused or fails closed."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I01 empirical operating points of the C08 kernel.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True)
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--profile", type=Path, help="pilot only: RUN.json of the reviewed DEV profile")
    parser.add_argument("--profile-sha256", help="pilot only: SHA-256 of the RUN.json that was reviewed")
    parser.add_argument("--ceiling-seconds", type=float, help="pilot only: largest elapsed plus projected seconds")
    args = parser.parse_args(argv)
    pilot, gate = args.stage == "pilot", (args.profile, args.profile_sha256, args.ceiling_seconds)
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if any((value is not None) != pilot for value in gate):
        parser.error("a pilot needs --profile, --profile-sha256 and --ceiling-seconds; a profile takes none of them")
    if pilot and not 0.0 < args.ceiling_seconds < math.inf:
        parser.error("--ceiling-seconds must be finite and positive")
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", design())
    record = dict(task=TASK, stage=args.stage, fingerprint=fingerprint(), c08_commit=C08_COMMIT,
                  c08_commit_check=committed_sources())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if pilot:
        elapsed = time.perf_counter() - start
        refusal = profile_refusal(args.profile, args.profile_sha256, elapsed, args.ceiling_seconds)
        record.update(status="PILOT_REFUSED", refusal=refusal, profile_sha256=args.profile_sha256,
                      ceiling_seconds=args.ceiling_seconds)
        if refusal is None:
            result, ready = run_pilot(save)
            record.update(result)
            if ready is not None:
                lineage = dict(
                    c08_commit=C08_COMMIT, design_fingerprint=record["fingerprint"], source_sha256=source_digests(),
                    profile_sha256=args.profile_sha256, files=file_digests(args.output))
                write_json(args.output / "READY.json", dict(ready, lineage=lineage))
    else:
        record.update(profile(save))
    record.update(files=file_digests(args.output), elapsed_seconds=time.perf_counter() - start,
                  process_peak_rss_mib=peak_rss_mib())
    write_json(args.output / "RUN.json", record)
    print(f"{record['status']}: {args.output / 'RUN.json'} sha256 {digest((args.output / 'RUN.json').read_bytes())}")
    return 0 if record["status"] in (PROFILE_COMPLETE, PILOT_COMPLETE) else 3


if __name__ == "__main__":
    raise SystemExit(main())

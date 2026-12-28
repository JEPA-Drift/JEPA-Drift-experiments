"""DEC28 IA F28-I02: equal-moment innovation target and IID cutoff transport for the accepted F28-I01 scores.

Source: stationary Gaussian AR(1) rows at K8, coefficient 0.4, unit marginal variance, independent coordinates.
Scores: the F28-I01 kernel and Page moment paths on their accepted FIT, read on marginal-scale rows, never whitened.
Primary: strict cutoffs of 512 full-path maxima under the same Gaussian AR law, frozen before HOLD and ALT.
Stress: the published F28-I01 IID cutoffs on the same AR scores, descriptive there, with one fresh IID HOLD check.
Target: coordinate-zero AR innovations on days 126..189 become a symmetric Gaussian scale mixture. The mean and the
covariance of the whole path stay those of the null; the fourth moment does not. Location and variance controls stay
F28-I01 observation pulses on the AR background.
Order: DEV profile, review, accepted FIT, AR CAL, both HOLD cohorts, then ALT. Each table precedes the next stage.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import io
import json
import math
import platform
import subprocess
import sys
import time
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec27_ia_c17 as c17
from experiments import dec28_ia_f28_i01 as i01
from experiments.audit_shape_runner import mean_interval
from experiments.dec26_ia_i09 import rate
from experiments.dec27_ia_c16 import peak_rss_mib, write_json
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import LENGTH, ONSET, day_counts
from jepadrift.pipelines import save_fair_csv

TASK, SEED, NAMESPACE, REPO = "F28-I02", 2026122802, 0x46323832, i01.REPO
PILOT_COMMIT = "65ef1e8daee819a2f7f8ee72fb5ba50f89abe2c4"
ACCEPTED_DIR, RUNNER = "results/dec28_ia/f28_i01_c08_pilot", "experiments/dec28_ia_f28_i01.py"
ACCEPTED_SHA256 = MappingProxyType({
    "CALIBRATION.csv": "7f0654856c4fe017fab9c9cee15e0b2dac674e83bfc14e20b26051c9535af736",
    "FIT.csv": "d2aaa23a950edb9f44b57089428dbaa11daf23e433a73e5e36a631e26b8abf7c",
    "DESIGN.json": "25697a5e36606f8463d550d7fbfae0e9af2983a93e28af994299451d62c29ab9"})
FIT_SHA256 = "10b344c73bc903481d4ab4a181517d80ce8f85fc21c363137df8204cba0e5d82"
PINNED = MappingProxyType({
    i01.C08_COMMIT: i01.C08_FILES,
    PILOT_COMMIT: (RUNNER, *(f"{ACCEPTED_DIR}/{name}" for name in ("READY.json", *ACCEPTED_SHA256)))})
SCORE_SOURCES = (*i01.C08_FILES, RUNNER, "jepadrift/monitors/cusum.py")
LAYOUT = ("n_fit", "reference_blocks", "reference_rows", "warm_start_rows", "active_memory_days", "active_state_floats",
          "first_day_without_warm_start", "fit_pairs", "fit_pair_bytes", "fit_peak_bytes_estimate")
FIT_TOLERANCE, ALPHA, K, AXIS, REPEATS = 1e-12, i01.ALPHA, i01.K, i01.AXIS, 3
ROLES = MappingProxyType(dict(
    DEV_NULL_AR=1, DEV_NULL_IID=2, DEV_ALT=3, CAL=4, HOLD_IID=5, HOLD_AR=6, ALT=7))
STREAMS = MappingProxyType(dict(NORMAL=1, REGIME=2))
SIZES = MappingProxyType(dict(DEV=16, CAL=512, HOLD_IID=1024, HOLD_AR=1024, ALT=128))
WORKLOADS = MappingProxyType(dict(CAL="DEV_NULL_AR", HOLD_IID="DEV_NULL_IID", HOLD_AR="DEV_NULL_AR", ALT="DEV_ALT"))
PHI = 0.4
GAIN = math.sqrt(1.0 - PHI ** 2)
MULTIPLIERS = (0.25, 1.75)
EXCESS = float(3.0 * (np.mean(np.square(MULTIPLIERS)) - np.mean(MULTIPLIERS) ** 2))
PULSE, MOMENT_DAYS = slice(ONSET - 1, i01.LAST_STEP_DAY), (125, 126, 127, 189, 190, 191, 375)
IID, AR = "IID_GAUSSIAN", "GAUSSIAN_AR1"
EQUAL_MOMENT = "EQUAL_MOMENT_INNOVATION_MIXTURE"
ORIENTATIONS = MappingProxyType(dict(ANTITHETIC_PLUS=1.0, ANTITHETIC_MINUS=-1.0))
CELLS = (*i01.CELLS, *((EQUAL_MOMENT, name) for name in ORIENTATIONS))
MATCHED, HISTORICAL = "MATCHED_AR_CAL", "HISTORICAL_F28_I01_IID_CAL"
PEAK, VALID = "PEAK", "VALID"
PROFILE_COMPLETE, PILOT_COMPLETE, MATCH = i01.PROFILE_COMPLETE, i01.PILOT_COMPLETE, i01.MATCH
INTERVAL = "NORMAL_95_OVER_BASES_GIVEN_FIT_AND_CUTOFFS"
COVARIANCE = "COV(X_S, X_T) = 0.4 ** |S - T| * I8 FOR ALL DAYS, REGIMES AVERAGED OUT"


class TransportError(ValueError):
    """An accepted F28-I01 input is not the published one."""


class Accepted(NamedTuple):
    """Checked F28-I01 inputs: FIT row, CAL rows, READY record, read-only IID cutoffs and file digests."""
    fit: dict
    calibration: list
    ready: dict
    cutoffs: MappingProxyType
    sha256: dict


class Reading(NamedTuple):
    """Name, scope and nominal level of one cutoff source under one null law; None means no level is claimed."""
    name: str
    scope: str
    alpha: float | None


READINGS = MappingProxyType({
    (HISTORICAL, IID): Reading("IID_SANITY_CHECK", i01.SCOPE, ALPHA),
    (MATCHED, AR): Reading(
        "PRIMARY_MATCHED_CALIBRATION", "EMPIRICAL_EPOCH_UNDER_THIS_GAUSSIAN_AR_GIVEN_THE_REALIZED_FIT", ALPHA),
    (HISTORICAL, AR): Reading(
        "TRANSPORT_STRESS", "DESCRIPTIVE_ONLY_THE_CUTOFF_WAS_FITTED_UNDER_ANOTHER_LAW", None)})
CONTRASTS = (
    *(("KERNEL_MINUS_MOMENT", (i01.KERNEL, source), (i01.MOMENT, source)) for source in (MATCHED, HISTORICAL)),
    *(("HISTORICAL_MINUS_MATCHED_CUTOFF", (arm, HISTORICAL), (arm, MATCHED)) for arm in i01.ARMS))


def require(condition, message):
    """Raise TransportError unless the condition holds."""
    if not condition:
        raise TransportError(message)


def read_table(data):
    """Records of CSV bytes with every float read back to the exact double that was written."""
    options = dict(float_precision="round_trip", keep_default_na=False, na_values=["NaN"])
    return pd.read_csv(io.BytesIO(data), **options).to_dict("records")


def accepted():
    """Accepted F28-I01 inputs after checks of their bytes, lineage, score sources, clock and cutoff doubles."""
    data = {name: (REPO / ACCEPTED_DIR / name).read_bytes() for name in ("READY.json", *ACCEPTED_SHA256)}
    sha256 = {name: i01.digest(content) for name, content in data.items()}
    ready = json.loads(data["READY.json"])
    lineage, clock, frozen = ready["lineage"], ready["clock"], ready["frozen"]
    for name, expected in ACCEPTED_SHA256.items():
        require(sha256[name] == lineage["files"][name] == expected, f"{name} is not the accepted F28-I01 file")
    for name in SCORE_SOURCES:
        found = i01.digest((REPO / name).read_bytes())
        require(found == lineage["source_sha256"][name], f"{name} is not the accepted F28-I01 score source")
    require(lineage["c08_commit"] == i01.C08_COMMIT and frozen["fit_sha256"] == FIT_SHA256,
            "READY.json has another C08 commit or FIT")
    require((clock["output_index_0_is_day"], clock["horizon"]) == (SCORE_START, LENGTH), "READY.json clock differs")
    (fit,), calibration = read_table(data["FIT.csv"]), read_table(data["CALIBRATION.csv"])
    cutoffs = {row["arm"]: row["cutoff"] for row in calibration}
    require(list(cutoffs) == list(i01.ARMS) and cutoffs == frozen["cutoffs"],
            "CALIBRATION.csv and READY.json hold different cutoffs")
    return Accepted(fit, calibration, ready, MappingProxyType(cutoffs), sha256)


def accepted_state(inputs):
    """(Frozen state, transport row) of the F28-I01 FIT redrawn from its own key and matched to its publication."""
    frozen, attempts = i01.freeze("FIT")
    row, published = attempts[-1], inputs.ready["frozen"]
    require(row["fit_sha256"] == inputs.fit["fit_sha256"] == FIT_SHA256, "the redrawn FIT has another fingerprint")
    require(frozen is not None and all(row[name] == inputs.fit[name] for name in LAYOUT),
            "the redrawn FIT has another block policy or cost")
    found = np.concatenate([[frozen.kernel.bandwidth], frozen.kernel.variance, frozen.center, frozen.scale])
    expected = np.concatenate([[published["bandwidth"]], *(
        published[name] for name in ("variance", "moment_center", "moment_scale"))])
    gap = float(np.abs(found / expected - 1.0).max())
    require(gap <= FIT_TOLERANCE, f"the redrawn FIT state differs from READY.json by {gap:.3g} relative")
    return frozen, dict(
        source="ACCEPTED_F28_I01_FIT_KEY", pilot_commit=PILOT_COMMIT, fit_sha256=row["fit_sha256"],
        largest_relative_gap=gap, bit_identical=np.array_equal(found, expected), **{name: row[name] for name in LAYOUT},
        bandwidth=frozen.kernel.bandwidth, peak_rss_mib=row["peak_rss_mib_after"])


def seed_sequence(role, base, stream):
    """SeedSequence of one role, base and stream; no target, orientation, arm, cutoff or batch enters the key."""
    return np.random.SeedSequence([SEED, NAMESPACE], spawn_key=(ROLES[role], base, STREAMS[stream]))


def generator(role, base, stream):
    """Generator of one role, base and stream."""
    return np.random.default_rng(seed_sequence(role, base, stream))


def normals(role, bases):
    """(B, LENGTH, K) standard normal inputs of independent keyed bases."""
    return np.stack([generator(role, base, "NORMAL").standard_normal((LENGTH, K)) for base in bases])


def regimes(role, bases):
    """(B, 64) fair variance multipliers of the pulse days; both orientations of a base read the same draws."""
    picks = np.stack([generator(role, base, "REGIME").integers(0, 2, size=i01.CAP) for base in bases])
    return np.array(MULTIPLIERS)[picks]


def ar_rows(normal):
    """(B, H, K) stationary unit-variance AR(1) rows; day 1 is its own standard normal, so no burn-in is needed."""
    rows = GAIN * normal
    rows[:, 0] = normal[:, 0]
    for day in range(1, rows.shape[1]):
        rows[:, day] += PHI * rows[:, day - 1]
    return rows


def draw(role, bases):
    """(cells, B, LENGTH, K) rows: one null cell, or all ALT cells built from the same inputs of each base."""
    normal = normals(role, bases)
    if role.endswith("IID"):
        return normal[None]
    background = ar_rows(normal)
    if not role.endswith("ALT"):
        return background[None]
    cells, pulse, spread = [], (slice(None), PULSE, AXIS), np.sqrt(regimes(role, bases))
    for target, sign in CELLS:
        if target == EQUAL_MOMENT:
            moved = normal.copy()
            moved[pulse] *= ORIENTATIONS[sign] * spread
            cells.append(ar_rows(moved))
        else:
            mean, variance = i01.CELLS[target, sign]
            moved = background.copy()
            moved[pulse] = mean + math.sqrt(variance) * background[pulse]
            cells.append(moved)
    return np.stack(cells)


def row_cumulants():
    """(LENGTH,) fourth cumulant of the unit-variance coordinate-zero rows under the equal-moment target."""
    cumulants = np.zeros(LENGTH)
    for index in range(1, LENGTH):
        entering = EXCESS if ONSET - 1 <= index < i01.LAST_STEP_DAY else 0.0
        cumulants[index] = PHI ** 4 * cumulants[index - 1] + GAIN ** 4 * entering
    return cumulants


def moment_rows():
    """Analytic innovation and row moments of coordinate zero around the pulse, under the null and the target."""
    cumulants, rows = row_cumulants(), []
    for law, day in product((AR, EQUAL_MOMENT), MOMENT_DAYS):
        inside = law == EQUAL_MOMENT and ONSET <= day <= i01.LAST_STEP_DAY
        rows.append(dict(
            law=law, day=day, coordinate=AXIS, innovation_mean=0.0, row_mean=0.0,
            innovation_variance=GAIN ** 2 * (float(np.mean(MULTIPLIERS)) if inside else 1.0),
            innovation_excess_kurtosis=EXCESS if inside else 0.0, row_variance=1.0, lag_one_covariance=PHI,
            row_excess_kurtosis=float(cumulants[day - 1]) if law == EQUAL_MOMENT else 0.0,
            covariance_scope=COVARIANCE, reading="ANALYTIC"))
    return rows


def score(arm, frozen, rows):
    """((B, LENGTH) accepted F28-I01 score path, (B,) validity); an invalid path is zeroed here and counted later."""
    valid = np.isfinite(rows).all(axis=(1, 2))
    path = np.zeros(rows.shape[:2])
    if valid.any():
        path[valid] = i01.ARMS[arm](frozen, rows[valid])
    valid &= np.isfinite(path).all(axis=1)
    path[~valid] = 0.0
    return path, valid


def maxima(arm, path, valid):
    """CAL reading: (B,) full-path maxima over days 65..375, undefined on an invalid path."""
    return {PEAK: np.where(valid, i01.maxima(arm, path), math.nan), VALID: valid}


def sources(law):
    """Cutoff sources declared for one null law."""
    return [source for source, own in READINGS if own == law]


def hits_at(cuts, law):
    """HOLD and ALT reading: (B,) first strict crossing day at every declared cutoff of the same score path, else -1."""
    def read(arm, path, valid):
        days = {source: np.where(valid, i01.hits_at(cuts[source])(arm, path), -1) for source in sources(law)}
        return {**days, VALID: valid}

    return read


def cohort(role, n, frozen, read):
    """({arm: {key: (cells, n) values}}, cost row); arms, cutoffs and cells share the inputs of each base."""
    begun, parts = time.perf_counter(), {arm: {} for arm in i01.ARMS}
    seconds = dict.fromkeys(("DRAW", *i01.ARMS), 0.0)
    for start in range(0, n, i01.BATCH_BASES):
        mark = time.perf_counter()
        cells = draw(role, range(start, min(start + i01.BATCH_BASES, n)))
        seconds["DRAW"] += time.perf_counter() - mark
        for arm, blocks in parts.items():
            mark = time.perf_counter()
            found = [read(arm, *score(arm, frozen, rows)) for rows in cells]
            for key in found[0]:
                blocks.setdefault(key, []).append(np.stack([values[key] for values in found]))
            seconds[arm] += time.perf_counter() - mark
    values = {arm: {key: np.concatenate(block, axis=1) for key, block in blocks.items()}
              for arm, blocks in parts.items()}
    return values, dict(
        role=role, n_base=n, n_paths=n * len(cells), seconds=time.perf_counter() - begun,
        **{f"{name.lower()}_seconds": value for name, value in seconds.items()}, process_peak_rss_mib=peak_rss_mib())


def invalid_paths(values):
    """{arm: count of invalid paths of one cohort}."""
    return {arm: int((~found[VALID]).sum()) for arm, found in values.items()}


def identity(arm, source, law, cuts):
    """Score, null law, cutoff source, claim and frozen cutoff of one declared reading."""
    reading = READINGS[source, law]
    return dict(
        arm=arm, score_unit=i01.UNITS[arm], null_law=law, cutoff_source=source, reading=reading.name,
        nominal_alpha=math.nan if reading.alpha is None else reading.alpha, alarm="FIRST_STRICT_GT",
        cutoff=cuts[source][arm], scope=reading.scope)


def calibration_rows(fitted, cuts, cal, inputs):
    """Matched AR cutoffs of this run, then the published IID rows with the digest of the file they came from."""
    rows = []
    for arm, (cutoff, rank) in fitted.items():
        values = cal[arm][PEAK][0]
        rows.append(dict(
            identity(arm, MATCHED, AR, cuts), n_cal=values.size, n_invalid=0, rank_k=rank,
            attainable=rank <= values.size, cal_events=int((values > cutoff).sum()),
            cal_at_cutoff=int((values == cutoff).sum()), cal_median=float(np.median(values)),
            cal_largest=float(values.max()), origin="THIS_RUN"))
    published = dict(null_law=IID, cutoff_source=HISTORICAL, reading="PUBLISHED_F28_I01_CALIBRATION",
                     origin=f"CALIBRATION.csv SHA-256 {inputs.sha256['CALIBRATION.csv']}")
    return rows + [dict(row, **published) for row in inputs.calibration]


def change(target, sign):
    """Generator-side description of one ALT cell, or of both cells of a target."""
    if target == EQUAL_MOMENT:
        return "INNOVATION VARIANCE X0.25 OR X1.75 AT EVEN ODDS; ORIENTATIONS SHARE ONE LAW"
    if sign == i01.BOTH:
        return "BOTH SIGNS, AVERAGED WITHIN BASE"
    mean, variance = i01.CELLS[target, sign]
    return f"OBSERVATION MEAN {mean:+g}, VARIANCE X{variance:g}"


def groups(values):
    """[(target, sign, (signs, n) values)]: the null cell, or each cell and then each target over both signs."""
    if len(values) == 1:
        return [(c17.NO_STEP, c17.NO_STEP, values)]
    cells = [(target, sign, values[i:i + 1]) for i, (target, sign) in enumerate(CELLS)]
    return cells + [(CELLS[i][0], i01.BOTH, values[i:i + 2]) for i in range(0, len(CELLS), 2)]


def hold_rows(law, hold, cuts):
    """One HOLD row per declared reading: attained risk on days 65..375, prealarms, pulse-window hits and classes."""
    rows = []
    for (arm, values), source in product(hold.items(), sources(law)):
        days = values[source][0]
        category, _ = c17.episode_endpoint(days)
        rows.append(dict(
            identity(arm, source, law, cuts), n_base=days.size, n_invalid=int((~values[VALID]).sum()),
            **rate("hold_risk", (days > 0).sum(), days.size),
            **rate("prealarm", (category == "PRE_ONSET").sum(), days.size),
            **rate("pulse_window", (category == "USEFUL").sum(), days.size), **day_counts(category)))
    return rows


def attained(table):
    """{(arm, cutoff source): its own HOLD events, denominator, risk and Wilson limits} under one null law."""
    return {(row["arm"], row["cutoff_source"]): {
        name: value for name, value in row.items() if name.startswith("hold_risk_")} for row in table}


def outcome_rows(alt, cuts, risk):
    """One ALT row per reading, target and sign group; capped loss and useful-conditional delay stay separate."""
    rows = []
    for (arm, values), source in product(alt.items(), sources(AR)):
        for (target, sign, days), (*_, valid) in zip(groups(values[source]), groups(values[VALID])):
            category, loss = c17.episode_endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                identity(arm, source, AR, cuts), **risk[arm, source], target=target, sign=sign,
                change=change(target, sign), n_base=days.shape[1], n_paths=days.size,
                n_invalid=int((~valid).sum()), **day_counts(category), **{
                    f"{outcome.lower()}_{name}": value for outcome, found in c17.base_values(target, days).items()
                    for name, value in mean_interval(found).items()},
                conditional_delay_n=int(useful.sum()),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def both_useful(days, reference):
    """Count of paths useful in both readings and their mean delay change; it conditions on both hits."""
    (own, loss), (other, baseline) = c17.episode_endpoint(days), c17.episode_endpoint(reference)
    shared = (own == "USEFUL") & (other == "USEFUL")
    return dict(n_both_useful=int(shared.sum()),
                delay_change_both_useful=float((loss - baseline)[shared].mean()) if shared.any() else math.nan)


def paired_rows(role, law, values, risk):
    """Per-base own-minus-reference differences of each declared contrast, beside the HOLD risk of both readings."""
    rows = []
    for contrast, own, reference in CONTRASTS:
        if not {own[1], reference[1]} <= set(sources(law)):
            continue
        pairs = zip(groups(values[own[0]][own[1]]), groups(values[reference[0]][reference[1]]))
        context = {f"{side}_{name}": value for side, (arm, source) in (("own", own), ("reference", reference))
                   for name, value in dict(arm=arm, cutoff_source=source, reading=READINGS[source, law].name,
                                           **risk[arm, source]).items()}
        for (target, sign, days), (*_, other) in pairs:
            left, right = c17.base_values(target, days), c17.base_values(target, other)
            delay = {} if target == c17.NO_STEP else both_useful(days, other)
            for outcome in left:
                difference = left[outcome] - right[outcome]
                rows.append(dict(
                    role=role, null_law=law, contrast=contrast, target=target, sign=sign, outcome=outcome,
                    n_base=difference.size, n_own_larger=int((difference > 0).sum()),
                    n_reference_larger=int((difference < 0).sum()), **mean_interval(difference), **delay, **context,
                    interval=INTERVAL, comparison="COMMON_PATHS_AT_UNMATCHED_ATTAINED_RISK"))
    return rows


def ready_body(table, transport):
    """Consumption record: every cutoff with its own null law, attained HOLD risk and scope."""
    names = ("arm", "null_law", "cutoff_source", "reading", "cutoff", "scope", "n_base", "n_invalid",
             "hold_risk_events", "hold_risk_estimate", "hold_risk_lower", "hold_risk_upper")
    return dict(
        status="READY", task=TASK, data="SYNTHETIC_ONLY", fit_sha256=transport["fit_sha256"],
        readings=[{name: row[name] for name in names} for row in table],
        limits="ONE FIT, ONE AR COEFFICIENT, ONE MIXTURE AND ONE PULSE; NO UNIVERSAL KERNEL OR TRANSPORT CLAIM")


def run_pilot(save, inputs):
    """(result, READY body or None): check FIT, freeze CAL, save both HOLD cohorts, and only then draw ALT."""
    try:
        frozen, transport = accepted_state(inputs)
    except TransportError as error:
        return dict(status="PILOT_FAILED_CLOSED_FIT_TRANSPORT", reason=str(error)), None
    save("MOMENTS", moment_rows())
    save("FIT", [transport])
    cal, cost = cohort("CAL", SIZES["CAL"], frozen, maxima)
    if any(invalid_paths(cal).values()):
        return dict(status="PILOT_FAILED_CLOSED_INVALID_CAL", invalid_cal_paths=invalid_paths(cal)), None
    fitted = {arm: strict_cutoff(cal[arm][PEAK][0], ALPHA) for arm in i01.ARMS}
    cuts = MappingProxyType({
        MATCHED: MappingProxyType({arm: cutoff for arm, (cutoff, _) in fitted.items()}), HISTORICAL: inputs.cutoffs})
    save("CALIBRATION", calibration_rows(fitted, cuts, cal, inputs))
    costs, table, paired, risks, invalid = [cost], [], [], {}, {}
    for role, law in (("HOLD_IID", IID), ("HOLD_AR", AR)):
        hold, cost = cohort(role, SIZES[role], frozen, hits_at(cuts, law))
        rows = hold_rows(law, hold, cuts)
        risks[law] = attained(rows)
        table += rows
        paired += paired_rows(role, law, hold, risks[law])
        costs.append(cost)
        invalid[role] = invalid_paths(hold)
    save("HOLD", table)
    save("HOLD_PAIRED", paired)
    alt, cost = cohort("ALT", SIZES["ALT"], frozen, hits_at(cuts, AR))
    invalid["ALT"] = invalid_paths(alt)
    save("OUTCOMES", outcome_rows(alt, cuts, risks[AR]))
    save("PAIRED", paired_rows("ALT", AR, alt, risks[AR]))
    save("COST", [*costs, cost])
    return dict(status=PILOT_COMPLETE, invalid_paths=invalid), ready_body(table, transport)


def profile(save):
    """Timed CAL, IID HOLD, AR HOLD and ALT workloads on DEV roles and a DEV FIT; every DEV score is discarded."""
    save("MOMENTS", moment_rows())
    frozen, table = i01.freeze("DEV_FIT")
    save("DEV_FIT", table)
    if frozen is None:
        return dict(status="PROFILE_FAILED_CLOSED_INVALID_DEV_FIT", reason=table[-1]["reason"])
    peaks, _ = cohort("DEV_NULL_AR", SIZES["DEV"], frozen, maxima)
    cuts = dict.fromkeys(
        (MATCHED, HISTORICAL), {arm: float(np.nanmax(found[PEAK])) for arm, found in peaks.items()})
    readers = dict(CAL=maxima, HOLD_IID=hits_at(cuts, IID), HOLD_AR=hits_at(cuts, AR), ALT=hits_at(cuts, AR))
    timings = [dict(cohort(role, SIZES["DEV"], frozen, readers[workload])[1], workload=workload, repeat=repeat)
               for repeat, (workload, role) in product(range(REPEATS), WORKLOADS.items())]
    projected = projection(timings)
    save("PROFILE", timings)
    save("PROJECTION", projected)
    seconds = {row["workload"]: row["projected_seconds"] for row in projected}
    return dict(
        status=PROFILE_COMPLETE, projected_seconds_by_workload=seconds, projected_seconds=sum(seconds.values()),
        largest_process_peak_rss_mib=max(row["largest_process_peak_rss_mib"] for row in projected))


def projection(timings):
    """Separate projected seconds of every final workload, each at its own slowest DEV cost per base."""
    rows = []
    for workload, role in WORKLOADS.items():
        own, n = [row for row in timings if row["workload"] == workload], SIZES[workload]
        cost = max(row["seconds"] / row["n_base"] for row in own)
        rows.append(dict(
            workload=workload, probe_role=role, n_base=n, n_paths=n * own[0]["n_paths"] // own[0]["n_base"],
            dev_seconds_per_base=cost, projected_seconds=cost * n,
            largest_process_peak_rss_mib=max(row["process_peak_rss_mib"] or math.nan for row in own)))
    return rows


def committed_inputs():
    """MATCH if the C08 and F28-I01 files equal their pinned commits byte for byte, else MISMATCH or UNAVAILABLE."""
    for commit, name in ((commit, name) for commit, names in PINNED.items() for name in names):
        try:
            found = subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:{name}"], capture_output=True)
        except OSError:
            return "UNAVAILABLE"
        if found.returncode:
            return "UNAVAILABLE"
        if found.stdout != (REPO / name).read_bytes():
            return "MISMATCH"
    return MATCH


def source_digests():
    """{repository path: SHA-256} of this module, the F28-I01 module and every source that F28-I01 pinned."""
    own = Path(__file__).resolve()
    return {own.relative_to(REPO).as_posix(): i01.digest(own.read_bytes()), **i01.source_digests()}


def design():
    """JSON-ready plan fixed before any draw; its digest, with sources and accepted bytes, binds DEV to the pilot."""
    inputs = accepted()
    fit, frozen = inputs.fit, inputs.ready["frozen"]
    return dict(
        task=TASK, seed=SEED, namespace=NAMESPACE, roles=dict(ROLES), streams=dict(STREAMS), sizes=dict(SIZES),
        batch_bases=i01.BATCH_BASES, repeats=REPEATS,
        key="SEEDSEQUENCE([SEED, NAMESPACE], SPAWN_KEY=(ROLE, BASE, STREAM)); CODES FROM 1",
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        source_sha256=source_digests(),
        accepted=dict(
            pilot_commit=PILOT_COMMIT, c08_commit=i01.C08_COMMIT, directory=ACCEPTED_DIR, sha256=inputs.sha256,
            fit_key=frozen["fit_key"], fit_sha256=FIT_SHA256, fit_relative_tolerance=FIT_TOLERANCE,
            cutoffs=dict(inputs.cutoffs), cutoff_read="ROUND-TRIP DOUBLES, EQUAL TO READY.JSON",
            independence="THE F28-I01 FIT AND CAL SHARE NO KEY WITH ANY ROLE HERE"),
        reference=dict(
            **{name: fit[name] for name in LAYOUT}, block_sizes=i01.BLOCK_SIZES, bandwidth=frozen["bandwidth"],
            variance=frozen["variance"], moment_center=frozen["moment_center"], moment_scale=frozen["moment_scale"],
            moment_drifts=frozen["moment_drifts"], moment_state_floats=4 * K,
            kernel_evaluations_per_row=fit["active_memory_days"] + fit["reference_rows"],
            kernel_memory="FIXED 16-ROW WINDOW", moment_memory="PAGE STATES SINCE DAY 65, NO RESET",
            direction="BOTH ARMS ALARM ON LARGE VALUES; UNCHANGED FROM F28-I01", units=dict(i01.UNITS)),
        nulls={
            AR: dict(coefficient=PHI, innovation_gain=GAIN, marginal="N(0, I8) ON EVERY DAY", initial="N(0, I8)",
                     coordinates="INDEPENDENT", inputs="ROWS ENTER THE SCORES ON THEIR MARGINAL SCALE, NOT WHITENED"),
            IID: "INDEPENDENT N(0, I8) ROWS, ONE FRESH HOLD AT THE HISTORICAL CUTOFF ONLY"},
        target=dict(
            name=EQUAL_MOMENT, coordinate=AXIS, days=(ONSET, i01.LAST_STEP_DAY),
            multipliers=MULTIPLIERS, odds=(0.5, 0.5), orientations=dict(ORIENTATIONS),
            innovation="GAIN * SQRT(MULTIPLIER) * NORMAL, INDEPENDENT OVER DAYS",
            label="ANTITHETIC SIGN OF THE PULSE NORMALS; BOTH ORIENTATIONS HAVE ONE LAW, SO IT IS NO EFFECT SIGN",
            pairing="ORIENTATIONS SHARE REGIMES AND DAYS 1..125, HENCE THEIR PREALARMS", covariance=COVARIANCE,
            after_offset="NULL INNOVATIONS; THE AR STATE IS NOT RESET", moments=moment_rows()),
        controls=dict(
            cells=[dict(target=target, sign=sign, mean=mean, variance=variance)
                   for (target, sign), (mean, variance) in i01.CELLS.items()],
            space="OBSERVATION COORDINATE ZERO ON THE AR BACKGROUND, DAYS 126..189, NO RESET"),
        access="SCORES READ THE FROZEN FIT AND ROWS FROM DAY 65; NO REGIME, LABEL, SIGN, ONSET OR AR COEFFICIENT",
        readings=[dict(cutoff_source=source, null_law=law, **reading._asdict())
                  for (source, law), reading in READINGS.items()],
        contrasts=CONTRASTS,
        calibration=dict(
            alpha=ALPHA, rule="STRICT CUTOFF AT RANK CEIL((N + 1)(1 - ALPHA)) OF FULL-PATH MAXIMA",
            selection="NO CUTOFF OR SCORE CHOICE READS HOLD OR ALT"),
        clock=dict(horizon=LENGTH, first_score=SCORE_START, useful=(ONSET, i01.LAST_STEP_DAY), cap=i01.CAP,
                   loss="DAY - 125 FOR A USEFUL FIRST HIT, ELSE THE CAP", onset_reset=False),
        hold_unit="ONE INDEPENDENT 375-DAY PATH PER BASE, CROSSINGS ON DAYS 65..375",
        invalid="CAL FAILS CLOSED; HOLD AND ALT KEEP THE PATH IN EVERY DENOMINATOR AS NO ALARM AND COUNT IT",
        uncertainty="WILSON 95 FOR HOLD RATES; NORMAL 95 OVER BASES AFTER AVERAGING SIGNS; NO MULTIPLICITY CORRECTION",
        order=("DESIGN", "DEV", "REVIEW", "ACCEPTED_FIT", "CAL", "HOLD_IID", "HOLD_AR", "ALT"))


def fingerprint():
    """SHA-256 of the canonical design."""
    return i01.digest(json.dumps(design(), sort_keys=True).encode())


def seal_refusal(path, reviewed_sha256, elapsed, ceiling_seconds, ceiling_mib):
    """Reason to refuse the pilot before any draw, or None for the reviewed, intact, matching and affordable seal."""
    data = path.read_bytes() if path.is_file() else b""
    if i01.digest(data) != reviewed_sha256:
        return "NOT_THE_REVIEWED_DEV_SEAL"
    record = json.loads(data)
    if record.get("status") != PROFILE_COMPLETE:
        return "NO_COMPLETE_DEV_PROFILE"
    if record["fingerprint"] != fingerprint():
        return "DEV_SEAL_OF_ANOTHER_DESIGN_OR_SOURCE"
    found = i01.file_digests(path.parent)
    if any(found.get(name) != value for name, value in record["files"].items()):
        return "DEV_TABLES_ALTERED"
    if committed_inputs() != MATCH:
        return "INPUTS_NOT_VERIFIED_AT_THE_PINNED_COMMITS"
    if not record["largest_process_peak_rss_mib"] <= ceiling_mib:
        return "MEASURED_MEMORY_ABOVE_CEILING"
    return None if elapsed + record["projected_seconds"] <= ceiling_seconds else "PROJECTION_ABOVE_CEILING"


def main(argv=None):
    """Command-line entry point: 0 on a completed stage, 3 when a stage is refused or fails closed."""
    start = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I02 equal-moment target and AR calibration transport.")
    parser.add_argument("--stage", choices=("profile", "pilot"), required=True)
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    parser.add_argument("--seal", type=Path, help="pilot only: SEAL.json of the reviewed DEV profile")
    parser.add_argument("--seal-sha256", help="pilot only: SHA-256 of the SEAL.json that was reviewed")
    parser.add_argument("--ceiling-seconds", type=float, help="pilot only: largest elapsed plus projected seconds")
    parser.add_argument("--ceiling-mib", type=float, help="pilot only: largest process peak measured in DEV")
    args = parser.parse_args(argv)
    pilot, gate = args.stage == "pilot", (args.seal, args.seal_sha256, args.ceiling_seconds, args.ceiling_mib)
    if args.output.exists():
        parser.error(f"{args.output} exists; choose a new output")
    if any((value is not None) != pilot for value in gate):
        parser.error("a pilot needs --seal, --seal-sha256, --ceiling-seconds and --ceiling-mib; a profile takes none")
    if pilot and not all(0.0 < value < math.inf for value in gate[2:]):
        parser.error("both ceilings must be finite and positive")
    try:
        inputs, plan = accepted(), design()
    except TransportError as error:
        parser.error(str(error))
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", plan)
    record = dict(task=TASK, stage=args.stage, fingerprint=fingerprint(), pilot_commit=PILOT_COMMIT,
                  c08_commit=i01.C08_COMMIT, committed_inputs=committed_inputs())

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if pilot:
        elapsed = time.perf_counter() - start
        refusal = seal_refusal(args.seal, args.seal_sha256, elapsed, args.ceiling_seconds, args.ceiling_mib)
        record.update(status="PILOT_REFUSED", refusal=refusal, seal_sha256=args.seal_sha256,
                      ceiling_seconds=args.ceiling_seconds, ceiling_mib=args.ceiling_mib)
        if refusal is None:
            result, ready = run_pilot(save, inputs)
            record.update(result)
            if ready is not None:
                lineage = dict(
                    pilot_commit=PILOT_COMMIT, c08_commit=i01.C08_COMMIT, design_fingerprint=record["fingerprint"],
                    seal_sha256=args.seal_sha256, files=i01.file_digests(args.output))
                write_json(args.output / "READY.json", dict(ready, lineage=lineage))
    else:
        record.update(profile(save))
    record.update(files=i01.file_digests(args.output), elapsed_seconds=time.perf_counter() - start,
                  process_peak_rss_mib=peak_rss_mib())
    path = args.output / ("RUN.json" if pilot else "SEAL.json")
    write_json(path, record)
    path.chmod(0o444)
    print(f"{record['status']}: {path} sha256 {i01.digest(path.read_bytes())}")
    return 0 if record["status"] in (PROFILE_COMPLETE, PILOT_COMPLETE) else 3


if __name__ == "__main__":
    raise SystemExit(main())

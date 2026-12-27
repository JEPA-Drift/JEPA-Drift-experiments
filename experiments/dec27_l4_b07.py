"""B07: paired interaction of representation and accumulator in the completed B03 study.

CLI: python -m experiments.dec27_l4_b07 --seal JSON --hold-table CSV --alt-table CSV
     --base-hits CSV --output CSV
Exit status is 0 for a published table. Any mismatch raises and publishes nothing. Nothing is
scored, calibrated, drawn or overwritten, and B03 is only read. The first hits stay local.

Inputs: the B03 seal, its HOLD and ALT tables, and the first-hit CSV of the same ALT stage. The
seal must be the one of this code, and ALT must name the digests of the HOLD and first-hit files.
Cutoffs, clock, cohorts and lineage must be the sealed ones in all 48 arms, the HOLD risks must
follow from their counts, and the ALT readings must follow from the first hits. A failed path
refuses the whole study.

Contrast: for one comparator R, one accumulated score, one condition and one alpha,
    D = (JEPA_accumulated - R_accumulated) - (JEPA_two_window - R_two_window)
with MEAN_BANK as the two-window score. The signs are averaged first, so D is one value per
independent base, and its mean, SEM and normal 95% interval use those values only. LOSS counts
from tick 125 and is 125 for a prealarm, late or missing alarm. sign_favoring_jepa is the sign of
delta for which the advantage of JEPA over R is larger with the accumulated score. A constant D
keeps its delta and gets no SEM or interval. n_prealarm counts the paths of both signs.

Reading: delta describes four complete pipelines, each at its own composite cutoff. Read it beside
the four HOLD risks, whose equality in the population is not established. Intervals are pointwise
and conditional on the world, encoders, CAL and pipeline. All rows share bases and are dependent,
so they give no joint interval and no vote.
"""
import argparse
import io
import math
import time
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import ALT, HOLD, MEAN, TICKS
from experiments.masked_night_monitor import MEAN_BANK, NO_ALARM, STRATA
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "B07_INTERACTION_V1", "REPRESENTATION_BY_ACCUMULATOR_INTERACTION"
READING = "DESCRIPTIVE_OF_COMPLETE_PIPELINES"
INTERVAL_SCOPE = "POINTWISE_CONDITIONAL_ON_WORLD_ENCODERS_CAL_AND_PIPELINE"
COMPARATORS = (RECONSTRUCTION, SHUFFLED_JEPA, risk.PCA)
ACCUMULATED, N_BASE = (kernels.IDENTITY, kernels.DIAGONAL), 128
RTOL = 1e-9  # Table floats may differ from sealed ones by their decimal rendering only.
FAVORS_JEPA = {r0.LOSS: "NEGATIVE", r0.USEFUL: "POSITIVE", r0.PREALARM: "NEGATIVE"}
CONTRAST_METRICS = {HOLD: (r0.ALARM, b03.ALARM_ANY), ALT: r0.METRICS[ALT]}
HIT_KEY = ("view", "detector", "condition", "alpha", "base_id", "sign")
HIT_COLUMNS = ("seal_sha256", "role", "target", "condition", "view", "detector", "alpha",
               "base_id", "sign", "first_hit", "status", "loss")
# ARM columns that hold one value within each of these groups.
GROUPED = {"code_commit": ["condition"], "input_sha256": ["condition"], "prefix_sha256": ["role"],
           "codes_sha256": ["view", "condition"]}
ARMS = ("jepa_accumulated", "reference_accumulated", "jepa_two_window", "reference_two_window")
READINGS = ("mean", "n_prealarm", *b03.RISK, "boundary", "stratum_boundary", "binding_strata")
COHORT = ("role", "condition", "target", "kl_alt_null", "first_replicate", "n_base",
          "code_commit", "input_sha256", "prefix_sha256")
VIEW = ("state_sha256", "transform_sha256", "codes_sha256")
PAIRED = ("n_pairs", "delta", "se", "lo95", "hi95", "interval")
COLUMNS = (
    "schema", "scope", "design", "reading", "interval_scope", "risk_equivalence",
    "anytime_validity", "sign_axis", "seal_sha256", "hold_csv_sha256", "alt_csv_sha256",
    "base_csv_sha256", "ia_commit", "score_source_sha256", "analysis_source_sha256",
    *b02.SOURCE, *l12.HORIZON, *COHORT, "view", "reference_view", "accumulated", "two_window",
    "alpha", "rank_level", "n_cal", *VIEW, *(f"reference_{name}" for name in VIEW), "metric",
    "sign_favoring_jepa", "status", *(f"{arm}_{name}" for arm, name in product(ARMS, READINGS)),
    "accumulated_delta", "two_window_delta", *PAIRED, "n_positive", "n_negative", "n_zero")


class Study(NamedTuple):
    """Verified study: seal, file digests, ALT rows and {metric: (base,)} values by arm key."""
    sealed: b03.Sealed
    digests: dict
    arms: dict
    values: dict


def _check(name, key, row, expected):
    """Refuse a table row unless it holds the expected fields; a nonfinite float never does."""
    for field, value in expected.items():
        found = row[field]
        if isinstance(value, float):
            same = (isinstance(found, (int, float)) and math.isfinite(found)
                    and math.isclose(found, value, rel_tol=RTOL))
        else:
            same = found == value
        if not same:
            raise ValueError(f"{name} {field} is {found!r}, expected {value!r} at {key}")


def arm_identity(role, key, sealed):
    """Fields of one ARM row that the seal and the declared cohort fix."""
    view, detector, stratum, alpha = key
    cut, transform = sealed.cuts[view, detector, alpha], sealed.body["transforms"][view]
    cohort = b03.COHORTS[b03.PAIRS[role][STRATA.index(stratum)]]
    fields = {
        "status": COMPLETE, "windows": " ".join(map(str, b03.WINDOWS[detector])),
        "rank_level": cut.rank_level, "n_cal": cut.n_base, "boundary": cut.boundary,
        "stratum_boundary": cut.stratum_boundaries[stratum],
        "binding_strata": " ".join(cut.binding), "first_replicate": cohort.key.first,
        "n_base": cohort.key.n_base, "n_active": transform["n_active"],
        "transform_sha256": transform["transform_sha256"],
        "state_sha256": sealed.body["lineage"]["views"][view]["state_sha256"]}
    if role == ALT:
        fields.update(target=cohort.target, kl_alt_null=b01.KL)
    return fields


def read_aggregate(path, role, sealed, **links):
    """({key: ARM row}, {key: CONTRAST row}, file digest) of one complete table of this seal."""
    data, name, body = Path(path).read_bytes(), f"{role} table", sealed.body
    text = {field: str for field in b03.COLUMNS if field.endswith(("sha256", "commit"))}
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip", dtype=text)
    l12._match(f"{name} columns", list(table), list(b03.COLUMNS))
    shared = {
        **links, "schema": b01.SCHEMA, "scope": l24.INTERFACE["scope"], "design": b03.DESIGN,
        "stage": role, "role": role, "seal_sha256": sealed.sha256, "ia_commit": kernels.IA_COMMIT,
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        **{field: body["lineage"]["source"][field] for field in b02.SOURCE}, **l12.HORIZON,
        "sign_axis": b03.SIGN_AXIS, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    for field, value in shared.items():
        l12._match(f"{name} {field}", set(table[field]), {value})
    places = product(b03.DETECTORS, STRATA, b03.ALPHAS)
    declared = {
        r0.ARM: (HIT_KEY[:4], list(b03.KEYS)),
        r0.CONTRAST: (("view", "reference_view", *HIT_KEY[1:4], "metric"), [
            (*b03.CONTRASTED, *place, metric)
            for place, metric in product(places, CONTRAST_METRICS[role])])}
    l12._match(f"{name} rows", len(table), sum(len(keys) for _, keys in declared.values()))
    found = {}
    for record, (names, keys) in declared.items():
        rows = table[table["record"] == record]
        l12._match(f"{name} {record} keys", list(zip(*(rows[field] for field in names))), keys)
        found[record] = dict(zip(keys, rows.to_dict("records")))
    arms = table[table["record"] == r0.ARM]
    for field, by in GROUPED.items():
        if arms[field].isna().any() or arms.groupby(by)[field].nunique().ne(1).any():
            raise ValueError(f"{name} {field} is not one value per {' and '.join(by)}")
    for key, row in found[r0.ARM].items():
        _check(name, key, row, arm_identity(role, key, sealed))
    return found[r0.ARM], found[r0.CONTRAST], e0._sha256(data)


def read_hits(data, sealed, bases):
    """{key: (base, sign) first hits} of the complete first-hit file in its declared order."""
    table = pd.read_csv(
        io.BytesIO(data), float_precision="round_trip", dtype={"seal_sha256": str})
    l12._match("first-hit columns", list(table), list(HIT_COLUMNS))
    for field, value in {"seal_sha256": sealed.sha256, "role": ALT, "target": MEAN}.items():
        l12._match(f"first-hit {field}", set(table[field]), {value})
    declared = [(*key, base, sign) for key, base, sign in product(b03.KEYS, bases, b01.SIGNS)]
    rows = list(zip(*(table[field] for field in HIT_KEY)))
    found, wanted = set(rows), set(declared)
    counts = len(rows) - len(found), len(wanted - found), len(found - wanted)
    if any(counts):
        raise ValueError("first-hit keys: {} repeated, {} missing, {} foreign".format(*counts))
    if rows != declared:
        raise ValueError("first-hit rows are not in the declared base and sign order")
    if not table["status"].isin([risk.ALARM, risk.NO_ALARM]).all():
        raise ValueError("first-hit status holds an invalid trace")
    alarm = (table["status"] == risk.ALARM).to_numpy()
    ticks = pd.to_numeric(table["first_hit"]).to_numpy(dtype=np.float64)
    first = l12.HORIZON["first_score_tick"]
    whole = (ticks >= first) & (ticks <= TICKS) & (ticks == np.floor(ticks))
    if not np.where(alarm, whole, np.isnan(ticks)).all():
        raise ValueError(f"first hits must be whole ticks from {first} to {TICKS} of an alarm")
    hits = np.where(alarm, ticks, NO_ALARM).astype(np.int64)
    if not np.array_equal(table["loss"], monitor.alarm_outcomes(hits)["loss"]):
        raise ValueError("first-hit loss does not follow from the original clock")
    return dict(zip(b03.KEYS, hits.reshape(len(b03.KEYS), len(bases), len(b01.SIGNS))))


def load(seal, hold_table, alt_table, base_hits):
    """Study of the four B03 files, if every digest, key, cutoff, risk and reading agrees."""
    sealed, data = b03.read_seal(seal), Path(base_hits).read_bytes()
    l12._match("B03 views", set(b03.VIEWS), {JEPA, *COMPARATORS})
    l12._match("B03 detectors", b03.DETECTORS, (MEAN_BANK, *ACCUMULATED))
    risks, hold_digest = b03.read_hold(hold_table, sealed)
    held, _, digest = read_aggregate(hold_table, HOLD, sealed)
    l12._match("HOLD table digest", digest, hold_digest)
    for key, row in held.items():
        n_base, n_alarm = row["n_base"], row["n_alarm_pos"] + row["n_alarm_neg"]
        _check("HOLD table", key, row, {
            "n_invalid_any": 0, "hold_risk_sign_mean": n_alarm / (len(b01.SIGNS) * n_base),
            "hold_risk_base_any": row["n_alarm_any"] / n_base})
    links = {"hold_csv_sha256": hold_digest, "base_csv_sha256": e0._sha256(data)}
    arms, contrasts, digest = read_aggregate(alt_table, ALT, sealed, **links)
    first, n_base = (int(arms[b03.KEYS[0]][name]) for name in ("first_replicate", "n_base"))
    l12._match("ALT independent bases", n_base, N_BASE)
    hits = read_hits(data, sealed, range(first, first + n_base))
    for key, row in arms.items():
        _check("ALT table", key, row, {**risks[key], **b03.arm_fields(ALT, hits[key])})
    values = {key: b03.base_values(ALT, found) for key, found in hits.items()}
    for key, row in contrasts.items():
        view, reference, *place, metric = key
        left, right = (values[(name, *place)][metric] for name in (view, reference))
        _check("ALT table contrast", key, row, {
            "status": COMPLETE, "n_pairs": n_base, "delta": float((left - right).mean())})
    return Study(sealed, {**links, "alt_csv_sha256": digest}, arms, values)


def interaction(jepa_accumulated, reference_accumulated, jepa_two_window, reference_two_window):
    """Paired difference of differences fields of four (base,) arms, one value per base."""
    accumulated = jepa_accumulated - reference_accumulated
    two_window = jepa_two_window - reference_two_window
    paired = audit_metrics.paired_contrast(accumulated, two_window)
    change = accumulated - two_window
    return {"accumulated_delta": accumulated.mean(), "two_window_delta": two_window.mean(),
            **{name: paired[name] for name in PAIRED}, "n_positive": int((change > 0).sum()),
            "n_negative": int((change < 0).sum()), "n_zero": int((change == 0).sum())}


def build_table(study):
    """One row per comparator, accumulated score, condition, alpha and metric."""
    sealed, body, rows = study.sealed, study.sealed.body, []
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN, "reading": READING,
        "interval_scope": INTERVAL_SCOPE, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED, "sign_axis": b03.SIGN_AXIS,
        "seal_sha256": sealed.sha256, **study.digests, "ia_commit": kernels.IA_COMMIT,
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        "analysis_source_sha256": e0._sha256(Path(__file__).read_bytes()),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **l12.HORIZON}
    for comparator, accumulated, condition, alpha in product(
            COMPARATORS, ACCUMULATED, STRATA, b03.ALPHAS):
        sides = product((accumulated, MEAN_BANK), (JEPA, comparator))
        keys = {arm: (view, detector, condition, alpha)
                for arm, (detector, view) in zip(ARMS, sides)}
        cuts = {arm: sealed.cuts[view, detector, alpha]
                for arm, (view, detector, *_) in keys.items()}
        ranks = {(cut.rank_level, cut.n_base) for cut in cuts.values()}
        if len(ranks) != 1:
            raise ValueError(f"the four cutoffs at alpha {alpha} differ in rank level or CAL size")
        (rank_level, n_cal), = ranks
        left, right = (study.arms[keys[arm]] for arm in ARMS[:2])
        place = {
            **{name: left[name] for name in (*COHORT, *VIEW)},
            **{f"reference_{name}": right[name] for name in VIEW},
            "view": JEPA, "reference_view": comparator, "accumulated": accumulated,
            "two_window": MEAN_BANK, "alpha": alpha, "rank_level": rank_level, "n_cal": n_cal}
        for arm, key in keys.items():
            row, cut = study.arms[key], cuts[arm]
            found = {"n_prealarm": int(row["n_prealarm_pos"] + row["n_prealarm_neg"]),
                     **{name: row[name] for name in b03.RISK}, "boundary": cut.boundary,
                     "stratum_boundary": cut.stratum_boundaries[condition],
                     "binding_strata": " ".join(cut.binding)}
            place.update({f"{arm}_{name}": value for name, value in found.items()})
        for metric, favors in FAVORS_JEPA.items():
            four = {arm: study.values[key][metric] for arm, key in keys.items()}
            rows.append({
                **shared, **place, "metric": metric, "sign_favoring_jepa": favors,
                "status": COMPLETE, **{f"{arm}_mean": found.mean() for arm, found in four.items()},
                **interaction(**four)})
    return pd.DataFrame(rows, columns=list(COLUMNS))


def main(argv=None):
    """Publish the interaction table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B07 representation by detector interaction")
    parser.add_argument("--seal", type=Path, required=True, help="B03 seal JSON")
    parser.add_argument("--hold-table", type=Path, required=True, help="published HOLD table")
    parser.add_argument("--alt-table", type=Path, required=True, help="published ALT table")
    parser.add_argument("--base-hits", type=Path, required=True, help="local ALT first-hit CSV")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    args, started = parser.parse_args(argv), time.perf_counter()
    e0._check_new(args.output)
    table = build_table(load(args.seal, args.hold_table, args.alt_table, args.base_hits))
    digest = e0.publish(table, args.output)
    for row in table[table["metric"] == r0.LOSS].itertuples():
        print(f"{row.reference_view} {row.accumulated} {row.condition} alpha={row.alpha} "
              f"loss_delta={row.delta:.4f} interval={row.interval}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

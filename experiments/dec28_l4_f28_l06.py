"""F28-L06: score recovery of the frozen F28-L05 channels, and attribution of its outcomes.

CLI: python -m experiments.dec28_l4_f28_l06 STAGE [...]
    contract   --output JSON: every fixed choice; nothing is loaded or drawn
    smoke      --output-dir DIR --private-dir DIR: fit and test on toy codes, on the CPU
    fit        RUN: FIT.json, the seal of every probe
    test       RUN --fit-sha256 HEX: RECOVERY.csv and RECOVERY.json
    attribute  --published DIR --output-dir DIR --code-commit SHA: ATTRIBUTION.csv and
               ATTRIBUTION.json, from the audited L05 aggregates alone
RUN is --published DIR --output-dir DIR --private-dir DIR --source-csv CSV --checkpoint-dir DIR
--lineage-root DIR --device cuda:0 --code-commit SHA, with results/dec28_l4_f28_l05 as published.
Exit status is 0 for a complete stage. Any mismatch raises. No encoder is trained, no detector is
run or selected, and nothing is overwritten. The JSON file of a stage is written last.

Splits: FIT and TEST are one raw DIAG draw each, at replicates of REGION that no other study uses.
PRIVATE_SCALE_X2 doubles the private columns of the same raw rows, so both conditions are paired.
TEST is drawn only after FIT.json has the approved digest and the stored probes have its digests.

Score: s = m' S^-1 x is the Gaussian local score of an observed mean m under the null covariance S
of its own condition. The mean enters the source before the scale, as in L05, so s is the same
number in both conditions, and its information is 2 KL for the shared mean and each private axis.
The 16 axes are a prespecified family of directions. They are not the score of the hidden-axis
mixture that L05 draws, and no detector receives an axis or a score.

Probe: least squares of s on the odd codes in NORM scales, through the origin, which is the known
center of odd codes. One probe per condition, representation and direction, on the same FIT rows.
It knows its condition and reads privileged labels on FIT rows, so it is a diagnostic only.
n_features and n_coefficients count one probe, and n_probes the probes behind a row.

Recovery: the mean over TEST rows of 2 s p - p^2, over the information 2 KL. Its expectation is at
most the share of the score that the codes keep. It can be negative, and it is never clipped. A
low value can be a limit of the linear class. It is no neural KL and no certified bound.

Intervals: TEST rows are independent, so every interval is over rows, given the probes, the maps
and this one world. AVERAGE takes the mean of the 16 axes within a row first. MINIMUM and MAXIMUM
are read from 16 simultaneous Bonferroni intervals, which hold under any dependence of the axes.

Attribution: every published reading and paired contrast of L05, unchanged. RESCUE is
HIGHER_CUTOFF plus ADDED_CHANNEL. A reading at the cutoff of another arm is a diagnostic. effect
is the sign of a contrast, BENEFIT or HARM, for the left arm.
"""
import argparse
import io
import json
import math
import resource
import time
from itertools import product
from pathlib import Path
from statistics import NormalDist
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05 as l05
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, DIAG, HOLD, NORM, OBS_DIM, TICKS
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "F28_L06_V1", "FIXED_SCORE_RECOVERY_AND_DETECTOR_ATTRIBUTION"
AUDITED_COMMIT = "b49fb255d4d88e7c9178ed92ab6bf961b61725d9"
PUBLISHED_DIR = Path(__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l05"
# File digests of the audited L05 receipts; HOLD.json and ALT.json name those of their tables.
PINS = {
    CAL: "952201265374771dacd960ddaacd0a15d47237f80abc16473573744b056ec2bd",
    HOLD: "9dfcd6d52d60009f4572a489712945d567e5f35488c224aad7cdf6bde768c206",
    ALT: "883a70826614429348f6ff059ccb1255c0fc284c9f04bfa1d22aa47cbe29ab32"}
REGION, MAX_ROWS, FIT, TEST = (7300000, 7399999), 4096, "FIT", "TEST"
PRODUCTION, TOY = "W101_INDEPENDENT_DIAG", l05.TOY
RECOVERY, ATTRIBUTION = "RECOVERY", "ATTRIBUTION"


class Split(NamedTuple):
    """One raw DIAG draw: its generator replicate and its number of independent rows."""
    replicate: int
    n_rows: int


# The smoke has its own replicates, so that it never opens a production split.
PLANS = {
    PRODUCTION: {FIT: Split(7300000, MAX_ROWS), TEST: Split(7310000, MAX_ROWS)},
    TOY: {FIT: Split(7390000, 256), TEST: Split(7391000, 256)}}
INFORMATION, SCORE_ATOL = 2.0 * b01.KL, 1e-9
SHARED, FAMILY = l05.SHARED_MEAN, "PRIVATE_AXIS_FAMILY"
TARGETS = SHARED, FAMILY
DIRECTIONS = (SHARED, *(f"PRIVATE_AXIS_{axis:02d}" for axis in range(d0.PRIVATE_DIM)))
ODD_SKETCH8, KNOWN_AXIS, RAW_SCORE = "ODD_SKETCH8", l05.KNOWN_AXIS, "PRIVILEGED_RAW_SCORE"
REPRESENTATIONS = {ODD_SKETCH8: (l05.SKETCH8,), **l05.ARMS}
CHANNELS = {**REPRESENTATIONS, KNOWN_AXIS: (l05.PRIVATE16,)}
PROBE, NO_AXIS = "PROBE", "NO_AXIS_BELONGS_TO_THE_SHARED_MEAN"
PROBE_CLASS = "LEAST_SQUARES_THROUGH_THE_ORIGIN_PER_CONDITION_AND_DIRECTION"
PROBE_ACCESS = "PRIVILEGED_SCORE_LABELS_ON_FIT_ROWS_AND_KNOWN_CONDITION"
AVERAGE, MINIMUM, MAXIMUM = "AVERAGE", "MINIMUM", "MAXIMUM"
Z95, Z_FAMILY = out.Z95, NormalDist().inv_cdf(1.0 - 0.05 / (2 * d0.PRIVATE_DIM))
WALD = "WALD_OVER_TEST_ROWS_GIVEN_THE_PROBES"
SIMULTANEOUS = "BONFERRONI_OVER_16_AXES_GIVEN_THE_PROBES"
# What each published L05 contrast says about a hybrid, and the better sign of each metric.
COMPONENTS = {
    "RESCUE": "TOTAL", "HIGHER_CUTOFF": "CUTOFF", "ADDED_CHANNEL": "CHANNEL",
    "UNCORRECTED_SEARCH": "CROSS_CUTOFF_DIAGNOSTIC", "PCA_CONTROL": "SAME_WIDTH_CONTROL",
    "RANDOM_CONTROL": "SAME_WIDTH_CONTROL", "ENCODER": "SAME_WIDTH_CONTROL"}
BETTER = {b15.BEFORE_OFFSET: 1.0, f28.USEFUL_LOSS: -1.0, r0.LOSS: -1.0, r0.PREALARM: -1.0,
          b03.ALARM_ANY: -1.0}
READINGS = {**out.MEANS, b03.ALARM_ANY: "attained_risk"}


def _contrasts():
    """(question, left, right) of every prespecified recovery contrast."""
    found = []
    for joint, code in l05.CODE_OF.items():
        found += [("ADDED_SKETCH", joint, code), ("ADDED_CODE", joint, ODD_SKETCH8),
                  ("PCA_CONTROL", joint, "ODD_PCA16"), ("RANDOM_CONTROL", joint, "ODD_RANDOM16")]
    return (*found, ("HYBRID_ENCODER", *l05.CODE_OF), ("CODE_ENCODER", *l05.CODE_OF.values()))


CONTRASTS = _contrasts()


def check_plans(plans):
    """Raise unless all splits are distinct bounded replicates of REGION."""
    splits = [split for plan in plans.values() for split in plan.values()]
    inside = all(REGION[0] <= split.replicate <= REGION[1] and 2 <= split.n_rows <= MAX_ROWS
                 for split in splits)
    if not inside or len({split.replicate for split in splits}) < len(splits):
        raise ValueError(f"splits must be distinct replicates of {REGION} with at most "
                         f"{MAX_ROWS} rows, got {splits}")


def budget(name):
    """Access, channels and size of one probe; a known axis reads one column of its channel."""
    channels = CHANNELS.get(name, ("GENERATOR_SCORE",))
    sizes = {KNOWN_AXIS: 1, RAW_SCORE: 0}
    width = sizes[name] if name in sizes else sum(l05.WIDTHS[part] for part in channels)
    return {"representation": name, "access": l05.ACCESS[name in sizes],
            "channels": "+".join(channels), "n_features": width, "n_coefficients": width}


def contract():
    """Every fixed choice of the study, with the digests of the files behind it."""
    check_plans(PLANS)
    files = [Path(part.__file__) for part in (l05, out, b15, parity, i0, d0)] + [Path(__file__)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "seed": e0.SEED, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "audited_commit": AUDITED_COMMIT, "audited_files": PINS,
        "region": REGION, "max_rows": MAX_ROWS, "generator_role": DIAG, "plans": PLANS,
        "strata": b01.STRATA, "pairing": "SAME_RAW_ROWS_IN_BOTH_CONDITIONS",
        "mean_insertion": "LINEAR_SOURCE_BEFORE_THE_NUISANCE_SCALE",
        "directions": DIRECTIONS, "raw_information": INFORMATION,
        "family": "PRESPECIFIED_DIRECTIONS_NOT_THE_HIDDEN_AXIS_MIXTURE",
        "representations": [budget(name) for name in (*CHANNELS, RAW_SCORE)],
        "probe_class": PROBE_CLASS, "probe_access": PROBE_ACCESS,
        "recovery": "MEAN_OF_2SP_MINUS_P2_OVER_RAW_INFORMATION_NEVER_CLIPPED",
        "contrasts": CONTRASTS, "z": [Z95, Z_FAMILY], "intervals": [WALD, SIMULTANEOUS],
        "neural_kl": "NOT_ESTIMATED", "cross_world": "NOT_INFERRED",
        "attribution": COMPONENTS, "operational_change": "NONE",
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def condition_gain(stratum):
    """(64,) scale of every observed column after the nuisance, as the generator applies it."""
    return r0.apply_stratum(np.ones((1, TICKS, OBS_DIM)), stratum, False)[0, -1]


def score_weights(source, stratum):
    """Generator only: (64, 17) weights of the local scores under the null of one condition."""
    gain = condition_gain(stratum)
    shifts = [source.shift, *(l05.private_shift(axis) for axis in range(d0.PRIVATE_DIM))]
    means = gain[:, None] * np.stack(shifts, axis=1)
    covariance = d0.source_covariance(source.world) * np.outer(gain, gain)
    weights = np.linalg.solve(covariance, means)
    found = np.sum(means * weights, axis=0)
    if not np.allclose(found, INFORMATION, rtol=1e-9, atol=0.0):
        raise ValueError(f"raw information must be {INFORMATION} in {stratum}, got {found}")
    return weights


def draw_split(source, name, plan, opened):
    """{stratum: (n, 64) observed null rows} of one open split, all from one raw draw."""
    f28.check_role(name, opened, "drawing")
    split = plan[name]
    raw = d0.sample_rows(source.world, DIAG, split.n_rows, replicate=split.replicate)
    return {stratum: raw * condition_gain(stratum) for stratum in b01.STRATA}


def encode_rows(study, fits, rows):
    """{channel: (n, width)} odd codes in NORM scales, which is what the L05 scores read."""
    codes = l05.encode(study.views, np.stack([rows, -rows])[None])
    return {name: l05._mapped(fits, codes, name)[0, 0] for name in codes}


def observe(study, fits, name, plan, opened):
    """({stratum: (codes, scores)}, identity) of one open split; the codes read rows alone."""
    found, identity = {}, {**plan[name]._asdict(), "generator_role": DIAG}
    for stratum, rows in draw_split(study.source, name, plan, opened).items():
        scores = rows @ score_weights(study.source, stratum)
        found[stratum] = encode_rows(study, fits, rows), scores
        identity[stratum] = {"rows_sha256": array_sha256(rows),
                             "scores_sha256": array_sha256(scores)}
    clean, scaled = (found[stratum][1] for stratum in b01.STRATA)
    if not np.abs(scaled - clean).max() <= SCORE_ATOL:
        raise ValueError(f"the {name} scores differ between the paired conditions")
    return found, identity


def read_design(name, codes):
    """(n, columns) features of one representation, its frozen channels side by side."""
    return np.concatenate([codes[channel] for channel in CHANNELS[name]], axis=1)


def fit_probe(name, codes, scores):
    """(coefficients (columns, 17), rank) of the fixed least-squares rule on FIT rows."""
    design = read_design(name, codes)
    if name == KNOWN_AXIS:
        slopes = np.sum(design * scores[:, 1:], axis=0) / np.sum(design ** 2, axis=0)
        weights, rank = np.hstack([np.zeros((len(slopes), 1)), np.diag(slopes)]), 1
    else:
        weights, _, rank, _ = np.linalg.lstsq(design, scores, rcond=None)
    if not np.isfinite(weights).all():
        raise ValueError(f"{name} coefficients must be finite")
    return np.ascontiguousarray(weights), int(rank)


def qualify(args, scope):
    """(study, fits, lineage) of the frozen L05 channels, or of the toy ones."""
    sealed = None
    if scope == TOY:
        study = l05.toy_study()
    else:
        out.read_published(args.published)
        sealed = out.read_record(args, CAL, PINS[CAL])
        l12._match("library versions", out.versions(), sealed["versions"])
        study = l05.load_study(
            args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)
        out._agree("frozen study", b03._plain(study.identity), sealed["study"])
    fits, norm = l05.fit_channels(study)
    transforms = {name: b02.transform_sha256(fit, b02.DIAGONAL) for name, fit in fits.items()}
    lineage = b03._plain({"study": study.identity, "norm": norm, "transforms": transforms})
    if sealed is not None:
        for name in out.QUALIFIED:
            out._agree(f"frozen {name}", lineage[name], sealed[name])
    return study, fits, lineage


def write_record(args, stage, scope, started, **fields):
    """Write the JSON file of one stage once and print the digest that a later stage quotes."""
    body = b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": scope,
        "contract_sha256": risk._json_sha256(contract()), "audited_commit": AUDITED_COMMIT,
        "code_commit": args.code_commit, "versions": out.versions(), **fields})
    profile = {"seconds": time.perf_counter() - started,
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    output = args.output_dir / f"{stage}.json"
    b03.write_seal({**body, "content_sha256": risk._json_sha256(body), "profile": profile}, output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())} profile={profile}")


def save_private(path, arrays):
    """Write local arrays once, read-only, and return the digest of the file."""
    with open(path, "xb") as file:
        np.savez(file, **arrays)
    path.chmod(0o400)
    return e0._sha256(path.read_bytes())


def load_private(path, digest):
    """{name: array} of one local file, if it has the recorded digest."""
    with np.load(io.BytesIO(out.read_exact(path, digest)), allow_pickle=False) as arrays:
        return {name: np.ascontiguousarray(arrays[name]) for name in arrays.files}


def run_fit(args, scope):
    """Fit every probe on FIT rows and seal it while TEST is still closed."""
    stored = args.private_dir / "PROBES.npz"
    for path in (args.output_dir / f"{FIT}.json", args.output_dir / f"{RECOVERY}.json", stored):
        e0._check_new(path)
    started = time.perf_counter()
    study, fits, lineage = qualify(args, scope)
    found, identity = observe(study, fits, FIT, PLANS[scope], (FIT,))
    weights, probes = {}, {}
    for (stratum, (codes, scores)), name in product(found.items(), CHANNELS):
        key = f"{stratum} {name}"
        weights[key], rank = fit_probe(name, codes, scores)
        probes[key] = {**budget(name), "n_directions": len(DIRECTIONS) - (name == KNOWN_AXIS),
                       "rank": rank, "weights_sha256": array_sha256(weights[key])}
    write_record(args, FIT, scope, started, lineage=lineage, fit_split=identity,
                 test_split="CLOSED", probes=probes, probes_sha256=save_private(stored, weights))


def read_fit(args, scope):
    """(approved FIT.json, {probe: coefficients}), if both are what this code sealed."""
    record = json.loads(out.read_exact(args.output_dir / f"{FIT}.json", args.fit_sha256))
    body = {name: value for name, value in record.items() if name not in out.UNSEALED}
    l12._match("FIT content_sha256", risk._json_sha256(body), record["content_sha256"])
    expected = {"schema": SCHEMA, "stage": FIT, "scope": scope,
                "contract_sha256": risk._json_sha256(contract())}
    for name, value in expected.items():
        l12._match(f"FIT {name}", record.get(name), value)
    weights = load_private(args.private_dir / "PROBES.npz", record["probes_sha256"])
    out._agree("sealed probes", {name: array_sha256(part) for name, part in weights.items()},
               {name: probe["weights_sha256"] for name, probe in record["probes"].items()})
    return record, weights


def wald(values):
    """Mean of independent row values with its interval, kept when negative."""
    n_rows, estimate = len(values), float(values.mean())
    se = float(values.std(ddof=1) / math.sqrt(n_rows))
    return {"status": COMPLETE, "n_rows": n_rows, "estimate": estimate, "se": se,
            "lo95": estimate - Z95 * se, "hi95": estimate + Z95 * se, "interval": WALD}


def family_fields(values):
    """{statistic: fields} of the (n, 16) row terms of the private axes."""
    mean, se = values.mean(axis=0), values.std(axis=0, ddof=1) / math.sqrt(len(values))
    low, high = mean - Z_FAMILY * se, mean + Z_FAMILY * se
    found = {AVERAGE: wald(values.mean(axis=1))}
    for name, pick, axis in ((MINIMUM, np.min, mean.argmin()), (MAXIMUM, np.max, mean.argmax())):
        found[name] = {
            "status": COMPLETE, "n_rows": len(values), "estimate": float(pick(mean)),
            "lo95": float(pick(low)), "hi95": float(pick(high)), "interval": SIMULTANEOUS,
            "attained_at": DIRECTIONS[1 + axis]}
    return found


def row_values(terms, target):
    """(n,) recovery of each row for the shared mean, or averaged over the private axes."""
    return terms[:, 0] if target == SHARED else terms[:, 1:].mean(axis=1)


def build_table(shared, terms, probes):
    """PROBE, family and CONTRAST rows of both conditions; no row is filtered."""
    rows = []

    def pair(question, condition, left, right, values):
        """One paired difference of two representations, or of two conditions of one."""
        reference = {f"reference_{name}": value for name, value in budget(right).items()}
        return {**shared, "record": r0.CONTRAST, "question": question, "condition": condition,
                **budget(left), **reference, **wald(values)}

    for stratum, parts in terms.items():
        for name, values in parts.items():
            at = {**shared, "condition": stratum, **budget(name),
                  "rank": probes.get(f"{stratum} {name}", {}).get("rank")}
            for column, target in enumerate(DIRECTIONS):
                found = wald(values[:, column])
                if name == KNOWN_AXIS and target == SHARED:
                    found = {"status": l05.UNAVAILABLE, "reason": NO_AXIS}
                rows.append({**at, "record": PROBE, "target": target, "n_probes": 1, **found})
            rows += [{**at, "record": FAMILY, "target": FAMILY, "n_probes": d0.PRIVATE_DIM,
                      "statistic": statistic, **found}
                     for statistic, found in family_fields(values[:, 1:]).items()]
        for (question, left, right), target in product(CONTRASTS, TARGETS):
            gap = row_values(parts[left], target) - row_values(parts[right], target)
            rows.append({**pair(question, stratum, left, right, gap), "target": target})
    clean, scaled = (terms[stratum] for stratum in b01.STRATA)
    for name, target in product(REPRESENTATIONS, TARGETS):
        gap = row_values(scaled[name], target) - row_values(clean[name], target)
        rows.append({**pair("X2_MINUS_CLEAN", "PAIRED", name, name, gap), "target": target})
    return pd.DataFrame(rows)


def run_test(args, scope):
    """Open TEST after the approved seal, and publish the recovery of the sealed probes."""
    stored = args.private_dir / "TEST_ROWS.npz"
    outputs = [args.output_dir / f"{RECOVERY}.{end}" for end in ("csv", "json")]
    for path in (*outputs, stored):
        e0._check_new(path)
    started, (record, weights) = time.perf_counter(), read_fit(args, scope)
    study, fits, lineage = qualify(args, scope)
    out._agree("sealed lineage", lineage, record["lineage"])
    found, identity = observe(study, fits, TEST, PLANS[scope], (TEST,))
    kept, terms = {}, {}
    for stratum, (codes, scores) in found.items():
        predicted = {name: read_design(name, codes) @ weights[f"{stratum} {name}"]
                     for name in CHANNELS}
        predicted[RAW_SCORE] = scores
        terms[stratum] = {name: i0.explained_terms(scores, part) / INFORMATION
                          for name, part in predicted.items()}
        kept.update({f"{stratum} {name}": part for name, part in predicted.items()})
    plan = PLANS[scope]
    shared = {
        "schema": SCHEMA, "design": DESIGN, "scope": scope, "fit_sha256": args.fit_sha256,
        "contract_sha256": record["contract_sha256"], "code_commit": args.code_commit,
        "world_id": b01.UNIT.world_id, "init_id": b01.UNIT.init_id, "generator_role": DIAG,
        "fit_replicate": plan[FIT].replicate, "n_fit_rows": plan[FIT].n_rows,
        "test_replicate": plan[TEST].replicate, "raw_information": INFORMATION,
        "probe_class": PROBE_CLASS, "probe_access": PROBE_ACCESS}
    table, private = build_table(shared, terms, record["probes"]), save_private(stored, kept)
    digest = e0.publish(table, outputs[0])
    write_record(args, RECOVERY, scope, started, fit_sha256=args.fit_sha256, lineage=lineage,
                 test_split=identity, rows=len(table), csv=outputs[0].name, csv_sha256=digest,
                 test_rows_sha256=private)
    print(f"{outputs[0].name} rows={len(table)} csv_sha256={digest}")


def read_outcomes(args):
    """({stage: receipt}, {stage: table}) of the audited L05 files; no row is drawn."""
    out.read_published(args.published)
    records, tables, links = {}, {}, {}
    for stage in out.STAGES:
        record = records[stage] = out.read_record(args, stage, PINS[stage], **links)
        links[f"{stage.lower()}_sha256"] = PINS[stage]
        if stage != CAL:
            path = args.published / f"{stage}.csv"
            tables[stage] = out.read_table(out.read_exact(path, record["csv_sha256"]))
    return records, tables


def attribution_table(shared, tables):
    """Every published reading and contrast, with its component and the sign of its effect."""
    constant = [*out.LINKS, *l05.shared_fields(None, None, None)]
    found = pd.concat([part.drop(columns=constant).assign(source_stage=stage)
                       for stage, part in tables.items()], ignore_index=True)
    gain = found["metric"].map(BETTER) * found["delta"]
    found["component"] = found["question"].map(COMPONENTS)
    found["effect"] = np.select([gain > 0.0, gain < 0.0, gain == 0.0],
                                ["BENEFIT", "HARM", "NO_CHANGE"], "NO_CONTRAST")
    clear = (found["lo95"] > 0.0) | (found["hi95"] < 0.0)
    found["interval_excludes_zero"] = clear.astype(object).where(found["lo95"].notna())
    first = [*shared, "source_stage", "component", "effect", "interval_excludes_zero"]
    return found.assign(**shared)[[*first, *(name for name in found if name not in first)]]


def check_attribution(table, cuts):
    """Raise unless cutoffs, contrasts and both components follow from the published readings."""
    rows, values, deltas = table.to_dict("records"), {}, {}
    sides = "", "reference_"
    for row in rows:
        for side in sides:
            arm = row[f"{side}cutoff_arm"]
            if isinstance(arm, str):
                found = row[f"{side}boundary"], row[f"{side}stratum_boundary"]
                sealed = cuts[arm].boundary, cuts[arm].stratum_boundaries[row["condition"]]
                l12._match(f"{arm} sealed cutoffs", found, sealed)
        if row["record"] in (l05.RISK, r0.ARM):
            place = row["target"], row["condition"], row["arm"], row["cutoff_arm"]
            values.update({(metric, *place): row[name] for metric, name in READINGS.items()})
    for row in rows:
        if row["record"] in (l05.RISK_CONTRAST, r0.CONTRAST) and row["status"] == COMPLETE:
            at = row["metric"], row["target"], row["condition"]
            left, right = (values[(*at, row[f"{side}arm"], row[f"{side}cutoff_arm"])]
                           for side in sides)
            name = f"{' '.join(at)} {row['question']}"
            out._agree(name, out.agree(row["delta"], left - right), True)
            deltas[(*at, row["cutoff_arm"], row["question"])] = row["delta"]
    for (*at, question), total in deltas.items():
        if question == "RESCUE":
            parts = [deltas[(*at, part)] for part in ("HIGHER_CUTOFF", "ADDED_CHANNEL")]
            out._agree(f"{' '.join(at)} components", out.agree(total, sum(parts)), True)


def run_attribute(args):
    """Publish the attribution of the frozen L05 outcomes; it draws, scores and ranks nothing."""
    outputs = [args.output_dir / f"{ATTRIBUTION}.{end}" for end in ("csv", "json")]
    for path in outputs:
        e0._check_new(path)
    started, (records, tables) = time.perf_counter(), read_outcomes(args)
    cuts, scope = out.read_cuts(records[CAL]["cuts"]), "W101_FROZEN_L05_AGGREGATES"
    table = attribution_table({
        "schema": SCHEMA, "design": DESIGN, "scope": scope, "code_commit": args.code_commit,
        **{f"{stage.lower()}_sha256": digest for stage, digest in PINS.items()}}, tables)
    check_attribution(table, cuts)
    digest, norm = e0.publish(table, outputs[0]), l05.KEYS[NORM, l05.NONE]
    write_record(
        args, ATTRIBUTION, scope, started, audited_files=PINS,
        source_csv_sha256={stage: records[stage]["csv_sha256"] for stage in tables},
        cutoffs={arm: cut.boundary for arm, cut in cuts.items()},
        search_cost=records[CAL]["search_cost"], operational_change="NONE",
        budget={"norm_bases": norm.n_base, "cal_bases": l05.KEYS[CAL, l05.NONE].n_base,
                "norm_rows_per_channel": norm.n_base * len(b01.SIGNS) * TICKS},
        rows=len(table), csv=outputs[0].name, csv_sha256=digest)
    print(f"{outputs[0].name} rows={len(table)} csv_sha256={digest}")


def _parser():
    """Command line of the five stages."""
    parser = argparse.ArgumentParser(description="F28-L06 score recovery and attribution")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("contract").add_argument(
        "--output", type=Path, required=True, help="new JSON contract")
    for stage in ("smoke", "fit", "test", "attribute"):
        options = stages.add_parser(stage)
        paths = {"--output-dir": "existing directory of the published files"}
        if stage != "attribute":
            paths["--private-dir"] = "existing local directory of mode 0700, apart from the rest"
        if stage == "smoke":
            options.set_defaults(published=PUBLISHED_DIR, code_commit=None)
        else:
            paths["--published"] = "results/dec28_l4_f28_l05 of the audited commit"
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage in ("fit", "test"):
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory",
                          "--lineage-root": "B03 cache root, read for norm/READY.json alone"})
            options.add_argument("--device", required=True, help="cuda:0")
        if stage == "test":
            options.add_argument("--fit-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of FIT.json")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args = _parser().parse_args(argv)
    if args.stage == "contract":
        e0._check_new(args.output)
        fixed = contract()
        b03.write_seal({**fixed, "contract_sha256": risk._json_sha256(fixed)}, args.output)
    elif args.stage == "attribute":
        run_attribute(args)
    else:
        out.check_private(args)
        scope = TOY if args.stage == "smoke" else PRODUCTION
        if args.stage != "test":
            run_fit(args, scope)
        if args.stage == "smoke":
            args.fit_sha256 = e0._sha256((args.output_dir / f"{FIT}.json").read_bytes())
        if args.stage != "fit":
            run_test(args, scope)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

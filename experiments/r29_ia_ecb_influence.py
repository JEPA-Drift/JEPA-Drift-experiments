"""ECB29-I04: CAL epoch influence and PC1 score attribution on one fixed case of the accepted ECB29-I02 monitor."""
import argparse
import hashlib
import json
import math
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

from jepadrift.monitors import bridge_scores as kernel

SCHEMA = "R29_ECB29_I04_INFLUENCE_ATTRIBUTION_V1"
PILOT_SHA256 = "eef764287da13cb467f092c9fcda231991e4963bf0a42f1caacaccbd571941d5"
I01_READY_SHA256 = "0d9a977015e385ffe330d6319d7019912f386e81414ac80a059ff6d92c4d57e3"
I02_READY = dict(
    schema="ECB_DIMENSION_READY_V1", disposition="ECB_DIMENSION_READY", task="ECB29-I02",
    scope="L4_METADATA_CODE_AND_DERIVED_AGGREGATES", source="Source: ECB statistics", values="DERIVED",
    reading="RETROSPECTIVE_CONDITIONAL_SENSITIVITY_AND_NATIVE_ALARM_BURDEN", **dimension.GATES,
    runner=dict(
        module="experiments.r29_ia_ecb_dimension", path="experiments/r29_ia_ecb_dimension.py",
        sha256="882f1137d2ae12571a4bce2997d98c06039873bb4476e1b33f278052888bade4"),
    tests=dict(
        path="tests/test_r29_ia_ecb_dimension.py", focused_checks_passed=93,
        sha256="3e7959160458c2d87ae20e6f4b69d77b300b0a7be2d9229932b81f5434ad4a84"),
    lineage=dict(
        i01_commit="4a909c7b1c913ce758253aee6edfd2834b9e84ed", i01_ready_sha256=I01_READY_SHA256,
        implementer="claude-opus-5-6",
        opus_diff_sha256="7c68bec554cb10fcd3a760996ce9c8eac39ba6f6160c875e6a86e102d91ab4d5"),
    design=dict(
        available_widths=["PCA4", "PCA8", "PCA20"], unavailable_widths=dict(FULL26="CONDITION_ABOVE_LIMIT"),
        variants_per_width=96, paired_backgrounds=2),
    historical_calibration=dict(
        sha256="ec6442d3c63c39e195cef69a7b34e8bca8843d40c7e7d1888ba6e389b98b505f",
        published_pilot_cal_maximum_absolute_difference=dict(
            PCA20=1.2789769243681803E-13, PCA8=5.5067062021407764E-14)),
    outputs_sha256={
        "CALIBRATION.json": "ec6442d3c63c39e195cef69a7b34e8bca8843d40c7e7d1888ba6e389b98b505f",
        "CAL_RECEIPT.json": "b855ea84aafa2ec0c8a96fbd70c87e32a3e905033d1e7c506de36ece3cef57ee",
        "HOLD.json": "2ef5c3a2794e20cae31b9ab0cbe241ef500ad32a40a012fd4f62a72cf931bf0c",
        "SENSITIVITY.json": "d559a06e9b3ee6b96eccf47c0e63b96f5491c82d9f8ddfe96e6fa6305fdcc554",
        "DIAGNOSTICS.json": "5f83a87c8305a48680f07e4cdcf3130cd60145624cf0d15ada83ce12f2ac751c",
        "STATUS.json": "7d7107f7e5ecde90541759b5d46cce2642d49a1ab6c7dcfdbe0fe65defb8a8a5"})
STAGES = ("CALIBRATION", "CAL_RECEIPT", "HOLD", "SENSITIVITY", "DIAGNOSTICS", "STATUS")
FROZEN = ("CAL_INFLUENCE", "DESIGN")
CASE = ("PC1", 0.125, 64)
CASES = tuple(row for row in shared.VARIANTS if (row.target, row.nats, row.duration) == CASE)
DURATION = CASE[2]
PRIMARY = "PRIMARY_HISTORICAL_STRICT_MAX_OF_THREE"
INFLUENCE_ONLY = "INFLUENCE_ONLY_NO_SELECTION_NO_DEPLOYMENT"
OTHER_SCALE = "DIAGNOSTIC_READING_ON_A_DIFFERENT_SCORE_SCALE"
CACHE = "RECONSTRUCTED_IN_MEMORY_ONLY_NO_ACCEPTED_PINNED_CACHE_SUPPLIED"
CLAIMS = dict(
    scope="Retrospective comparison conditional on two reused backgrounds",
    native_kl="NOT_CLAIMED", equal_risk_dominance="NOT_CLAIMED", causal_decomposition="NOT_CLAIMED")
LAYERS = dict(
    information="Retained TRAIN Gaussian proxy information of the representation, reused from the published I02 rows",
    score="Estimation and score changes at a fixed batch, read as changed-interval means, not as a decomposition",
    threshold="Omit-one boundaries read on the fixed PCA20 score trace, separate from every score movement")
RULES = dict(
    anchor="Original PCA20 diagonal score",
    width="Accepted PCA8 score on the same raw variants; its inherited JS dimension term depends on the width",
    mean="Only the causal mean is cut to its first TRAIN PC; it sees no injected sign, scale, onset or future row",
    variance="Accepted identity metric on the same standardized PCA20 paths with mean, dimension and reset fixed",
    movement="Mean score over the 64 changed ticks, each injected path beside the unchanged twin of its background",
    reference="The original PCA20 cutoff is the common numeric reference, fixed before scoring")


@dataclass(frozen=True)
class Contrast:
    """One frozen score contrast: width, working metric and number of retained causal mean coordinates."""
    name: str
    role: str
    width: int
    metric: str
    kept: int
    reading: str

    @property
    def archived(self):
        """Whether I02 archived endpoints of this exact score."""
        return self.metric == "diagonal" and self.kept == self.width


CONTRASTS = (
    Contrast("PCA20_DIAGONAL", "ANCHOR", 20, "diagonal", 20, "ORIGINAL_SCORE"),
    Contrast("PCA8_DIAGONAL", "PROJECTION_WIDTH", 8, "diagonal", 8, "WIDTH_DEPENDENT_JS_DIMENSION_TERM"),
    Contrast(
        "PCA20_DIAGONAL_PC1_MEAN", "MEAN_DIRECTION", 20, "diagonal", 1,
        "PRIVILEGED_PC1_SUBSPACE_MEAN_ATTRIBUTION_ONLY"),
    Contrast("PCA20_IDENTITY", "VARIANCE", 20, "identity", 20, "ACCEPTED_IDENTITY_WORKING_METRIC"))
ANCHOR = CONTRASTS[0]


class Ledger(pilot.Ledger):
    """Stage order and output digests of one run under the ECB29-I04 schema and gates."""

    def save(self, name, payload):
        """Write one aggregate JSON file atomically and record its SHA-256."""
        record = dict(schema=SCHEMA, gates=dimension.GATES, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()

    def frozen(self, name):
        """Payload of one earlier stage read back after checking its recorded digest."""
        data = (self.output / f"{name}.json").read_bytes()
        if hashlib.sha256(data).hexdigest() != self.files[f"{name}.json"]:
            raise pilot.Refusal("FROZEN_STAGE_CHANGED")
        return json.loads(data)

    def seals(self):
        """Digests of both frozen stages, each checked against its file."""
        for name in FROZEN:
            self.frozen(name)
        return {f"{name.lower()}_sha256": self.files[f"{name}.json"] for name in FROZEN}


class TraceCache:
    """Private write-once score traces of the fixed native case, held in memory and never serialized."""

    def __init__(self, fit, batch):
        self.fit, self.batch, self.traces = fit, batch, {}

    def trace(self, width, metric, kept):
        """Read-only scores of one contrast; the accepted kernel witnesses the replay before any restricted mean."""
        key = width, metric, kept
        if key not in self.traces:
            rows = pilot.standardize(self.fit, width, self.batch)
            if kept == width:
                arm = pilot.Arm(f"PCA{width}_{metric.upper()}", width, metric, False)
                scores = pilot.score_arm(self.fit, arm, self.batch, None)
                if not np.allclose(replay_scores(rows, metric, width), scores, rtol=1e-10, atol=1e-10):
                    raise pilot.Refusal("DIAGNOSTIC_REPLAY_MISMATCH")
            else:
                self.trace(width, metric, width)
                scores = replay_scores(rows, metric, kept)
            shared.lock(scores)
            self.traces[key] = scores
        return self.traces[key]


def replay_scores(rows, metric, kept):
    """Causal scores by the accepted kernel operations with only the first causal mean coordinates retained."""
    (paths, ticks, _), windows = rows.shape, kernel.WINDOWS
    scores, capital = np.full((paths, ticks), -np.inf), np.zeros((paths, len(windows)))
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for tick in range(kernel.SCORE_START - 1, ticks):
                means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in windows], axis=1)
                means[..., kept:] = 0.0
                tilt = kernel._tilt(means, rows[:, tick - kernel.MEMORY:tick], metric)
                counts = np.minimum(tick, windows)[:, None]
                capital = np.maximum(0.0, capital + kernel._increments(rows[:, tick], means, tilt, counts))
                scores[:, tick] = capital.max(axis=1)
    except FloatingPointError:
        raise pilot.Refusal("SCORES_NOT_FINITE") from None
    return scores


def check_code():
    """Refuse any accepted source that differs from its pin."""
    dimension.check_code()
    for module, pin in ((dimension, I02_READY["runner"]["sha256"]), (pilot, PILOT_SHA256)):
        if shared.file_sha256(module.__file__) != pin:
            raise pilot.Refusal("ACCEPTED_CODE_MISMATCH")


def approved_ready(path):
    """SHA-256 of the I02 READY file after checking its whole record against the pinned one."""
    try:
        data = path.read_bytes()
        record = json.loads(data)
    except (OSError, ValueError):
        raise pilot.Refusal("I02_READY_UNREADABLE") from None
    if record != I02_READY:
        raise pilot.Refusal("I02_READY_PIN_MISMATCH")
    return hashlib.sha256(data).hexdigest()


def approved_stage(args, name):
    """One published I02 stage after checking its digest, schema, gates and lineage."""
    pins = I02_READY["outputs_sha256"]
    path = getattr(args, f"i02_{name.lower()}")
    record = json.loads(pilot.verified_bytes(path, pins[f"{name}.json"], f"I02_{name}"))
    lineage, sealed = record["provenance"], record.get("calibration_sha256", pins["CALIBRATION.json"])
    found = record["schema"], record["gates"], lineage["ready_sha256"], lineage["code_sha256"], sealed
    if found != (
            dimension.SCHEMA, dimension.GATES, I01_READY_SHA256, I02_READY["runner"]["sha256"],
            pins["CALIBRATION.json"]):
        raise pilot.Refusal(f"I02_{name}_LINEAGE_MISMATCH")
    return record


def approved_calibration(args):
    """Published CAL maxima after reconciling the calibration, its receipt and the final status with the READY."""
    calibration, receipt, status = (approved_stage(args, name) for name in ("CALIBRATION", "CAL_RECEIPT", "STATUS"))
    design, pins = I02_READY["design"], I02_READY["outputs_sha256"]
    found = (
        set(calibration["arms"]), receipt["widths"], receipt["unavailable_widths"], status["status"],
        dict(status["outputs"], **{"STATUS.json": pins["STATUS.json"]}))
    widths = design["available_widths"]
    if found != (set(widths), widths, design["unavailable_widths"], pilot.COMPLETE, pins):
        raise pilot.Refusal("I02_STAGE_MISMATCH")
    return calibration["arms"]


def influence_row(maxima, cutoff):
    """Binding ordinals, runner-up margin and every omit-one boundary of three archived CAL epoch maxima."""
    if len(maxima) != dimension.CAL_EPOCHS or not all(map(math.isfinite, maxima)) or max(maxima) != cutoff:
        raise pilot.Refusal("ARCHIVED_CAL_MAXIMA_INCONSISTENT")
    omitted = []
    for index in range(len(maxima)):
        boundary = max(maxima[:index] + maxima[index + 1:])
        omitted.append(dict(
            omitted_ordinal=index + 1, boundary=boundary, change_from_primary=boundary - cutoff,
            reading=INFLUENCE_ONLY))
    binding = [index + 1 for index, value in enumerate(maxima) if value == cutoff]
    return dict(
        cutoff=cutoff, reading=PRIMARY, binding_ordinals=binding, tied=len(binding) > 1,
        margin_to_runner_up=cutoff - sorted(maxima)[-2], omit_one=omitted)


def influence_payload(arms):
    """CAL epoch influence of every admitted width from the archived maxima alone."""
    table = {
        name: dict(width=row["width"], **influence_row(row["cal_maxima"], row["cutoff"]))
        for name, row in arms.items()}
    if not {f"PCA{contrast.width}" for contrast in CONTRASTS} <= set(table):
        raise pilot.Refusal("CONTRAST_WIDTH_NOT_ADMITTED")
    calibration = I02_READY["outputs_sha256"]["CALIBRATION.json"]
    return dict(
        calibration_sha256=calibration, rule=dimension.CUTOFF_RULE, ordinals="ONE_BASED_CAL_EPOCH_ORDER", arms=table)


def design_payload(influence, digest):
    """Frozen case, contrasts, common numeric reference and labels, written before any score or final aggregate."""
    target, nats, duration = CASE
    return dict(
        cal_influence_sha256=digest, rules=RULES, layers=LAYERS, claims=CLAIMS, cache=CACHE,
        contrasts=[asdict(contrast) for contrast in CONTRASTS],
        case=dict(
            target=target, information_nats=nats, duration=duration, onset_tick=shared.ONSET, signs=shared.SIGNS,
            backgrounds=dimension.BACKGROUNDS, injected_paths=len(CASES), unchanged_twins=shared.BACKGROUNDS),
        common_numeric_reference=dict(
            value=influence["arms"][f"PCA{ANCHOR.width}"]["cutoff"], source=ANCHOR.name, reading=OTHER_SCALE))


def case_batch(contract):
    """Read-only raw batch of the fixed case: the unchanged twins, then the accepted injected copies."""
    batch = np.concatenate([contract.backgrounds, np.stack([shared.injected_epoch(contract, row) for row in CASES])])
    shared.lock(batch)
    return batch


def paired_rows(hits):
    """Endpoints of every injected path beside the unchanged twin of its own background, in the I02 row layout."""
    rows = []
    for case, hit in zip(CASES, hits[shared.BACKGROUNDS:], strict=True):
        own, twin = (dimension.endpoint(tick, DURATION) for tick in (hit, hits[case.background]))
        rows.append(dict(
            target=case.target, information_nats=case.nats, duration=case.duration, sign=case.sign,
            background=dimension.BACKGROUNDS[case.background], **own, twin=twin,
            loss_minus_twin=own["capped_loss"] - twin["capped_loss"]))
    return rows


def boundary_reading(trace, boundary):
    """Strict first-hit partitions and paired endpoints of one fixed trace at one fixed boundary."""
    hits, count = pilot.first_hits(trace, boundary), shared.BACKGROUNDS
    partitions = {
        name: {outcome: int(mask.sum()) for outcome, mask in shared.episode_partition(part, DURATION)[0].items()}
        for name, part in (("injected", hits[count:]), ("unchanged", hits[:count]))}
    return dict(boundary=boundary, partitions=partitions, cases=paired_rows(hits))


def check_archived(traces, boundaries, sensitivity):
    """Refuse reconstructed traces whose primary endpoints differ from the corresponding archived I02 rows."""
    for contrast in CONTRASTS:
        if not contrast.archived:
            continue
        name = f"PCA{contrast.width}"
        published = [
            {field: value for field, value in row.items() if field != "original_64_cap"}
            for row in sensitivity["arms"][name]["variants"]
            if (row["target"], row["information_nats"], row["duration"]) == CASE]
        if boundary_reading(traces[contrast.name], boundaries[name]["cutoff"])["cases"] != published:
            raise pilot.Refusal("ARCHIVED_ENDPOINT_MISMATCH")


def movement_rows(trace, anchor):
    """Changed-interval mean scores beside the own twin and the same reading of the anchor."""
    span, rows = dimension.changed_ticks(DURATION), []
    for path, case in enumerate(CASES, shared.BACKGROUNDS):
        own, twin, base, base_twin = (
            float(scores[index, span].mean()) for scores in (trace, anchor) for index in (path, case.background))
        rows.append(dict(
            sign=case.sign, background=dimension.BACKGROUNDS[case.background], mean_score=own, twin_mean_score=twin,
            own_minus_twin=own - twin, change_from_anchor=(own - twin) - (base - base_twin)))
    return rows


def retained_row(diagnostics, width):
    """Published TRAIN Gaussian proxy information of the fixed target at one width."""
    rows = diagnostics["arms"][width]["retained_information"]
    return next(row for row in rows if (row["target"], row["information_nats"]) == CASE[:2])


def attribution_payload(traces, boundaries, design, diagnostics):
    """Information, score movement and labelled endpoint readings of the frozen contrasts, kept apart."""
    reference, anchor = design["common_numeric_reference"], traces[ANCHOR.name]
    movement = {
        contrast.name: dict(
            role=contrast.role, reading=contrast.reading, js_excess_dimension=contrast.width - 2,
            cases=movement_rows(traces[contrast.name], anchor))
        for contrast in CONTRASTS}
    original = {
        contrast.name: dict(
            reading=PRIMARY, **boundary_reading(traces[contrast.name], boundaries[f"PCA{contrast.width}"]["cutoff"]))
        for contrast in CONTRASTS if contrast.archived}
    common = {
        contrast.name: dict(reading=OTHER_SCALE, **boundary_reading(traces[contrast.name], reference["value"]))
        for contrast in CONTRASTS if contrast != ANCHOR}
    return dict(
        layers=LAYERS, claims=CLAIMS, risk=dimension.RISK, score_movement=movement,
        retained_information={name: retained_row(diagnostics, name) for name in ("PCA20", "PCA8")},
        original_operating_points=original, common_numeric_reference=dict(reference, arms=common))


def influence_readings(trace, row):
    """Every omit-one boundary read on one fixed trace in ordinal order, beside the primary reading."""
    primary, readings = boundary_reading(trace, row["cutoff"]), []
    for item in row["omit_one"]:
        reading = boundary_reading(trace, item["boundary"])
        for case, base in zip(reading["cases"], primary["cases"], strict=True):
            case["change_from_primary"] = dict(
                capped_loss=case["capped_loss"] - base["capped_loss"],
                twin_capped_loss=case["twin"]["capped_loss"] - base["twin"]["capped_loss"],
                loss_minus_twin=case["loss_minus_twin"] - base["loss_minus_twin"])
        readings.append(dict(item, **reading))
    return dict(primary=dict(reading=PRIMARY, **primary), omit_one=readings)


def boundary_payload(trace, boundaries, hold):
    """Threshold influence on the fixed original trace beside the published historical HOLD burden."""
    burden = {
        name: {field: value for field, value in hold["arms"][name].items() if field != "cost"}
        for name in ("PCA20", "PCA8")}
    return dict(
        claims=CLAIMS, risk=dimension.RISK, score=ANCHOR.name, **influence_readings(trace, boundaries["PCA20"]),
        historical_hold=dict(reading="PUBLISHED_I02_BURDEN_AT_THE_PRIMARY_CUTOFFS_NOT_RESCORED", arms=burden))


def execute(args, ledger):
    """Bind the pins, freeze the boundaries and contrasts, then score the fixed case and open the final aggregates."""
    ledger.enter("VERIFY")
    check_code()
    reference, ready_sha256 = dimension.ready_contract(args.ready)
    if ready_sha256 != I01_READY_SHA256:
        raise pilot.Refusal("I01_READY_DIGEST_MISMATCH")
    ledger.provenance.update(
        ready_sha256=ready_sha256, i02_ready_sha256=approved_ready(args.i02_ready),
        i02_outputs_sha256=I02_READY["outputs_sha256"], i02_code_sha256=I02_READY["runner"]["sha256"],
        code_sha256=shared.file_sha256(__file__), kernel_sha256=dimension.KERNEL_SHA256, numpy=np.__version__)
    arms = approved_calibration(args)
    ledger.enter("CAL_INFLUENCE")
    ledger.save("CAL_INFLUENCE", influence_payload(arms))
    ledger.enter("DESIGN")
    ledger.save("DESIGN", design_payload(ledger.frozen("CAL_INFLUENCE"), ledger.files["CAL_INFLUENCE.json"]))
    ledger.enter("CONTRACT")
    contract = shared.load_contract(args.input, args.protocol, args.exposure)
    dimension.check_contract(contract.metadata, reference)
    ledger.provenance.update(group_digests=contract.metadata["group_digests"], contract={
        name: value for name, value in contract.metadata["provenance"].items() if name != "vintage"})
    ledger.enter("TRACES")
    seals, cache = ledger.seals(), TraceCache(contract.grid.fit, case_batch(contract))
    traces = {row.name: cache.trace(row.width, row.metric, row.kept) for row in CONTRASTS}
    ledger.save("TRACE_RECEIPT", dict(
        seals, cache=CACHE, paths=len(cache.batch), contrasts=list(traces), replay_witness="MATCHED_ACCEPTED_KERNEL",
        final_aggregates="NOT_OPENED"))
    ledger.enter("ENDPOINTS")
    boundaries, design = ledger.frozen("CAL_INFLUENCE")["arms"], ledger.frozen("DESIGN")
    check_archived(traces, boundaries, approved_stage(args, "SENSITIVITY"))
    ledger.roles["SENSITIVITY"] = "FIXED_CASE_RECONSTRUCTED_AND_MATCHED"
    ledger.enter("ATTRIBUTION")
    diagnostics = approved_stage(args, "DIAGNOSTICS")
    ledger.save("ATTRIBUTION", dict(seals, **attribution_payload(traces, boundaries, design, diagnostics)))
    ledger.enter("BOUNDARY_INFLUENCE")
    hold = approved_stage(args, "HOLD")
    ledger.save("BOUNDARY_INFLUENCE", dict(seals, **boundary_payload(traces[ANCHOR.name], boundaries, hold)))
    ledger.roles["HOLD"] = "PUBLISHED_AGGREGATE_REUSED"
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I04 CAL influence and PC1 attribution.")
    options = dict(
        input="admitted long-table archive", protocol="frozen protocol JSON",
        exposure="approved aggregate exposure JSON", ready="pinned ECB29-I01 READY JSON",
        i02_ready="pinned ECB29-I02 READY JSON", output="new or empty output directory")
    options.update({f"i02_{name.lower()}": f"pinned ECB29-I02 {name} JSON" for name in STAGES})
    for name, text in options.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=Path, required=True, help=text)
    args = parser.parse_args(argv)
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        usable = not any(args.output.iterdir())
    except OSError:
        usable = False
    if not usable:
        print(pilot.FAILED, "OUTPUT_NOT_AN_EMPTY_DIRECTORY", file=sys.stderr)
        return 2
    ledger = Ledger(args.output, dict(attribution=shared.ATTRIBUTION))
    status, reason, code = pilot.COMPLETE, None, 0
    try:
        execute(args, ledger)
    except pilot.Refusal as stop:
        status, reason, code = pilot.FAILED, stop.reason, 4
    except Exception:
        status, reason, code = pilot.FAILED, "UNEXPECTED_FAILURE", 4
    if reason:
        ledger.close("STOPPED")
    phase = ledger.stages[-1]["phase"]
    try:
        ledger.save("STATUS", dict(
            status=status, phase=phase, reason=reason, stages=ledger.stages, final_roles=ledger.roles,
            outputs=dict(ledger.files)))
    except (OSError, ValueError):
        status, reason, code = pilot.FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

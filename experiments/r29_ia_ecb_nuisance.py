"""ECB29-I06: fixed covariance nuisances and one shape diagnostic under the frozen ECB29-I02 monitors and cutoffs."""
import argparse
import hashlib
import itertools
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as bounded
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

SCHEMA = "R29_ECB29_I06_COVARIANCE_NUISANCE_V1"
COMMITS = dict(
    source_parent="8faed1c09f3f2f236f269d3881a6664eee40b59d", i01="4a909c7b1c913ce758253aee6edfd2834b9e84ed",
    i02="92cb8ad3d78d81222543a735ed73731485d5014a")
I01_READY_SHA256 = "0d9a977015e385ffe330d6319d7019912f386e81414ac80a059ff6d92c4d57e3"
I02_READY_SHA256 = "e72379333322ff60cf9a3507d643be8c65e2e4379ce8c1d35d43e69b714bb678"
DIMENSION_SHA256 = "882f1137d2ae12571a4bce2997d98c06039873bb4476e1b33f278052888bade4"
STAGE_SHA256 = dict(
    CALIBRATION="ec6442d3c63c39e195cef69a7b34e8bca8843d40c7e7d1888ba6e389b98b505f",
    CAL_RECEIPT="b855ea84aafa2ec0c8a96fbd70c87e32a3e905033d1e7c506de36ece3cef57ee",
    STATUS="7d7107f7e5ecde90541759b5d46cce2642d49a1ab6c7dcfdbe0fe65defb8a8a5")
LINEAGE = dict(
    archive_sha256="b5d17f9c2054527565b99161bd77c00f5b848cec08b141a6b0eaf73ad588607a",
    code_sha256="7d56eafde215c5735199117ac5e02fd789f44bd224c3bfcbacecd9750dd7a31e",
    exposure_sha256="94dbc7210255d214c184177928990b1c0375d7e14bdeccbb13df6f4850df67a6",
    manifest_sha256="e008e2a353df0a3a98307941df056d956d7d21966f77e600099576112cc24795",
    pilot_code_sha256="eef764287da13cb467f092c9fcda231991e4963bf0a42f1caacaccbd571941d5",
    protocol_sha256="0462dd6a2b52480d8dae8a155ebf92084065e0c377e63d4b1e17911d4ea9937a")
STAGE_FIELDS = dict(
    CALIBRATION="arms gates provenance rule schema support unavailable_widths",
    CAL_RECEIPT="calibration_sha256 final_roles gates provenance schema unavailable_widths variants widths",
    STATUS="final_roles gates outputs phase provenance reason schema stages status widths")
ARM_FIELDS = {"cal_maxima", "cutoff", "width"}
ARCHIVED_WIDTHS, UNAVAILABLE = ["PCA4", "PCA8", "PCA20"], dict(FULL26="CONDITION_ABOVE_LIMIT")
ARMS = tuple(pilot.Arm(name, bounded.WIDTHS[name], "diagonal", False) for name in ("PCA8", "PCA20"))
DURATION, NATS, SIGNS = 64, 0.125, dict(PC1_PLUS=1.0, PC1_MINUS=-1.0)
WINDOW = bounded.changed_ticks(DURATION)
IDENTITY, SCALE, ROTATION = "IDENTITY", "COMMON_SCALE_3_2", "TRAIN_PC2_PC3_ROTATION_PI_6"
TWIN, SHAPE = "TWIN", "TRAIN_PC4_PC5_UNIT_DETERMINANT_STRETCH"
NUISANCES, TREATMENTS = (IDENTITY, SCALE, ROTATION), (TWIN, *SIGNS, SHAPE)
PATHS = tuple(itertools.product(bounded.BACKGROUNDS, NUISANCES, TREATMENTS))
FACTOR, ANGLE, ROTATED = 1.5, math.pi / 6.0, [2, 3]
STRETCH, STRETCHED = [math.sqrt(3.0 / 2.0), math.sqrt(2.0 / 3.0)], [4, 5]
WITNESS_FLOOR, TOLERANCE = 1e-6, 1e-9
PATH_LIMIT, OUTPUT_LIMIT = 64, 131072
NATIVE, SEMI_SYNTHETIC = "NATIVE_HISTORICAL_UNCHANGED", "SEMI_SYNTHETIC_TRANSFORMED_HISTORICAL"
CONVENTIONS = dict(
    map="Centred rows y about the frozen TRAIN centre become y M on ticks 81 to 144 inclusive, raw elsewhere",
    scale="The common factor multiplies centred returns, so a covariance is multiplied by its square",
    location="The frozen raw PC1 shift is added after the nuisance and is never rescaled by it",
    shape="The stretch acts before the nuisance without a separate shift; the centred window mean is mapped too",
    commutator="Commutator norm of rotated and frozen TRAIN covariance over the squared norm of the PC2-PC3 block",
    separation="Change of the TRAIN log variance ratio of PC4 to PC5 from each nuisance to the stretched nuisance",
    delivered="Covariance change norm of demeaned changed windows over the sum of both norms, and their trace ratio",
    scope="TRAIN witnesses claim no covariance transport to later epochs; no shape detection is guaranteed",
    units="Two base histories; signs, nuisances, treatments and widths are dependent readings without pooled errors",
    attribution="Contrasts are descriptive and carry no causal attribution")
DESIGN = dict(
    arms={arm.name: arm.width for arm in ARMS}, monitor="CAUSAL_DIAGONAL_C02_LR_JS", cutoff_rule=bounded.CUTOFF_RULE,
    clock=dict(
        horizon=shared.HORIZON, first_scored_tick=shared.FIRST_SCORE, onset_tick=shared.ONSET, duration=DURATION,
        last_changed_tick=pilot.LAST_SHIFT),
    nuisances={
        IDENTITY: dict(reference=True), SCALE: dict(return_factor=FACTOR, covariance_factor=FACTOR ** 2),
        ROTATION: dict(train_ranks=ROTATED, angle_radians=ANGLE)},
    location=dict(target="PC1", information_nats=NATS, signs=SIGNS),
    shape=dict(identifier=SHAPE, train_ranks=STRETCHED, return_factors=STRETCH),
    treatments=list(TREATMENTS), base_histories=len(bounded.BACKGROUNDS), loss_cap=DURATION, path_limit=PATH_LIMIT,
    witness_floor=WITNESS_FLOOR, tolerance=TOLERANCE, conventions=CONVENTIONS)


@dataclass(frozen=True, eq=False, repr=False)
class Operators:
    """Private row maps about one TRAIN centre, beside their publishable scalar witnesses."""
    centre: np.ndarray
    nuisances: dict
    target: np.ndarray
    witnesses: dict


class Ledger(bounded.Ledger):
    """Stage order and output digests of one run under the ECB29-I06 schema and the closed gates."""

    def save(self, name, payload):
        """Write one bounded aggregate JSON file atomically and record its SHA-256."""
        record = dict(schema=SCHEMA, gates=bounded.GATES, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        if len(data) > OUTPUT_LIMIT:
            raise pilot.Refusal("OUTPUT_ABOVE_LIMIT")
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()


def plane_map(loadings, ranks, block):
    """Row map acting as a 2 x 2 block on two one-based TRAIN PCs and as the identity on their complement."""
    axes = loadings[:, [rank - 1 for rank in ranks]]
    return np.eye(len(loadings)) + axes @ (block - np.eye(2)) @ axes.T


def log_ratio(covariance, loadings):
    """Log population variance ratio of the two stretched TRAIN PCs under one covariance."""
    first, second = (loadings[:, rank - 1] @ covariance @ loadings[:, rank - 1] for rank in STRETCHED)
    return float(np.log(first / second))


def geometry_witnesses(nuisances, target, loadings, deviations):
    """Normalized TRAIN witnesses of the rotation and of the target, refused when degenerate or unidentifiable."""
    covariance = (loadings * deviations ** 2) @ loadings.T
    moved = {name: linear.T @ covariance @ linear for name, linear in nuisances.items()}
    block = sum(deviations[rank - 1] ** 4 for rank in ROTATED)
    commutator = moved[ROTATION] @ covariance - covariance @ moved[ROTATION]
    rotation = float(np.linalg.norm(commutator) / block)
    if not (math.isfinite(rotation) and rotation > WITNESS_FLOOR):
        raise pilot.Refusal("ROTATION_COMMUTES_WITH_TRAIN_COVARIANCE")
    ratios = {name: log_ratio(after, loadings) for name, after in moved.items()}
    drift = max(abs(value - log_ratio(covariance, loadings)) for value in ratios.values())
    separation = {}
    for name, linear in nuisances.items():
        joint = target @ linear
        separation[name] = log_ratio(joint.T @ covariance @ joint, loadings) - ratios[name]
    finite = all(math.isfinite(value) for value in (drift, *separation.values()))
    if not finite or drift > TOLERANCE or min(map(abs, separation.values())) <= WITNESS_FLOOR:
        raise pilot.Refusal("SHAPE_TARGET_UNIDENTIFIABLE")
    return dict(rotation_commutator=rotation, nuisance_ratio_drift=drift, shape_separation=separation)


def fitted_operators(centre, loadings, deviations):
    """Fixed operators for any independently admitted TRAIN fit: pure, without input, output or ECB state."""
    parts = [np.array(part, dtype=np.float64) for part in (centre, loadings, deviations)]
    centre, loadings, deviations = parts
    count = centre.size
    shaped = centre.shape == deviations.shape == (count,) and loadings.shape == (count, count)
    if not shaped or count < max(STRETCHED) or not all(np.isfinite(part).all() for part in parts):
        raise pilot.Refusal("OPERATOR_GEOMETRY_INVALID")
    skew = np.abs(loadings.T @ loadings - np.eye(count)).max()
    ordered = (np.diff(deviations) <= 0.0).all() and deviations[max(STRETCHED) - 1] > 0.0 and deviations[-1] >= 0.0
    if skew > TOLERANCE or not ordered:
        raise pilot.Refusal("OPERATOR_GEOMETRY_DEGENERATE")
    cosine, sine = math.cos(ANGLE), math.sin(ANGLE)
    nuisances = {
        IDENTITY: np.eye(count), SCALE: FACTOR * np.eye(count),
        ROTATION: plane_map(loadings, ROTATED, np.array([[cosine, sine], [-sine, cosine]]))}
    target = plane_map(loadings, STRETCHED, np.diag(STRETCH))
    witnesses = geometry_witnesses(nuisances, target, loadings, deviations)
    shared.lock(centre, target, *nuisances.values())
    return Operators(centre, nuisances, target, witnesses)


def transformed(rows, operators, linear):
    """Copy of (..., 180, d) raw epochs mapped about the TRAIN centre on ticks 81 to 144 only."""
    if rows.shape[-2:] != (shared.HORIZON, len(operators.centre)):
        raise pilot.Refusal("EPOCH_SHAPE_MISMATCH")
    moved = rows.copy()
    moved[..., WINDOW, :] += (rows[..., WINDOW, :] - operators.centre) @ (linear - np.eye(len(linear)))
    return moved


def treated_paths(raw, operators, shift):
    """Twin, signed location and shape copies of one raw epoch, sharing one treated base under each nuisance."""
    paths = []
    for linear in operators.nuisances.values():
        twin = transformed(raw, operators, linear)
        signed = np.stack([twin] * len(SIGNS))
        signed[:, WINDOW] += np.array(list(SIGNS.values()))[:, None, None] * shift
        paths += [twin, *signed, transformed(raw, operators, operators.target @ linear)]
    return np.stack(paths)


def covariance_change(before, after):
    """Bounded relative norm and trace ratio between the demeaned changed windows of one raw pair."""
    first, second = (np.cov(rows[WINDOW], rowvar=False) for rows in (before, after))
    size, trace = np.linalg.norm(first) + np.linalg.norm(second), np.trace(first)
    if not (size > 0.0 and trace > 0.0):
        raise pilot.Refusal("DELIVERED_WINDOW_DEGENERATE")
    change = float(np.linalg.norm(second - first) / size)
    return dict(relative_change=change, trace_ratio=float(np.trace(second) / trace))


def check_code():
    """Refuse a contract, kernel, pilot or I02 runner source that differs from its accepted pin."""
    bounded.check_code()
    for module, pin in ((bounded, DIMENSION_SHA256), (pilot, LINEAGE["pilot_code_sha256"])):
        if shared.file_sha256(module.__file__) != pin:
            raise pilot.Refusal("ACCEPTED_CODE_MISMATCH")


def check_policy(records):
    """Refuse any archived I02 schema, lineage, role or cutoff departure from the published strict CAL policy."""
    calibration, receipt, status = (records[name] for name in STAGE_SHA256)
    fields = {name: set(names.split()) for name, names in STAGE_FIELDS.items()}
    identity = [(record.get("schema"), record.get("gates")) for record in records.values()]
    if {name: set(record) for name, record in records.items()} != fields or any(
            pair != (bounded.SCHEMA, bounded.GATES) for pair in identity):
        raise pilot.Refusal("I02_SCHEMA_MISMATCH")
    source = calibration["provenance"]
    pins = dict(
        attribution=shared.ATTRIBUTION, code_sha256=DIMENSION_SHA256, kernel_sha256=bounded.KERNEL_SHA256,
        ready_sha256=I01_READY_SHA256, group_digests=bounded.GROUP_DIGESTS)
    matched = all(source.get(name) == pin for name, pin in pins.items()) and all(
        source["contract"].get(name) == pin for name, pin in LINEAGE.items())
    if not matched or any(record["provenance"] != source for record in records.values()):
        raise pilot.Refusal("I02_LINEAGE_MISMATCH")
    closed = dict.fromkeys(("HOLD", "SENSITIVITY"), pilot.NOT_REACHED)
    sealed = dict(
        calibration_sha256=STAGE_SHA256["CALIBRATION"], final_roles=closed, unavailable_widths=UNAVAILABLE,
        variants=len(shared.VARIANTS), widths=ARCHIVED_WIDTHS)
    finished = dict(
        status=pilot.COMPLETE, phase="DIAGNOSTICS", reason=None, final_roles=dict.fromkeys(closed, "SCORED"))
    outputs = {name: status["outputs"].get(f"{name}.json") for name in ("CALIBRATION", "CAL_RECEIPT")}
    if any(receipt[name] != value for name, value in sealed.items()) or any(
            status[name] != value for name, value in finished.items()) or any(
            digest != STAGE_SHA256[name] for name, digest in outputs.items()):
        raise pilot.Refusal("I02_ROLE_MISMATCH")
    arms = calibration["arms"]
    if calibration["rule"] != bounded.CUTOFF_RULE or set(arms) != set(ARCHIVED_WIDTHS):
        raise pilot.Refusal("I02_CUTOFF_MISMATCH")
    for name, row in arms.items():
        maxima = row["cal_maxima"]
        exact = set(row) == ARM_FIELDS and row["width"] == bounded.WIDTHS[name] and len(maxima) == bounded.CAL_EPOCHS
        if not exact or not all(map(math.isfinite, maxima)) or row["cutoff"] != max(maxima):
            raise pilot.Refusal("I02_CUTOFF_MISMATCH")


def archived_calibration(directory):
    """Archived I02 calibration after its stage digests and policy are verified; no cutoff is recomputed."""
    records = {}
    for name, digest in STAGE_SHA256.items():
        records[name] = json.loads(pilot.verified_bytes(directory / f"{name}.json", digest, f"I02_{name}"))
    check_policy(records)
    return records["CALIBRATION"]


def check_local(contract, calibration):
    """Refuse a local contract whose lineage or width support differs from the archived I02 calibration."""
    local, archived = json.loads(json.dumps(contract.metadata["provenance"])), calibration["provenance"]["contract"]
    if any(archived.get(name) != value for name, value in local.items() if name not in ("numpy", "vintage")):
        raise pilot.Refusal("I02_CONTRACT_LINEAGE_MISMATCH")
    sides = [
        {name: (row["width"], row["state"]) for name, row in support.items()}
        for support in (bounded.width_support(contract.grid.fit), calibration["support"])]
    if sides[0] != sides[1]:
        raise pilot.Refusal("I02_SUPPORT_MISMATCH")


def scoring_plan(contract):
    """Bounded path counts per width, read from eligibility masks before any final return is opened."""
    cal, hold = (
        len(pilot.epoch_starts(pilot.true_runs(contract.views[role].eligible), shared.HORIZON))
        for role in ("CAL", "HOLD"))
    if cal != bounded.CAL_EPOCHS:
        raise pilot.Refusal("CAL_EPOCH_COUNT_MISMATCH")
    plan = dict(hold_epochs=hold, hold_paths=hold * len(NUISANCES), sensitivity_paths=len(PATHS))
    if not hold or plan["hold_paths"] + plan["sensitivity_paths"] > PATH_LIMIT:
        raise pilot.Refusal("SCORING_PLAN_REFUSED")
    if len(contract.backgrounds) != len(bounded.BACKGROUNDS):
        raise pilot.Refusal("BACKGROUND_COUNT_MISMATCH")
    return plan


def sealed_cutoffs(ledger, policy):
    """Cutoffs read back from the seal after the frozen design and the archived policy are verified again."""
    design, seal = (
        json.loads(pilot.verified_bytes(ledger.output / f"{name}.json", ledger.files[f"{name}.json"], name))
        for name in ("DESIGN", "SEAL"))
    if design["design"] != DESIGN or seal["design_sha256"] != ledger.files["DESIGN.json"] or seal["arms"] != policy:
        raise pilot.Refusal("SEAL_MISMATCH")
    return {name: row["cutoff"] for name, row in seal["arms"].items()}


def hold_payload(contract, operators, cutoffs):
    """Native HOLD burden beside, and never pooled with, its semi-synthetic nuisance twins."""
    native = bounded.hold_payload(contract, ARMS, cutoffs)
    epochs, table = bounded.role_epochs(contract.views["HOLD"]), {}
    twins = {
        name: transformed(epochs, operators, linear)
        for name, linear in operators.nuisances.items() if name != IDENTITY}
    batch = np.concatenate(list(twins.values()))
    for arm in ARMS:
        begun = time.perf_counter()
        scores = pilot.score_arm(contract.grid.fit, arm, batch, None)
        table[arm.name] = dict(cost=pilot.cost_row(begun, len(batch)), twins={})
        for name, part in zip(twins, np.split(scores, len(twins))):
            row = pilot.replay_row(part, cutoffs[arm.name])
            del row["first_alarm_ticks"]
            table[arm.name]["twins"][name] = row
    delivered = {
        name: [covariance_change(before, after) for before, after in zip(epochs, twin)]
        for name, twin in twins.items()}
    return dict(
        role="HOLD", native=dict(native, label=NATIVE), transformed=dict(
            label=SEMI_SYNTHETIC, null_status="UNKNOWN", arms=table, delivered_covariance=delivered))


def outcome_rows(hits):
    """Endpoints and matched contrasts of each background and nuisance, without pooling the two histories."""
    ends, rows = {path: bounded.endpoint(hit, DURATION) for path, hit in zip(PATHS, hits)}, []
    for background, nuisance in itertools.product(bounded.BACKGROUNDS, NUISANCES):
        chosen = {treatment: ends[background, nuisance, treatment] for treatment in TREATMENTS}
        losses = {treatment: end["capped_loss"] for treatment, end in chosen.items()}
        losses["PC1_SIGN_AVERAGED"] = sum(losses[sign] for sign in SIGNS) / len(SIGNS)
        if nuisance == IDENTITY:
            reference = losses
        rows.append(dict(
            background=background, nuisance=nuisance, outcomes=chosen, sign_averaged_loss=losses["PC1_SIGN_AVERAGED"],
            loss_minus_twin={name: loss - losses[TWIN] for name, loss in losses.items() if name != TWIN},
            loss_minus_identity={name: loss - reference[name] for name, loss in losses.items()}))
    return rows


def delivered_rows(batch):
    """Delivered covariance change of every nuisance against its raw base and of the shape against its twin."""
    epochs, rows = dict(zip(PATHS, batch)), []
    for background, nuisance in itertools.product(bounded.BACKGROUNDS, NUISANCES):
        raw, twin, shape = (
            epochs[background, name, treatment]
            for name, treatment in ((IDENTITY, TWIN), (nuisance, TWIN), (nuisance, SHAPE)))
        rows.append(dict(
            background=background, nuisance=nuisance, nuisance_against_raw=covariance_change(raw, twin),
            shape_against_twin=covariance_change(twin, shape)))
    return rows


def sensitivity_batch(contract, operators):
    """Read-only raw batch in PATHS order, shared by both widths and scored once by each."""
    shift = contract.grid.shifts[shared.TARGETS.index("PC1"), shared.INFORMATION.index(NATS)]
    batch = np.concatenate([treated_paths(raw, operators, shift) for raw in contract.backgrounds])
    shared.lock(batch)
    return batch


def sensitivity_payload(contract, operators, cutoffs):
    """Conditional paired outcomes of the two frozen bases at both widths."""
    batch, table = sensitivity_batch(contract, operators), {}
    for arm in ARMS:
        begun = time.perf_counter()
        scores = pilot.score_arm(contract.grid.fit, arm, batch, None)
        cost = pilot.cost_row(begun, len(batch))
        table[arm.name] = dict(rows=outcome_rows(pilot.first_hits(scores, cutoffs[arm.name])), cost=cost)
    return dict(
        role="SENSITIVITY", labels=dict(identity_twin=NATIVE, other_paths=SEMI_SYNTHETIC), null_status="UNKNOWN",
        base_histories=len(contract.backgrounds), dependent_paths=len(batch), risk=bounded.RISK, arms=table,
        delivered_covariance=delivered_rows(batch))


def execute(args, ledger):
    """Verify the lineage, freeze design and seal, then score HOLD and SENSITIVITY once at each width."""
    ledger.enter("VERIFY")
    check_code()
    pilot.verified_bytes(args.i01_ready, I01_READY_SHA256, "I01_READY")
    pilot.verified_bytes(args.i02_ready, I02_READY_SHA256, "I02_READY")
    reference = bounded.ready_contract(args.i01_ready)[0]
    calibration = archived_calibration(args.i02_stages)
    ledger.provenance.update(
        i01_ready_sha256=I01_READY_SHA256, i02_ready_sha256=I02_READY_SHA256, i02_stage_sha256=STAGE_SHA256,
        i02_code_sha256=DIMENSION_SHA256, kernel_sha256=bounded.KERNEL_SHA256, contract=LINEAGE)
    ledger.enter("CONTRACT")
    contract = shared.load_contract(args.input, args.protocol, args.exposure)
    bounded.check_contract(contract.metadata, reference)
    check_local(contract, calibration)
    ledger.enter("DESIGN")
    plan, fit = scoring_plan(contract), contract.grid.fit
    operators = fitted_operators(fit.centre, fit.loadings, fit.deviations)
    ledger.save("DESIGN", dict(design=DESIGN, scoring_plan=plan, train_witnesses=operators.witnesses))
    ledger.enter("SEAL")
    policy = {arm.name: calibration["arms"][arm.name] for arm in ARMS}
    common = dict(design_sha256=ledger.files["DESIGN.json"])
    ledger.save("SEAL", dict(common, rule=bounded.CUTOFF_RULE, arms=policy, final_roles=dict(ledger.roles)))
    common["seal_sha256"] = ledger.files["SEAL.json"]
    for role, evaluate in (("HOLD", hold_payload), ("SENSITIVITY", sensitivity_payload)):
        cutoffs = sealed_cutoffs(ledger, policy)
        ledger.enter(role)
        ledger.save(role, dict(common, **evaluate(contract, operators, cutoffs)))
        ledger.roles[role] = "SCORED"
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I06 covariance nuisance on financial backgrounds.")
    for name, text in (
            ("--input", "admitted long-table archive"), ("--protocol", "frozen protocol JSON"),
            ("--exposure", "approved aggregate exposure JSON"), ("--i01-ready", "pinned ECB29-I01 READY JSON"),
            ("--i02-ready", "pinned ECB29-I02 READY JSON"), ("--i02-stages", "archived ECB29-I02 stage directory"),
            ("--output", "new or empty output directory")):
        parser.add_argument(name, type=Path, required=True, help=text)
    args = parser.parse_args(argv)
    try:
        args.output.mkdir(parents=True, exist_ok=True)
        usable = not any(args.output.iterdir())
    except OSError:
        usable = False
    if not usable:
        print(pilot.FAILED, "OUTPUT_NOT_AN_EMPTY_DIRECTORY", file=sys.stderr)
        return 2
    ledger = Ledger(args.output, dict(attribution=shared.ATTRIBUTION, commits=COMMITS, numpy=np.__version__))
    ledger.provenance["code_sha256"] = shared.file_sha256(__file__)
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
    except (OSError, ValueError, pilot.Refusal):
        status, reason, code = pilot.FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

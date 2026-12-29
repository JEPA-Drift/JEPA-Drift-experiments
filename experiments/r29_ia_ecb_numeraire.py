"""ECB29-I07: USD numeraire diagnostic of the frozen ECB29-I02 monitors under transported EUR interventions."""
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
from experiments import r29_ia_ecb_nuisance as nuisance
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

SCHEMA = "R29_ECB29_I07_NUMERAIRE_V1"
COMMITS = dict(nuisance.COMMITS, source_parent="bdd1bc5e49324a94895d346ed4c0a50af310cdde")
EUR, USD, RAW = "EUR", "USD", "FULL26"
MEMBERSHIP = dict(frozen_dimension=26, usd_occurrences=1)
TARGETS, NATS, DURATION = tuple(bounded.FAMILIES["PCA_AXIS"][:2]), 0.125, 64
CASES = tuple(
    case for case in shared.VARIANTS
    if case.target in TARGETS and (case.nats, case.duration) == (NATS, DURATION))
POSITIONS = [shared.VARIANTS.index(case) for case in CASES]
WINDOW = bounded.changed_ticks(DURATION)
RELATIVE_TOLERANCE, PATH_LIMIT = 1e-6, 64
SEALED = ("DESIGN", "INFORMATION", "EUR_POLICY", "USD_POLICY")
ORIGINS = dict(EUR="ARCHIVED_I02_CALIBRATION", USD="TRANSFORMED_CAL_EPOCHS_OF_THIS_RUN")
PROXY, UNAVAILABLE = "TRAIN_GAUSSIAN_MODEL_PROXY", "UNAVAILABLE_AT_MATCHED_COMPARISON"
EXCLUSIONS = dict(
    raw_detector="FULL26 is never scored here; the full raw information is the only full-coordinate reference",
    widths="PCA4 belongs to ECB29-I02 and is not part of this comparison",
    interventions="PC12, PC20, RAW_COORDINATE, DENSE, 0.03125 nats and 32 sessions are not scored",
    scores="Full-metric, lagged-RMS, PCA-residual and retuned scores are not substituted for an unavailable arm",
    data="No new acquisition, numeraire search or fresh native observation")
CONVENTIONS = dict(
    map="Row operator A sends the USD slot to -r_USD and every other slot to r_i - r_USD in the original slot order",
    fit="USD centre, covariance and axes come from transformed TRAIN rows only; the EUR fit is the ECB29-I01 fit",
    interventions="Registered EUR shifts d are transported as d A; no direction is chosen in USD coordinates",
    information="Full information uses the accepted EUR TRAIN covariance S and its congruence A' S A",
    retained="Information of the mapped shift under the mapped covariance for the PCA map fitted in each frame",
    tolerance=(
        "Largest absolute departure over the largest absolute reference entry; the refitted centre departure is "
        "instead taken slot by slot over the TRAIN standard deviation of the transported EUR fit"),
    thresholds="Each cutoff is on the score scale of its own frame and width; cutoffs are not compared across them",
    hold="Native alarm burden on shared historical epochs with unknown null status, separate by frame and width",
    units="Two reused base histories with paired signs; no pooled uncertainty is reported",
    scope="Coordinate-dependence diagnostic without causal mechanism or financial-strategy claim")
DESIGN = dict(
    numeraires=[EUR, USD], widths={arm.name: arm.width for arm in nuisance.ARMS}, monitor="CAUSAL_DIAGONAL_C02_LR_JS",
    cutoff_rule=bounded.CUTOFF_RULE, clock=nuisance.DESIGN["clock"], targets=list(TARGETS), information_nats=NATS,
    signs=list(shared.SIGNS), base_histories=len(bounded.BACKGROUNDS), loss_cap=DURATION, path_limit=PATH_LIMIT,
    relative_tolerance=RELATIVE_TOLERANCE, exclusions=EXCLUSIONS, conventions=CONVENTIONS)


@dataclass(frozen=True, eq=False, repr=False)
class Frame:
    """Private coordinate system of one numeraire: transport, TRAIN fit, reference covariance and target shifts."""
    name: str
    linear: np.ndarray
    fit: pilot.Fit
    covariance: np.ndarray
    shifts: np.ndarray
    support: dict

    @property
    def arms(self):
        """Registered arms whose width passes the frozen support rule in this frame."""
        return tuple(arm for arm in nuisance.ARMS if self.support[arm.name]["state"] == pilot.SUPPORTED)

    def seen(self, rows):
        """Raw EUR rows in this frame; the EUR rows themselves are returned unchanged."""
        return rows if self.name == EUR else rows @ self.linear


class Ledger(bounded.Ledger):
    """Stage order and output digests of one run under the ECB29-I07 schema and the closed gates."""

    def save(self, name, payload):
        """Write one bounded aggregate JSON file atomically and record its SHA-256."""
        record = dict(schema=SCHEMA, gates=bounded.GATES, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        if len(data) > nuisance.OUTPUT_LIMIT:
            raise pilot.Refusal("OUTPUT_ABOVE_LIMIT")
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()


def usd_slot(codes):
    """Position of the single USD slot of the reconciled 26-code universe."""
    found = codes.count(USD)
    if found != MEMBERSHIP["usd_occurrences"]:
        raise pilot.Refusal("USD_SLOT_DUPLICATED" if found else "USD_SLOT_MISSING")
    if not len(codes) == len(set(codes)) == MEMBERSHIP["frozen_dimension"]:
        raise pilot.Refusal("USD_UNIVERSE_MISMATCH")
    return codes.index(USD)


def row_operator(dimension, slot):
    """Self-inverse row map A: column `slot` of x A is -x_slot and every other column i is x_i - x_slot."""
    linear = np.eye(dimension)
    linear[slot] = -1.0
    return linear


def numeraire_frames(contract):
    """(EUR, USD) frames: the accepted EUR fit, and the USD fit of transformed TRAIN rows alone."""
    grid, linear = contract.grid, row_operator(len(contract.codes), usd_slot(contract.codes))
    fit, diagnostics = pilot.fit_train(contract.views["TRAIN"].rows @ linear)
    if fit is None:
        raise pilot.Refusal(f"USD_{diagnostics['reason']}")
    shifts = grid.shifts[[shared.TARGETS.index(target) for target in TARGETS], shared.INFORMATION.index(NATS)]
    congruent = linear.T @ grid.covariance @ linear
    congruent, moved = (congruent + congruent.T) / 2.0, shifts @ linear
    shared.lock(linear, congruent, shifts, moved, fit.centre, fit.loadings, fit.deviations)
    return (
        Frame(EUR, np.eye(len(linear)), grid.fit, grid.covariance, shifts, bounded.width_support(grid.fit)),
        Frame(USD, linear, fit, congruent, moved, bounded.width_support(fit)))


def relative_gap(values, reference):
    """Largest absolute departure over the largest absolute reference entry."""
    return float(np.abs(values - reference).max() / np.abs(reference).max())


def centre_gap(centre, reference, covariance):
    """Largest centre departure in standard deviations of its slot, or infinity without finite positive scales."""
    variances = np.diagonal(covariance)
    finite = all(np.isfinite(values).all() for values in (centre, reference, variances))
    if not finite or (variances <= 0.0).any():
        return math.inf
    return float((np.abs(centre - reference) / np.sqrt(variances)).max())


def covariance_rank(covariance):
    """Numerical rank after scaling to a unit diagonal, or zero without a finite positive diagonal."""
    scales = np.diagonal(covariance)
    if not np.isfinite(covariance).all() or (scales <= 0.0).any():
        return 0
    return int(np.linalg.matrix_rank(covariance / np.sqrt(np.outer(scales, scales)), hermitian=True))


def fitted_covariance(fit):
    """TRAIN covariance rebuilt from the axes and standard deviations of one fit."""
    return (fit.loadings * fit.deviations ** 2) @ fit.loadings.T


def numerical_witnesses(frames):
    """Rank and invariance witnesses of the coordinate change, refused outside the named relative tolerance."""
    first, second = frames
    linear, reference = second.linear, np.full(len(TARGETS), NATS)
    if not np.array_equal(linear @ linear, np.eye(len(linear))):
        raise pilot.Refusal("NUMERAIRE_MAP_NOT_SELF_INVERSE")
    ranks = {frame.name: covariance_rank(frame.covariance) for frame in frames}
    if set(ranks.values()) != {len(linear)}:
        raise pilot.Refusal("COVARIANCE_RANK_DEFICIENT")
    transported = linear.T @ fitted_covariance(first.fit) @ linear
    gaps = dict(
        refit_centre=centre_gap(second.fit.centre, first.fit.centre @ linear, transported),
        refit_covariance=relative_gap(fitted_covariance(second.fit), transported))
    for frame in frames:
        full = shared.gaussian_information(frame.shifts, frame.covariance)
        gaps[f"{frame.name.lower()}_information"] = relative_gap(full, reference)
    if not all(gap <= RELATIVE_TOLERANCE for gap in gaps.values()):
        raise pilot.Refusal("NUMERAIRE_INVARIANCE_NOT_VERIFIED")
    return dict(map_self_inverse=True, covariance_rank=ranks, relative_gaps=gaps)


def retained_row(frame, arm):
    """TRAIN variance share and retained model information of one width, or its explicit unsupported state."""
    state, width = frame.support[arm.name]["state"], arm.width
    if state != pilot.SUPPORTED:
        return dict(status=state)
    kept = shared.retained_information(frame.shifts, frame.covariance, bounded.linear_map(frame.fit, width))
    if not (np.isfinite(kept).all() and kept.max() <= NATS * (1.0 + RELATIVE_TOLERANCE)):
        raise pilot.Refusal("RETAINED_INFORMATION_INVALID")
    variances = frame.fit.deviations ** 2
    return dict(
        status=state, train_variance_share=float(variances[:width].sum() / variances.sum()),
        targets={
            target: dict(retained_nats=value, retained_share=value / NATS)
            for target, value in zip(TARGETS, kept.tolist())})


def information_payload(contract, frames, witnesses):
    """Full raw information beside retained information by frame and width, as a model proxy only."""
    table = {}
    for frame in frames:
        full = shared.gaussian_information(frame.shifts, frame.covariance)
        table[frame.name] = dict(
            full_raw_nats=dict(zip(TARGETS, full.tolist())),
            retained={arm.name: retained_row(frame, arm) for arm in nuisance.ARMS})
    return dict(
        reading=PROXY, covariance_rule=contract.grid.rule, registered_nats=NATS, witnesses=witnesses, frames=table)


def matched_widths(frames):
    """Registered widths supported in both frames."""
    supported = [{arm.name for arm in frame.arms} for frame in frames]
    return [arm.name for arm in nuisance.ARMS if all(arm.name in names for names in supported)]


def support_payload(frames):
    """Support by frame and width, matched widths and the explicit state of the unavailable raw detector."""
    states = {frame.name: frame.support[RAW]["state"] for frame in frames}
    if all(state == pilot.SUPPORTED for state in states.values()):
        raise pilot.Refusal("RAW_DETECTOR_EXCLUSION_NOT_CONFIRMED")
    names = [arm.name for arm in nuisance.ARMS]
    return dict(
        widths={frame.name: {name: frame.support[name] for name in (*names, RAW)} for frame in frames},
        matched_widths=matched_widths(frames), raw_detector=dict(status=UNAVAILABLE, states=states))


def scoring_plan(contract, frames):
    """Bounded path counts, read from the eligibility masks before any final return is opened."""
    cal, hold = (
        len(pilot.epoch_starts(pilot.true_runs(contract.views[role].eligible), shared.HORIZON))
        for role in ("CAL", "HOLD"))
    if cal != bounded.CAL_EPOCHS:
        raise pilot.Refusal("CAL_EPOCH_COUNT_MISMATCH")
    if len(contract.backgrounds) != len(bounded.BACKGROUNDS):
        raise pilot.Refusal("BACKGROUND_COUNT_MISMATCH")
    paths, scorings = len(bounded.BACKGROUNDS) + len(CASES), sum(len(frame.arms) for frame in frames)
    total = scorings * (hold + paths)
    if not hold or total > PATH_LIMIT:
        raise pilot.Refusal("SCORING_PLAN_REFUSED")
    return dict(
        usd_cal_paths=cal * len(frames[1].arms), hold_epochs=hold, sensitivity_paths=paths,
        frame_width_scorings=scorings, final_scored_paths=total)


def seal_policies(ledger, policies):
    """Persist both cutoff policies, then bind them with the design and the information record in one seal."""
    for name, arms in policies.items():
        ledger.save(f"{name}_POLICY", dict(rule=bounded.CUTOFF_RULE, origin=ORIGINS[name], arms=arms))
    digests = {name: ledger.files[f"{name}.json"] for name in SEALED}
    ledger.save("SEAL", dict(sealed_sha256=digests, final_roles=dict(ledger.roles)))


def sealed_cutoffs(ledger, policies):
    """Cutoffs read back by frame after the seal, the design and both strict CAL policies are verified again."""
    records = {
        name: json.loads(pilot.verified_bytes(ledger.output / f"{name}.json", ledger.files[f"{name}.json"], name))
        for name in (*SEALED, "SEAL")}
    digests = {name: ledger.files[f"{name}.json"] for name in SEALED}
    stored = {name: records[f"{name}_POLICY"]["arms"] for name in policies}
    if (records["DESIGN"]["design"], records["SEAL"]["sealed_sha256"], stored) != (DESIGN, digests, policies):
        raise pilot.Refusal("SEAL_MISMATCH")
    for row in itertools.chain.from_iterable(arms.values() for arms in stored.values()):
        maxima = row["cal_maxima"]
        exact = len(maxima) == bounded.CAL_EPOCHS and all(map(math.isfinite, maxima))
        if not exact or row["cutoff"] != max(maxima):
            raise pilot.Refusal("CUTOFF_RULE_MISMATCH")
    return {name: {arm: row["cutoff"] for arm, row in arms.items()} for name, arms in stored.items()}


def scored(frame, arm, rows):
    """(scores, cost) of one supported arm on rows already expressed in its frame."""
    begun = time.perf_counter()
    scores = pilot.score_arm(frame.fit, arm, rows, None)
    return scores, pilot.cost_row(begun, len(rows))


def hold_payload(contract, frames, cutoffs):
    """Native retrospective HOLD burden by frame and width on the same historical epochs."""
    raw, table = bounded.role_epochs(contract.views["HOLD"]), {}
    for frame in frames:
        rows, table[frame.name] = frame.seen(raw), {}
        for arm in frame.arms:
            scores, cost = scored(frame, arm, rows)
            burden = pilot.replay_row(scores, cutoffs[frame.name][arm.name])
            del burden["first_alarm_ticks"]
            table[frame.name][arm.name] = dict(burden, cost=cost)
    return dict(
        role="HOLD", label=nuisance.NATIVE, null_status="UNKNOWN", shared_epochs=len(raw),
        exposure=contract.metadata["counts"]["roles"]["HOLD"], risk=bounded.RISK, frames=table)


def sensitivity_batches(contract, frames):
    """Read-only batches by frame, unchanged twins first, after checking the transported interventions."""
    raw = np.concatenate([contract.backgrounds, np.stack([shared.injected_epoch(contract, case) for case in CASES])])
    batches, bases = {frame.name: frame.seen(raw) for frame in frames}, [case.background for case in CASES]
    for frame in frames:
        expected = frame.seen(contract.backgrounds)[bases]
        signed = np.stack([case.sign * frame.shifts[TARGETS.index(case.target)] for case in CASES])
        expected[:, WINDOW] += signed[:, None]
        if not relative_gap(batches[frame.name][len(bounded.BACKGROUNDS):], expected) <= RELATIVE_TOLERANCE:
            raise pilot.Refusal("TRANSPORTED_INTERVENTION_MISMATCH")
    shared.lock(*batches.values())
    return batches


def case_rows(hits):
    """Endpoints of the registered cases beside their own twins, in the row layout published by ECB29-I02."""
    twins = len(bounded.BACKGROUNDS)
    full = np.zeros(twins + len(shared.VARIANTS), dtype=np.int64)
    full[:twins] = hits[:twins]
    full[twins + np.array(POSITIONS)] = hits[twins:]
    rows = bounded.comparison_rows(full)
    return [rows[position] for position in POSITIONS]


def base_losses(rows):
    """Twin loss and sign-averaged losses of every background and target, with both signs paired."""
    table = {}
    for base in itertools.product(bounded.BACKGROUNDS, TARGETS):
        pair = [row for row in rows if (row["background"], row["target"]) == base]
        if sorted(row["sign"] for row in pair) != [-1, 1]:
            raise pilot.Refusal("SIGN_PAIR_INCOMPLETE")
        table[base] = dict(
            twin_loss=pair[0]["twin"]["capped_loss"],
            sign_averaged_loss=sum(row["capped_loss"] for row in pair) / 2.0,
            sign_averaged_loss_minus_twin=sum(row["loss_minus_twin"] for row in pair) / 2.0)
    return table


def frame_contrasts(eur_rows, usd_rows):
    """Conditional USD minus EUR losses of each base history and target, never pooled across histories."""
    first, second = base_losses(eur_rows), base_losses(usd_rows)
    return [
        dict(
            background=background, target=target, eur=losses, usd=second[background, target],
            usd_minus_eur={name: second[background, target][name] - loss for name, loss in losses.items()})
        for (background, target), losses in first.items()]


def sensitivity_payload(contract, frames, cutoffs):
    """Conditional paired outcomes of the two frozen bases by frame and width, with matched-width contrasts."""
    batches, table = sensitivity_batches(contract, frames), {}
    for frame in frames:
        table[frame.name] = {}
        for arm in frame.arms:
            scores, cost = scored(frame, arm, batches[frame.name])
            hits = pilot.first_hits(scores, cutoffs[frame.name][arm.name])
            table[frame.name][arm.name] = dict(rows=case_rows(hits), cost=cost)
    contrasts = {
        name: frame_contrasts(table[EUR][name]["rows"], table[USD][name]["rows"]) for name in matched_widths(frames)}
    return dict(
        role="SENSITIVITY", null_status="UNKNOWN", base_histories=len(contract.backgrounds),
        dependent_paths=len(batches[EUR]), risk=bounded.RISK, frames=table, matched_contrasts=contrasts,
        eur_identity_reconciliation="PENDING_LATER_COMPARISON_WITH_PUBLISHED_I02_ROWS")


def execute(args, ledger):
    """Verify the lineage, freeze design, information and both policies, then score the final roles once."""
    ledger.enter("VERIFY")
    nuisance.check_code()
    pilot.verified_bytes(args.i01_ready, nuisance.I01_READY_SHA256, "I01_READY")
    pilot.verified_bytes(args.i02_ready, nuisance.I02_READY_SHA256, "I02_READY")
    reference = bounded.ready_contract(args.i01_ready)[0]
    calibration = nuisance.archived_calibration(args.i02_stages)
    ledger.provenance.update(
        i01_ready_sha256=nuisance.I01_READY_SHA256, i02_ready_sha256=nuisance.I02_READY_SHA256,
        i02_stage_sha256=nuisance.STAGE_SHA256, i02_code_sha256=nuisance.DIMENSION_SHA256,
        i06_code_sha256=shared.file_sha256(nuisance.__file__), kernel_sha256=bounded.KERNEL_SHA256,
        contract=nuisance.LINEAGE)
    ledger.enter("CONTRACT")
    contract = shared.load_contract(args.input, args.protocol, args.exposure)
    bounded.check_contract(contract.metadata, reference)
    nuisance.check_local(contract, calibration)
    ledger.enter("DESIGN")
    frames = numeraire_frames(contract)
    support, witnesses = support_payload(frames), numerical_witnesses(frames)
    ledger.arms = {
        name: {width: row["state"] for width, row in rows.items()} for name, rows in support["widths"].items()}
    plan = scoring_plan(contract, frames)
    ledger.save("DESIGN", dict(design=DESIGN, usd_membership=MEMBERSHIP, support=support, scoring_plan=plan))
    ledger.save("INFORMATION", information_payload(contract, frames, witnesses))
    ledger.enter("CAL")
    usd, epochs = frames[1], bounded.role_epochs(contract.views["CAL"])
    policies = {
        EUR: {arm.name: calibration["arms"][arm.name] for arm in frames[0].arms},
        USD: bounded.calibrate(usd.fit, usd.arms, usd.seen(epochs))}
    ledger.enter("SEAL")
    seal_policies(ledger, policies)
    common = dict(seal_sha256=ledger.files["SEAL.json"], width_states=ledger.arms)
    for role, evaluate in (("HOLD", hold_payload), ("SENSITIVITY", sensitivity_payload)):
        cutoffs = sealed_cutoffs(ledger, policies)
        ledger.enter(role)
        ledger.save(role, dict(common, **evaluate(contract, frames, cutoffs)))
        ledger.roles[role] = "SCORED"
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I07 numeraire diagnostic.")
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
    ledger.arms = dict.fromkeys((EUR, USD), pilot.NOT_REACHED)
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
            widths=ledger.arms, outputs=dict(ledger.files)))
    except (OSError, ValueError, pilot.Refusal):
        status, reason, code = pilot.FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

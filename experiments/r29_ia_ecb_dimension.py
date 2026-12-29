"""ECB29-I02: fixed PCA widths of the accepted LR-JS monitor against the frozen ECB29-I01 injected support."""
import argparse
import hashlib
import itertools
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

from jepadrift.monitors import bridge_scores as kernel

SCHEMA = "R29_ECB29_I02_DIMENSION_SUPPORT_V1"
CONTRACT_SHA256 = "7d56eafde215c5735199117ac5e02fd789f44bd224c3bfcbacecd9750dd7a31e"
KERNEL_SHA256 = "7d475e2c2cb98171ff97802d94ba1afb29e6bd14180ed9a5ad8879599f1224f1"
GROUP_DIGESTS = dict(
    derived="dd84391368e41e59857ba5e599b131577d9c6d9529377d1d0f0c320d181140b8",
    design="729a3c0bc05242989cc14cabf611592d5c9a2206876c29b1bd8b432d61d76941",
    fitted="9d4ce63d8dde60587cafc2a37a7de1e7ab7e692ce5c94c88272efd21485937ce",
    source="e38bb0a6a18c5b7c6fac6a6a828bb9324aca4d515eef1a4d00d15bfaebec4c9c")
GATES = dict(finance_gate="FINANCE_TRANSFER_BLOCKED", l4_receiving_admission_required=True)
READY_PINS = dict(schema="ECB_COMMON_READY_V1", disposition="ECB_COMMON_READY", task="ECB29-I01", **GATES)
WIDTHS = dict(PCA4=4, PCA8=8, PCA20=20, FULL26=26)
BACKGROUNDS = ("B1", "B2")
FAMILIES = {
    kind: [target for target, other in shared.ALIGNMENT.items() if other == kind]
    for kind in dict.fromkeys(shared.ALIGNMENT.values())}
CAL_EPOCHS, NEGLIGIBLE_SHARE = 3, 1e-9
RETAINED, NEGLIGIBLE = "RETAINED", "NEGLIGIBLE_RETAINED_INFORMATION"
DEFINED, NO_DIRECTION = "DEFINED", "NO_NONZERO_ESTIMATED_DIRECTION"
CUTOFF_RULE = "SCORE STRICTLY ABOVE THE MAXIMUM OF THREE DISJOINT CAL EPOCH MAXIMA; DESCRIPTIVE HISTORICAL REFERENCE"
RISK = dict(
    empirical="Retrospective first-hit counts on the stated epochs only; the native null status is unknown",
    model_based_risk="NOT_COMPUTED; TRAIN Gaussian information is a scale proxy and no native KL",
    analytic_guarantee="NONE")
CONVENTIONS = dict(
    retained="TRAIN Gaussian information of the mapped shift d A under A' S A for the standardized map A of each width",
    zero_gain="Share of changed ticks whose positive-part James-Stein gain is zero, by strictly past window",
    conditioning="Largest over smallest diagonal entry of the accepted shrunk covariance of the 64 previous rows",
    alignment=(
        "Signed cosine of the gain-scaled diagonal-precision scoring direction and the signed mapped target d A, with "
        "the Euclidean inner product of standardized TRAIN PCA coordinates, over changed ticks with nonzero direction"),
    units="Ticks, windows, signs, amplitudes and durations are dependent readings of two backgrounds",
    thresholds="Each cutoff is a historical reference on the score scale of its own width, without secondary tuning")


@dataclass(frozen=True, eq=False, repr=False)
class Trace:
    """Private causal monitor internals by path and tick, never serialized."""
    scores: np.ndarray
    gains: np.ndarray
    conditions: np.ndarray
    directions: np.ndarray


class Ledger(pilot.Ledger):
    """Stage order and output digests of one run under the ECB29-I02 schema and gates."""

    def save(self, name, payload):
        """Write one aggregate JSON file atomically and record its SHA-256."""
        record = dict(schema=SCHEMA, gates=GATES, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()


def check_code():
    """Refuse a contract or kernel source that differs from its accepted pin."""
    for module, pin in ((shared, CONTRACT_SHA256), (kernel, KERNEL_SHA256)):
        if shared.file_sha256(module.__file__) != pin:
            raise pilot.Refusal("ACCEPTED_CODE_MISMATCH")


def ready_contract(path):
    """(contract, SHA-256) of the READY file after checking its pins and recomputing its digest groups."""
    try:
        data = path.read_bytes()
        ready = json.loads(data)
    except (OSError, ValueError):
        raise pilot.Refusal("READY_UNREADABLE") from None
    reference = ready["contract"]
    pins = {name: ready.get(name) for name in READY_PINS}
    groups = reference["group_digests"], shared.group_digests(reference["digests"])
    if pins != READY_PINS or ready["runner"]["sha256"] != CONTRACT_SHA256 or groups != (GROUP_DIGESTS, GROUP_DIGESTS):
        raise pilot.Refusal("READY_PIN_MISMATCH")
    return reference, hashlib.sha256(data).hexdigest()


def check_contract(metadata, reference):
    """Refuse any digest group or other material departure from the reconciled READY contract."""
    local = json.loads(json.dumps(metadata))
    for group, digest in GROUP_DIGESTS.items():
        if local["group_digests"].get(group) != digest:
            raise pilot.Refusal(f"CONTRACT_{group.upper()}_GROUP_MISMATCH")
    sides = [
        dict(side, provenance={name: value for name, value in side["provenance"].items() if name != "numpy"})
        for side in (local, reference)]
    if sides[0] != sides[1]:
        raise pilot.Refusal("CONTRACT_METADATA_MISMATCH")


def width_support(fit):
    """Support state and condition of every width under the accepted pilot eigenvalue rule."""
    variances, support = fit.deviations ** 2, {}
    for name, width in WIDTHS.items():
        state, condition = pilot.SUPPORTED, None
        if len(variances) < width:
            state = "SELECTED_CURRENCIES_BELOW_WIDTH"
        elif variances[width - 1] <= 0.0:
            state = "NONPOSITIVE_RETAINED_EIGENVALUE"
        else:
            condition = float(variances[0] / variances[width - 1])
            if condition > pilot.MAX_CONDITION:
                state = "CONDITION_ABOVE_LIMIT"
        support[name] = dict(width=width, state=state, condition=condition)
    return support


def linear_map(fit, width):
    """Raw-to-standardized linear map of the leading TRAIN PCA coordinates."""
    return fit.loadings[:, :width] / fit.deviations[:width]


def role_epochs(view):
    """Disjoint 180-session return epochs of one contract role."""
    return pilot.epoch_panels(view.returns, pilot.true_runs(view.eligible))


def calibrate(fit, arms, epochs):
    """CAL epoch maxima and primary cutoff of every available width."""
    if len(epochs) != CAL_EPOCHS:
        raise pilot.Refusal("CAL_EPOCH_COUNT_MISMATCH")
    table = {}
    for arm in arms:
        maxima = pilot.score_arm(fit, arm, epochs, None).max(axis=1)
        table[arm.name] = dict(width=arm.width, cal_maxima=maxima.tolist(), cutoff=float(maxima.max()))
    return table


def hold_payload(contract, arms, cutoffs):
    """Native HOLD burden of every available width beside its eligible and scored exposure."""
    epochs, table = role_epochs(contract.views["HOLD"]), {}
    counts = contract.metadata["counts"]["roles"]["HOLD"]
    exposure = dict(
        counts, epochs=len(epochs), epoch_sessions=len(epochs) * pilot.HORIZON,
        discarded_tail_intervals=counts["eligible_intervals"] - len(epochs) * pilot.HORIZON,
        scored_sessions=len(epochs) * (pilot.HORIZON - kernel.SCORE_START + 1))
    for arm in arms:
        begun = time.perf_counter()
        scores = pilot.score_arm(contract.grid.fit, arm, epochs, None)
        cost = pilot.cost_row(begun, len(epochs))
        row = pilot.replay_row(scores, cutoffs[arm.name])
        del row["first_alarm_ticks"]
        table[arm.name] = dict(row, cost=cost)
    return dict(role="HOLD", exposure=exposure, risk=RISK, arms=table)


def sensitivity_batch(contract):
    """Read-only raw batch shared by every width: the unchanged twins, then the registered variants."""
    injected = [shared.injected_epoch(contract, variant) for variant in shared.VARIANTS]
    batch = np.concatenate([contract.backgrounds, np.stack(injected)])
    shared.lock(batch)
    return batch


def endpoint(hit, duration):
    """Partition, inclusive useful delay and episode-capped loss of one first hit."""
    masks, delay = shared.episode_partition(np.array([hit]), duration)
    useful = int(delay[0]) if masks["useful"][0] else None
    outcome = next(name for name, mask in masks.items() if mask[0])
    return dict(outcome=outcome, useful_delay=useful, capped_loss=duration if useful is None else useful)


def comparison_rows(hits):
    """Endpoints of all variants, each beside the unchanged twin of its own background."""
    rows = []
    for variant, hit in zip(shared.VARIANTS, hits[len(BACKGROUNDS):]):
        twin_hit = hits[variant.background]
        own, twin = endpoint(hit, variant.duration), endpoint(twin_hit, variant.duration)
        row = dict(
            target=variant.target, information_nats=variant.nats, duration=variant.duration, sign=variant.sign,
            background=BACKGROUNDS[variant.background], **own, twin=twin,
            loss_minus_twin=own["capped_loss"] - twin["capped_loss"])
        if variant.duration == pilot.EPISODE:
            original = pilot.partition(np.array([hit, twin_hit]))[1]
            row["original_64_cap"] = dict(loss=int(original[0]), loss_minus_twin=int(original[0] - original[1]))
        rows.append(row)
    return rows


def mean_change(rows, field, value):
    """Mean loss difference over the rows whose field has one value."""
    return float(np.mean([row["loss_minus_twin"] for row in rows if row[field] == value]))


def family_rows(rows):
    """Loss contrasts of the fixed target families with one averaged value per background."""
    table = []
    for family, nats, duration in itertools.product(FAMILIES, shared.INFORMATION, shared.DURATIONS):
        chosen = [
            row for row in rows
            if row["target"] in FAMILIES[family] and (row["information_nats"], row["duration"]) == (nats, duration)]
        change = {name: mean_change(chosen, "background", name) for name in BACKGROUNDS}
        table.append(dict(
            family=family, information_nats=nats, duration=duration, by_background=change,
            by_target={name: mean_change(chosen, "target", name) for name in FAMILIES[family]},
            contrast=pilot.contrast_row(np.array(list(change.values())))))
    return table


def sensitivity_payload(fit, arms, cutoffs, batch):
    """(payload, private scores) of the paired conditional comparison at every available width."""
    table, kept = {}, {}
    for arm in arms:
        begun = time.perf_counter()
        kept[arm.name] = pilot.score_arm(fit, arm, batch, None)
        cost = pilot.cost_row(begun, len(batch))
        hits = pilot.first_hits(kept[arm.name], cutoffs[arm.name])
        rows = comparison_rows(hits)
        twins = [
            dict(background=name, duration=duration, **endpoint(hit, duration))
            for name, hit in zip(BACKGROUNDS, hits) for duration in shared.DURATIONS]
        table[arm.name] = dict(unchanged_twins=twins, variants=rows, families=family_rows(rows), cost=cost)
    payload = dict(role="SENSITIVITY", unit="BACKGROUND_EPOCH", backgrounds=len(BACKGROUNDS), risk=RISK, arms=table)
    return payload, kept


def causal_trace(rows):
    """Internals of the accepted diagonal monitor replayed on standardized rows from strictly past windows."""
    (paths, ticks, width), windows = rows.shape, kernel.WINDOWS
    excess, capital = width - 2.0, np.zeros((paths, len(windows)))
    scores, conditions = np.zeros((paths, ticks)), np.ones((paths, ticks))
    gains, directions = np.zeros((paths, ticks, len(windows))), np.zeros((paths, ticks, len(windows), width))
    for tick in range(kernel.SCORE_START - 1, ticks):
        past = rows[:, tick - kernel.MEMORY:tick]
        means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in windows], axis=1)
        tilt, counts = kernel._tilt(means, past, "diagonal"), np.minimum(tick, windows)[:, None]
        energy = counts * np.sum(means * tilt, axis=-1, keepdims=True)
        gain = 1.0 - excess / np.maximum(energy, excess)
        capital = np.maximum(0.0, capital + kernel._increments(rows[:, tick], means, tilt, counts))
        scales = np.diagonal(kernel._shrunk_covariance(past), axis1=1, axis2=2)
        scores[:, tick], conditions[:, tick] = capital.max(axis=1), scales.max(axis=1) / scales.min(axis=1)
        gains[:, tick], directions[:, tick] = gain[..., 0], gain * tilt
    return Trace(scores, gains, conditions, directions)


def retained_rows(grid, width):
    """TRAIN Gaussian information kept by the standardized map for every target and information level."""
    shifts = grid.shifts.reshape(-1, grid.shifts.shape[-1])
    kept = shared.retained_information(shifts, grid.covariance, linear_map(grid.fit, width))
    rows = []
    for (target, nats), value in zip(itertools.product(shared.TARGETS, shared.INFORMATION), kept.tolist()):
        status = NEGLIGIBLE if value <= NEGLIGIBLE_SHARE * nats else RETAINED
        rows.append(dict(
            target=target, information_nats=nats, retained_nats=value, retained_share=value / nats, status=status))
    return rows


def changed_ticks(duration):
    """Zero-based changed interval of one registered duration."""
    return slice(shared.ONSET - 1, shared.ONSET - 1 + duration)


def monitor_row(trace, paths, span):
    """Zero-gain shares by window and metric conditioning of selected paths over one interval."""
    zero, condition = trace.gains[paths, span] == 0.0, trace.conditions[paths, span]
    return dict(
        zero_gain_share={str(window): float(share) for window, share in zip(kernel.WINDOWS, zero.mean(axis=(0, 1)))},
        metric_condition=dict(median=float(np.median(condition)), maximum=float(condition.max())))


def alignment_row(directions, targets, status):
    """Signed cosine aggregates by window, or the fixed reason why no cosine is defined."""
    if status == NEGLIGIBLE:
        return dict(status=NEGLIGIBLE)
    norms = np.linalg.norm(directions, axis=-1)
    scale = norms * np.linalg.norm(targets, axis=-1)[:, None, None]
    products = np.sum(directions * targets[:, None, None], axis=-1)
    windows = {}
    for index, window in enumerate(kernel.WINDOWS):
        used = scale[..., index] > 0.0
        cosine = products[..., index][used] / scale[..., index][used]
        windows[str(window)] = dict(
            zero_directions=int((~used).sum()), directions=int(used.sum()),
            mean_cosine=float(cosine.mean()) if used.any() else None,
            positive_share=float((cosine > 0.0).mean()) if used.any() else None)
    return dict(status=DEFINED if (norms > 0.0).any() else NO_DIRECTION, windows=windows)


def mechanism_rows(grid, width, trace, retained):
    """Gain, conditioning and alignment aggregates of every target, information level and duration."""
    rows, linear = [], linear_map(grid.fit, width)
    for (index, known), duration in itertools.product(enumerate(retained), shared.DURATIONS):
        key = known["target"], known["information_nats"], duration
        chosen = [i for i, item in enumerate(shared.VARIANTS) if (item.target, item.nats, item.duration) == key]
        paths, span = [len(BACKGROUNDS) + i for i in chosen], changed_ticks(duration)
        signs = np.array([[shared.VARIANTS[i].sign] for i in chosen])
        shift = grid.shifts.reshape(len(retained), -1)[index] @ linear
        rows.append(dict(
            target=key[0], information_nats=key[1], duration=duration, **monitor_row(trace, paths, span),
            alignment=alignment_row(trace.directions[paths, span], signs * shift, known["status"])))
    return rows


def diagnostic_payload(contract, arms, batch, scores, table):
    """Mechanism readings of every available width from a replay checked against its kept scores."""
    grid, readings, scored = contract.grid, {}, slice(kernel.SCORE_START - 1, None)
    for arm in arms:
        trace = causal_trace(pilot.standardize(grid.fit, arm.width, batch))
        if not np.allclose(trace.scores[:, scored], scores[arm.name][:, scored], rtol=1e-10, atol=1e-10):
            raise pilot.Refusal("DIAGNOSTIC_REPLAY_MISMATCH")
        retained = retained_rows(grid, arm.width)
        unchanged = [
            dict(duration=duration, **monitor_row(trace, slice(len(BACKGROUNDS)), changed_ticks(duration)))
            for duration in shared.DURATIONS]
        readings[arm.name] = dict(
            retained_information=retained, unchanged=unchanged, changed=mechanism_rows(grid, arm.width, trace, retained))
    thresholds = {name: dict(cutoff=row["cutoff"], cal_maxima=row["cal_maxima"]) for name, row in table.items()}
    return dict(conventions=CONVENTIONS, arms=readings, threshold_comparison=thresholds)


def execute(args, ledger):
    """Verify, calibrate and seal, then score the final roles and diagnose the kept scores."""
    ledger.enter("VERIFY")
    check_code()
    reference, ready_sha256 = ready_contract(args.ready)
    ledger.enter("CONTRACT")
    contract = shared.load_contract(args.input, args.protocol, args.exposure)
    check_contract(contract.metadata, reference)
    lineage = {name: value for name, value in contract.metadata["provenance"].items() if name != "vintage"}
    ledger.provenance.update(
        ready_sha256=ready_sha256, code_sha256=shared.file_sha256(__file__), kernel_sha256=KERNEL_SHA256,
        numpy=np.__version__, contract=lineage, group_digests=contract.metadata["group_digests"])
    fit = contract.grid.fit
    support = width_support(fit)
    ledger.arms = {name: row["state"] for name, row in support.items()}
    absent = {name: state for name, state in ledger.arms.items() if state != pilot.SUPPORTED}
    arms = [pilot.Arm(name, width, "diagonal", False) for name, width in WIDTHS.items() if name not in absent]
    ledger.enter("CAL")
    table = calibrate(fit, arms, role_epochs(contract.views["CAL"]))
    ledger.save("CALIBRATION", dict(rule=CUTOFF_RULE, support=support, unavailable_widths=absent, arms=table))
    common = dict(calibration_sha256=ledger.files["CALIBRATION.json"], unavailable_widths=absent)
    ledger.save("CAL_RECEIPT", dict(
        common, widths=[arm.name for arm in arms], variants=len(shared.VARIANTS), final_roles=dict(ledger.roles)))
    cutoffs = pilot.archived_cutoffs(ledger.output, common["calibration_sha256"])
    ledger.enter("HOLD")
    ledger.save("HOLD", dict(common, **hold_payload(contract, arms, cutoffs)))
    ledger.roles["HOLD"] = "SCORED"
    ledger.enter("SENSITIVITY")
    batch = sensitivity_batch(contract)
    payload, scores = sensitivity_payload(fit, arms, cutoffs, batch)
    ledger.save("SENSITIVITY", dict(common, **payload))
    ledger.roles["SENSITIVITY"] = "SCORED"
    ledger.enter("DIAGNOSTICS")
    ledger.save("DIAGNOSTICS", dict(common, **diagnostic_payload(contract, arms, batch, scores, table)))
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I02 dimension versus injected support.")
    for name, text in (
            ("--input", "admitted long-table archive"), ("--protocol", "frozen protocol JSON"),
            ("--exposure", "approved aggregate exposure JSON"), ("--ready", "pinned ECB29-I01 READY JSON"),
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
    ledger = Ledger(args.output, dict(attribution=shared.ATTRIBUTION))
    ledger.arms = dict.fromkeys(WIDTHS, pilot.NOT_REACHED)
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
    except (OSError, ValueError):
        status, reason, code = pilot.FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

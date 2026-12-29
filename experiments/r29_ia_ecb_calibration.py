"""ECB29-I03: a CAL-only block-bootstrap cutoff beside the sealed ECB29-I02 historical cutoff of the LR-JS monitor."""
import argparse
import hashlib
import itertools
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

from jepadrift.monitors import epoch_tail_bank as tail

SCHEMA = "R29_ECB29_I03_CALIBRATION_SENSITIVITY_V1"
COMMON_READY_SHA256 = "0d9a977015e385ffe330d6319d7019912f386e81414ac80a059ff6d92c4d57e3"
DIMENSION_SHA256 = "882f1137d2ae12571a4bce2997d98c06039873bb4476e1b33f278052888bade4"
DIMENSION_READY_PINS = dict(
    schema="ECB_DIMENSION_READY_V1", disposition="ECB_DIMENSION_READY", task="ECB29-I02", **dimension.GATES)
WIDTH_DESIGN = dict(
    available_widths=["PCA4", "PCA8", "PCA20"], unavailable_widths=dict(FULL26="CONDITION_ABOVE_LIMIT"),
    variants_per_width=96, paired_backgrounds=2)
OUTPUT_PINS = {
    "CALIBRATION.json": "ec6442d3c63c39e195cef69a7b34e8bca8843d40c7e7d1888ba6e389b98b505f",
    "CAL_RECEIPT.json": "b855ea84aafa2ec0c8a96fbd70c87e32a3e905033d1e7c506de36ece3cef57ee",
    "HOLD.json": "2ef5c3a2794e20cae31b9ab0cbe241ef500ad32a40a012fd4f62a72cf931bf0c",
    "SENSITIVITY.json": "d559a06e9b3ee6b96eccf47c0e63b96f5491c82d9f8ddfe96e6fa6305fdcc554",
    "DIAGNOSTICS.json": "5f83a87c8305a48680f07e4cdcf3130cd60145624cf0d15ada83ce12f2ac751c",
    "STATUS.json": "7d7107f7e5ecde90541759b5d46cce2642d49a1ab6c7dcfdbe0fe65defb8a8a5",
}
ALPHA, SURROGATES, RANK, MEAN_BLOCK, BATCH = 0.05, 1024, 974, 21, 64
DOMAIN = (20261229, 3, 21)
CLOCK = tail.ScoringClock(shared.FIRST_SCORE, shared.HORIZON)
HISTORICAL, BOOTSTRAP = "HISTORICAL_POLICY", "BOOTSTRAP_POLICY"
BOOTSTRAP_RULE = "SCORE STRICTLY ABOVE THE 974TH SMALLEST OF 1024 CAL BLOCK-BOOTSTRAP EPOCH MAXIMA"
SCOPE = dict(
    reference="The eligible CAL returns of one reconciled copy under the registered block rule",
    calibration="Conditional Monte Carlo calibration on that reference; surrogate epochs add no market history",
    guarantee="NONE; neither a native false-alarm guarantee nor exchangeability of native epochs is established",
    admission="Another host applies this policy only after admitting and reconciling its own receive copy")
SAMPLER = dict(
    blocks="Noncircular stationary blocks of whole raw return vectors, continued with probability 20/21",
    boundaries="A new uniform eligible start is forced after every missing gap and at the role boundary",
    shortening=(
        "Forced restarts and the cut at 180 sessions shorten blocks below the nominal mean of 21, and rows early in "
        "a contiguous run are drawn less often than later ones"),
    generator="PCG64 of SeedSequence((20261229, 3, 21, replicate)) with a zero-based replicate",
    draws="Per replicate 180 eligible start positions, then 180 integers below 21 whose zeros begin a new block",
    sharing="Every width scores the same draws; indices, vectors and score paths stay in memory")
CONVENTIONS = dict(
    change="Bootstrap policy minus historical policy on the same scores, variants and unchanged twins",
    cutoffs="Differences are on the score scale of one width and are not comparable across widths",
    material="A difference is read only through changed registered endpoints beside the attained cutoff difference",
    units="Two historical backgrounds are the units; variants of one background are dependent readings",
    ranking="NONE; no pooled rank over widths or policies and no tuning on HOLD or SENSITIVITY")
CHANGED, UNCHANGED = "REGISTERED_ENDPOINTS_CHANGED", "REGISTERED_ENDPOINTS_UNCHANGED"
OUTCOMES = ("prealarm", "useful", "late", "miss")
VARIANT_KEY = ("target", "information_nats", "duration", "sign", "background")
ENDPOINT = ("outcome", "useful_delay", "capped_loss", "twin", "loss_minus_twin")
BURDEN = (
    "epochs_alarmed", "above_cutoff_sessions", "above_cutoff_share", "crossing_runs", "longest_crossing_run",
    "mean_crossing_run")
ARGUMENTS = dict(
    input="admitted long-table archive", protocol="frozen protocol JSON", exposure="approved aggregate exposure JSON",
    ready="pinned ECB29-I01 READY JSON", dimension_ready="ECB29-I02 READY JSON",
    calibration="pinned I02 CALIBRATION JSON", cal_receipt="pinned I02 CAL_RECEIPT JSON",
    hold="pinned I02 HOLD JSON", sensitivity="pinned I02 SENSITIVITY JSON", output="new or empty output directory")


@dataclass(frozen=True)
class WidthCutoff:
    """Strict bootstrap cutoff of one width with its order statistic and attained counts of surrogate maxima."""
    width: int
    cutoff: float
    rank: int
    surrogate_epochs: int
    below_cutoff: int
    tied_at_cutoff: int
    above_cutoff: int


@dataclass(frozen=True)
class BootstrapPolicy:
    """CAL-only policy record: rule, support, reproducibility, reference scope and one strict cutoff per width."""
    rule: str
    alpha: float
    support: dict
    reproducibility: dict
    scope: dict
    arms: dict

    def cutoffs(self):
        """Strict cutoff of every width in the record."""
        return {name: row.cutoff for name, row in self.arms.items()}


class Ledger(pilot.Ledger):
    """Stage order and output digests of one run under the ECB29-I03 schema and gates."""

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


def dimension_ready(path):
    """SHA-256 of the I02 READY file after checking its gates, lineage, widths and published digests."""
    try:
        data = path.read_bytes()
        ready = json.loads(data)
    except (OSError, ValueError):
        raise pilot.Refusal("I02_READY_UNREADABLE") from None
    found = {name: ready.get(name) for name in DIMENSION_READY_PINS}
    bound = ready["runner"]["sha256"], ready["lineage"]["i01_ready_sha256"], ready["design"], ready["outputs_sha256"]
    if found != DIMENSION_READY_PINS or bound != (DIMENSION_SHA256, COMMON_READY_SHA256, WIDTH_DESIGN, OUTPUT_PINS):
        raise pilot.Refusal("I02_READY_PIN_MISMATCH")
    return hashlib.sha256(data).hexdigest()


def stage_aggregate(path, name):
    """Parsed I02 stage aggregate whose bytes equal their published digest."""
    return json.loads(pilot.verified_bytes(path, OUTPUT_PINS[f"{name}.json"], f"I02_{name}"))


def historical_policy(calibration, receipt):
    """Primary policy record carrying the sealed I02 cutoffs over unchanged."""
    digest, table = OUTPUT_PINS["CALIBRATION.json"], calibration["arms"]
    sealed = receipt["calibration_sha256"] == digest and set(receipt["final_roles"].values()) == {pilot.NOT_REACHED}
    expected = dimension.CUTOFF_RULE, set(WIDTH_DESIGN["available_widths"])
    if not sealed or (calibration["rule"], set(table)) != expected:
        raise pilot.Refusal("HISTORICAL_POLICY_MISMATCH")
    return dict(
        rule=calibration["rule"], calibration_sha256=digest,
        arms={name: dict(width=row["width"], cutoff=row["cutoff"]) for name, row in table.items()})


def admitted_arms(fit):
    """Diagonal arms of the admitted widths after refusing any departure from the I02 width support."""
    absent, support = WIDTH_DESIGN["unavailable_widths"], dimension.width_support(fit)
    if any(row["state"] != absent.get(name, pilot.SUPPORTED) for name, row in support.items()):
        raise pilot.Refusal("WIDTH_SUPPORT_MISMATCH")
    return [pilot.Arm(name, width, "diagonal", False) for name, width in dimension.WIDTHS.items() if name not in absent]


def seed_stream(replicate):
    """Isolated generator of one zero-based surrogate epoch."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence((*DOMAIN, replicate))))


def block_rows(eligible):
    """(private row positions, aggregate support) of all surrogate epochs drawn from the eligible rows alone."""
    starts, shape = np.flatnonzero(eligible), (SURROGATES, shared.HORIZON)
    if not len(starts):
        raise pilot.Refusal("CAL_ELIGIBLE_ROWS_ABSENT")
    rows, renewed, forced = np.zeros(shape, dtype=np.int64), np.zeros(shape, dtype=bool), np.zeros(shape, dtype=bool)
    for replicate in range(SURROGATES):
        stream = seed_stream(replicate)
        rows[replicate] = starts[stream.integers(len(starts), size=shared.HORIZON)]
        renewed[replicate] = stream.integers(MEAN_BLOCK, size=shared.HORIZON) == 0
    followed = np.append(eligible[1:], False)
    for tick in range(1, shared.HORIZON):
        previous = rows[:, tick - 1]
        forced[:, tick] = ~renewed[:, tick] & ~followed[previous]
        rows[:, tick] = np.where(renewed[:, tick] | forced[:, tick], rows[:, tick], previous + 1)
    runs, random_restarts, boundary_restarts = pilot.true_runs(eligible), int(renewed[:, 1:].sum()), int(forced.sum())
    blocks = SURROGATES + random_restarts + boundary_restarts
    support = dict(
        eligible_rows=len(starts), eligible_runs=len(runs),
        longest_eligible_run=max(stop - start for start, stop in runs), distinct_rows_drawn=len(np.unique(rows)),
        surrogate_epochs=SURROGATES, epoch_sessions=shared.HORIZON, surrogate_sessions=rows.size, blocks=blocks,
        random_restarts=random_restarts, boundary_restarts=boundary_restarts, final_blocks_cut_at_horizon=SURROGATES,
        nominal_mean_block=MEAN_BLOCK, realized_mean_block=rows.size / blocks)
    return rows, support


def surrogate_scores(fit, arm, returns, rows):
    """(surrogates, ticks) private causal scores, reset at every epoch and computed in bounded batches."""
    return np.concatenate([
        pilot.score_arm(fit, arm, returns[rows[first:first + BATCH]], None) for first in range(0, len(rows), BATCH)])


def width_cutoff(arm, scores):
    """Strict cutoff of one width at the registered rank, with ties and exceedances among the surrogate maxima."""
    threshold, maxima = tail.fit_joint_threshold(scores, CLOCK, ALPHA), scores[:, CLOCK.first - 1:].max(axis=1)
    if (threshold.rank, threshold.n_cal) != (RANK, SURROGATES):
        raise pilot.Refusal("ORDER_STATISTIC_MISMATCH")
    below, above = int((maxima < threshold.cutoff).sum()), int((maxima > threshold.cutoff).sum())
    return WidthCutoff(
        width=arm.width, cutoff=threshold.cutoff, rank=threshold.rank, surrogate_epochs=threshold.n_cal,
        below_cutoff=below, tied_at_cutoff=len(maxima) - below - above, above_cutoff=above)


def bootstrap_policy(fit, arms, view):
    """Typed secondary policy from the TRAIN fit and one reconciled CAL view; every width shares the same draws."""
    rows, support = block_rows(view.eligible)
    table = {arm.name: width_cutoff(arm, surrogate_scores(fit, arm, view.returns, rows)) for arm in arms}
    reproducibility = dict(
        SAMPLER, batch_epochs=BATCH, numpy=np.__version__,
        draws_sha256=shared.canonical_digest("bootstrap/draws", rows))
    return BootstrapPolicy(BOOTSTRAP_RULE, ALPHA, support, reproducibility, SCOPE, table)


def sealed_cutoffs(ledger, name):
    """Cutoffs read back from one sealed policy file after checking its recorded digest."""
    data = pilot.verified_bytes(ledger.output / f"{name}.json", ledger.files[f"{name}.json"], name)
    return {arm: row["cutoff"] for arm, row in json.loads(data)["arms"].items()}


def check_order(rise, shift):
    """Refuse first hits that move against the cutoff although both policies read the same scores."""
    if rise * shift < 0 or (shift and not rise):
        raise pilot.Refusal("POLICY_ORDER_MISMATCH")


def position(row):
    """Order of one endpoint by its first hit: the partition, then the useful delay."""
    return OUTCOMES.index(row["outcome"]) * shared.HORIZON + (row["useful_delay"] or 0)


def changes(old, new):
    """Bootstrap minus historical value of every field, null where either side is undefined."""
    return {name: None if old[name] is None or new[name] is None else new[name] - old[name] for name in old}


def hold_comparison(historical, bootstrap, rise):
    """Native HOLD burden of one width under both policies and its change."""
    old, new = ({name: side[name] for name in BURDEN} for side in (historical, bootstrap))
    change = changes(old, new)
    check_order(rise, -change["above_cutoff_sessions"])
    return dict(historical=old, bootstrap=new, change=change, reading=CHANGED if any(change.values()) else UNCHANGED)


def aligned_variants(historical, bootstrap):
    """Variant pairs of both policies after refusing any departure from the registered order of the 96 variants."""
    design = [
        (item.target, item.nats, item.duration, item.sign, dimension.BACKGROUNDS[item.background])
        for item in shared.VARIANTS]
    for rows in (historical, bootstrap):
        if [tuple(row[name] for name in VARIANT_KEY) for row in rows] != design:
            raise pilot.Refusal("VARIANT_ALIGNMENT_MISMATCH")
    return list(zip(historical, bootstrap))


def variant_row(old, new, rise):
    """One registered variant with both endpoints, each beside the reading of its own unchanged twin."""
    for first, second in ((old, new), (old["twin"], new["twin"])):
        check_order(rise, position(second) - position(first))
    return dict(
        {name: old[name] for name in VARIANT_KEY}, historical={name: old[name] for name in ENDPOINT},
        bootstrap={name: new[name] for name in ENDPOINT}, change=dict(
            useful_hits=int(new["outcome"] == "useful") - int(old["outcome"] == "useful"),
            capped_loss=new["capped_loss"] - old["capped_loss"],
            twin_capped_loss=new["twin"]["capped_loss"] - old["twin"]["capped_loss"],
            loss_minus_twin=new["loss_minus_twin"] - old["loss_minus_twin"]))


def partition_row(rows):
    """First-hit partition counts and mean episode-capped losses of a group of variants under one policy."""
    return dict(
        {name: sum(row["outcome"] == name for row in rows) for name in OUTCOMES},
        mean_capped_loss=float(np.mean([row["capped_loss"] for row in rows])),
        mean_loss_minus_twin=float(np.mean([row["loss_minus_twin"] for row in rows])))


def target_rows(pairs):
    """Policy changes of every target, duration and background over its four signed amplitudes."""
    table = []
    for key in itertools.product(shared.TARGETS, shared.DURATIONS, dimension.BACKGROUNDS):
        chosen = [pair for pair in pairs if (pair[0]["target"], pair[0]["duration"], pair[0]["background"]) == key]
        old, new = (partition_row(side) for side in zip(*chosen))
        table.append(dict(
            target=key[0], duration=key[1], background=key[2], variants=len(chosen), historical=old, bootstrap=new,
            change=changes(old, new)))
    return table


def background_contrasts(table):
    """Changes of every target and duration summarized with one value per historical background."""
    contrasts = []
    for key in itertools.product(shared.TARGETS, shared.DURATIONS):
        chosen = [row["change"] for row in table if (row["target"], row["duration"]) == key]
        contrasts.append(dict(target=key[0], duration=key[1], **{
            name: pilot.contrast_row(np.array([change[name] for change in chosen]))
            for name in ("useful", "mean_capped_loss", "mean_loss_minus_twin")}))
    return contrasts


def sensitivity_comparison(historical, bootstrap, rise):
    """Same-variant comparison of one width under both policies, with the two backgrounds kept apart."""
    pairs = aligned_variants(historical["variants"], bootstrap["variants"])
    variants, table = [variant_row(old, new, rise) for old, new in pairs], target_rows(pairs)
    changed = {}
    for name in dimension.BACKGROUNDS:
        chosen = [pair for pair in pairs if pair[0]["background"] == name]
        changed[name] = {field: sum(old[field] != new[field] for old, new in chosen) for field in ENDPOINT}
    moved = any(count for row in changed.values() for count in row.values())
    return dict(
        reading=CHANGED if moved else UNCHANGED, changed_variants=changed, by_target_and_background=table,
        background_contrasts=background_contrasts(table), variants=variants)


def comparison_payload(hold, sensitivity, cutoffs):
    """Both policies compared width by width from (historical, bootstrap) pairs of aggregates and cutoffs."""
    table = {}
    for name in WIDTH_DESIGN["available_widths"]:
        old, new = (side[name] for side in cutoffs)
        rise = new - old
        table[name] = dict(
            cutoffs=dict(
                historical=old, bootstrap=new, difference=rise, relative_difference=rise / old if old > 0.0 else None),
            hold=hold_comparison(*(side["arms"][name] for side in hold), rise),
            sensitivity=sensitivity_comparison(*(side["arms"][name] for side in sensitivity), rise))
    return dict(conventions=CONVENTIONS, scope=SCOPE, hold_exposure=hold[0]["exposure"], arms=table)


def execute(args, ledger):
    """Verify and seal both policies on CAL, then open the I02 final aggregates and score the final roles."""
    ledger.enter("VERIFY")
    dimension.check_code()
    if shared.file_sha256(dimension.__file__) != DIMENSION_SHA256:
        raise pilot.Refusal("ACCEPTED_CODE_MISMATCH")
    reference, common_sha256 = dimension.ready_contract(args.ready)
    if common_sha256 != COMMON_READY_SHA256:
        raise pilot.Refusal("I01_READY_DIGEST_MISMATCH")
    ready_sha256 = dimension_ready(args.dimension_ready)
    historical = historical_policy(
        stage_aggregate(args.calibration, "CALIBRATION"), stage_aggregate(args.cal_receipt, "CAL_RECEIPT"))
    ledger.enter("CONTRACT")
    contract = shared.load_contract(args.input, args.protocol, args.exposure)
    dimension.check_contract(contract.metadata, reference)
    lineage = {name: value for name, value in contract.metadata["provenance"].items() if name != "vintage"}
    ledger.provenance.update(
        i01_ready_sha256=common_sha256, i02_ready_sha256=ready_sha256, i02_outputs_sha256=OUTPUT_PINS,
        code_sha256=shared.file_sha256(__file__), i02_code_sha256=DIMENSION_SHA256,
        kernel_sha256=dimension.KERNEL_SHA256, threshold_code_sha256=shared.file_sha256(tail.__file__),
        numpy=np.__version__, contract=lineage, group_digests=contract.metadata["group_digests"])
    fit = contract.grid.fit
    arms = admitted_arms(fit)
    ledger.arms = dict(dict.fromkeys([arm.name for arm in arms], "ADMITTED"), **WIDTH_DESIGN["unavailable_widths"])
    ledger.enter("CAL")
    ledger.save(HISTORICAL, historical)
    ledger.save(BOOTSTRAP, asdict(bootstrap_policy(fit, arms, contract.views["CAL"])))
    ledger.enter("SEAL")
    cutoffs = sealed_cutoffs(ledger, HISTORICAL), sealed_cutoffs(ledger, BOOTSTRAP)
    common = dict(policies_sha256=dict(ledger.files), unavailable_widths=WIDTH_DESIGN["unavailable_widths"])
    ledger.save("POLICY_RECEIPT", dict(
        common, widths=[arm.name for arm in arms], variants=len(shared.VARIANTS), final_roles=dict(ledger.roles),
        i02_final_aggregates="NOT_OPENED"))
    ledger.enter("HOLD")
    hold = stage_aggregate(args.hold, "HOLD"), dimension.hold_payload(contract, arms, cutoffs[1])
    if hold[0]["exposure"] != hold[1]["exposure"]:
        raise pilot.Refusal("HOLD_EXPOSURE_MISMATCH")
    ledger.save("BOOTSTRAP_HOLD", dict(common, **hold[1]))
    ledger.roles["HOLD"] = "SCORED"
    ledger.enter("SENSITIVITY")
    primary = stage_aggregate(args.sensitivity, "SENSITIVITY")
    payload = dimension.sensitivity_payload(fit, arms, cutoffs[1], dimension.sensitivity_batch(contract))[0]
    ledger.save("BOOTSTRAP_SENSITIVITY", dict(common, **payload))
    ledger.roles["SENSITIVITY"] = "SCORED"
    ledger.enter("COMPARISON")
    ledger.save("COMPARISON", dict(common, **comparison_payload(hold, (primary, payload), cutoffs)))
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I03 CAL-only calibration sensitivity.")
    for name, text in ARGUMENTS.items():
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
    ledger.arms = dict.fromkeys(dimension.WIDTHS, pilot.NOT_REACHED)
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

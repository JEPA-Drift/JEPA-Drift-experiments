"""ECB29-I05: fitted-Gaussian dimension control of the accepted LR-JS monitor, conditional on one TRAIN fit."""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

from jepadrift.monitors import bridge_scores as kernel
from jepadrift.monitors import epoch_tail_bank as bank
from jepadrift.stats import covariance as estimators

SCHEMA, LABEL = "R29_ECB29_I05_FITTED_GAUSSIAN_V1", "FITTED_SYNTHETIC"
LINEAGE = dict(
    baseline_commit="2460645edcbeffe88505e42d8599b699a3d3725b",
    admission_commit="2c774b6bddbf2d67550cadaa091a3d3c53126d13",
    implementer="claude-opus-5-6",
    opus_diff_sha256="2534d1b8439618cd82b5039465818bd5d243d25f2c2f2ccdd52e32098e2ed62f",
    opus_correction_diff_sha256="aac866148cdf9b91f366154dc49b21077878e80a4c522782719316f13585e625",
    native_contract_sha256="6ea0cebc1a39f596b998edbb3e3f18f46b1c4ef14919f1aeee597069f1e084e2",
    ia_source_admission_sha256="957cd509bdafd6d4f2bf33b57b9a524f439d4b7be996be95afea4ba74bafa568")
TESTS_SHA256 = "e8e6bbf0f3c88463b632a3c82d10040865be8a2b52cfd9729d92aeea58035ee9"
PROVENANCE = dict(
    archive_sha256=pilot.ARCHIVE_SHA256, protocol_sha256=pilot.PROTOCOL_SHA256,
    code_sha256=dimension.CONTRACT_SHA256,
    pilot_code_sha256="eef764287da13cb467f092c9fcda231991e4963bf0a42f1caacaccbd571941d5",
    exposure_sha256="94dbc7210255d214c184177928990b1c0375d7e14bdeccbb13df6f4850df67a6",
    manifest_sha256="e008e2a353df0a3a98307941df056d956d7d21966f77e600099576112cc24795")
UNBOUND = {"source/calendar", "source/roles", "fitted/norm_seed"}
SEED_WORDS = (20261229, 5)
ROLE_CODES = dict(FIT=1, CAL=2, HOLD=3, ALT=4)
BASES = dict(FIT=128, CAL=512, HOLD=1024, ALT=128)
BATCH = 32
REFERENCE = "PRIVILEGED_PC1_AXIS"
SHRUNK = dict(PCA8=8, PCA20=20)
ARMS = {**SHRUNK, REFERENCE: 1}
WIDEST = max(ARMS.values())
PAIRS = dict(
    PCA20_MINUS_PCA8=("PCA20", "PCA8"), PCA8_MINUS_REFERENCE=("PCA8", REFERENCE),
    PCA20_MINUS_REFERENCE=("PCA20", REFERENCE))
ALPHA, STRICT_RANK = 0.05, 488
DEFF = 1.0
UNITS = dict(HOLD="SIMULATED_HOLD_EPOCH", ALT="SIMULATED_ALT_BASE_WITH_SIGNS_AVERAGED")
TARGET, NATS, DURATION = "PC1", 0.125, 64
CHANGED = dimension.changed_ticks(DURATION)
CLOCK = bank.ScoringClock(kernel.SCORE_START, pilot.HORIZON)
VARIANTS = dict(UNCHANGED=0.0, PLUS=1.0, MINUS=-1.0)
SPECTRAL_TOLERANCE, INFORMATION_TOLERANCE, ROUND_TRIP_TOLERANCE = 1e-12, 1e-8, 1e-9
CLAIMS = dict(
    scope="Fitted synthetic reference conditional on one TRAIN fit; no new native market history or native risk",
    policy="The original historical cutoffs and policy are unchanged",
    thresholds="Conditional-model order statistics of simulated CAL, separate from attained HOLD risk",
    comparison="A difference at the attained cutoffs does not identify the causal contribution of any mechanism",
    analytic_guarantee="NONE")
ORDINARY_MEAN = dict(
    operational_comparison="UNAVAILABLE",
    reason="NO_ACCEPTED_ORDINARY_MEAN_SCORER_AT_WIDTHS_8_AND_20_WITH_THE_C02_CLOCK_CAP_METRIC_AND_WINDOW_BANK",
    substitute="Aggregate norm, angle and zero-gain readings of the past mean and its James-Stein rescaling")
CONVENTIONS = dict(
    norm="Diagonal-precision norm of the strictly past window mean before the unit score cap",
    cosine="Signed cosine of the diagonal-precision direction and the signed target in standardized coordinates",
    js="A positive gain rescales the ordinary direction without turning it; a zero gain removes it",
    pooling="Dependent readings of changed ticks 81 to 144 over both signs of every ALT base",
    reference="One coordinate carries no James-Stein shrinkage, so the privileged axis has no reading here")


@dataclass(frozen=True, eq=False, repr=False)
class Model:
    """Private fitted Gaussian: accepted TRAIN grid, full-rank factor and signed raw PC1 shift."""
    grid: shared.Grid
    factor: np.ndarray
    shift: np.ndarray


class Ledger(pilot.Ledger):
    """Stage order and output digests of one run under the ECB29-I05 schema, label and gates."""

    def __init__(self, output, provenance):
        super().__init__(output, provenance)
        self.roles = dict.fromkeys(BASES, pilot.NOT_REACHED)

    def save(self, name, payload):
        """Write one aggregate JSON file atomically and record its SHA-256."""
        record = dict(
            schema=SCHEMA, label=LABEL, gates=dimension.GATES, claims=CLAIMS, provenance=self.provenance, **payload)
        data = (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        partial = self.output / f"{name}.partial"
        with open(partial, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, self.output / f"{name}.json")
        self.files[f"{name}.json"] = hashlib.sha256(data).hexdigest()


def bound_ready(path):
    """(contract, SHA-256) of the READY file after checking its digests, lineage, clock and the code in use."""
    dimension.check_code()
    if shared.file_sha256(pilot.__file__) != PROVENANCE["pilot_code_sha256"]:
        raise pilot.Refusal("ACCEPTED_CODE_MISMATCH")
    reference, digest = dimension.ready_contract(path)
    data = path.read_bytes()
    ready, clock = json.loads(data), reference["clock"]
    found = {name: reference["provenance"].get(name) for name in PROVENANCE}
    same = hashlib.sha256(data).hexdigest() == digest and ready["tests"]["sha256"] == TESTS_SHA256
    if not same or ready["lineage"] != LINEAGE or found != PROVENANCE:
        raise pilot.Refusal("READY_LINEAGE_MISMATCH")
    ticks = clock["first_score_tick"], clock["onset_tick"], clock["horizon"]
    if ticks != (CLOCK.first, CHANGED.start + 1, CLOCK.last) or reference["covariance_rule"] != shared.RAW_RULE:
        raise pilot.Refusal("READY_CONVENTION_MISMATCH")
    return reference, digest


def load_panel(args, reference):
    """(panel, protocol, approved exposure) of the pinned files with level values parsed inside TRAIN only."""
    protocol = json.loads(pilot.verified_bytes(args.protocol, pilot.PROTOCOL_SHA256, "PROTOCOL"))
    archive = pilot.verified_bytes(args.input, pilot.ARCHIVE_SHA256, "ARCHIVE")
    approved, digest = shared.approved_exposure(args.exposure, protocol, shared.file_sha256(pilot.__file__))
    if digest != reference["provenance"]["exposure_sha256"]:
        raise pilot.Refusal("EXPOSURE_LINEAGE_MISMATCH")
    start, stop = (date.fromisoformat(edge) for edge in protocol["roles"]["TRAIN"])
    return pilot.read_panel(archive, shared.documentary_codes(protocol), start, stop), protocol, approved


def train_grid(panel, protocol, approved, reference):
    """Accepted TRAIN grid after reconciling columns, exposure, counts and every TRAIN and fitted digest."""
    spans = pilot.role_spans(panel.sessions, protocol["roles"])
    columns, refused = pilot.select_universe(panel, spans["TRAIN"])
    codes = tuple(panel.codes[column] for column in columns)
    found = list(codes), refused, pilot.exposure_row(panel, columns, spans["TRAIN"])
    if found != (approved["selected_codes"], approved["train_attrition"], approved["roles"]["TRAIN"]):
        raise pilot.Refusal("TRAIN_EXPOSURE_MISMATCH")
    view = shared.role_view(panel, columns, spans["TRAIN"])
    if view.rows.shape != (shared.TRAIN_RETURNS, shared.DIMENSION):
        raise pilot.Refusal("FROZEN_COUNT_MISMATCH")
    grid = shared.build_grid(view.rows, protocol["manifest_sha256"])
    digests = shared.contract_digests(
        panel.sessions, codes, spans, dict(TRAIN=view), grid, np.zeros(grid.width))
    bound = {f"{group}/{name}" for group, rows in digests.items() for name in rows} - UNBOUND
    changed = [name for name in shared.differing_digests(dict(digests=digests), reference) if name in bound]
    if changed:
        raise pilot.Refusal(f"TRAIN_{changed[0].split('/')[0].upper()}_DIGEST_MISMATCH")
    return grid


def gaussian_model(grid):
    """Fitted Gaussian on the frozen TRAIN geometry after the covariance admission checks."""
    fit, covariance = grid.fit, grid.covariance
    factor, support = fit.loadings * fit.deviations, dimension.width_support(fit)
    close = dict(rtol=0.0, atol=SPECTRAL_TOLERANCE * float(fit.deviations[0]) ** 2)
    admitted = (
        grid.rule == shared.RAW_RULE and np.isfinite(covariance).all() and fit.deviations[-1] > 0.0
        and all(support[name]["state"] == pilot.SUPPORTED for name in SHRUNK)
        and np.allclose(covariance, covariance.T, **close) and np.allclose(factor @ factor.T, covariance, **close))
    if admitted:
        try:
            np.linalg.cholesky(covariance)
        except np.linalg.LinAlgError:
            admitted = False
    if not admitted:
        raise pilot.Refusal("COVARIANCE_INADMISSIBLE")
    shared.lock(factor)
    shift = grid.shifts[shared.TARGETS.index(TARGET), shared.INFORMATION.index(NATS)]
    return Model(grid, factor, shift)


def information_table(model):
    """Exact per-tick Gaussian information of the PC1 shift in raw coordinates and after every arm's map."""
    shift, covariance = model.shift[None], model.grid.covariance
    table = dict(RAW=float(shared.gaussian_information(shift, covariance)[0]))
    for name, width in ARMS.items():
        linear = dimension.linear_map(model.grid.fit, width)
        table[name] = float(shared.retained_information(shift, covariance, linear)[0])
    if not all(math.isclose(value, NATS, rel_tol=INFORMATION_TOLERANCE) for value in table.values()):
        raise pilot.Refusal("RETAINED_INFORMATION_MISMATCH")
    return table


def design_payload(model):
    """Complete frozen design, written before the first simulated draw."""
    if set(ROLE_CODES) != set(BASES) or len(set(ROLE_CODES.values())) != len(BASES):
        raise pilot.Refusal("ROLE_CODES_NOT_UNIQUE")
    information = information_table(model)
    return dict(
        generator="PCG64", seed_words=SEED_WORDS, key="(seed words, role code, replicate)", role_codes=ROLE_CODES,
        bases=BASES, batch_bases=BATCH, arms=ARMS, reference_arm=REFERENCE,
        reference_inputs="Signed leading TRAIN axis only; shift sign, onset and magnitude are withheld",
        clock=dict(
            first_score_tick=CLOCK.first, horizon=CLOCK.last, onset_tick=CHANGED.start + 1,
            last_changed_tick=CHANGED.stop),
        shift=dict(target=TARGET, nats_per_tick=NATS, duration=DURATION, variants=VARIANTS),
        calibration=dict(alpha=ALPHA, rank=STRICT_RANK, crossing="SCORE STRICTLY ABOVE THE CUTOFF"),
        information=dict(nats_per_tick=information, episode_nats=DURATION * NATS),
        ordinary_mean=ORDINARY_MEAN)


def role_stream(role, replicate):
    """Isolated PCG64 generator of one base in one declared role."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence((*SEED_WORDS, ROLE_CODES[role], replicate))))


def batches(role):
    """Half-open replicate ranges of the bounded batches of one role."""
    return [(first, min(first + BATCH, BASES[role])) for first in range(0, BASES[role], BATCH)]


def latent_draws(model, role, first, stop):
    """(bases, 180, d) independent standard normal draws, one stream per base."""
    shape = pilot.HORIZON, len(model.factor)
    return np.stack([role_stream(role, replicate).standard_normal(shape) for replicate in range(first, stop)])


def raw_rows(model, latent):
    """Raw returns of the fitted Gaussian for standard normal draws."""
    return model.grid.fit.centre + latent @ model.factor.T


def projected(model, raw):
    """Standardized rows at the widest arm, whose leading coordinates serve every narrower arm."""
    return pilot.standardize(model.grid.fit, WIDEST, raw)


def score_rows(rows):
    """(epochs, 180) causal diagonal C02 scores reset at every epoch, with minus infinity before tick 65."""
    width = rows.shape[2]
    try:
        scores, valid = kernel.lr_js_scores(rows, centre=np.zeros(width), scale=np.ones(width), metric="diagonal")
    except ValueError:
        raise pilot.Refusal("SCORES_NOT_FINITE") from None
    return np.where(valid, scores, -np.inf)


def role_scores(model, role):
    """Private score paths of every arm on the same unchanged bases of one role."""
    kept = {name: [] for name in ARMS}
    for first, stop in batches(role):
        rows = projected(model, raw_rows(model, latent_draws(model, role, first, stop)))
        for name, width in ARMS.items():
            kept[name].append(score_rows(rows[..., :width]))
    return {name: np.concatenate(parts) for name, parts in kept.items()}


def check_clock(scores, altered):
    """Refuse scores before tick 65, gaps after it, or any dependence on later ticks or neighbouring epochs."""
    warm, head = CLOCK.first - 1, slice(None, CHANGED.start)
    sound = np.isneginf(scores[:, :warm]).all() and np.isfinite(scores[:, warm:]).all()
    if not sound or not np.allclose(scores[:, head], altered[:, head], rtol=1e-12, atol=1e-12):
        raise pilot.Refusal("CLOCK_WITNESS_FAILED")


def witness_payload(model):
    """Numerical round trip and scoring clock of the FIT role; nothing downstream reads it."""
    begun, error, moment = time.perf_counter(), 0.0, np.zeros((WIDEST, WIDEST))
    for first, stop in batches("FIT"):
        latent = latent_draws(model, "FIT", first, stop)
        rows = projected(model, raw_rows(model, latent))
        error = max(error, float(np.abs(rows - latent[..., :WIDEST]).max()))
        flat = rows.reshape(-1, WIDEST)
        moment += flat.T @ flat / (BASES["FIT"] * pilot.HORIZON)
        altered = rows[::-1].copy()
        altered[:, CHANGED.start:] *= -1.0
        for width in ARMS.values():
            check_clock(score_rows(rows[..., :width]), score_rows(altered[..., :width])[::-1])
    if error > ROUND_TRIP_TOLERANCE:
        raise pilot.Refusal("NUMERICAL_WITNESS_FAILED")
    return dict(
        role="FIT", bases=BASES["FIT"], use="NUMERICAL_AND_CLOCK_WITNESS_ONLY", clock="PASSED", round_trip="PASSED",
        largest_round_trip_error=error, largest_second_moment_error=float(np.abs(moment - np.eye(WIDEST)).max()),
        cost=pilot.cost_row(begun, 2 * len(ARMS) * BASES["FIT"]))


def calibration_payload(scores):
    """Strict conditional-model cutoff of every arm from the complete simulated CAL paths."""
    table = {}
    for name, paths in scores.items():
        threshold = bank.fit_joint_threshold(paths, CLOCK, ALPHA)
        if (threshold.rank, threshold.n_cal) != (STRICT_RANK, BASES["CAL"]) or not threshold.attainable:
            raise pilot.Refusal("CAL_RANK_MISMATCH")
        table[name] = dict(
            width=ARMS[name], cutoff=threshold.cutoff, rank=threshold.rank, cal_epochs=threshold.n_cal, alpha=ALPHA)
    return dict(role="CAL", rule="SCORE STRICTLY ABOVE THE CUTOFF; CONDITIONAL-MODEL REFERENCE", arms=table)


def design_effect(role):
    """Declared design effect and independent unit of one scored role."""
    return dict(deff=DEFF, independent_unit=UNITS[role])


def standard_error(variance, units):
    """Standard error of a mean over independent units after scaling its variance by the design effect."""
    return math.sqrt(DEFF * variance / units)


def hold_payload(scores, cutoffs):
    """Attained risk of every fixed cutoff on the fresh fitted-Gaussian HOLD epochs."""
    table = {}
    for name, paths in scores.items():
        alarmed = pilot.first_hits(paths, cutoffs[name]) > 0
        share = float(alarmed.mean())
        table[name] = dict(
            epochs=len(alarmed), epochs_alarmed=int(alarmed.sum()), attained_risk=share,
            standard_error=standard_error(share * (1.0 - share), len(alarmed)))
    return dict(role="HOLD", nominal_alpha=ALPHA, design_effect=design_effect("HOLD"), arms=table)


def variant_copies(model, raw):
    """(3, bases, 180, d) unchanged, positive and negative copies of the same raw bases."""
    copies = np.repeat(raw[None], len(VARIANTS), axis=0)
    for copy, sign in zip(copies, VARIANTS.values()):
        copy[:, CHANGED] += sign * model.shift
    return copies


def mean_readings(rows, targets):
    """Private norms, gains and target cosines of the ordinary window means on changed ticks."""
    windows, excess = np.array(kernel.WINDOWS), rows.shape[2] - 2.0
    readings = np.zeros((3, len(rows), DURATION, len(windows)))
    for index, tick in enumerate(range(CHANGED.start, CHANGED.stop)):
        means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in kernel.WINDOWS], axis=1)
        tilt = kernel._tilt(means, rows[:, tick - kernel.MEMORY:tick], "diagonal")
        power = np.sum(means * tilt, axis=-1)
        gains = 1.0 - excess / np.maximum(np.minimum(tick, windows) * power, excess)
        scale = np.linalg.norm(tilt, axis=-1) * np.linalg.norm(targets, axis=-1)[:, None]
        products = np.sum(tilt * targets[:, None], axis=-1)
        cosines = np.divide(products, scale, out=np.zeros_like(scale), where=scale > 0.0)
        readings[:, :, index] = np.sqrt(power), gains, cosines
    return readings


def alternative_run(model):
    """(scores, readings) of the paired ALT bases; the target enters the readings and never a scorer."""
    scores, readings = {name: [] for name in ARMS}, {name: [] for name in SHRUNK}
    signs = np.array([sign for sign in VARIANTS.values() if sign])
    for first, stop in batches("ALT"):
        raw = raw_rows(model, latent_draws(model, "ALT", first, stop))
        rows = projected(model, variant_copies(model, raw))
        for name, width in ARMS.items():
            paths = score_rows(rows[..., :width].reshape(-1, pilot.HORIZON, width))
            scores[name].append(paths.reshape(rows.shape[:3]))
        for name, width in SHRUNK.items():
            target = model.shift @ dimension.linear_map(model.grid.fit, width)
            targets = np.repeat(signs, stop - first)[:, None] * target
            readings[name].append(mean_readings(rows[1:, ..., :width].reshape(-1, pilot.HORIZON, width), targets))
    return tuple({name: np.concatenate(parts, axis=1) for name, parts in kept.items()} for kept in (scores, readings))


def paired_row(change):
    """Paired summary with one value per independent base."""
    return dict(pilot.contrast_row(change), standard_error=standard_error(np.var(change, ddof=1), len(change)))


def alternative_payload(scores, cutoffs):
    """Outcomes, twin differences and between-arm contrasts with signs paired inside every base."""
    table, losses, changes = {}, {}, {}
    for name, paths in scores.items():
        hits = {variant: pilot.first_hits(part, cutoffs[name]) for variant, part in zip(VARIANTS, paths)}
        loss = {variant: pilot.partition(ticks)[1] for variant, ticks in hits.items()}
        losses[name] = (loss["PLUS"] + loss["MINUS"]) / 2.0
        changes[name] = losses[name] - loss["UNCHANGED"]
        compared = dict(PLUS=loss["PLUS"] - loss["UNCHANGED"], MINUS=loss["MINUS"] - loss["UNCHANGED"])
        table[name] = dict(
            outcomes={variant: pilot.outcome_row(ticks) for variant, ticks in hits.items()},
            loss_minus_twin={key: paired_row(value) for key, value in compared.items()},
            sign_paired_loss_minus_twin=paired_row(changes[name]))
    between = {
        pair: dict(
            sign_paired_loss=paired_row(losses[one] - losses[two]),
            sign_paired_loss_minus_twin=paired_row(changes[one] - changes[two]))
        for pair, (one, two) in PAIRS.items()}
    return dict(
        role="ALT", unit="INDEPENDENT_SIMULATED_BASE, counted as backgrounds", loss_cap=DURATION, arms=table,
        between_arms=between, design_effect=design_effect("ALT"))


def estimation_payload(readings):
    """Aggregate ordinary-mean and James-Stein norms, target cosines and zero-gain shares by window."""
    arms = {}
    for name, values in readings.items():
        arms[name] = {}
        for window, radius, gain, cosine in zip(kernel.WINDOWS, *np.moveaxis(values, -1, 1)):
            kept = gain > 0.0
            arms[name][str(window)] = dict(
                ordinary_mean_norm=float(radius.mean()), js_mean_norm=float((gain * radius).mean()),
                zero_gain_share=float(1.0 - kept.mean()), ordinary_mean_cosine=float(cosine.mean()),
                js_mean_cosine_where_nonzero=float(cosine[kept].mean()) if kept.any() else None)
    return dict(role="ALT", conventions=CONVENTIONS, ordinary_mean=ORDINARY_MEAN, arms=arms)


def execute(args, ledger):
    """Verify, fit and declare, calibrate and seal, then score HOLD and ALT at the archived cutoffs."""
    ledger.enter("VERIFY")
    reference, ready_sha256 = bound_ready(args.ready)
    modules = dict(dimension=dimension, tail_bank=bank, covariance=estimators)
    ledger.provenance.update(
        ready_sha256=ready_sha256, contract=dict(PROVENANCE), code_sha256=shared.file_sha256(__file__),
        kernel_sha256=dimension.KERNEL_SHA256, numpy=np.__version__,
        limitations=reference["provenance"]["limitations"],
        unpinned_module_sha256={name: shared.file_sha256(module.__file__) for name, module in modules.items()})
    ledger.enter("TRAIN")
    grid = train_grid(*load_panel(args, reference), reference)
    ledger.enter("MODEL")
    model = gaussian_model(grid)
    ledger.save("DESIGN", design_payload(model))
    ledger.enter("FIT")
    ledger.save("WITNESS", witness_payload(model))
    ledger.roles["FIT"] = "WITNESSED"
    ledger.enter("CAL")
    ledger.save("CALIBRATION", calibration_payload(role_scores(model, "CAL")))
    ledger.roles["CAL"] = "SEALED"
    seal = dict(calibration_sha256=ledger.files["CALIBRATION.json"], design_sha256=ledger.files["DESIGN.json"])
    ledger.save("CAL_RECEIPT", dict(seal, arms=list(ARMS), roles=dict(ledger.roles)))
    ledger.enter("HOLD")
    cutoffs = pilot.archived_cutoffs(ledger.output, seal["calibration_sha256"])
    ledger.save("HOLD", dict(seal, **hold_payload(role_scores(model, "HOLD"), cutoffs)))
    ledger.roles["HOLD"] = "SCORED"
    ledger.enter("ALT")
    cutoffs = pilot.archived_cutoffs(ledger.output, seal["calibration_sha256"])
    scores, readings = alternative_run(model)
    ledger.save("ALT", dict(seal, **alternative_payload(scores, cutoffs)))
    ledger.save("ESTIMATION", dict(seal, **estimation_payload(readings)))
    ledger.roles["ALT"] = "SCORED"
    ledger.close("DONE")


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers and fitted-synthetic aggregates only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I05 fitted-Gaussian dimension control.")
    for name, text in (
            ("--input", "admitted long-table archive, mounted read-only"), ("--protocol", "frozen protocol JSON"),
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
            status=status, phase=phase, reason=reason, stages=ledger.stages, roles=ledger.roles,
            outputs=dict(ledger.files)))
    except (OSError, ValueError):
        status, reason, code = pilot.FAILED, "STATUS_NOT_WRITTEN", 4
    print(status, phase, reason or "NONE", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

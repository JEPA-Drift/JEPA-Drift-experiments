"""R29 ECB29-I01: shared calendar, role and injection contract of the frozen ECB pre-2020 panel.

Command:
  python -m experiments.r29_ia_ecb_contract --input ARCHIVE --protocol PROTOCOL --exposure EXPOSURE --output OUTPUT
Order: verify pins, parse, reconcile calendar, columns and exposure, fit the target grid on TRAIN, digest every role.
CONTRACT.json holds digests, approved counts and fixed identifiers only; detailed arrays stay on the Contract in memory.
The approved exposure is bound by its lineage pins, among them the SHA-256 of the accepted pilot file in use, and by
equality of its whole payload with the recomputed one.
No score of a historical role is computed. Exit codes: 0 reconciled, 2 unusable output, 4 failed closed.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from experiments import r29_ia_ecb_pilot as pilot

import numpy as np

from jepadrift.monitors.bridge_scores import SCORE_START
from jepadrift.stats.covariance import eigh_desc

SCHEMA, STATUS = "R29_ECB29_I01_CONTRACT_V1", "LOCALLY_RECONCILED"
ATTRIBUTION = "Source: ECB statistics"
DIMENSION, TRAIN_RETURNS, BACKGROUNDS = 26, 769, 2
FIRST_SCORE, HORIZON, ONSET, EMBARGO = 65, 180, 81, 65
PC_RANKS, DENSE_SEED = (1, 8, 12, 20), 20261229
ALIGNMENT = dict(
    PC1="PCA_AXIS", PC8="PCA_AXIS", PC12="PCA_AXIS", PC20="PCA_AXIS", RAW_COORDINATE="RAW_AXIS", DENSE="DENSE")
TARGETS = tuple(ALIGNMENT)
INFORMATION = (0.03125, 0.125)
DURATIONS, SIGNS = (32, 64), (1, -1)
EIGENVALUE_FLOOR = 1e-12
RAW_RULE, FLOOR_RULE = "RAW_TRAIN_SAMPLE_COVARIANCE", "TRAIN_EIGENVALUES_FLOORED_AT_1E-12_OF_THE_LARGEST"
EPOCH_DAY = date(1970, 1, 1).toordinal()
DTYPES = dict(b="|b1", i="<i8", f="<f8")
ENCODING = "R29_ECB_CONTRACT_DIGEST_V1"
ENCODING_RULE = (
    "SHA-256 of an 8-byte little-endian header length, the compact ASCII JSON header [encoding, label, dtype, shape] "
    "and the C-order body. Masks are |b1, integers <i8 and reals finite <f8 with negative zero made positive. Strings "
    "are UTF-8, each after its 8-byte little-endian length. Dates are <i8 days since 1970-01-01 without a time zone. "
    "Roles are one-based in the order TRAIN, DEV, NORM, CAL, HOLD, SENSITIVITY, beside an embargo flag. Invalid levels "
    "and returns of refused intervals are zero beside their masks.")
COMPARISON_RULE = (
    "Groups source and design are portable. Groups derived and fitted are bitwise only for one NumPy, BLAS and CPU "
    "build. A differing derived role-return digest leaves cross-host return equivalence unestablished until the role "
    "returns are independently reconciled locally; matching calendar and source masks alone is insufficient. A "
    "difference confined to fitted arrays leaves their equivalence unestablished until they are compared locally.")
CONVENTIONS = dict(
    returns="Log end level minus log start level of consecutive open sessions inside one usable role",
    pca="TRAIN n-1 covariance, decreasing eigenvalues, every loading signed to a nonnegative sum, PC1 first",
    linear_map=(
        "z = (x - c) A with A = V_k diag(1 / s_k), TRAIN mean c, leading signed loadings V_k and TRAIN standard "
        "deviations s_k; a raw mean shift d becomes d A and a raw covariance S becomes A' S A"),
    norm_seed="NORM coordinatewise mean squares after the TRAIN map at the chosen width; never an input of the grid",
    score="Causal LR-JS scores reset at every 180-session epoch; the first valid score is one-based tick 65",
    dense="Unit PCG64 standard normal draw of SeedSequence(20261229) in raw coordinates, signed to a nonnegative sum",
    raw_coordinate="Acquisition manifest SHA-256 as a big-endian unsigned integer modulo 26, positive sign",
    information="Half the squared TRAIN Mahalanobis norm of the raw shift, in nats per changed session",
    anchor="PC1 at 0.125 nats for 64 sessions is the historical pilot probe of 0.5 TRAIN PC1 standard deviations",
    useful="First hit from tick 81 to the last changed tick inclusive; delay is hit - 81 + 1",
    other_hits="Prealarm before tick 81, late after the last changed tick, miss without a hit; counted separately")
RISK = dict(
    empirical_risk="NOT_COMPUTED; historical first-hit accounting on two SENSITIVITY backgrounds only",
    model_based_risk="NOT_COMPUTED; fitted TRAIN Gaussian information scales shifts and is no native KL",
    analytic_guarantee="NONE")
GATES = dict(global_finance="CLOSED", receiving_copy_l4="SEPARATE_INDEPENDENT_ADMISSION_REQUIRED")


@dataclass(frozen=True, eq=False, repr=False)
class RoleView:
    """Private usable sessions of one role: day numbers, validity, common and interval masks, levels and returns."""
    days: np.ndarray
    valid: np.ndarray
    common: np.ndarray
    eligible: np.ndarray
    levels: np.ndarray
    returns: np.ndarray

    @property
    def rows(self):
        """Returns of the eligible intervals in date order."""
        return self.returns[self.eligible]


@dataclass(frozen=True, eq=False, repr=False)
class Grid:
    """Private TRAIN-only target grid: directions by target, shifts by target and information, maps by projection."""
    fit: pilot.Fit
    width: int
    covariance: np.ndarray
    rule: str
    directions: np.ndarray
    amplitudes: np.ndarray
    shifts: np.ndarray
    maps: dict
    retained: dict


@dataclass(frozen=True)
class Variant:
    """One registered injection on one zero-based SENSITIVITY background epoch."""
    target: str
    nats: float
    duration: int
    sign: int
    background: int


@dataclass(frozen=True, eq=False, repr=False)
class Contract:
    """Shared in-memory contract; only `metadata` may leave the process."""
    codes: tuple
    sessions: tuple
    spans: dict
    views: dict
    grid: Grid
    norm_seed: np.ndarray
    backgrounds: np.ndarray
    metadata: dict


VARIANTS = tuple(
    Variant(*choice) for choice in itertools.product(TARGETS, INFORMATION, DURATIONS, SIGNS, range(BACKGROUNDS)))


def canonical_digest(label, values):
    """SHA-256 of one labelled array or tuple of strings under ENCODING_RULE."""
    if isinstance(values, tuple):
        dtype, shape = "utf8", [len(values)]
        items = [value.encode() for value in values]
        body = b"".join(len(item).to_bytes(8, "little") + item for item in items)
    else:
        dtype, shape = DTYPES.get(values.dtype.kind), list(values.shape)
        if dtype is None:
            raise pilot.Refusal("DIGEST_DTYPE_UNSUPPORTED")
        if dtype == "<f8":
            if not np.isfinite(values).all():
                raise pilot.Refusal("DIGEST_VALUE_NONFINITE")
            values = values + 0.0
        body = values.astype(dtype).tobytes(order="C")
    header = json.dumps([ENCODING, label, dtype, shape], separators=(",", ":")).encode("ascii")
    return hashlib.sha256(len(header).to_bytes(8, "little") + header + body).hexdigest()


def differing_digests(first, second):
    """Sorted group/name identifiers whose digests differ or are missing between two contract metadata records."""
    sides = [
        {f"{group}/{name}": value for group, rows in side["digests"].items() for name, value in rows.items()}
        for side in (first, second)]
    names = sides[0].keys() | sides[1].keys()
    return tuple(sorted(name for name in names if sides[0].get(name) != sides[1].get(name)))


def exposure_payload(panel, protocol):
    """Aggregate exposure recomputed with the accepted pilot helpers, in the layout of the approved file."""
    universe, spans = protocol["universe"], pilot.role_spans(panel.sessions, protocol["roles"])
    columns, refused = pilot.select_universe(panel, spans["TRAIN"])
    return dict(
        documentary_candidates=len(panel.codes), documentary_exclusions=universe["exclude"],
        train_attrition=refused, selected_codes=[panel.codes[column] for column in columns],
        selected_dimension=len(columns), archive_rows=panel.counts,
        roles={role: pilot.exposure_row(panel, columns, spans[role]) for role in pilot.ROLES})


def documentary_codes(protocol):
    """Frozen candidate codes in acquisition rank after the documentary exclusions."""
    universe = protocol["universe"]
    return tuple(code for code in universe["documentary_candidate_codes"] if code not in universe["exclude"])


def analysis_window(protocol):
    """Half-open analysis window from the start of TRAIN to the end of SENSITIVITY."""
    return date.fromisoformat(protocol["roles"]["TRAIN"][0]), date.fromisoformat(protocol["roles"]["SENSITIVITY"][1])


def check_panel(panel, protocol, approved):
    """Refuse any departure from the frozen conventions, calendar, column order or approved aggregate exposure."""
    roles = protocol["roles"]
    frozen = SCORE_START, pilot.HORIZON, pilot.ONSET, roles["embargo_open_sessions"], tuple(roles["embargo_roles"])
    if frozen != (FIRST_SCORE, HORIZON, ONSET, EMBARGO, pilot.ROLES[1:]):
        raise pilot.Refusal("CONVENTION_MISMATCH")
    if tuple(panel.sessions) != pilot.open_sessions(*analysis_window(protocol)):
        raise pilot.Refusal("CALENDAR_MISMATCH")
    payload = exposure_payload(panel, protocol)
    codes = payload["selected_codes"]
    if panel.codes != documentary_codes(protocol) or codes != approved.get("selected_codes"):
        raise pilot.Refusal("COLUMN_ORDER_MISMATCH")
    if payload != {name: value for name, value in approved.items() if name not in ("schema", "provenance")}:
        raise pilot.Refusal("EXPOSURE_MISMATCH")
    rows = payload["roles"]
    counts = len(codes), rows["TRAIN"]["eligible_intervals"], rows["SENSITIVITY"]["capacity"][str(HORIZON)]["epochs"]
    if counts != (DIMENSION, TRAIN_RETURNS, BACKGROUNDS):
        raise pilot.Refusal("FROZEN_COUNT_MISMATCH")
    return payload


def day_numbers(days):
    """Signed days since 1970-01-01 of calendar dates."""
    return np.array([day.toordinal() - EPOCH_DAY for day in days], dtype=np.int64)


def lock(*arrays):
    """Make private arrays read-only."""
    for array in arrays:
        array.setflags(write=False)


def role_view(panel, columns, span):
    """Read-only role view; refused intervals and invalid levels are zero beside their masks."""
    returns, runs = pilot.role_returns(panel, columns, span)
    eligible = np.zeros(len(returns), dtype=bool)
    for start, stop in runs:
        eligible[start:stop] = True
    if not np.isfinite(returns[eligible]).all():
        raise pilot.Refusal("ELIGIBLE_RETURN_NONFINITE")
    valid = panel.state[span.start:span.stop][:, columns] == pilot.VALID
    view = RoleView(
        days=day_numbers(panel.sessions[span.start:span.stop]), valid=valid,
        common=pilot.common_sessions(panel, columns, span), eligible=eligible,
        levels=np.where(valid, panel.levels[span.start:span.stop][:, columns], 0.0),
        returns=np.where(eligible[:, None], returns, 0.0))
    lock(*vars(view).values())
    return view


def reference_covariance(rows, centre):
    """(covariance, rule): the raw TRAIN n-1 covariance, or its eigenvalues floored at 1e-12 of the largest."""
    covariance = (rows - centre).T @ (rows - centre) / (len(rows) - 1)
    variances, loadings = eigh_desc(covariance)
    floor = EIGENVALUE_FLOOR * variances[0]
    if variances[-1] >= floor:
        return covariance, RAW_RULE
    return (loadings * np.maximum(variances, floor)) @ loadings.T, FLOOR_RULE


def gaussian_information(shifts, covariance):
    """Half the squared Mahalanobis norm of every (m, d) mean shift under one common covariance."""
    return 0.5 * np.sum(shifts.T * np.linalg.solve(covariance, shifts.T), axis=0)


def retained_information(shifts, covariance, linear):
    """Information kept by x -> x @ linear, applied to both the raw mean shifts and the raw covariance."""
    return gaussian_information(shifts @ linear, linear.T @ covariance @ linear)


def raw_coordinate(manifest_sha256, dimension):
    """Position of the raw target: the manifest digest as a big-endian unsigned integer modulo the dimension."""
    return int.from_bytes(bytes.fromhex(manifest_sha256), "big") % dimension


def dense_direction(dimension):
    """Unit dense raw direction of the predeclared isolated seed, signed to a nonnegative sum."""
    stream = np.random.Generator(np.random.PCG64(np.random.SeedSequence(DENSE_SEED)))
    draw = stream.standard_normal(dimension)
    return draw / np.linalg.norm(draw) * (-1.0 if draw.sum() < 0 else 1.0)


def build_grid(rows, manifest_sha256):
    """Target grid and retained information from TRAIN returns alone."""
    fit, diagnostics = pilot.fit_train(rows)
    if fit is None:
        raise pilot.Refusal(diagnostics["reason"])
    dimension = rows.shape[1]
    if dimension < max(PC_RANKS):
        raise pilot.Refusal("DIMENSION_BELOW_TARGET_RANK")
    covariance, rule = reference_covariance(rows, fit.centre)
    directions = np.vstack([
        fit.loadings[:, [rank - 1 for rank in PC_RANKS]].T,
        np.eye(dimension)[raw_coordinate(manifest_sha256, dimension)], dense_direction(dimension)])
    amplitudes = np.sqrt(np.array(INFORMATION) / gaussian_information(directions, covariance)[:, None])
    if not math.isclose(amplitudes[0, 1], pilot.SHIFT_SCALE * fit.deviations[0], rel_tol=1e-9):
        raise pilot.Refusal("PC1_ANCHOR_MISMATCH")
    shifts = amplitudes[:, :, None] * directions[:, None, :]
    arms = pilot.declared_arms(diagnostics["support"])
    maps = {f"PCA{arm.width}": fit.loadings[:, :arm.width] / fit.deviations[:arm.width] for arm in arms}
    retained = {
        name: retained_information(shifts.reshape(-1, dimension), covariance, linear).reshape(amplitudes.shape)
        for name, linear in maps.items()}
    lock(fit.centre, fit.loadings, fit.deviations, covariance, directions, amplitudes, shifts)
    lock(*maps.values(), *retained.values())
    return Grid(fit, arms[-1].width, covariance, rule, directions, amplitudes, shifts, maps, retained)


def episode_partition(hits, duration):
    """First-hit masks and inclusive useful delay, zero outside it, for one-based hits with zero as a miss."""
    if duration not in DURATIONS:
        raise pilot.Refusal("DURATION_NOT_REGISTERED")
    offset = ONSET + duration
    masks = dict(
        prealarm=(hits > 0) & (hits < ONSET), useful=(hits >= ONSET) & (hits < offset), late=hits >= offset,
        miss=hits == 0)
    return masks, np.where(masks["useful"], hits - ONSET + 1, 0)


def injected_epoch(contract, variant):
    """(180, d) raw copy of one background with the signed shift on its changed sessions only."""
    if variant not in VARIANTS:
        raise pilot.Refusal("VARIANT_NOT_REGISTERED")
    epoch = contract.backgrounds[variant.background].copy()
    shift = contract.grid.shifts[TARGETS.index(variant.target), INFORMATION.index(variant.nats)]
    epoch[ONSET - 1:ONSET - 1 + variant.duration] += variant.sign * shift
    return epoch


def contract_digests(sessions, codes, spans, views, grid, seed):
    """Digests of every whole artifact by comparison group, each labelled with its own name."""
    roles = np.zeros((len(sessions), 2), dtype=np.int64)
    source, derived = dict(calendar=day_numbers(sessions), roles=roles, columns=codes), {}
    for index, (role, view) in enumerate(views.items(), 1):
        span = spans[role]
        roles[span.first:span.stop, 0] = index
        roles[span.first:span.start, 1] = 1
        for name in ("days", "valid", "common", "eligible", "levels"):
            source[f"{role}/{name}"] = getattr(view, name)
        endpoints = np.column_stack([view.days[:-1], view.days[1:]])
        source[f"{role}/eligible_dates"] = endpoints[view.eligible]
        derived[f"{role}/returns"] = view.returns
    fitted = dict(
        centre=grid.fit.centre, loadings=grid.fit.loadings, deviations=grid.fit.deviations, covariance=grid.covariance,
        directions=grid.directions, amplitudes=grid.amplitudes, shifts=grid.shifts, norm_seed=seed)
    fitted.update({f"retained/{name}": values for name, values in grid.retained.items()})
    design = dict(variants=tuple(
        f"{row.target}|{row.nats!r}|{row.duration}|{row.sign:+d}|{row.background}" for row in VARIANTS))
    groups = dict(source=source, derived=derived, fitted=fitted, design=design)
    return {
        group: {name: canonical_digest(f"{group}/{name}", values) for name, values in rows.items()}
        for group, rows in groups.items()}


def group_digests(digests):
    """One digest per comparison group over its sorted name=digest entries."""
    return {
        group: canonical_digest(group, tuple(f"{name}={rows[name]}" for name in sorted(rows)))
        for group, rows in digests.items()}


def public_metadata(payload, grid, digests, provenance):
    """Publishable record: fixed identifiers, approved counts and whole-artifact digests only."""
    counted = ("open_sessions", "embargoed_sessions", "usable_sessions", "eligible_intervals", "refused_intervals")
    roles = {role: {name: row[name] for name in counted} for role, row in payload["roles"].items()}
    targets = {
        name: dict(alignment=kind, reading="INFORMATION_CONTRAST" if kind == "DENSE" else "ACCESS_DIAGNOSTIC")
        for name, kind in ALIGNMENT.items()}
    return dict(
        schema=SCHEMA, status=STATUS, attribution=ATTRIBUTION, values="DERIVED", provenance=provenance, gates=GATES,
        conventions=CONVENTIONS, risk=RISK, covariance_rule=grid.rule, projections=list(grid.maps), targets=targets,
        information_nats=INFORMATION, clock=dict(
            first_score_tick=FIRST_SCORE, onset_tick=ONSET, horizon=HORIZON, durations=DURATIONS, signs=SIGNS),
        counts=dict(
            columns=payload["selected_dimension"], backgrounds=BACKGROUNDS, variants=len(VARIANTS), roles=roles),
        exposure="COMPLETE_MATCH", encoding=ENCODING, encoding_rule=ENCODING_RULE, comparison_rule=COMPARISON_RULE,
        digests=digests, group_digests=group_digests(digests))


def reconcile(panel, protocol, approved, provenance):
    """Contract of one parsed panel after every check against the frozen protocol and the approved exposure."""
    payload = check_panel(panel, protocol, approved)
    codes, spans = tuple(payload["selected_codes"]), pilot.role_spans(panel.sessions, protocol["roles"])
    columns = [panel.codes.index(code) for code in codes]
    views = {role: role_view(panel, columns, spans[role]) for role in pilot.ROLES}
    grid = build_grid(views["TRAIN"].rows, protocol["manifest_sha256"])
    seed = pilot.norm_seed(grid.fit, grid.width, views["NORM"].rows)
    if seed is None:
        raise pilot.Refusal("NORM_COMMON_RETURNS_BELOW_32")
    final = views["SENSITIVITY"]
    backgrounds = pilot.epoch_panels(final.returns, pilot.true_runs(final.eligible))
    lock(seed, backgrounds)
    digests = contract_digests(panel.sessions, codes, spans, views, grid, seed)
    metadata = public_metadata(payload, grid, digests, provenance)
    return Contract(codes, panel.sessions, spans, views, grid, seed, backgrounds, metadata)


def approved_exposure(path, protocol, pilot_sha256):
    """(record, SHA-256) of the approved exposure file after checking its schema, lineage pins and pilot digest."""
    try:
        data = path.read_bytes()
        approved = json.loads(data)
    except (OSError, ValueError):
        raise pilot.Refusal("EXPOSURE_UNREADABLE") from None
    lineage = dict(
        archive_sha256=pilot.ARCHIVE_SHA256, protocol_sha256=pilot.PROTOCOL_SHA256,
        manifest_sha256=protocol["manifest_sha256"], vintage=protocol["vintage"], attribution=ATTRIBUTION,
        code_sha256=pilot_sha256)
    found = approved.get("provenance", {})
    if approved.get("schema") != pilot.SCHEMA or any(found.get(name) != value for name, value in lineage.items()):
        raise pilot.Refusal("EXPOSURE_LINEAGE_MISMATCH")
    return approved, hashlib.sha256(data).hexdigest()


def file_sha256(path):
    """SHA-256 of one source file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_contract(archive_path, protocol_path, exposure_path):
    """Verify the pins, then parse and reconcile; every failure is a Refusal with a fixed identifier."""
    try:
        protocol = json.loads(pilot.verified_bytes(Path(protocol_path), pilot.PROTOCOL_SHA256, "PROTOCOL"))
        archive = pilot.verified_bytes(Path(archive_path), pilot.ARCHIVE_SHA256, "ARCHIVE")
        pilot_sha256 = file_sha256(pilot.__file__)
        approved, exposure_sha256 = approved_exposure(Path(exposure_path), protocol, pilot_sha256)
        provenance = dict(
            archive_sha256=pilot.ARCHIVE_SHA256, protocol_sha256=pilot.PROTOCOL_SHA256,
            manifest_sha256=protocol["manifest_sha256"], vintage=protocol["vintage"],
            limitations=protocol["comparison"]["disclosure"], exposure_sha256=exposure_sha256,
            pilot_code_sha256=pilot_sha256, code_sha256=file_sha256(__file__), numpy=np.__version__,
            exposure_code_matches_pilot=approved["provenance"].get("code_sha256") == pilot_sha256)
        panel = pilot.read_panel(archive, documentary_codes(protocol), *analysis_window(protocol))
        return reconcile(panel, protocol, approved, provenance)
    except pilot.Refusal:
        raise
    except Exception:
        raise pilot.Refusal("UNEXPECTED_FAILURE") from None


def main(argv=None):
    """Command-line entry point; it prints and writes fixed identifiers, approved counts and digests only."""
    parser = argparse.ArgumentParser(description="R29 ECB29-I01 local calendar, role and injection contract.")
    for name, text in (
            ("--input", "admitted long-table archive"), ("--protocol", "frozen protocol JSON"),
            ("--exposure", "approved aggregate exposure JSON"), ("--output", "new or empty output directory")):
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
    try:
        metadata = load_contract(args.input, args.protocol, args.exposure).metadata
        partial = args.output / "CONTRACT.partial"
        partial.write_text(json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
        os.replace(partial, args.output / "CONTRACT.json")
    except pilot.Refusal as stop:
        print(pilot.FAILED, stop.reason, file=sys.stderr)
        return 4
    except (OSError, ValueError):
        print(pilot.FAILED, "CONTRACT_NOT_WRITTEN", file=sys.stderr)
        return 4
    print(STATUS, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

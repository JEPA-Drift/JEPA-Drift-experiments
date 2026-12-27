"""C04 secondary outcomes: reference access and matched memory on the B01 monitoring paths.

CLI: python -m experiments.dec27_l4_c04_outcomes STAGE --cache-root DIR --reservoir DIR [...]
    seal   --output JSON: the cutoffs of both grids, from NORM, CAL and the CAL reservoir
    cache  --role ROLE --source-csv CSV --checkpoint-dir DIR --device cuda:0 --code-commit SHA:
           one new final reservoir, on the GPU
    hold   --output CSV --base-output CSV: the HOLD table and its private first hits
    alt    --output CSV --base-output CSV: the ALT table and its private first hits
All but seal need --seal JSON and --seal-sha256 HEX, the published digest in its seal_sha256.
Stage alt and cache --role ALT also need --hold-table CSV, --hold-sha256 HEX, the published digest
of that file, and --hold-reservoir DIR. Exit status is 0 for a complete stage. Any mismatch raises
and publishes no table. Nothing is fitted after CAL, resealed or overwritten.

Order: the seal and NORM are checked before any HOLD manifest, reservoir or view is opened. The
HOLD table is checked against the seal, the HOLD manifests and its own counts before any ALT one.
A final reservoir must name the same seal, and for ALT the same HOLD table, as its gates.

Grids, on world 101 at the one nominal level 0.05:
    REFERENCE_ACCESS  ADJACENT, INDEPENDENT_REFERENCE and PREFIX_REFERENCE from tick 128, for four
                      views and both conditions. The cutoff is the larger of two per condition.
    MATCHED_MEMORY    ADJACENT and four Page arms for JEPA, RECONSTRUCTION and PCA. Its cutoffs
                      come from CLEAN alone, so they cover no PRIVATE_SCALE_X2 path.
ADJACENT has one cutoff in each grid, read from the same scores. No B03 cutoff is used.

Cutoffs: each CAL base gives one maximum over widths, eligible ticks and both signs, and the rank
recipe of B03 gives one cutoff per condition. Crossing is strict and nothing resets at the change.

Tables: ARM rows hold one cell of a grid. CONTRAST rows are arm minus baseline on shared bases, so
a negative LOSS delta favors the arm. Both sides carry their HOLD risks and counts, clock and
reference rows. Every mean and interval uses one value per base, with its signs averaged. A path
whose score overflows before an alarm is invalid. It keeps its count, and a reading that needs it
is empty. mean_delay covers useful hits only. --base-output stays local.

Reading: exploratory, at the observed operating points of one world. Equal nominal levels do not
make two risks equal, so read every outcome beside both HOLD risks. An arm that starts at tick 128
has fewer eligible ticks, can have no prealarm and has a delay of at least 3 ticks. Rows share
bases and are dependent.
"""
import argparse
import io
import json
import math
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06_outcomes as b06r
from experiments import dec27_l4_c04_reference as ref
from experiments import dec27_l4_c04_scores as c04
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, TICKS
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "C04_OUTCOMES_V1", "REFERENCE_ACCESS_AND_MATCHED_MEMORY"
CLAIM, ALPHA = "EXPLORATORY_OBSERVED_OPERATING_POINTS", 0.05
CROSSING, UNIT = "SCORE_STRICTLY_ABOVE_BOUNDARY", "ONE_BASE_WITH_BOTH_SIGNS"
REFERENCE_ACCESS, MATCHED_MEMORY = "REFERENCE_ACCESS", "MATCHED_MEMORY"


class Grid(NamedTuple):
    """One calibration profile, its cells and {contrast: (arm, baseline)}."""
    profile: str
    regime_scope: str
    views: tuple
    arms: tuple
    strata: tuple
    contrasts: dict


GRIDS = MappingProxyType({
    REFERENCE_ACCESS: Grid(
        "COMPOSITE_OF_BOTH_CONDITIONS", "CLEAN_AND_PRIVATE_SCALE_X2", b03.VIEWS,
        c04.WINDOW_ARMS, b01.STRATA, {
            "INDEPENDENT_MINUS_ADJACENT": (c04.INDEPENDENT, c04.ADJACENT),
            "PREFIX_MINUS_ADJACENT": (c04.PREFIX, c04.ADJACENT)}),
    MATCHED_MEMORY: Grid(
        "CLEAN_ONLY", "CLEAN_ONLY_NO_PRIVATE_SCALE_COVERAGE", (JEPA, RECONSTRUCTION, risk.PCA),
        (c04.ADJACENT, *c04.PAGE_ARMS), (CLEAN,), {
            "MATCHED_MINUS_HISTORICAL_WIDTHS": (c04.PAGE_MATCHED, c04.PAGE_HISTORICAL),
            "COMMON_PAGE_MINUS_ADJACENT": (c04.PAGE_COMMON, c04.ADJACENT),
            "BOUNDED_MINUS_CUMULATIVE": (c04.PAGE_BOUNDED, c04.PAGE_COMMON),
            "COMMON_MINUS_ORIGINAL_CLOCK": (c04.PAGE_COMMON, c04.PAGE_MATCHED)})})
# (grid, view, arm), (grid, view, arm, condition), the distinct scorings, and the contrasts.
CUTS = tuple((name, *place) for name, grid in GRIDS.items()
             for place in product(grid.views, grid.arms))
CELLS = tuple((*key, stratum) for key in CUTS for stratum in GRIDS[key[0]].strata)
SCANS = tuple(dict.fromkeys(cell[1:] for cell in CELLS))
PLACES = tuple((name, *place) for name, grid in GRIDS.items()
               for place in product(grid.views, grid.strata, grid.contrasts))

# Design fields taken from B03 unchanged.
SHARED = ("cache_schema", "ia_commit", "radial_cap", "geometry", "strata", "signs", "cal_unit",
          "risk_equivalence", "anytime_validity")
# The first score tick belongs to an arm here, not to the study.
CLOCK = {name: tick for name, tick in l12.HORIZON.items() if name != "first_score_tick"}
BUDGET = ("widths", "first_score_tick", "eligible_ticks", "max_suffix", "extra_reference_rows",
          "prefix_reference_rows")
SIDE = ("arm", *BUDGET, "reference_codes_sha256", "boundary", "stratum_boundary",
        "binding_strata")
ANY = (*b03.SIDES, "any")
COUNTS = (*(f"n_alarm_{side}" for side in ANY), *(f"n_no_alarm_{side}" for side in b03.SIDES),
          *(f"n_invalid_{side}" for side in ANY))
LINK = ("hold_status", "hold_n_base", *(f"hold_{name}" for name in COUNTS), *b03.RISK)
OUTCOMES = (*(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)),
            "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "claim", "stage", "seal_sha256", "hold_csv_sha256", "ia_commit",
    "source_files_sha256", *b02.SOURCE, *CLOCK, "sign_axis", "uncertainty_unit", "crossing",
    "risk_equivalence", "anytime_validity", "reservoir_first_replicate", "reservoir_raw_sha256",
    "record", "grid", "calibration_profile", "regime_scope", "contrast", "metric", "view",
    "state_sha256", "transform_sha256", "n_active", "alpha", "rank_level", "n_cal", "condition",
    "first_replicate", "n_base", *b06r.INPUTS, "codes_sha256", *SIDE,
    *(f"baseline_{name}" for name in SIDE))
MEASURED = (
    "base_csv_sha256", "status", *LINK, *OUTCOMES,
    *(f"baseline_{name}" for name in (*LINK, *OUTCOMES)), "n_pairs", "delta", "se", "lo95",
    "hi95", "discordant_up", "discordant_down", "interval")
COLUMNS = (*FIXED, *MEASURED)


def _baseline(fields):
    return {f"baseline_{name}": value for name, value in fields.items()}


def _known(fields):
    """The fields with every empty CSV value as None, so that two of them compare equal."""
    return {name: None if pd.isna(value) else value for name, value in fields.items()}


def cells_of(place):
    """(arm cell, baseline cell) of one contrast."""
    grid, view, stratum, contrast = place
    return [(grid, view, arm, stratum) for arm in GRIDS[grid].contrasts[contrast]]


def budget(arm):
    """BUDGET fields of one arm: widths, clock, longest sum and reference rows per signed path."""
    spec = c04.ARMS[arm]
    return dict(zip(BUDGET, (
        " ".join(map(str, spec.widths)), spec.first_tick, TICKS - spec.first_tick + 1,
        spec.suffix, spec.extra_rows, c04.REFERENCE_ROWS if arm == c04.PREFIX else 0)))


def design():
    """Every fixed choice behind the cutoffs and hits, with the digests of their source files."""
    shared, modules = b03.design(), (b01, l24, d0, b06r, c04, ref)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    names = ("norm", *(name for pair in b03.PAIRS.values() for name in pair))
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "claim": CLAIM, "alpha": ALPHA, "crossing": CROSSING,
        "uncertainty_unit": UNIT, **{name: shared[name] for name in SHARED}, "clock": CLOCK,
        "source_world": [e0.SEED, b01.UNIT.world_id, b01.UNIT.init_id], "kl_alt_null": b01.KL,
        "roles": {name: shared["roles"][name] for name in names},
        "grids": {name: grid._asdict() for name, grid in GRIDS.items()},
        "arms": {arm: budget(arm) for arm in c04.ARMS}, "chunk_bases": b03.CHUNK,
        "reservoir_schema": ref.SCHEMA,
        "reservoirs": {role: ref.reservoir_key(role) for role in (CAL, HOLD, ALT)},
        "sources": {**shared["sources"],
                    **{file.name: e0._sha256(file.read_bytes()) for file in files}}})


def reservoir_manifest(directory, role, root, gates):
    """Manifest of one reservoir that was written under exactly these gate digests."""
    manifest = ref.read_manifest(directory, role, root)
    l12._match(f"{role} reservoir gates", manifest["gates"], gates)
    return manifest


def open_role(root, reservoir, role, lineage, gates):
    """({stratum: b02.Cache} of the monitored paths, b02.Cache of the reservoir) of one role."""
    manifest = reservoir_manifest(reservoir, role, root, gates)
    pair = b03.load_pair(root, role, lineage)
    return pair, b02.Cache(manifest, ref.check_arrays(reservoir, manifest))


def scan(arm, fit, codes, extra, read):
    """(base, sign, ...) values that read keeps of the (base, sign, tick) scores, in chunks."""
    parts = []
    for start in range(0, len(codes), b03.CHUNK):
        block = slice(start, start + b03.CHUNK)
        reference = extra[block] if c04.ARMS[arm].extra_rows else None
        parts.append(read(c04.score_arm(arm, fit, codes[block], reference).path))
    return np.concatenate(parts)


def path_maxima(scores):
    """(base, sign) largest score of every path, NaN if the path failed."""
    return scores.max(axis=-1)


def first_hits(cuts, scores):
    """(base, sign, cutoff) first strict crossings of every cutoff on the same scores."""
    paths = scores.reshape(-1, scores.shape[-1])
    hits = np.stack([monitor.first_alarms(paths, cut) for cut in cuts], axis=1)
    return hits.reshape(*scores.shape[:2], len(cuts))


def threshold(boundaries, level, n_base):
    """Threshold at the largest of the given {stratum: cutoff}."""
    boundary = max(boundaries.values())
    binding = tuple(name for name, value in boundaries.items() if value == boundary)
    return monitor.Threshold(boundary, ALPHA, level, binding, boundaries, n_base, TICKS)


def calibrate(maxima):
    """Threshold from {stratum: (base, sign) CAL path maxima}, one maximum per base.

    This is monitor.calibrate, which takes both conditions only, for one or two of them.
    """
    boundaries = {}
    for stratum, values in maxima.items():
        reduced = values.max(axis=1)
        boundaries[stratum], level = rank_boundary(reduced, ALPHA)
        if reduced.min() == reduced.max():
            raise ValueError(f"{stratum} CAL maxima are all identical, no threshold is defined")
    return threshold(boundaries, level, len(reduced))


def cut_rows(cuts):
    """Seal rows of {(grid, view, arm): Threshold}."""
    return b03._plain([
        {"grid": grid, "profile": GRIDS[grid].profile, "view": view, "arm": arm,
         "rank": round(cut.rank_level * (cut.n_base + 1)), "cut": asdict(cut)}
        for (grid, view, arm), cut in cuts.items()])


def make_seal(root, reservoir):
    """Content and digest of the seal, from NORM, both CAL conditions and the CAL reservoir."""
    fits, fields = b03.load_norm(root)
    pair, pool = open_role(root, reservoir, CAL, fields["lineage"], {})
    maxima = {(view, arm, stratum): scan(
        arm, fits[view], pair[stratum].arrays[view], pool.arrays[view], path_maxima)
        for view, arm, stratum in SCANS}
    cuts = {(grid, *place): calibrate({
        stratum: maxima[(*place, stratum)] for stratum in GRIDS[grid].strata})
        for grid, *place in CUTS}
    cal = {stratum: b03.cohort_identity(cache.manifest) for stratum, cache in pair.items()}
    codes = {view: part["codes_sha256"] for view, part in pool.manifest["views"].items()}
    names = "role", "base_range", "shape", "raw_sha256", "code_commit"
    identity = {**{name: pool.manifest[name] for name in names}, "codes_sha256": codes}
    body = b03._plain({"design": design(), **fields, "cal": cal, "reservoir": identity,
                       "cuts": cut_rows(cuts)})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path, published):
    """b03.Sealed of the published seal, if its every choice is the one of this code."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("published seal sha256", digest, published)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    expected, found = design(), body.get("design") or {}
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    key, extra = b03.COHORTS["cal-clean"].key, ref.reservoir_key(CAL)
    sides = {**body["cal"], "reservoir": body["reservoir"]}
    first = dict(zip((*b01.STRATA, "reservoir"), (key.first, key.first, extra.first)))
    l12._match("seal CAL identities", [
        (name, side["role"], side["base_range"]) for name, side in sides.items()], [
        (name, CAL, [start, start + key.n_base]) for name, start in first.items()])
    rows = body["cuts"]
    l12._match("seal cutoffs", [
        (row["grid"], row["view"], row["arm"], *row["cut"]["stratum_boundaries"])
        for row in rows], [(*place, *GRIDS[place[0]].strata) for place in CUTS])
    level = rank_boundary(np.arange(float(key.n_base)), ALPHA)[1]
    cuts = {place: threshold(row["cut"]["stratum_boundaries"], level, key.n_base)
            for place, row in zip(CUTS, rows)}
    l12._match("seal thresholds", rows, cut_rows(cuts))
    return b03.Sealed(digest, body, cuts)


def outline(role, sealed, manifests, reservoir, hold_sha256=None):
    """FIXED fields of every ARM row in the order of CELLS, then of every CONTRAST row."""
    body = sealed.body
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN, "claim": CLAIM,
        "stage": role, "seal_sha256": sealed.sha256, "hold_csv_sha256": hold_sha256,
        "ia_commit": body["design"]["ia_commit"],
        "source_files_sha256": risk._json_sha256(body["design"]["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **CLOCK,
        "sign_axis": b03.SIGN_AXIS, "uncertainty_unit": UNIT, "crossing": CROSSING,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "reservoir_first_replicate": reservoir["base_range"][0],
        "reservoir_raw_sha256": reservoir["raw_sha256"]}

    def where(grid, view, stratum):
        """Grid, view and cohort of one row."""
        manifest, transform = manifests[stratum], body["transforms"][view]
        frozen, cut = manifest["views"][view], sealed.cuts[grid, view, c04.ADJACENT]
        first, stop = manifest["base_range"]
        return {**shared, "grid": grid, "calibration_profile": GRIDS[grid].profile,
                "regime_scope": GRIDS[grid].regime_scope, "view": view, "condition": stratum,
                "state_sha256": frozen["state_sha256"], "codes_sha256": frozen["codes_sha256"],
                "transform_sha256": transform["transform_sha256"],
                "n_active": transform["n_active"], "alpha": cut.alpha,
                "rank_level": cut.rank_level, "n_cal": cut.n_base, "first_replicate": first,
                "n_base": stop - first, **{name: manifest[name] for name in b06r.INPUTS}}

    def side(grid, view, arm, stratum):
        """SIDE fields of one arm."""
        cut, digest = sealed.cuts[grid, view, arm], None
        if c04.ARMS[arm].extra_rows:
            digest = reservoir["views"][view]["codes_sha256"]
        return {"arm": arm, **budget(arm), "reference_codes_sha256": digest,
                "boundary": cut.boundary, "stratum_boundary": cut.stratum_boundaries[stratum],
                "binding_strata": " ".join(cut.binding)}

    rows = [{"record": r0.ARM, **where(grid, view, stratum), **side(grid, view, arm, stratum)}
            for grid, view, arm, stratum in CELLS]
    for place, metric in product(PLACES, b06r.METRICS[role]):
        left, right = (side(*cell) for cell in cells_of(place))
        rows.append({"record": r0.CONTRAST, "contrast": place[-1], "metric": metric,
                     **where(*place[:3]), **left, **_baseline(right)})
    return rows


def build_table(role, sealed, manifests, reservoir, hits, *, links=None, hold_sha256=None):
    """Table of one role; links is {cell: LINK fields} of HOLD, its own if the role is HOLD."""
    sides, status, values = {}, {}, {}
    for cell in CELLS:
        found = b03.arm_fields(role, hits[cell])
        status[cell], values[cell] = found["status"], b03.base_values(role, hits[cell])
        if role == HOLD:
            sides[cell] = {
                "hold_status": found["status"], "hold_n_base": len(hits[cell]),
                **{f"hold_{name}": found[name] for name in COUNTS},
                **{name: found[name] for name in b03.RISK}}
        else:
            sides[cell] = {**links[cell], **{name: found.get(name) for name in OUTCOMES}}
    measured = [{"status": status[cell], **sides[cell]} for cell in CELLS]
    for place, metric in product(PLACES, b06r.METRICS[role]):
        left, right = cells_of(place)
        measured.append({**sides[left], **_baseline(sides[right]), **b03.contrast(
            metric, values[left][metric], values[right][metric])})
    rows = zip(outline(role, sealed, manifests, reservoir, hold_sha256), measured)
    return pd.DataFrame([{**fixed, **found} for fixed, found in rows], columns=list(COLUMNS))


def base_table(role, sealed, manifests, hits):
    """Private first hit and status of every signed path in every cell, with its ALT loss."""
    parts = []
    for cell in CELLS:
        found, manifest = hits[cell].reshape(-1), manifests[cell[-1]]
        bases = np.arange(*manifest["base_range"])
        status = np.where(found > 0, risk.ALARM, np.where(
            found == monitor.INVALID, risk.PATH_INVALID, risk.NO_ALARM))
        part = pd.DataFrame({
            "seal_sha256": sealed.sha256, "role": role, "target": manifest["target"],
            **dict(zip(("grid", "view", "arm", "condition"), cell)),
            "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": np.tile(b01.SIGNS, len(bases)),
            "first_hit": pd.Series(found, dtype="Int64").where(found > 0), "status": status})
        if role == ALT:
            part["loss"] = monitor.alarm_outcomes(found)["loss"]
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def recount(row):
    """LINK fields that the HOLD counts of one row imply, or None if no paths give the counts."""
    n_base, (pos, neg, either) = row["n_base"], (row[f"hold_n_alarm_{side}"] for side in ANY)
    lost_pos, lost_neg, lost = (row[f"hold_n_invalid_{side}"] for side in ANY)
    possible = (
        pos + row["hold_n_no_alarm_pos"] + lost_pos == n_base
        and neg + row["hold_n_no_alarm_neg"] + lost_neg == n_base
        and max(pos, neg) <= either <= min(n_base, pos + neg)
        and 0 <= lost <= min(n_base - either, lost_pos + lost_neg))
    if not possible:
        return None
    complete = lost_pos + lost_neg == 0
    return {
        **{name: row[name] for name in LINK}, "hold_n_base": n_base,
        "hold_status": COMPLETE if complete else risk.WITHHELD,
        "hold_risk_sign_mean": (pos + neg) / (2 * n_base) if complete else None,
        "hold_risk_base_any": None if lost else either / n_base}


def read_hold(path, digest, root, sealed, reservoir):
    """{cell: LINK fields} of the exact, complete HOLD table of this seal.

    The HOLD manifests give every FIXED column. The counts give the risks and the deltas.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    manifests = {stratum: b03.read_cohort(root, name, sealed.body["lineage"])
                 for stratum, name in zip(b01.STRATA, b03.PAIRS[HOLD])}
    fixed = pd.DataFrame(outline(HOLD, sealed, manifests, reservoir), columns=list(FIXED))
    expected = pd.read_csv(io.StringIO(fixed.to_csv(index=False)), float_precision="round_trip")
    l12._match("HOLD columns", list(table), list(COLUMNS))
    l12._match("HOLD rows", len(table), len(expected))
    l12._match("HOLD number of first-hit digests", table["base_csv_sha256"].nunique(), 1)
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)
    rows, links = table.to_dict("records"), {}
    for cell, row in zip(CELLS, rows):
        links[cell], label = _known({name: row[name] for name in LINK}), " ".join(cell)
        l12._match(f"HOLD {label} risk link", links[cell], recount(row))
        l12._match(f"HOLD {label} status", row["status"], links[cell]["hold_status"])
    for (place, metric), row in zip(product(PLACES, b06r.METRICS[HOLD]), rows[len(CELLS):]):
        sides, label = [links[cell] for cell in cells_of(place)], " ".join((*place, metric))
        carried = [_known({name: row[f"{prefix}{name}"] for name in LINK})
                   for prefix in ("", "baseline_")]
        l12._match(f"HOLD {label} risk links", carried, sides)
        left, right = (side[b06r.RISK_OF[metric]] for side in sides)
        if left is None or right is None:
            found, state = pd.isna(row["delta"]), r0.PAIR_INVALID
        else:
            found, state = math.isclose(row["delta"], left - right, abs_tol=1e-12), COMPLETE
        paired = row["n_pairs"] == row["n_base"]
        l12._match(f"HOLD {label} contrast", (row["status"], found, paired),
                   (state, True, state == COMPLETE))
    return links


def permit(role, root, seal, seal_sha256, prior):
    """(Sealed, {view: Fit}, gate digests, HOLD links), if all that precedes the role is verified.

    prior holds the HOLD table, its published digest and the HOLD reservoir, read for ALT only.
    """
    sealed, links = read_seal(seal, seal_sha256), None
    fits, gates = b03.refit(root, sealed), {"cal_seal_sha256": sealed.sha256}
    if role == ALT:
        table, digest, directory = prior
        reservoir = reservoir_manifest(directory, HOLD, root, gates)
        links = read_hold(table, digest, root, sealed, reservoir)
        gates = {**gates, "hold_table_sha256": digest}
    return sealed, fits, gates, links


def audit(sealed, fits, pair, pool):
    """{cell: (base, sign) first hits} at the sealed cutoffs, from one scoring of every path."""
    hits = {}
    for place in SCANS:
        (view, arm, stratum), cells = place, [cell for cell in CELLS if cell[1:] == place]
        read = partial(first_hits, [sealed.cuts[cell[:3]] for cell in cells])
        found = scan(arm, fits[view], pair[stratum].arrays[view], pool.arrays[view], read)
        hits.update({cell: found[..., column] for column, cell in enumerate(cells)})
    return hits


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="C04 reference access and matched memory")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("seal", "cache", "hold", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="B03 cache root of the B01 cohort directories, read only")
        options.add_argument("--reservoir", type=Path, required=True,
                             help="local reservoir directory of the role, new for stage cache")
        if stage != "cache":
            options.add_argument("--output", type=Path, required=True, help="new file to publish")
        if stage == "seal":
            continue
        options.add_argument("--seal", type=Path, required=True, help="file of stage seal")
        options.add_argument("--seal-sha256", required=True,
                             help="published digest of the seal content")
        options.add_argument("--hold-table", type=Path, help="published HOLD table, for ALT only")
        options.add_argument("--hold-sha256", help="published SHA-256 of that file")
        options.add_argument("--hold-reservoir", type=Path, help="HOLD reservoir directory")
        if stage != "cache":
            options.add_argument("--base-output", type=Path, required=True,
                                 help="new private first-hit CSV path")
            continue
        options.add_argument("--role", choices=(HOLD, ALT), required=True)
        options.add_argument("--source-csv", type=Path, required=True, help="L05 table")
        options.add_argument("--checkpoint-dir", type=Path, required=True,
                             help="private L13 directory")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    if args.stage == "seal":
        e0._check_new(args.output)
        seal = make_seal(args.cache_root, args.reservoir)
        b03.write_seal(seal, args.output)
        for place, cut in read_seal(args.output, seal["seal_sha256"]).cuts.items():
            print(f"{' '.join(place)} rank_level={cut.rank_level:.5f} "
                  f"boundary={cut.boundary:.6g} binding={'+'.join(cut.binding)}")
        print(f"{args.output.name} seal_sha256={seal['seal_sha256']}")
        return 0
    role = args.role if args.stage == "cache" else args.stage.upper()
    prior = args.hold_table, args.hold_sha256, args.hold_reservoir
    if [value is None for value in prior] != [role == HOLD] * len(prior):
        parser.error("ALT needs --hold-table, --hold-sha256 and --hold-reservoir, HOLD none")
    outputs = [args.reservoir] if args.stage == "cache" else [args.output, args.base_output]
    if len({path.resolve() for path in outputs}) < len(outputs):
        parser.error("--output and --base-output must differ")
    for path in outputs:
        e0._check_new(path)
    sealed, fits, gates, links = permit(
        role, args.cache_root, args.seal, args.seal_sha256, prior)
    if args.stage == "cache":
        views = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
        manifest = ref.write_reservoir(
            views, role, args.reservoir, cache_root=args.cache_root,
            code_commit=args.code_commit, gates=gates)
        print(f"{role} base_range={manifest['base_range']} raw_sha256={manifest['raw_sha256']}")
    else:
        pair, pool = open_role(
            args.cache_root, args.reservoir, role, sealed.body["lineage"], gates)
        manifests = {stratum: cache.manifest for stratum, cache in pair.items()}
        hits = audit(sealed, fits, pair, pool)
        table = build_table(role, sealed, manifests, pool.manifest, hits, links=links,
                            hold_sha256=args.hold_sha256)
        private = base_table(role, sealed, manifests, hits)
        table["base_csv_sha256"] = e0.publish(private, args.base_output)
        args.base_output.chmod(0o400)
        digest = e0.publish(table, args.output)
        print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

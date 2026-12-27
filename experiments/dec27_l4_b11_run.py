"""B11-R outcomes of the type-blind joint bank beside its two matched-type references.

CLI: python -m experiments.dec27_l4_b11_run STAGE --cache-root DIR --scales JSON
     --results-root DIR --output PATH [...]
    seal  --scales-sha256 HEX --b03-seal-file-sha256 HEX --b03-hold-file-sha256 HEX
          --b05-seal-file-sha256 HEX --b05-hold-file-sha256 HEX: the CAL seal, a JSON file
    hold  --seal JSON --seal-sha256 HEX --private-output CSV: the HOLD table
    alt   the options of hold, --hold-table CSV and --hold-sha256 HEX: the ALT table
Exit status is 0 for a complete stage. Any mismatch raises and publishes no table. Nothing is
trained, selected, resealed or overwritten, and no stage uses a GPU.

Order: every stage replays the published B11 scales on NORM and DEV_NULL and checks both old
studies under --results-root. Only then does seal read CAL. hold needs the published seal digest
first, and alt also the published digest of the HOLD file, whose grid, risks and deltas are
recomputed from its counts before any ALT manifest is read. An unpublished digest opens nothing
of its role.

Joint arm: JOINT_MAX of B11, the larger of two member scores over their DEV scales. Each CAL base
gives one maximum over members, ticks 65 to 375 and both signs. The cutoff of a view is the 25th
largest of 512, in the condition where that is larger. The calibration receives joint maxima
only, so no member cutoff, target or onset can enter it.

References: DIAGONAL_LR_JS for MEAN and SECOND_MOMENT_BANK for COVARIANCE, at the B03 and B05
cutoffs of nominal level 0.05, carried from their seals and never refitted. Choosing one needs
the change type, so they are privileged references and not deployable arms. On HOLD their counts
must repeat the old tables exactly.

Tables: ARM rows hold one arm, view, condition and target. CONTRAST rows are JOINT_MAX minus one
reference on shared bases, so a negative LOSS delta favors the joint arm. HOLD has all three
arms, ALT the joint arm and the reference of its target. Signs are averaged within a base, and
every mean and interval uses one value per base. A path that fails before an alarm is invalid.
It keeps its count, and a reading that needs it is empty. mean_delay covers useful hits only.
--private-output has the signed first hits and stays local, outside the directory of --output.

Reading: observed risks within 375 ticks in one world, conditional on the fits, scales and CAL.
Equal nominal levels do not make two risks equal, so read every outcome beside both HOLD risks.
Rows share bases and are dependent.
"""
import argparse
import io
import json
import math
import re
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b05_run as b05r
from experiments import dec27_l4_b11 as b11
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, COVARIANCE, HOLD, MEAN, TICKS
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "B11_OUTCOMES_V1", "TYPE_BLIND_JOINT_BANK_OUTCOMES"
CLAIM, UNIT = "OBSERVED_FINITE_HORIZON_RISKS_OF_ONE_WORLD", "ONE_BASE_WITH_BOTH_SIGNS"
CROSSING = "SCORE_STRICTLY_ABOVE_BOUNDARY"
# Locked design values; every stage compares the source modules with them.
WORLD, WIDTH, ALPHA, RANK, N_CAL = 101, 8, 0.05, b11.CAL_RANK, 512
CLOCK = {"ticks": 375, "first_score_tick": 65, "generator_onset": 125, "onset_tick": 126,
         "useful_last_tick": 250, "loss_cap": 125}
VIEWS, STRATA, NO_TARGET = b11.VIEWS, b01.STRATA, b01.NO_TARGET
JOINT, LOCATION, SPREAD = b11.JOINT, b11.LOCATION, b11.SPREAD
MATCHED = {MEAN: LOCATION, COVARIANCE: SPREAD}
TYPE_OF = {arm: target for target, arm in MATCHED.items()}
SEAL_FILE, HOLD_FILE = "SEAL.json", "HOLD.csv"
# Column endings of digests and commits. They are text, as a number loses its leading zeros.
TEXT = ("_sha256", "_commit")


class Study(NamedTuple):
    """Published study: directory, module, its arm and transform columns, and its seal digest."""
    name: str
    module: ModuleType
    column: str
    transform: str
    seal_sha256: str


STUDIES = {
    LOCATION: Study("dec27_l4_b03", b03, "detector", "transform_sha256",
                    "5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe"),
    SPREAD: Study("dec27_l4_b05", b05r, "arm", "input_transform_sha256",
                  "ff73bfe50d5cf6043fc8440766d49dc5a22a5e3dd544d9a3b4b0eef1107829c7")}
# Arms of each target, then the (target, view, condition, arm) cells and references of a role.
ARMS_OF = {NO_TARGET: (JOINT, LOCATION, SPREAD), MEAN: (JOINT, LOCATION),
           COVARIANCE: (JOINT, SPREAD)}
TARGETS = {HOLD: (NO_TARGET,), ALT: (MEAN, COVARIANCE)}
CELLS = {role: tuple((*place, arm) for place in product(targets, VIEWS, STRATA)
                     for arm in ARMS_OF[place[0]]) for role, targets in TARGETS.items()}
PAIRS = {role: tuple(cell for cell in cells if cell[-1] != JOINT)
         for role, cells in CELLS.items()}
PLACES = tuple(product(VIEWS, STRATA))
METRICS = {HOLD: (r0.ALARM, b03.ALARM_ANY), ALT: r0.METRICS[ALT]}
RISK_OF = dict(zip(METRICS[HOLD], b03.RISK))

BODY = ("design", "scales_sha256", "scales", "lineage", "norm", "dev", "transforms",
        "references", "cal", "cuts")
CARRIED = ("lineage", "norm", "dev", "transforms")
IDENTITY = ("code_commit", "input_sha256", "prefix_sha256", "codes_sha256")
INPUTS = ("role", "target", "kl_alt_null", "target_sha256", "code_commit", "input_sha256",
          "prefix_sha256")
SIDE = ("arm", "access", "matched_target", "windows", "boundary", "stratum_boundary",
        "binding_strata", "cut_seal_sha256", "old_hold_csv_sha256",
        *(f"old_{name}" for name in b03.RISK))
ANY = (*b03.SIDES, "any")
COUNTS = (*(f"n_alarm_{side}" for side in ANY), *(f"n_no_alarm_{side}" for side in b03.SIDES),
          *(f"n_invalid_{side}" for side in ANY))
LINK = ("hold_status", "hold_n_base", *(f"hold_{name}" for name in COUNTS), *b03.RISK)
OUTCOMES = (*(f"n_{part}_{side}" for part, side in product(b03.PARTS, b03.SIDES)),
            "useful_recall", "prealarm_rate", "mean_loss", "n_delay_base", "mean_delay")
# Columns that the seal and the manifests decide, then those that the paths decide.
FIXED = (
    "schema", "scope", "design", "claim", "stage", "seal_sha256", "scales_sha256",
    "hold_csv_sha256", "ia_commit", "source_files_sha256", *b02.SOURCE, *CLOCK, "sign_axis",
    "uncertainty_unit", "crossing", "probability_reading", "risk_equivalence",
    "anytime_validity", "record", "metric", "view", "readout", "width", "state_sha256",
    "transform_sha256", "n_active", "location_scale", "spread_scale", "condition", "alpha",
    "rank", "rank_level", "n_cal", "first_replicate", "n_base", *INPUTS, "codes_sha256", *SIDE,
    *(f"reference_{name}" for name in SIDE))
MEASURED = (
    "base_csv_sha256", "status", *LINK, *OUTCOMES,
    *(f"reference_{name}" for name in (*LINK, *OUTCOMES)), "n_pairs", "delta", "se", "lo95",
    "hi95", "discordant_up", "discordant_down", "interval")
COLUMNS = (*FIXED, *MEASURED)


def _reference(fields):
    return {f"reference_{name}": value for name, value in fields.items()}


def design():
    """Every fixed choice behind the cutoffs and hits, with the digests of their source files."""
    widths = {width for _, _, width in risk.VIEWS}
    l12._match("locked world and widths", (b01.UNIT.world_id, widths), (WORLD, {WIDTH}))
    l12._match("locked clock", dict(l12.HORIZON), CLOCK)
    accepted, location, spread = b11.design(), b03.design(), b05r.design()
    world, modules = d0.make_world(e0.SEED, WORLD), (l12, l24, risk, d0, e0, reconstruction)
    targets = {kind: d0.make_target(world, kind, b01.KL) for kind in MATCHED}
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    kept = ("cache_schema", "ia_commit", "radial_cap", "views", "geometry", "strata", "signs",
            "members", "joint_rule", "joint_inputs", "matched_type", "matched_type_reading",
            "later_calibration", "risk_equivalence", "anytime_validity")
    return b03._plain({
        **{name: accepted[name] for name in kept}, "schema": SCHEMA, "design": DESIGN,
        "claim": CLAIM, "uncertainty_unit": UNIT, "crossing": CROSSING, "clock": CLOCK,
        "source_world": [e0.SEED, WORLD, b01.UNIT.init_id], "width": WIDTH, "alpha": ALPHA,
        "rank": RANK, "n_cal": N_CAL, "kl_alt_null": b01.KL, "arms": ARMS_OF,
        "target_sha256": {kind: risk._json_sha256(asdict(target))
                          for kind, target in targets.items()},
        "studies": {arm: [study.name, study.seal_sha256] for arm, study in STUDIES.items()},
        "cohorts": {**location["roles"], **spread["cohorts"]},
        "sources": {**accepted["sources"], **spread["sources"],
                    **{file.name: e0._sha256(file.read_bytes()) for file in files}}})


def check_cut(name, cut):
    """The Threshold, if it is the larger strict rank cutoff of both conditions on CAL."""
    parts = cut.stratum_boundaries
    binding = tuple(stratum for stratum in STRATA if parts.get(stratum) == cut.boundary)
    found = (cut.alpha, cut.n_base, cut.ticks, b05r.rank(cut), cut.rank_level, sorted(parts),
             cut.boundary, cut.binding)
    l12._match(f"{name} cutoff", found, (ALPHA, N_CAL, TICKS, RANK, RANK / (N_CAL + 1),
                                         sorted(STRATA), max(parts.values()), binding))
    return cut


def threshold(row):
    """monitor.Threshold of one sealed cutoff."""
    return monitor.Threshold(**{**row, "binding": tuple(row["binding"])})


def link_of(fields, n_base):
    """LINK fields of one HOLD arm from its B03 counts, risks and status, None for no risk."""
    return {"hold_status": fields["status"], "hold_n_base": int(n_base),
            **{f"hold_{name}": int(fields[name]) for name in COUNTS},
            **{name: None if pd.isna(fields[name]) else float(fields[name])
               for name in b03.RISK}}


def recount(link, n_base):
    """LINK fields that the counts of a link imply, or None if no n_base pairs give them."""
    pos, neg, either = (link[f"hold_n_alarm_{side}"] for side in ANY)
    lost_pos, lost_neg, lost = (link[f"hold_n_invalid_{side}"] for side in ANY)
    possible = (
        pos + link["hold_n_no_alarm_pos"] + lost_pos == n_base
        and neg + link["hold_n_no_alarm_neg"] + lost_neg == n_base
        and max(pos, neg) <= either <= min(n_base, pos + neg)
        and 0 <= lost <= min(n_base - either, lost_pos + lost_neg))
    if not possible:
        return None
    complete = lost_pos + lost_neg == 0
    return {**link, "hold_n_base": n_base,
            "hold_status": COMPLETE if complete else risk.WITHHELD,
            "hold_risk_sign_mean": (pos + neg) / (2 * n_base) if complete else None,
            "hold_risk_base_any": None if lost else either / n_base}


def old_identity(study, body, transform, cut, stratum):
    """Columns of one old HOLD row that its seal, the cohort and the clock decide."""
    key = b01.KEYS[HOLD]
    return {
        "stage": HOLD, "role": HOLD, "target": NO_TARGET, "seal_sha256": study.seal_sha256,
        "first_replicate": key.first, "n_base": key.n_base, study.transform: transform,
        "score_source_sha256": risk._json_sha256(body["design"]["sources"]),
        "n_cal": cut.n_base, "rank_level": cut.rank_level, "boundary": cut.boundary,
        "stratum_boundary": cut.stratum_boundaries[stratum],
        "binding_strata": " ".join(cut.binding),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **CLOCK}


def read_table(data):
    """Table of CSV bytes with exact floats, and every digest and commit as the text written."""
    names = pd.read_csv(io.BytesIO(data), nrows=0).columns
    text = {name: str for name in names if name.endswith(TEXT)}
    return pd.read_csv(io.BytesIO(data), dtype=text, float_precision="round_trip")


def read_reference(arm, directory, files, locked):
    """(seal fields, b03.Sealed) of one published study whose two files have these digests.

    The module of the study checks its content digest, design and sources. Nothing is refitted.
    """
    study, folder = STUDIES[arm], Path(directory) / STUDIES[arm].name
    data = {name: (folder / name).read_bytes() for name in (SEAL_FILE, HOLD_FILE)}
    for name, content in data.items():
        l12._match(f"{study.name} {name} sha256", e0._sha256(content), files[name])
    sealed = study.module.read_seal(folder / SEAL_FILE)
    l12._match(f"{study.name} published seal", sealed.sha256, study.seal_sha256)
    _, digest = study.module.read_hold(folder / HOLD_FILE, sealed)
    l12._match(f"{study.name} parsed {HOLD_FILE} sha256", digest, files[HOLD_FILE])
    body = sealed.body
    maps = {view: part.get("arms", {arm: part})[arm][study.transform]
            for view, part in body["transforms"].items()}
    expected = {view: part["transform_sha256"] for view, part in locked.body["transforms"].items()}
    l12._match(f"{study.name} transforms", maps, expected)
    for name in ("lineage", "norm"):
        l12._match(f"{study.name} {name}", body[name], locked.body[name])
    cuts = {view: check_cut(f"{study.name} {view} {arm}", sealed.cuts[view, arm, ALPHA])
            for view in VIEWS}
    table = read_table(data[HOLD_FILE])
    own = (table["record"] == r0.ARM) & (table[study.column] == arm) & (table["alpha"] == ALPHA)
    rows = table[own].to_dict("records")
    places = [(row["view"], row["condition"]) for row in rows]
    l12._match(f"{study.name} HOLD places", places, list(PLACES))
    hold = {view: {} for view in VIEWS}
    for (view, stratum), row in zip(PLACES, rows):
        label = f"{study.name} HOLD {view} {stratum}"
        expected = old_identity(study, body, maps[view], cuts[view], stratum)
        l12._match(f"{label} identity", {name: row[name] for name in expected}, expected)
        link = link_of(row, row["n_base"])
        l12._match(f"{label} risk link", link, recount(link, b01.KEYS[HOLD].n_base))
        hold[view][stratum] = {**{name: row[name] for name in IDENTITY}, "link": link}
    prefixes = {part["prefix_sha256"] for sides in hold.values() for part in sides.values()}
    l12._match(f"{study.name} HOLD number of shared prefixes", len(prefixes), 1)
    fields = b03._plain({
        "study": study.name, "matched_target": TYPE_OF[arm], "seal_sha256": sealed.sha256,
        "files": files, "cuts": {view: asdict(cut) for view, cut in cuts.items()},
        "cal": body["cal"], "hold": hold})
    return fields, sealed


def read_references(directory, files, locked):
    """({member: seal fields}, {member: b03.Sealed}) of both studies, on the same cohorts."""
    found, seals = {}, {}
    for arm in STUDIES:
        found[arm], seals[arm] = read_reference(arm, directory, files[arm], locked)
    first, second = found.values()
    l12._match("CAL identities of both studies", second["cal"], first["cal"])
    for view, stratum in PLACES:
        sides = [[part["hold"][view][stratum][name] for name in IDENTITY]
                 for part in (second, first)]
        l12._match(f"HOLD {view} {stratum} identity of both studies", *sides)
    return found, seals


def open_scales(root, path, published):
    """b11.Locked of the published artifact, replayed on NORM and DEV_NULL after its digest."""
    digest, _, _ = b11.read_artifact(path)
    l12._match("published scales sha256", digest, published)
    locked = b11.load_scales(root, path)
    l12._match("replayed scales sha256", locked.sha256, published)
    return locked


def scan(fit, codes, scales, arms, read):
    """{arm: (base, sign) values} that read(arm, path) keeps of the B11 scores, in chunks."""
    parts = {arm: [] for arm in arms}
    for start in range(0, len(codes), b03.CHUNK):
        scored = b11.score(fit, codes[start:start + b03.CHUNK], scales)
        for arm, kept in parts.items():
            kept.append(read(arm, scored[arm].path))
    return {arm: np.concatenate(kept) for arm, kept in parts.items()}


def path_maxima(_, path):
    """(base, sign) largest score over the ticks, NaN if the path failed."""
    return path.max(axis=-1)


def first_hits(cuts, view, arm, path):
    """(base, sign) first strict crossings of the one cutoff of a view and arm."""
    hits = monitor.first_alarms(path.reshape(-1, path.shape[-1]), cuts[view, arm])
    return hits.reshape(path.shape[:2])


def calibrate(maxima, bases):
    """Threshold of one view from its {condition: (base, sign) joint maxima} alone."""
    reduced = {stratum: values.max(axis=1) for stratum, values in maxima.items()}
    return check_cut("joint", monitor.calibrate(reduced, bases, role=CAL, alpha=ALPHA))


def read_pair(root, role, lineage):
    """{condition: manifest} of one B03 role; no array is opened."""
    return {stratum: b03.read_cohort(root, name, lineage)
            for stratum, name in zip(STRATA, b03.PAIRS[role])}


def same_manifests(name, pair, manifests):
    """The opened {condition: Cache}, if its manifests are the ones checked before."""
    found = {stratum: cache.manifest for stratum, cache in pair.items()}
    l12._match(f"{name} opened manifests agreement", found == manifests, True)
    return pair


def make_seal(root, scales, scales_sha256, results, files):
    """Content and digest of the seal; CAL is read after the scales and both studies pass."""
    locked = open_scales(root, scales, scales_sha256)
    references, _ = read_references(results, files, locked)
    manifests = read_pair(root, CAL, locked.body["lineage"])
    cal = b03._plain({stratum: b03.cohort_identity(part) for stratum, part in manifests.items()})
    for arm, reference in references.items():
        l12._match(f"{arm} CAL identities", reference["cal"], cal)
    pair = same_manifests(CAL, b03.load_pair(root, CAL, locked.body["lineage"]), manifests)
    bases, cuts = np.arange(*manifests[CLEAN]["base_range"]), []
    for view in VIEWS:
        fit, scales_of = locked.fits[view], locked.scales[view]
        maxima = {stratum: scan(fit, cache.arrays[view], scales_of, (JOINT,), path_maxima)[JOINT]
                  for stratum, cache in pair.items()}
        cut = calibrate(maxima, bases)
        cuts.append({"view": view, "arm": JOINT, "rank": b05r.rank(cut), "cut": asdict(cut)})
    body = b03._plain({
        "design": design(), "scales_sha256": locked.sha256, "scales": locked.scales,
        **{name: locked.body[name] for name in CARRIED}, "references": references, "cal": cal,
        "cuts": cuts})
    return {**body, "seal_sha256": risk._json_sha256(body)}


def read_seal(path, published):
    """b03.Sealed of the published seal with {(view, arm): Threshold}, if this code repeats it."""
    body = json.loads(Path(path).read_text())
    if not isinstance(body, dict):
        raise ValueError("seal must be a JSON object")
    digest = body.pop("seal_sha256", None)
    l12._match("published seal sha256", digest, published)
    l12._match("seal sha256", risk._json_sha256(body), digest)
    l12._match("seal fields", sorted(body), sorted(BODY))
    expected, found = design(), body["design"]
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"seal {name}", found.get(name), expected.get(name))
    places = [(row["view"], row["arm"], row["rank"]) for row in body["cuts"]]
    l12._match("seal joint cutoffs", places, [(view, JOINT, RANK) for view in VIEWS])
    l12._match("seal reference arms", list(body["references"]), list(STUDIES))
    rows = {(row["view"], JOINT): row["cut"] for row in body["cuts"]}
    for arm, reference in body["references"].items():
        l12._match(f"seal {arm} CAL identities", reference["cal"], body["cal"])
        rows.update({(view, arm): reference["cuts"][view] for view in VIEWS})
    cuts = {(view, arm): check_cut(f"seal {view} {arm}", threshold(row))
            for (view, arm), row in rows.items()}
    return b03.Sealed(digest, body, cuts)


def reopen(root, scales, results, seal, seal_sha256):
    """(b03.Sealed, b11.Locked, {member: b03.Sealed}) once all that the seal names is repeated."""
    sealed = read_seal(seal, seal_sha256)
    body, locked = sealed.body, open_scales(root, scales, sealed.body["scales_sha256"])
    files = {arm: reference["files"] for arm, reference in body["references"].items()}
    references, seals = read_references(results, files, locked)
    repeated = {**{name: locked.body[name] for name in CARRIED}, "scales": locked.scales,
                "references": references}
    for name, value in repeated.items():
        l12._match(f"sealed {name} agreement", body[name] == value, True)
    return sealed, locked, seals


def hold_manifests(root, sealed):
    """{condition: HOLD manifest}, if both old studies read exactly these cohorts."""
    manifests = read_pair(root, HOLD, sealed.body["lineage"])
    for (arm, reference), (view, stratum) in product(
            sealed.body["references"].items(), PLACES):
        part = manifests[stratum]
        found = {**{name: part[name] for name in IDENTITY[:3]},
                 "codes_sha256": part["views"][view]["codes_sha256"]}
        expected = {name: reference["hold"][view][stratum][name] for name in IDENTITY}
        l12._match(f"{arm} HOLD {view} {stratum} identity", found, expected)
    return manifests


def load_alt(root, sealed, covariance):
    """{target: {condition: Cache}} of both ALT pairs, from the loaders of B03 and B05.

    All four manifests must share bases, signs and the exact prefix before an array is opened.
    """
    lineage, targets = sealed.body["lineage"], sealed.body["design"]["target_sha256"]
    norm = b03.read_cohort(root, "norm", lineage)
    manifests = {MEAN: read_pair(root, ALT, lineage), COVARIANCE: {
        stratum: b05r.read_changed(root, name, norm, targets[COVARIANCE])
        for stratum, name in zip(STRATA, b05r.CHANGED)}}

    def shared(manifest):
        """Bases, signs and prefix digests of one cohort."""
        codes = {view: manifest["views"][view]["prefix_codes_sha256"] for view in VIEWS}
        return [manifest[name] for name in ("base_range", "signs", "prefix_sha256")], codes

    for target, stratum in product(manifests, STRATA):
        part, label = manifests[target][stratum], f"ALT {target} {stratum}"
        l12._match(f"{label} target_sha256", part["target_sha256"], targets[target])
        l12._match(f"{label} common prefix", shared(part), shared(manifests[MEAN][CLEAN]))
    return {MEAN: same_manifests(MEAN, b03.load_pair(root, ALT, lineage), manifests[MEAN]),
            COVARIANCE: same_manifests(
                COVARIANCE, b05r.load_changed(root, covariance), manifests[COVARIANCE])}


def audit(role, sealed, locked, pairs):
    """{cell of CELLS: (base, sign) first hits}, from one scoring of every path."""
    hits = {}
    for target, view, stratum in product(TARGETS[role], VIEWS, STRATA):
        found = scan(locked.fits[view], pairs[target][stratum].arrays[view], locked.scales[view],
                     ARMS_OF[target], partial(first_hits, sealed.cuts, view))
        hits.update({(target, view, stratum, arm): part for arm, part in found.items()})
    return hits


def outline(role, sealed, manifests, hold_sha256=None):
    """FIXED fields of every ARM row in the order of CELLS, then of every CONTRAST row."""
    body = sealed.body
    shared = {
        "schema": SCHEMA, "scope": l24.INTERFACE["scope"], "design": DESIGN, "claim": CLAIM,
        "stage": role, "seal_sha256": sealed.sha256, "scales_sha256": body["scales_sha256"],
        "hold_csv_sha256": hold_sha256, "ia_commit": body["design"]["ia_commit"],
        "source_files_sha256": risk._json_sha256(body["design"]["sources"]),
        **{name: body["lineage"]["source"][name] for name in b02.SOURCE}, **CLOCK,
        "sign_axis": b03.SIGN_AXIS, "uncertainty_unit": UNIT, "crossing": CROSSING,
        "probability_reading": b05r.READINGS[role], "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}

    def where(target, view, stratum):
        """View, cohort and cutoff level of one row."""
        manifest, transform = manifests[target][stratum], body["transforms"][view]
        frozen, scales = manifest["views"][view], body["scales"][view]
        cut, (first, stop) = sealed.cuts[view, JOINT], manifest["base_range"]
        return {
            **shared, "view": view, "readout": frozen["readout"], "width": frozen["width"],
            "state_sha256": frozen["state_sha256"], "codes_sha256": frozen["codes_sha256"],
            "transform_sha256": transform["transform_sha256"],
            "n_active": transform["n_active"], "location_scale": scales[LOCATION],
            "spread_scale": scales[SPREAD], "condition": stratum, "alpha": cut.alpha,
            "rank": b05r.rank(cut), "rank_level": cut.rank_level, "n_cal": cut.n_base,
            "first_replicate": first, "n_base": stop - first,
            **{name: manifest[name] for name in INPUTS}}

    def side(view, stratum, arm):
        """SIDE fields of one arm; only a reference has an old HOLD risk link."""
        cut, reference = sealed.cuts[view, arm], body["references"].get(arm)
        widths = [b11.MEMBERS[name] for name in ((arm,) if reference else b11.MEMBERS)]
        fields = {
            "arm": arm, "access": "TYPE_BLIND", "boundary": cut.boundary,
            "windows": " / ".join(" ".join(map(str, part)) for part in widths),
            "stratum_boundary": cut.stratum_boundaries[stratum],
            "binding_strata": " ".join(cut.binding), "cut_seal_sha256": sealed.sha256}
        if reference:
            old = reference["hold"][view][stratum]["link"]
            fields.update({
                "access": body["design"]["matched_type_reading"],
                "matched_target": reference["matched_target"],
                "cut_seal_sha256": reference["seal_sha256"],
                "old_hold_csv_sha256": reference["files"][HOLD_FILE],
                **{f"old_{name}": old[name] for name in b03.RISK}})
        return fields

    rows = [{"record": r0.ARM, **where(*cell[:3]), **side(*cell[1:])} for cell in CELLS[role]]
    for cell, metric in product(PAIRS[role], METRICS[role]):
        rows.append({"record": r0.CONTRAST, "metric": metric, **where(*cell[:3]),
                     **side(*cell[1:3], JOINT), **_reference(side(*cell[1:]))})
    return rows


def check_old_link(sealed, place, link):
    """Raise unless a reference repeats the counts and risks of its old HOLD table exactly."""
    view, stratum, arm = place
    if arm in sealed.body["references"]:
        old = sealed.body["references"][arm]["hold"][view][stratum]["link"]
        l12._match(f"{view} {stratum} {arm} old risk link", link, old)


def build_table(role, sealed, manifests, hits, *, links=None, hold_sha256=None):
    """Table of one role; links is {(view, condition, arm): LINK fields} of HOLD, for ALT."""
    sides, status, values = {}, {}, {}
    for cell in CELLS[role]:
        found, values[cell] = b03.arm_fields(role, hits[cell]), b03.base_values(role, hits[cell])
        status[cell] = found["status"]
        if role == HOLD:
            sides[cell] = link_of(found, len(hits[cell]))
            check_old_link(sealed, cell[1:], sides[cell])
        else:
            sides[cell] = {**links[cell[1:]], **{name: found.get(name) for name in OUTCOMES}}
    measured = [{"status": status[cell], **sides[cell]} for cell in CELLS[role]]
    for cell, metric in product(PAIRS[role], METRICS[role]):
        joint = (*cell[:3], JOINT)
        measured.append({**sides[joint], **_reference(sides[cell]), **b03.contrast(
            metric, values[joint][metric], values[cell][metric])})
    rows = zip(outline(role, sealed, manifests, hold_sha256), measured)
    return pd.DataFrame([{**fixed, **found} for fixed, found in rows], columns=list(COLUMNS))


def first_hit_table(role, sealed, manifests, hits):
    """Private first hit and status of every signed path in every cell, with its ALT loss."""
    parts = []
    for cell in CELLS[role]:
        found = hits[cell].reshape(-1)
        bases = np.arange(*manifests[cell[0]][cell[2]]["base_range"])
        status = np.where(found > 0, risk.ALARM, np.where(
            found == monitor.INVALID, risk.PATH_INVALID, risk.NO_ALARM))
        part = pd.DataFrame({
            "seal_sha256": sealed.sha256, "role": role,
            **dict(zip(("target", "view", "condition", "arm"), cell)),
            "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": np.tile(b01.SIGNS, len(bases)),
            "first_hit": pd.Series(found, dtype="Int64").where(found > 0), "status": status})
        if role == ALT:
            part["loss"] = monitor.alarm_outcomes(found)["loss"]
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def read_hold(path, digest, sealed, manifests):
    """{(view, condition, arm): LINK fields} of the exact, complete HOLD table of this seal.

    The seal and the HOLD manifests give every FIXED column. The counts give the risks and the
    deltas, and a reference must still repeat its old table.
    """
    data = Path(path).read_bytes()
    l12._match("HOLD file sha256", e0._sha256(data), digest)
    table = read_table(data)
    fixed = pd.DataFrame(outline(HOLD, sealed, {NO_TARGET: manifests}), columns=list(FIXED))
    expected = read_table(fixed.to_csv(index=False).encode())
    l12._match("HOLD columns", list(table), list(COLUMNS))
    l12._match("HOLD rows", len(table), len(expected))
    l12._match("HOLD number of first-hit digests", table["base_csv_sha256"].nunique(), 1)
    for name in FIXED:
        l12._match(f"HOLD {name} agreement", table[name].equals(expected[name]), True)

    def carried(row, prefix=""):
        """LINK fields of one row, with every empty value as None."""
        values = {name: row[f"{prefix}{name}"] for name in LINK}
        return {name: None if pd.isna(value) else value for name, value in values.items()}

    rows, links = table.to_dict("records"), {}
    for cell, row in zip(CELLS[HOLD], rows):
        place, label = cell[1:], " ".join(cell[1:])
        links[place] = carried(row)
        l12._match(f"HOLD {label} risk link", links[place], recount(links[place], row["n_base"]))
        l12._match(f"HOLD {label} status", row["status"], links[place]["hold_status"])
        check_old_link(sealed, place, links[place])
    for (cell, metric), row in zip(product(PAIRS[HOLD], METRICS[HOLD]), rows[len(CELLS[HOLD]):]):
        sides, label = [links[(*cell[1:3], JOINT)], links[cell[1:]]], " ".join((*cell[1:], metric))
        found = [carried(row), carried(row, "reference_")]
        l12._match(f"HOLD {label} risk links", found, sides)
        left, right = (side[RISK_OF[metric]] for side in sides)
        if left is None or right is None:
            agrees, state = pd.isna(row["delta"]), r0.PAIR_INVALID
        else:
            agrees, state = math.isclose(row["delta"], left - right, abs_tol=1e-12), COMPLETE
        paired = row["n_pairs"] == row["n_base"]
        l12._match(f"HOLD {label} contrast", (row["status"], agrees, paired),
                   (state, True, state == COMPLETE))
    return links


def tables(role, sealed, locked, pairs, **published):
    """(aggregate table, private first hits) of one role."""
    manifests = {target: {stratum: cache.manifest for stratum, cache in pair.items()}
                 for target, pair in pairs.items()}
    hits = audit(role, sealed, locked, pairs)
    return (build_table(role, sealed, manifests, hits, **published),
            first_hit_table(role, sealed, manifests, hits))


def hold(root, scales, results, seal, seal_sha256):
    """Both HOLD tables; no HOLD file is read before the published seal is repeated."""
    sealed, locked, _ = reopen(root, scales, results, seal, seal_sha256)
    manifests = hold_manifests(root, sealed)
    pair = b03.load_pair(root, HOLD, sealed.body["lineage"])
    return tables(HOLD, sealed, locked, {NO_TARGET: same_manifests(HOLD, pair, manifests)})


def alt(root, scales, results, seal, seal_sha256, hold_table, hold_sha256):
    """Both ALT tables; the published HOLD table passes before any ALT manifest is read."""
    sealed, locked, seals = reopen(root, scales, results, seal, seal_sha256)
    links = read_hold(hold_table, hold_sha256, sealed, hold_manifests(root, sealed))
    pairs = load_alt(root, sealed, seals[SPREAD])
    return tables(ALT, sealed, locked, pairs, links=links, hold_sha256=hold_sha256)


def _digest(value):
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError(f"expected 64 lowercase hex digits, got {value!r}")
    return value


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B11 joint bank calibration and first hits")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("seal", "hold", "alt"):
        options = stages.add_parser(stage)
        options.add_argument("--cache-root", type=Path, required=True,
                             help="local directory of the B01 cohort directories, read only")
        options.add_argument("--scales", type=Path, required=True, help="published B11 scales")
        options.add_argument("--results-root", type=Path, required=True,
                             help="directory with dec27_l4_b03 and dec27_l4_b05")
        options.add_argument("--output", type=Path, required=True, help="new file to publish")
        if stage == "seal":
            options.add_argument("--scales-sha256", type=_digest, required=True,
                                 help="published scales_sha256 of the artifact")
            for (arm, study), name in product(STUDIES.items(), (SEAL_FILE, HOLD_FILE)):
                option = f"--{study.name[-3:]}-{name.split('.')[0].lower()}-file-sha256"
                options.add_argument(option, dest=f"{arm}/{name}", type=_digest, required=True,
                                     help=f"published SHA-256 of the file {study.name}/{name}")
            continue
        options.add_argument("--seal", type=Path, required=True, help="file of stage seal")
        options.add_argument("--seal-sha256", type=_digest, required=True,
                             help="published seal_sha256 of that file")
        options.add_argument("--private-output", type=Path, required=True,
                             help="new local first-hit CSV, in another directory")
        if stage == "alt":
            options.add_argument("--hold-table", type=Path, required=True,
                                 help="published HOLD table of the seal")
            options.add_argument("--hold-sha256", type=_digest, required=True,
                                 help="published SHA-256 of that file")
    args, started = parser.parse_args(argv), time.perf_counter()
    common = args.cache_root, args.scales
    e0._check_new(args.output)
    if args.stage == "seal":
        files = {arm: {name: vars(args)[f"{arm}/{name}"] for name in (SEAL_FILE, HOLD_FILE)}
                 for arm in STUDIES}
        seal = make_seal(*common, args.scales_sha256, args.results_root, files)
        b03.write_seal(seal, args.output)
        sealed = read_seal(args.output, seal["seal_sha256"])
        for view in VIEWS:
            cut = sealed.cuts[view, JOINT]
            print(f"{view} {JOINT} rank={b05r.rank(cut)} rank_level={cut.rank_level:.5f} "
                  f"boundary={cut.boundary:.6g} binding={'+'.join(cut.binding)}")
        print(f"{args.output.name} seal_sha256={sealed.sha256}")
    else:
        if args.output.resolve().parent == args.private_output.resolve().parent:
            parser.error("--private-output must be outside the directory of --output")
        e0._check_new(args.private_output)
        common = *common, args.results_root, args.seal, args.seal_sha256
        if args.stage == "hold":
            table, private = hold(*common)
        else:
            table, private = alt(*common, args.hold_table, args.hold_sha256)
        table["base_csv_sha256"] = e0.publish(private, args.private_output)
        args.private_output.chmod(0o400)
        digest = e0.publish(table, args.output)
        counts = table["record"].value_counts()
        print(f"{args.output.name} arms={counts[r0.ARM]} contrasts={counts[r0.CONTRAST]} "
              f"csv_sha256={digest}")
    print(f"numpy={np.__version__} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

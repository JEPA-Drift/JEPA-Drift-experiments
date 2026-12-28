"""F28-L14-K: two new CAL panels for two frozen W121 arms, read on one HOLD and one ALT cohort.

CLI: python -m experiments.dec28_l4_f28_l14 STAGE --l04-published DIR --results DIR [...]
    design  DESIGN.json: every choice below, on the CPU; no new row is drawn
    smoke   RUN: all later stages and the replay at the smoke keys, then SMOKE.json
    cal     RUN --panel {A,B}: CAL_A.json or CAL_B.json, the composite cutoffs of one panel
    hold    RUN SEALS: HOLD.csv and HOLD.json
    alt     RUN SEALS --hold-sha256 HEX: ALT.csv, ALT_RANKING.csv and ALT.json
    replay  LOCAL SEALS [--hold-sha256 HEX [--alt-sha256 HEX]]: scores the private codes again
            on the CPU, writes nothing and raises on any difference
LOCAL is --design-sha256 HEX --l04-private-root DIR --private-root DIR. RUN is LOCAL with
--checkpoint-dir DIR --device cuda:0 --code-commit SHA. SEALS is --cal-a-sha256 HEX
--cal-b-sha256 HEX. A digest is the approved file SHA-256 of a published JSON record. Exit status
is 0 for a complete stage. Nothing is trained, selected or overwritten. A JSON record is written
last, so a stage without it is incomplete and must be cleared by hand.

Arms: JEPA and RECONSTRUCTION at width 8 with ODD_KNOWN, the odd code (g(x) - g(-x)) / 2 about the
true center, which is zero and privileged for both. States, NORM transforms and diagonal Page are
those of F28-L04, checked at fixed digests and fitted again from the private NORM codes. The
F28-L02 decision on estimated centers stands, and no such arm is read here.

Clock: ORIENTATION_PLUS alone. Sign -1 is not drawn, as it only negates an odd code about zero.

Panels: A and B hold 512 bases each at replicates of their own, every base in CLEAN and in
PRIVATE_SCALE_X2. Each gives every arm its own strict composite cutoff, the larger of both rank
cutoffs. hold needs both approved seals, and alt also HOLD.json, before a view is loaded or a row
of the new role is drawn.

Reading: each HOLD and ALT base is encoded and scored once per arm, and both cutoffs read those
scores. The panels so share all their paths and are no two replications. Every row belongs to one
panel, with its attained HOLD risk and its own paired interval, and nothing is pooled. The primary
reading is USEFUL_LOSS in ALT under PRIVATE_SCALE_X2: the delay of a hit in ticks 126 to 189, and
125 for every other path. ALT_RANKING.csv sets the directions of both panels and of the published
W121 contrast side by side, and a REVERSED ranking is a result like any other.

Scope: one world, one fit and one NORM. The spread between the panels shows the dependence on the
CAL draw at this fit. It says nothing about another fit.
"""
import argparse
import json
import math
import resource
import tempfile
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as l03r
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_f28_l04_outcomes as out
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, DIAG, HOLD, LINEAR_SHARED, MEAN, NORM, ONSET, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256

SCHEMA, DESIGN = "F28_L14_V1", "TWO_CAL_PANELS_AT_ONE_FROZEN_FIT"
# Snapshot and final comparison of F28-L04, and the file digests of its W121 records.
SNAPSHOT = "c1b61ae95d6e98fe6f4124d020e4f93ae5986297"
COMPARISON = "25dce6e1c70accf9a9426841b783beef682e15bc"
PINNED = {
    NORM: "1d237bf6bfd03532ebece6064281025678aa92c0e7fc6410b3f06de1adaadf98",
    CAL: "fe1f042e6726e1ad732449ccc5f333e27e71c878d99beba904df8001071c86e2",
    HOLD: "f4db861d2063301932d0f744f8b9e435fdde71191175948ef8fb8756f0f0dbc4",
    ALT: "e7d10e5f789a9f10086a54727074b26ed4bcc2f98dda0ab42c53f99bc43ac8a8"}
WORLD_ID, VIEWS, ARM = 121, (JEPA, RECONSTRUCTION), l04.KNOWN
CONDITIONS, CENTERS = l04.CALIBRATED, (ic.TRUE,)
SEALS = {"A": "CAL_A", "B": "CAL_B"}
STAGES = (*SEALS.values(), HOLD, ALT)
# Records that must be approved before a stage, and the stages whose files it must not find.
NEEDS = {**dict.fromkeys(SEALS.values(), ()), HOLD: tuple(SEALS.values()), ALT: STAGES[:3]}
CLOSED = {stage: (stage, *(late for late in (HOLD, ALT) if late not in (stage, *NEEDS[stage])))
          for stage in STAGES}
PRODUCTION, SMOKE = "PRODUCTION", "SMOKE_ONLY"
REGION = range(8400000, 8500000)
KEYS = {
    PRODUCTION: {
        "CAL_A": b01.Key(CAL, 8400000, 512), "CAL_B": b01.Key(CAL, 8410000, 512),
        HOLD: b01.Key(HOLD, 8420000, 1024), ALT: b01.Key(ALT, 8430000, 128)},
    SMOKE: {
        "CAL_A": b01.Key(DIAG, 8490000, 40), "CAL_B": b01.Key(DIAG, 8491000, 40),
        HOLD: b01.Key(DIAG, 8492000, 8), ALT: b01.Key(ALT, 8493000, 4)}}
METRICS, PRIMARY = out.METRICS, (ALT, PRIVATE_SCALE_X2, f28.USEFUL_LOSS)
SHARING = "SAME_HOLD_AND_ALT_PATHS_AND_SCORES_FOR_BOTH_PANELS_NOT_TWO_REPLICATIONS"
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_FIT_NORM_AND_ONE_CAL_PANEL"
PRIOR = ("role", "condition", "metric", "delta", "lo95", "hi95", "attained_risk",
         "reference_attained_risk")
# Columns that a cohort record decides.
COHORT = ("cohort", "path_role", "condition", "private_scale", "target", "kl_alt_null",
          "target_first_tick", "target_last_tick", "input_sha256", "prefix_sha256")
SIDE = ("input", "width", "control", "arm", "arm_role", "access", "input_center",
        "latent_center", "encoder_passes", "state_sha256", "transform_sha256", "codes_sha256",
        "boundary", "clean_boundary", "x2_boundary", "binding_strata", "rank_level", "n_cal",
        *l03r.COUNTS, "risk_role", "risk_status", "attained_risk")
ENDS = ("", "_se", "_lo95", "_hi95")
MEASURED = {
    HOLD: ("n_alarm_pos", "n_no_alarm_pos", "n_invalid_pos", "n_alarm_base", "n_invalid_base"),
    ALT: (*(f"n_{part}_pos" for part in b15.PARTS), "n_full_horizon_pos", *(
        f"{name}{end}" for name, end in product(
            ("useful_loss", "before_offset_recall", "prealarm_rate", "mean_loss"), ENDS)),
        "n_delay_base", "mean_delay")}
PAIRED = ("metric", "family", "delta_favoring_arm", "n_pairs", *co.INTERVAL, "discordant_up",
          "discordant_down", "interval", "direction")
LINKS = ("design_sha256", "cal_a_sha256", "cal_b_sha256", "hold_sha256")
COLUMNS = {role: (
    "schema", "scope", *LINKS, "norm_sha256", "code_commit", "cell", "seed", "world_id", "init_id",
    *l12.HORIZON, "detector", "windows", *(f"memory_{name}" for name in f28.MEMORY[f28.PAGE]),
    "alpha", "crossing", "clock_restart", "event_times_used_by", "endpoint", "reading",
    "independent_unit", "interval_scope", "path_sharing", "risk_equivalence", "anytime_validity",
    "panel", "role", "generator_role", "first_replicate", "n_base", "nuisance_first_tick", *COHORT,
    "record", "status", *SIDE, *found, *PAIRED, *(f"reference_{name}" for name in SIDE))
    for role, found in MEASURED.items()}
RANKED = ("status", "delta", "lo95", "hi95", "attained_risk", "reference_attained_risk",
          "direction")
RANKING = (
    "schema", "scope", *LINKS, "code_commit", "role", "condition", "metric", "family",
    "delta_favoring_arm", "input", "reference_input", "arm", "path_sharing",
    *(f"{name}_{panel.lower()}" for panel, name in product(SEALS, RANKED)), "panel_ranking",
    "published_w121_delta", "published_w121_direction", "published_against_a",
    "published_against_b")


class Cohort(NamedTuple):
    """One condition of one role: sign +1 of every base, encoded at x and at its reflection."""
    scope: str
    name: str
    condition: str

    @property
    def world_id(self):
        """The one frozen world."""
        return WORLD_ID

    @property
    def key(self):
        """Reserved generator role, first replicate and number of bases."""
        return KEYS[self.scope][self.name]

    @property
    def signs(self):
        """Observed sign of the primary orientation."""
        return b01.SIGNS[:1]

    @property
    def centers(self):
        """Center whose reflection follows x in the codes."""
        return CENTERS

    @property
    def folder(self):
        """Private directory of the codes."""
        return f"{self.name}-{self.condition}".lower()


def check_keys():
    """Raise unless both scopes lie in the region and no two roles share a replicate."""
    used = [base for keys in KEYS.values() for key in keys.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the region", [base for base in used if base not in REGION], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def l04_args(args):
    """Options of the accepted L04 runner for W121, on its published and private files."""
    return argparse.Namespace(
        world_id=WORLD_ID, published=args.l04_published, results=args.l04_published,
        private_root=args.l04_private_root, checkpoint_dir=args.checkpoint_dir, device=args.device)


def prior(args):
    """Published W121 contrasts of the two locked arms, from the pinned L04 tables."""
    own, found = l04_args(args), []
    place = {"record": r0.CONTRAST, "endpoint": pc.PLUS, "input": JEPA, "arm": ARM,
             "reference_input": RECONSTRUCTION, "reference_arm": ARM}
    for role in (HOLD, ALT):
        record = out.read_record(own, role, PINNED[role])
        path = out.home(own.results, WORLD_ID) / f"{role}.csv"
        table = co.read_table(co.read_exact(f"W121 {role}.csv", path, record["csv_sha256"]))
        for name, value in place.items():
            table = table[table[name] == value]
        rows = table.loc[table["condition"].isin(CONDITIONS), list(PRIOR)].astype(object)
        found += rows.where(rows.notna(), None).to_dict("records")
    places = [(row["role"], row["condition"], row["metric"]) for row in found]
    expected = [(role, *cell) for role in (HOLD, ALT)
                for cell in product(CONDITIONS, METRICS[role])]
    l12._match("published W121 contrasts", places, expected)
    return found


def resources(scope):
    """Counts of one scope: every path is encoded at x and at its reflection."""
    paths = sum(key.n_base for key in KEYS[scope].values()) * len(CONDITIONS)
    rows = paths * (1 + len(CENTERS)) * TICKS
    return {"paths": paths, "encoder_rows_per_view": rows, "views": len(VIEWS),
            "scoring_passes_per_path_and_view": 1,
            "private_code_bytes": rows * b01.WIDTH * np.dtype(np.float64).itemsize * len(VIEWS)}


def design(args):
    """Every choice fixed before a new row is drawn, as strict JSON."""
    check_keys()
    role, access = l04.ARMS[ARM]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_ANY_NEW_DRAW",
        "contracts": ["F28-L14", "B16"], "snapshot": SNAPSHOT,
        "parent": {"comparison_commit": COMPARISON, "design_sha256": out.DESIGN_SHA256,
                   "stage_sha256": out.STAGE_SHA256[WORLD_ID], "records_sha256": PINNED},
        "world": {"seed": e0.SEED, "world_id": WORLD_ID, "init_id": l04.INIT_ID,
                  "cell": LINEAR_SHARED},
        "comparators": [{"input": view, "width": b01.WIDTH, "arm": ARM, "arm_role": role,
                         "access": access, **ic.ARMS[ARM]._asdict()} for view in VIEWS],
        "selection": "LOCKED_BY_THE_REQUEST_FROM_PUBLISHED_W121_BEFORE_ANY_NEW_DRAW",
        "estimated_centers": "F28_L02_ZERO_VARIANTS_ADVANCE_STANDS_NOT_EVALUATED_HERE",
        "published_w121": prior(args),
        "detector": f28.PAGE, "windows": b03.WINDOWS[f28.PAGE], "memory": f28.MEMORY[f28.PAGE],
        "clock": l12.HORIZON, "alpha": pc.ALPHA, "crossing": out.COMPARISON["crossing"],
        "endpoint": pc.PLUS, "signs": b01.SIGNS[:1], "conditions": CONDITIONS,
        "cutoff": "LARGER_OF_THE_CLEAN_AND_X2_RANK_CUTOFFS_PER_PANEL_AND_ARM",
        "scales": {condition: l04.SCALES[condition] for condition in CONDITIONS},
        "alternative": {"target": MEAN, "kl_alt_null": b01.KL, "first_tick": l04.EPISODE.first,
                        "last_tick": l04.EPISODE.last},
        "roles": {scope: {name: key._asdict() for name, key in keys.items()}
                  for scope, keys in KEYS.items()},
        "metrics": METRICS, "primary": PRIMARY, "contrast": "JEPA_MINUS_RECONSTRUCTION",
        "interval_scope": INTERVALS, "path_sharing": SHARING,
        "invalid_paths": "WITHHELD_NEVER_CAPPED", "approved_before": NEEDS,
        "stop": "TWO_PANELS_NO_NEW_TARGET_NO_ARM_SELECTION_NO_THIRD_PANEL",
        "columns": {**COLUMNS, "ALT_RANKING": RANKING}, "resources": resources(PRODUCTION),
        "sources": {**out.plan(WORLD_ID)["sources"],
                    Path(__file__).name: e0._sha256(Path(__file__).read_bytes())}})


def read_design(args):
    """The approved design, if this code and the pinned L04 files give every choice again."""
    path, expected = args.results / "DESIGN.json", design(args)
    found = json.loads(co.read_exact("approved DESIGN.json", path, args.design_sha256))
    for name in dict.fromkeys((*expected, *found)):
        l03r._agree(f"design {name}", found.get(name), expected.get(name))
    return found


def open_l04(args):
    """(stage receipts, World) of W121, with its NORM transforms fitted again as recorded."""
    own = l04_args(args)
    return out.approve(own.published), out.open_world(own, PINNED[NORM])


def load_views(args, stages, opened):
    """The two locked views in their recorded states."""
    views = out.load_views(l04_args(args), stages, opened.norm["states"])
    return {view: views[view] for view in VIEWS}


def links(args, stage):
    """Approved file digests that a stage depends on, by option name."""
    names = ("DESIGN", *NEEDS[stage])
    return {name: getattr(args, name) for name in (f"{part.lower()}_sha256" for part in names)}


def check_closed(args, stage):
    """Raise if any file of this stage or of a later one exists, private or published."""
    found = [path.name for name in CLOSED[stage] for path in (
        *args.private_root.glob(f"{name.lower()}*"), *args.results.glob(f"{name}*"))]
    l12._match("files of a stage that must still be closed", found, [])


def check_cohorts(args, stage, opened, cohorts):
    """Raise unless a record holds both conditions of one role on the same rows before tick 126."""
    l12._match(f"{stage} conditions", list(cohorts), list(CONDITIONS))
    for condition, record in cohorts.items():
        fixed = out.identity(Cohort(args.scope, stage, condition), opened.source)
        for name, value in fixed.items():
            l12._match(f"{stage} {condition} {name}", record.get(name), value)
        l12._match(f"{stage} {condition} views", list(record["codes_sha256"]), list(VIEWS))
    prefixes = {record["prefix_sha256"] for record in cohorts.values()}
    l12._match(f"number of distinct {stage} prefixes", len(prefixes), 1)


def open_codes(args, stage, opened, cohorts):
    """{condition: {view: read-only codes}} of one recorded role, with equal digests and prefix."""
    check_cohorts(args, stage, opened, cohorts)
    codes = {condition: {} for condition in CONDITIONS}
    for condition, view in product(CONDITIONS, VIEWS):
        path = args.private_root / Cohort(args.scope, stage, condition).folder / f"{view}.npy"
        found = np.load(path, mmap_mode="r", allow_pickle=False)
        l12._match(f"{stage} {condition} {view} codes_sha256", array_sha256(found),
                   cohorts[condition]["codes_sha256"][view])
        codes[condition][view] = found
    for view in VIEWS:
        early = [codes[condition][view][..., :ONSET, :] for condition in CONDITIONS]
        l12._match(f"{stage} {view} equal codes before the onset", np.array_equal(*early), True)
    return codes


def encode_role(args, stage, opened, views):
    """(codes as open_codes gives them, {condition: record}) of one freshly drawn role."""
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    (args.private_root / ".gitignore").write_text("*\n")
    cohorts = {}
    for condition in CONDITIONS:
        cohort = Cohort(args.scope, stage, condition)
        cohorts[condition] = out.encode_cohort(
            views, cohort, opened.source, opened.centers, args.private_root / cohort.folder)
    return open_codes(args, stage, opened, cohorts), cohorts


def fit_of(opened, view):
    """Frozen NORM transform of one locked arm."""
    return out.track_fit(opened.fits, (view, ARM))[0]


def calibrate(args, stage, opened, codes):
    """{view: composite Threshold} of one panel, from one maximum per base and condition."""
    key, cuts = KEYS[args.scope][stage], {}
    for view in VIEWS:
        maxima = {condition: cr.maxima(ARM, fit_of(opened, view), part[view], CENTERS)
                  for condition, part in codes.items()}
        cuts[view] = pc.calibrate(maxima, np.arange(key.first, key.first + key.n_base))[pc.PLUS]
    return cuts


def cut_rows(cuts):
    """Seal rows of {view: Threshold}."""
    return b03._plain([{"input": view, "arm": ARM, "access": l04.ARMS[ARM][1],
                        "endpoint": pc.PLUS, "cut": asdict(cut)} for view, cut in cuts.items()])


def read_record(args, stage, opened):
    """Approved record of one stage, if it names this scope, its predecessors and its cohorts."""
    approved = getattr(args, f"{stage.lower()}_sha256")
    record = json.loads(co.read_exact(
        f"approved {stage}.json", args.results / f"{stage}.json", approved))
    expected = {"schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage)}
    for name, value in expected.items():
        l12._match(f"{stage}.json {name}", record.get(name), value)
    check_cohorts(args, stage, opened, record["cohorts"])
    return record


def read_seals(args, opened):
    """{(panel, view): Threshold} of both approved seals, if the panels hold different rows."""
    cuts, inputs = {}, {condition: set() for condition in CONDITIONS}
    for panel, stage in SEALS.items():
        record, n_base = read_record(args, stage, opened), KEYS[args.scope][stage].n_base
        own = {row["input"]: cr.threshold(row["cut"]["stratum_boundaries"], n_base)
               for row in record["cuts"]}
        places = [(view, list(cut.stratum_boundaries)) for view, cut in own.items()]
        l12._match(f"{stage} sealed arms", places, [(view, list(CONDITIONS)) for view in VIEWS])
        l03r._agree(f"{stage} sealed composite cutoffs", record["cuts"], cut_rows(own))
        cuts.update({(panel, view): cut for view, cut in own.items()})
        for condition, rows in inputs.items():
            rows.add(record["cohorts"][condition]["input_sha256"])
    l12._match("number of distinct CAL panels", [len(rows) for rows in inputs.values()],
               [len(SEALS)] * len(CONDITIONS))
    return cuts


def first_hits(codes, opened, cuts, read=monitor.first_alarms):
    """{(condition, view): (base, 1, panel) first strict crossings}, from one scoring pass each."""
    hits = {}
    for (condition, part), view in product(codes.items(), VIEWS):
        own = [cuts[panel, view] for panel in SEALS]
        hits[condition, view] = co.scan(
            ARM, fit_of(opened, view), part[view], CENTERS, own, read)
    return hits


def check_causal(stage, hits):
    """Raise if a path alarms before tick 65, or differs between the conditions before tick 126."""
    for view in VIEWS:
        early = [np.where((part > 0) & (part <= ONSET), part, monitor.NO_ALARM)
                 for part in (hits[condition, view] for condition in CONDITIONS)]
        silent = all(((part < 0) | (part >= monitor.FIRST_TICK)).all() for part in early)
        l12._match(f"{stage} {view} causal first hits", (np.array_equal(*early), silent),
                   (True, True))


def at(hits, panel, condition, view):
    """(base, 1) first hits of one arm at the cutoff of one panel."""
    return hits[condition, view][:, :, list(SEALS).index(panel)]


def attained(hits):
    """{(panel, condition, view): attained risk fields} of the HOLD first hits."""
    return {place: l03r.null_risk(pc.PLUS, at(hits, *place))
            for place in product(SEALS, CONDITIONS, VIEWS)}


def frame(rows, columns):
    """Table of these columns; a field that the design does not declare raises."""
    l12._match("undeclared columns", sorted(set().union(*rows) - set(columns)), [])
    return pd.DataFrame(rows, columns=list(columns))


def build_table(args, role, opened, cuts, cohorts, hits, risks, code_commit):
    """ARM rows of both arms, then their CONTRAST rows, for each panel and condition."""
    transforms = {(row["input"], row["arm"]): row["transform_sha256"]
                  for row in opened.norm["transforms"]}
    shared = {
        "schema": SCHEMA, "scope": args.scope, **links(args, role), "norm_sha256": PINNED[NORM],
        "code_commit": code_commit, "cell": LINEAR_SHARED, "seed": e0.SEED, "world_id": WORLD_ID,
        "init_id": l04.INIT_ID, **l12.HORIZON, "detector": f28.PAGE,
        "windows": " ".join(map(str, b03.WINDOWS[f28.PAGE])),
        **{f"memory_{name}": value for name, value in f28.MEMORY[f28.PAGE].items()},
        "alpha": pc.ALPHA, "crossing": out.COMPARISON["crossing"], "clock_restart": "NONE",
        "event_times_used_by": "OUTCOME_SCORING_ONLY", "endpoint": pc.PLUS,
        "reading": pr.READINGS[role, pc.PLUS], "independent_unit": risk.BASE,
        "interval_scope": INTERVALS, "path_sharing": SHARING,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "nuisance_first_tick": ONSET + 1, "role": role}

    def place(panel, condition):
        """Panel and cohort of one row."""
        found = cohorts[condition]
        key = found["generator"]
        return {**shared, "panel": panel, "generator_role": key["role"],
                "first_replicate": key["first"], "n_base": key["n_base"],
                **{name: found[name] for name in COHORT}}

    def side(panel, condition, view):
        """Access, lineage, sealed cutoffs and attained HOLD risk of one arm."""
        cut, (arm_role, access), center = cuts[panel, view], l04.ARMS[ARM], ic.ARMS[ARM]
        levels = [cut.stratum_boundaries[name] for name in CONDITIONS]
        return {
            "input": view, "width": b01.WIDTH, "control": e0.CONTROLS[view][0], "arm": ARM,
            "arm_role": arm_role, "access": access, "input_center": center.center,
            "latent_center": center.latent, "encoder_passes": 1 + len(CENTERS),
            "state_sha256": opened.norm["states"][view],
            "transform_sha256": transforms[view, ARM],
            "codes_sha256": cohorts[condition]["codes_sha256"][view], "boundary": cut.boundary,
            "clean_boundary": levels[0], "x2_boundary": levels[1],
            "binding_strata": " ".join(cut.binding), "rank_level": cut.rank_level,
            "n_cal": cut.n_base, **risks[panel, condition, view]}

    rows = [{**place(panel, condition), "record": r0.ARM, **side(panel, condition, view),
             **out.arm_reading(role, pc.PLUS, at(hits, panel, condition, view))}
            for panel, condition, view in product(SEALS, CONDITIONS, VIEWS)]
    for panel, condition in product(SEALS, CONDITIONS):
        left, right = (out.base_values(role, pc.PLUS, at(hits, panel, condition, view))
                       for view in VIEWS)
        reference = side(panel, condition, RECONSTRUCTION)
        row = {**place(panel, condition), "record": r0.CONTRAST, **side(panel, condition, JEPA),
               **{f"reference_{name}": value for name, value in reference.items()}}
        for metric in METRICS[role]:
            found = b03.contrast(b03.ALARM_ANY if metric == r0.ALARM else metric,
                                 left[metric], right[metric])
            favoring = out.FAVORING[metric]
            rows.append({
                **row, "metric": metric, "family": family(role, condition, metric),
                "delta_favoring_arm": favoring, **found,
                "direction": out.direction(favoring, found.get("delta"))})
    return frame(rows, COLUMNS[role])


def family(role, condition, metric):
    """PRIMARY for the one locked reading of each panel."""
    return "PRIMARY" if (role, condition, metric) == PRIMARY else "SECONDARY"


def compare(first, second):
    """Whether two point estimates rank the arms alike, whatever their intervals resolve."""
    if "NOT_AVAILABLE" in (first, second):
        return "NOT_AVAILABLE"
    if first == second:
        return "SAME"
    return "TIE_ON_ONE_SIDE" if "EQUAL" in (first, second) else "REVERSED"


def ranking_table(args, published, tables, code_commit):
    """One row per contrast, with both panels and the published W121 reading side by side."""
    old, rows = {(row["role"], row["condition"], row["metric"]): row for row in published}, []
    for role, table in tables.items():
        pairs = table[table["record"] == r0.CONTRAST].astype(object)
        pairs = pairs.where(pairs.notna(), None).to_dict("records")
        found = {(row["panel"], row["condition"], row["metric"]): row for row in pairs}
        for condition, metric in product(CONDITIONS, METRICS[role]):
            sides = {panel: found[panel, condition, metric] for panel in SEALS}
            ways = [side["direction"] for side in sides.values()]
            before = old[role, condition, metric]["delta"]
            then = out.direction(out.FAVORING[metric], before)
            rows.append({
                "schema": SCHEMA, "scope": args.scope, **links(args, ALT),
                "code_commit": code_commit, "role": role, "condition": condition, "metric": metric,
                "family": family(role, condition, metric),
                "delta_favoring_arm": out.FAVORING[metric], "input": JEPA,
                "reference_input": RECONSTRUCTION, "arm": ARM, "path_sharing": SHARING,
                **{f"{name}_{panel.lower()}": side[name]
                   for panel, side in sides.items() for name in RANKED},
                "panel_ranking": compare(*ways), "published_w121_delta": before,
                "published_w121_direction": then,
                **{f"published_against_{panel.lower()}": compare(then, way)
                   for panel, way in zip(SEALS, ways)}})
    return frame(rows, RANKING)


def check_direct(role, hits, table):
    """Raise unless every mean, delay and paired difference follows from a loop over the bases."""
    rows, means = iter(table.to_dict("records")), {}
    for place in product(SEALS, CONDITIONS, VIEWS):
        row, (values, delay) = next(rows), out.direct_values(role, pc.PLUS, at(hits, *place))
        means[place] = {name: math.fsum(part) / len(part) for name, part in values.items()}
        expected = {out.READ[name]: value for name, value in means[place].items()}
        expected.update({"mean_delay": delay} if role == ALT else {})
        for name, value in expected.items():
            l12._match(f"direct {role} {' '.join(place)} {name} agreement",
                       co.agree(row.get(name), value), True)
    for place in product(SEALS, CONDITIONS):
        left, right = (means[(*place, view)] for view in VIEWS)
        for metric in METRICS[role]:
            l12._match(f"direct {role} {' '.join(place)} {metric} delta agreement",
                       co.agree(next(rows)["delta"], left[metric] - right[metric]), True)
    l12._match("rows after the last contrast", next(rows, None), None)


def hits_file(args, stage):
    """Private first hits of one role."""
    return args.private_root / f"{stage.lower()}_hits.npz"


def table_sha256(table):
    """Digest of a table as the publisher writes it."""
    with tempfile.TemporaryDirectory() as folder:
        return e0.publish(table, Path(folder) / "table.csv")


def read_role(args, stage, opened, cuts, risks=None):
    """(record, hits, risks, table) of a published role, rebuilt from its private first hits."""
    record = read_record(args, stage, opened)
    with np.load(hits_file(args, stage), allow_pickle=False) as file:
        hits = {tuple(name.split("/")): file[name] for name in file.files}
    l12._match(f"{stage} first_hits_sha256", co.hits_sha256(hits), record["first_hits_sha256"])
    co.read_exact(f"{stage}.csv", args.results / f"{stage}.csv", record["csv_sha256"])
    risks = risks or attained(hits)
    table = build_table(args, stage, opened, cuts, record["cohorts"], hits, risks,
                        record["code_commit"])
    check_direct(stage, hits, table)
    l12._match(f"{stage}.csv rebuilt from the first hits", table_sha256(table),
               record["csv_sha256"])
    return record, hits, risks, table


def write_record(args, stage, **fields):
    """Publish the JSON record of one stage once and return the digest that approval must quote."""
    ended, output = time.perf_counter(), args.results / f"{stage}.json"
    profile = {"open_seconds": round(args.opened - args.started, 2),
               "work_seconds": round(ended - args.opened, 2),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage),
        "code_commit": args.code_commit, "versions": out.versions(), **fields,
        "profile": profile}), output)
    digest = e0._sha256(output.read_bytes())
    print(f"{args.scope} {output.name} sha256={digest}", flush=True)
    return digest


def run_stage(args, stage):
    """Open one role after every gate, publish its aggregates and return its record digest."""
    args.started = time.perf_counter()
    check_closed(args, stage)
    fixed = read_design(args)
    stages, opened = open_l04(args)
    cuts = read_seals(args, opened) if NEEDS[stage] else None
    held = read_role(args, HOLD, opened, cuts) if stage == ALT else None
    views = load_views(args, stages, opened)
    args.opened = time.perf_counter()
    codes, cohorts = encode_role(args, stage, opened, views)
    if cuts is None:
        rows = cut_rows(calibrate(args, stage, opened, codes))
        return write_record(args, stage, cohorts=cohorts, cuts=rows)
    hits = first_hits(codes, opened, cuts)
    check_causal(stage, hits)
    table = build_table(args, stage, opened, cuts, cohorts, hits,
                        held[2] if held else attained(hits), args.code_commit)
    check_direct(stage, hits, table)
    co.save_hits(hits, hits_file(args, stage))
    fields = {"cohorts": cohorts, "first_hits_sha256": co.hits_sha256(hits), "rows": len(table),
              "csv_sha256": e0.publish(table, args.results / f"{stage}.csv")}
    if held:
        ranking = ranking_table(
            args, fixed["published_w121"], {HOLD: held[3], ALT: table}, args.code_commit)
        fields["ranking_sha256"] = e0.publish(ranking, args.results / "ALT_RANKING.csv")
    return write_record(args, stage, **fields)


def replay_codes(args, stage, opened, cohorts):
    """Private codes of one role whose raw rows, drawn again, have the recorded digests."""
    for condition in CONDITIONS:
        found = {}
        for _ in out.streamed(Cohort(args.scope, stage, condition), opened.source, found):
            pass
        expected = {name: cohorts[condition][name] for name in out.DIGESTED}
        l12._match(f"{stage} {condition} raw rows", found, expected)
    return open_codes(args, stage, opened, cohorts)


def run_replay(args):
    """Score the private codes of both seals and of every role whose digest is given again."""
    fixed, (_, opened) = read_design(args), open_l04(args)
    cuts, tables, risks = read_seals(args, opened), {}, None
    for stage in SEALS.values():
        record = read_record(args, stage, opened)
        codes = replay_codes(args, stage, opened, record["cohorts"])
        l03r._agree(f"{stage} replayed cutoffs", cut_rows(calibrate(args, stage, opened, codes)),
                    record["cuts"])
        print(f"{args.scope} {stage} replayed cutoffs={len(record['cuts'])}")
    for stage in (HOLD, ALT):
        if getattr(args, f"{stage.lower()}_sha256") is None:
            return
        record, hits, risks, tables[stage] = read_role(args, stage, opened, cuts, risks)
        codes = replay_codes(args, stage, opened, record["cohorts"])
        again = first_hits(codes, opened, cuts, co.direct_alarms)
        l12._match(f"{stage} replayed first hits", co.hits_sha256(again),
                   record["first_hits_sha256"])
        print(f"{args.scope} {stage} replayed rows={record['rows']}")
    ranking = ranking_table(args, fixed["published_w121"], tables, record["code_commit"])
    l12._match("replayed ALT_RANKING.csv", table_sha256(ranking), record["ranking_sha256"])
    co.read_exact("ALT_RANKING.csv", args.results / "ALT_RANKING.csv", record["ranking_sha256"])


def run_design(args):
    """Publish the design once."""
    args.results.mkdir(exist_ok=True)
    output = args.results / "DESIGN.json"
    b03.write_seal(design(args), output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())}")


def run_smoke(args):
    """Every stage and the replay on few bases; the tables stay private and are no evidence."""
    output, root = args.results / "SMOKE.json", args.private_root / "smoke"
    e0._check_new(output)
    read_design(args)
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    root.mkdir(mode=0o700)
    (args.private_root / ".gitignore").write_text("*\n")
    results = root / "results"
    results.mkdir()
    (results / "DESIGN.json").write_bytes((args.results / "DESIGN.json").read_bytes())
    own = argparse.Namespace(**{
        **vars(args), "scope": SMOKE, "results": results, "private_root": root / "private"})
    profiles, projected = {}, {}
    for stage in STAGES:
        setattr(own, f"{stage.lower()}_sha256", run_stage(own, stage))
        profiles[stage] = json.loads((results / f"{stage}.json").read_bytes())["profile"]
        ratio = KEYS[PRODUCTION][stage].n_base / KEYS[SMOKE][stage].n_base
        projected[stage] = round(
            profiles[stage]["open_seconds"] + ratio * profiles[stage]["work_seconds"], 1)
    run_replay(own)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": "SMOKE", "scope": SMOKE,
        "links": {"design_sha256": args.design_sha256}, "code_commit": args.code_commit,
        "versions": out.versions(), "roles": {
            name: key._asdict() for name, key in KEYS[SMOKE].items()},
        "checks": "ALL_STAGES_AND_THE_REPLAY_PASSED",
        "outcomes": "BUILT_CHECKED_AND_KEPT_PRIVATE_NOT_EVIDENCE", "profiles": profiles,
        "projected_production_seconds": projected, "resources": resources(PRODUCTION)}), output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())} projected={projected}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L14 two CAL panels at one frozen W121 fit")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"design": (), "smoke": ("design",), "cal": ("design",),
               "hold": ("design", "cal-a", "cal-b"), "alt": ("design", "cal-a", "cal-b", "hold"),
               "replay": ("design", "cal-a", "cal-b")}
    for stage, needed in digests.items():
        options = stages.add_parser(stage)
        options.set_defaults(scope=PRODUCTION, l04_private_root=None, checkpoint_dir=None,
                             device="cpu")
        paths = {"l04-published": "published F28-L04 directory of DESIGN.json, w121 and w122",
                 "results": "directory of the F28-L14 records"}
        if stage != "design":
            paths.update({"l04-private-root": "private F28-L04 directory of w121/norm-clean",
                          "private-root": "local directory of the new codes and first hits"})
        if stage not in ("design", "replay"):
            paths["checkpoint-dir"] = "private directory of the fitted W121 states"
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage == "cal":
            options.add_argument("--panel", choices=tuple(SEALS), required=True)
        for name, text in paths.items():
            options.add_argument(f"--{name}", type=Path, required=True, help=text)
        for name in needed:
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of its JSON record")
        for name in ("hold", "alt") if stage == "replay" else ():
            options.add_argument(f"--{name}-sha256", type=pc._digest,
                                 help="approved file SHA-256 of its JSON record")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "design":
        run_design(args)
        return 0
    private, results = args.private_root.resolve(), args.results.resolve()
    for path, label in ((results, "--results"), (args.l04_private_root.resolve(), "the L04 root")):
        if path in (private, *private.parents):
            parser.error(f"--private-root must be outside {label}")
    if args.stage == "replay" and args.alt_sha256 and not args.hold_sha256:
        parser.error("--alt-sha256 needs --hold-sha256")
    if args.stage in ("smoke", "replay"):
        {"smoke": run_smoke, "replay": run_replay}[args.stage](args)
    else:
        run_stage(args, SEALS[args.panel] if args.stage == "cal" else args.stage.upper())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

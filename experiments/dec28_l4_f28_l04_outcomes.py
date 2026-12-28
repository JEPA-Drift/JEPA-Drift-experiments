"""F28-L04-R: staged CAL, HOLD and ALT outcomes of the locked independent worlds 121 and 122.

CLI: python -m experiments.dec28_l4_f28_l04_outcomes STAGE --published DIR --results DIR [...]
    norm    WORLD ENCODER: the FIT1024 center and the NORM transforms, as NORM.json
    cal     WORLD ENCODER --norm-sha256 HEX: the composite cutoffs, as CAL.json
    hold    WORLD ENCODER --seal-sha256 HEX: HOLD.csv and HOLD.json
    alt     WORLD ENCODER --seal-sha256 HEX --hold-sha256 HEX: ALT.csv and ALT.json
    replay  WORLD --seal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]: rescores the private
            codes on the CPU, writes nothing and raises on any difference
    report  --alt-sha256 HEX HEX --code-commit SHA: WORLDS.csv and WORLDS.json, on the CPU
WORLD is --world-id {121,122} --private-root DIR, and ENCODER is --checkpoint-dir DIR --device
cuda:0 --code-commit SHA. A digest option is the approved file SHA-256 of a published JSON record.
Exit status is 0 for a complete stage. Nothing is trained, selected or overwritten.

Gates: every stage first checks DESIGN.json and the stage receipts of both worlds at the digests
fixed below. cal then needs the approved NORM.json, hold CAL.json, and alt CAL.json and HOLD.json,
before a view is loaded or a row of the new role is drawn. alt also rebuilds HOLD.csv byte for
byte from the private first hits at the sealed cutoffs. A stage is refused once its own or a later
output exists, so a broken stage must be cleared by hand.

Worlds: each has its own fits, center, transforms, cutoffs, keys, records and private directory,
and a record of one world is refused by the other. report puts them side by side with their range
and never averages them.

Codes: x, then its reflections about the true center and about FIT1024, all encoded. NORM also
holds FIT128, as the accepted fit indexes it, but no locked arm reads it. PCA4 is the first four
PCA columns. It has its own cutoffs and its own arm-minus-RAW rows, and enters no matched contrast.

Cutoffs: the larger of the x1 and x2 rank cutoffs of each input, arm and endpoint. first_hits takes
no condition, so x1.5 and x3 read the same numbers. Their risks are transport measurements.

Readings: ORIENTATION_PLUS reads sign +1 alone, and BASE_ANY both signs of a base at its own cutoff.
attained_risk is that of any alarm within 375 ticks. A before-offset hit lies in ticks 126 to 189.
useful_loss charges 125 to every other path, mean_loss is the historical delay capped at 125
that ignores the offset, and mean_delay is conditional on a before-offset hit. A path that fails
before an alarm is counted, and a reading that needs it is withheld. Rows share bases.

Access: only ODD_KNOWN reads the true center, which the accepted truth probe checks on NORM codes.
Event times and conditions enter the reading of finished first hits only.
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
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as l03r
from experiments import dec28_l4_f28_l04 as l04
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, SHARED_DIM, TICKS)
from experiments.masked_night_reconstruction import array_sha256

SCHEMA, REPORT_SCHEMA = "F28_L04_OUTCOMES_V1", "F28_L04_WORLDS_V1"
# Reviewed digests of the published design and of the two QUALIFIED stage receipts.
DESIGN_SHA256 = "a509e2854800ba317036fe317d22642600711813da049a48d096a10d219cee98"
DESIGN_FILE_SHA256 = "93b3a4303c26d3d094929da16934a04aed54c55878e45d4164b9450a7832b83f"
STAGE_SHA256 = {
    121: "17882170aa3764edbc9a6a2b9f75aa28e8528414925fadc96f17e5da678565cc",
    122: "05c9c2ed20fd9c41a7de8823783ea79d5168ba0a8debe62033ae1a61ea9ee339"}
STAGES, ENDPOINTS = (NORM, CAL, HOLD, ALT), {pc.PLUS: "PRIMARY", pc.BASE_ANY: "SECONDARY"}
NULL_PATH, DELAY = "NULL_PATH", "CONDITIONAL_DELAY"
COMPARISON, VIEWS = l04.comparison_design(), tuple(arm for _, arm, _ in l04.VIEWS)
# Every detector track: one input, one arm.
TRACKS = tuple(product(l04.INPUTS, l04.ARMS))
# Centers whose reflections follow x in the CAL, HOLD and ALT codes.
CENTERS = tuple(ic.ARMS[name].center for name in l04.ARMS if ic.ARMS[name].center)
# {role: {condition: closed role of the design}}.
COHORTS = {role: {condition: name for name, (conditions, own, _) in l04.CLOSED.items()
                  if own == role for condition in conditions} for role in STAGES}
# The two locked families as (family, track, reference track), always on the same rows.
FAMILIES = COMPARISON["paired_within_condition"]
PAIRS = (
    *(("arm_minus_raw", (label, left), (label, right))
      for label, (left, right) in product(l04.INPUTS, FAMILIES["arm_minus_raw"])),
    *(("jepa_minus_matched_control", (left, name), (right, name)) for (left, right), name
      in product(FAMILIES["jepa_minus_matched_control"], l04.ARMS)))
METRICS = {HOLD: (r0.ALARM,), ALT: f28.METRICS}
# Column of each reading in an ARM row, and the sign of a delta that favors the first arm.
READ = {
    r0.ALARM: "attained_risk", b15.BEFORE_OFFSET: "before_offset_recall",
    f28.USEFUL_LOSS: "useful_loss", r0.LOSS: "mean_loss", r0.PREALARM: "prealarm_rate"}
FAVORING = {metric: "POSITIVE" if metric == b15.BEFORE_OFFSET else "NEGATIVE" for metric in READ}
DIGESTED = {"input_sha256": TICKS, "prefix_sha256": ONSET}
INTERVALS = "POINTWISE_PAIRED_95_CONDITIONAL_ON_ONE_WORLD_FIT_CENTER_NORM_AND_CAL"
# Columns that name one reading in both worlds.
PLACE = (
    "role", "path_role", "cohort", "condition", "private_scale", "cutoff", "target",
    "target_first_tick", "target_last_tick", "endpoint", "endpoint_rank", "record", "family",
    "metric", "delta_favoring_arm", "input", "width", "dim_matched", "arm", "arm_role", "access",
    "reference_input", "reference_arm", "reference_access")


class Cohort(NamedTuple):
    """One condition of one closed role of one world."""
    world_id: int
    name: str
    condition: str

    @property
    def key(self):
        """Reserved generator role, first replicate and number of bases."""
        return l04.CLOSED_KEYS[self.world_id][self.name]

    @property
    def signs(self):
        """Observed signs of every base; NORM holds sign +1 alone."""
        return b01.SIGNS[:1] if self.name == NORM else b01.SIGNS

    @property
    def centers(self):
        """Centers whose reflections are encoded after the observed path."""
        return ic.CENTERS if self.name == NORM else CENTERS

    @property
    def folder(self):
        """Private directory of the codes."""
        return f"{self.key.role}-{self.condition}".lower()


class World(NamedTuple):
    """Verified center, transforms and source of one world, then its seal and cutoffs."""
    world_id: int
    norm_sha256: str
    norm: dict
    centers: dict
    fits: dict
    source: b15.Source
    seal: Optional[dict] = None
    cuts: Optional[dict] = None


def home(root, world_id):
    """Directory of one world below a published or private root."""
    return Path(root) / f"w{world_id}"


def versions():
    """Library versions that a code or a refitted state can depend on."""
    return {"torch": str(torch.__version__), "numpy": np.__version__}


def approve(published):
    """{world: stage receipt}, if the design and both QUALIFIED fits are the reviewed ones."""
    path, stages = Path(published) / "DESIGN.json", {}
    l12._match("DESIGN.json sha256", e0._sha256(path.read_bytes()), DESIGN_FILE_SHA256)
    l04.read_design(path, DESIGN_SHA256)
    names = "schema", "status", "world_id", "init_id", "design_sha256", "closed_roles_drawn"
    for world_id, digest in STAGE_SHA256.items():
        folder = home(published, world_id)
        data = (folder / b10k.STAGE_JSON).read_bytes()
        l12._match(f"W{world_id} stage sha256", e0._sha256(data), digest)
        stage = stages[world_id] = json.loads(data)
        l12._match(f"W{world_id} stage outcome", [stage[name] for name in names], [
            l04.STAGE_SCHEMA, b10k.QUALIFIED, world_id, l04.INIT_ID, DESIGN_SHA256, False])
        for name, expected in stage["files"].items():
            found = e0._sha256((folder / name).read_bytes())
            l12._match(f"W{world_id} {name} sha256", found, expected)
    return stages


def plan(world_id):
    """What every record of one world fixes beyond the design, with the files behind it."""
    modules = co, l03r, f28, pr, b06
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return b03._plain({
        "schema": SCHEMA, "world_id": world_id, "init_id": l04.INIT_ID,
        "design_sha256": DESIGN_SHA256, "stages": STAGE_SHA256,
        "roles": {name: key._asdict() for name, key in l04.CLOSED_KEYS[world_id].items()},
        "cohorts": COHORTS, "scales": l04.SCALES, "endpoints": ENDPOINTS, "contrasts": PAIRS,
        "metrics": METRICS, "cutoff": COMPARISON["cutoff"], "transport": COMPARISON["transport"],
        "invalid_paths": "WITHHELD_NEVER_CAPPED",
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def read_record(args, stage, approved):
    """Published JSON record of one stage of this world, at its approved file digest."""
    data = (home(args.results, args.world_id) / f"{stage}.json").read_bytes()
    l12._match(f"approved {stage}.json sha256", e0._sha256(data), approved)
    record, expected = json.loads(data), plan(args.world_id)
    l12._match(f"{stage}.json stage", record["stage"], stage)
    for name in dict.fromkeys((*expected, *record["plan"])):
        l12._match(f"{stage}.json {name}", record["plan"].get(name), expected.get(name))
    return record


def write_record(args, stage, **fields):
    """Publish the JSON record of one stage once, and print the digest that approval must quote."""
    output = home(args.results, args.world_id) / f"{stage}.json"
    profile = {"seconds": round(time.perf_counter() - args.started, 1),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    b03.write_seal(b03._plain({
        "stage": stage, "plan": plan(args.world_id), "code_commit": args.code_commit,
        "versions": versions(), **fields, "profile": profile}), output)
    print(f"W{args.world_id} {output.name} sha256={e0._sha256(output.read_bytes())}")


def check_closed(args, *stages):
    """Raise if any file of these stages exists, private or published."""
    private, results = (home(root, args.world_id) for root in (args.private_root, args.results))
    found = [path.name for stage in stages for path in (
        *private.glob(f"{stage.lower()}*"), *results.glob(f"{stage}.*"))]
    l12._match("files of a stage that must still be closed", found, [])


def load_views(args, stages, states=None):
    """The five verified views of this world, if states has the same digests or is not given."""
    l12._match("library versions", versions(), stages[args.world_id]["versions"])
    views = l04.load_frozen(
        args.world_id, home(args.published, args.world_id), args.checkpoint_dir,
        stage_sha256=STAGE_SHA256[args.world_id], design_sha256=DESIGN_SHA256, device=args.device)
    l12._match("views", list(views), list(VIEWS))
    if states is not None:
        l12._match("view states", view_states(views), states)
    return views


def view_states(views):
    """{view: digest of its frozen state}."""
    return {name: view.fields["state_sha256"] for name, view in views.items()}


def make_source(world_id):
    """World, MEAN target and its shift per changed row, as B15 holds them for world 101."""
    world = d0.make_world(e0.SEED, world_id)
    target = d0.make_target(world, MEAN, b01.KL)
    return b15.Source(world, target, d0.target_moments(world, target)[0])


def episode(source, base):
    """Path (375, 64) of one ALT base with the shared mean shift on ticks 126 to 189 only."""
    null, persistent = d0.sample_pair(source.world, source.target, replicate=base)
    path, changed = null.copy(), l04.EPISODE.changed
    path[changed] += source.shift
    checks = {
        "accepted shift": np.array_equal(path[changed], persistent[changed]),
        "support": np.array_equal((path != null).any(axis=1), changed),
        "shared columns": not source.shift[SHARED_DIM:].any()}
    l12._match(f"base {base} episode checks", checks, dict.fromkeys(checks, True))
    return path


def draw(cohort, source):
    """Yield observed rows (base, sign, 375, 64): the path, its private scale, then its signs."""
    key, scale = cohort.key, l04.SCALES[cohort.condition]
    stop = key.first + key.n_base
    for start in range(key.first, stop, cr.BLOCK):
        bases = range(start, min(start + cr.BLOCK, stop))
        paths = np.stack([episode(source, base) if key.role == ALT else d0.sample_rows(
            source.world, key.role, TICKS, replicate=base) for base in bases])
        scaled = l04.scale_private(paths, scale)
        yield np.stack([sign * scaled for sign in cohort.signs], axis=1)


def streamed(cohort, source, found):
    """Yield the blocks of draw, and put the digests of all rows and of the prefix into found."""
    paths = cohort.key.n_base, len(cohort.signs)
    streams = {name: b01._stream_digest((*paths, ticks, OBS_DIM))
               for name, ticks in DIGESTED.items()}
    for rows in draw(cohort, source):
        for name, ticks in DIGESTED.items():
            streams[name].update(rows[:, :, :ticks].tobytes())
        yield rows
    found.update({name: stream.hexdigest() for name, stream in streams.items()})


def identity(cohort, source):
    """Every recorded field of one cohort that is fixed before its rows are drawn."""
    key, changed = cohort.key, cohort.key.role == ALT
    return b03._plain({
        "role": key.role, "cohort": cohort.name, "condition": cohort.condition,
        "path_role": l04.EPISODE.name if changed else NULL_PATH,
        "private_scale": l04.SCALES[cohort.condition], "signs": cohort.signs,
        "centers": cohort.centers,
        "generator": {"seed": e0.SEED, "world_id": cohort.world_id, **key._asdict()},
        "target": MEAN if changed else risk.NO_TARGET, "kl_alt_null": b01.KL if changed else None,
        "target_sha256": risk._json_sha256(asdict(source.target)) if changed else None,
        "target_first_tick": l04.EPISODE.first if changed else None,
        "target_last_tick": l04.EPISODE.last if changed else None})


def encode_cohort(views, cohort, source, centers, folder):
    """Write one private (base, sign, endpoint, tick, 8) array per view; returns its record."""
    centers, done, measured = {name: centers[name] for name in cohort.centers}, 0, {}
    shape = cohort.key.n_base, len(cohort.signs), 1 + len(centers), TICKS, b01.WIDTH
    folder.mkdir(mode=0o700)
    arrays = {view: np.lib.format.open_memmap(
        folder / f"{view}.npy", mode="w+", dtype=np.float64, shape=shape) for view in views}
    for rows in streamed(cohort, source, measured):
        for view, codes in l04.encode(views, rows, centers).items():
            arrays[view][done:done + len(rows)] = codes
        done += len(rows)
    for array in arrays.values():
        array.flush()
    return {**identity(cohort, source), **measured,
            "codes_sha256": {view: array_sha256(array) for view, array in arrays.items()}}


def check_cohorts(role, opened, cohorts):
    """{condition: Cohort} of one role, if the record holds exactly those cohorts."""
    l12._match(f"{role} conditions", list(cohorts), list(COHORTS[role]))
    found = {condition: Cohort(opened.world_id, name, condition)
             for condition, name in COHORTS[role].items()}
    for condition, cohort in found.items():
        for name, value in identity(cohort, opened.source).items():
            l12._match(f"{role} {condition} {name}", cohorts[condition].get(name), value)
        l12._match(f"{role} {condition} views", list(cohorts[condition]["codes_sha256"]),
                   list(VIEWS))
    if len(found) > 1:
        prefixes = [cohorts[condition]["prefix_sha256"] for condition in l04.CALIBRATED]
        l12._match(f"{role} x1 and x2 prefix_sha256", prefixes[1], prefixes[0])
    return found


def open_codes(args, role, opened, cohorts):
    """{condition: {view: read-only codes}} of one recorded role, with equal digests.

    The x1 and x2 cohorts share their bases, so all their codes before tick 126 must be equal.
    """
    codes = {}
    for condition, cohort in check_cohorts(role, opened, cohorts).items():
        codes[condition] = {}
        for view, digest in cohorts[condition]["codes_sha256"].items():
            path = home(args.private_root, args.world_id) / cohort.folder / f"{view}.npy"
            found = np.load(path, mmap_mode="r", allow_pickle=False)
            l12._match(f"{role} {condition} {view} codes_sha256", array_sha256(found), digest)
            codes[condition][view] = found
    check_prefix(codes)
    return codes


def check_prefix(codes):
    """Raise if the private scale from tick 126 on moved an earlier code of the paired cohorts."""
    paired = [codes[condition] for condition in l04.CALIBRATED if condition in codes]
    for view in VIEWS if len(paired) > 1 else ():
        clean, scaled = (part[view][..., :ONSET, :] for part in paired)
        l12._match(f"{view} equal codes before the onset", np.array_equal(clean, scaled), True)


def encode_role(args, role, opened, views):
    """(codes as open_codes gives them, {condition: record}) of one freshly drawn role."""
    cohorts = {}
    for condition, name in COHORTS[role].items():
        cohort = Cohort(opened.world_id, name, condition)
        cohorts[condition] = encode_cohort(
            views, cohort, opened.source, opened.centers,
            home(args.private_root, args.world_id) / cohort.folder)
        print(f"W{args.world_id} {role} {condition} encoded "
              f"seconds={time.perf_counter() - args.started:.1f}", flush=True)
    return open_codes(args, role, opened, cohorts), cohorts


def fit_centers(world_id):
    """(record of the FIT1024 center, {center: vector}) from the CENTER_FIT stream alone."""
    key = l04.CLOSED_KEYS[world_id][ic.CENTER_FIT]
    fitted, centers = ic.fit_centers(
        ic.Plan(l04.DESIGN, world_id, {ic.CENTER_FIT: key}), cr.SOURCE)
    return b03._plain({name: {
        "n_rows": found.n_rows, "rows_sha256": found.rows_sha256,
        "center_sha256": array_sha256(found.value), "noise_floor": found.noise_floor}
        for name, found in fitted.items() if name in CENTERS}), centers


def fit_arms(norm):
    """{(view, arm): Fit} from {view: NORM codes}; an arm with undeclared truth access raises."""
    fits = {}
    for (view, codes), (name, (_, access)) in product(norm.items(), l04.ARMS.items()):
        own = np.asarray(codes)[:, 0]
        fit = fits[view, name] = ic.fit_arm(name, own, role=NORM)
        l12._match(f"{view} {name} access", ic.fit_reads_truth(name, fit, own, own),
                   access == ic.PRIVILEGED)
    return fits


def track_fit(fits, track):
    """(fit, view, width) of one track on the leading columns of its view."""
    label, name = track
    view, width = l04.INPUTS[label]
    return l04.leading(fits[view, name], width), view, width


def transform_rows(fits):
    """Record rows of the NORM transform of every track, with its checked truth access."""
    rows = []
    for label, name in TRACKS:
        role, access = l04.ARMS[name]
        rows.append({
            "input": label, "arm": name, "arm_role": role, "access": access,
            "depends_on_truth": access == ic.PRIVILEGED,
            "transform_sha256": b02.transform_sha256(
                track_fit(fits, (label, name))[0], b02.DIAGONAL)})
    return rows


def open_world(args, norm_sha256):
    """World of an approved NORM.json, if its center and transforms are fitted again as recorded."""
    norm, source = read_record(args, NORM, norm_sha256), make_source(args.world_id)
    fitted, centers = fit_centers(args.world_id)
    l03r._agree("recorded center", norm["centers"], fitted)
    opened = World(args.world_id, norm_sha256, norm, centers, {}, source)
    fits = fit_arms(open_codes(args, NORM, opened, norm["cohorts"])[CLEAN])
    l03r._agree("recorded transforms", norm["transforms"], transform_rows(fits))
    return opened._replace(fits=fits)


def calibrate(opened, codes):
    """{(input, arm, endpoint): composite Threshold}, one maximum per CAL base and condition."""
    key, cuts = l04.CLOSED_KEYS[opened.world_id][CAL], {}
    bases = np.arange(key.first, key.first + key.n_base)
    for track in TRACKS:
        fit, view, width = track_fit(opened.fits, track)
        maxima = {condition: cr.maxima(track[1], fit, part[view][..., :width], CENTERS)
                  for condition, part in codes.items()}
        found = pc.calibrate(maxima, bases)
        cuts.update({(*track, endpoint): found[endpoint] for endpoint in ENDPOINTS})
    return cuts


def cut_rows(cuts):
    """Seal rows of every cutoff, with the null role and the truth access behind it."""
    return b03._plain([{
        "input": label, "arm": name, "access": l04.ARMS[name][1], "endpoint": endpoint,
        "endpoint_rank": ENDPOINTS[endpoint], "role": CAL, "path_role": NULL_PATH,
        "cut": asdict(cut)} for (label, name, endpoint), cut in cuts.items()])


def read_cuts(rows, n_base):
    """{(input, arm, endpoint): Threshold}, if each is the larger of its x1 and x2 cutoffs."""
    cuts = {(row["input"], row["arm"], row["endpoint"]): cr.threshold(
        row["cut"]["stratum_boundaries"], n_base) for row in rows}
    expected = [(*track, endpoint) for track, endpoint in product(TRACKS, ENDPOINTS)]
    l12._match("sealed tracks", list(cuts), expected)
    for place, cut in cuts.items():
        l12._match(f"sealed conditions of {' '.join(place)}", list(cut.stratum_boundaries),
                   list(l04.CALIBRATED))
    l03r._agree("sealed composite cutoffs", rows, cut_rows(cuts))
    return cuts


def reopen(args):
    """World of an approved CAL.json, whose NORM record is the one that the seal names."""
    seal = read_record(args, CAL, args.seal_sha256)
    opened = open_world(args, seal["norm_sha256"])
    check_cohorts(CAL, opened, seal["cohorts"])
    cuts = read_cuts(seal["cuts"], l04.CLOSED_KEYS[args.world_id][CAL].n_base)
    return opened._replace(seal=seal, cuts=cuts)


def first_hits(codes, fits, cuts, read=monitor.first_alarms):
    """{(condition, input, arm): (base, sign, endpoint) first strict crossings}.

    The cutoffs have no condition, so every regime reads the same sealed composite.
    """
    hits = {}
    for (condition, part), track in product(codes.items(), TRACKS):
        fit, view, width = track_fit(fits, track)
        own = [cuts[(*track, endpoint)] for endpoint in ENDPOINTS]
        hits[(condition, *track)] = co.scan(
            track[1], fit, part[view][..., :width], CENTERS, own, read)
    return hits


def at(hits, condition, endpoint, track):
    """(base, sign) first hits of one track at the cutoff of one endpoint."""
    return hits[(condition, *track)][:, :, list(ENDPOINTS).index(endpoint)]


def cells(role):
    """(condition, endpoint) of one role, in the order of its table."""
    return tuple(product(COHORTS[role], ENDPOINTS))


def attained(hits):
    """{(condition, endpoint, track): full-epoch risk fields} of the HOLD first hits."""
    return {(*cell, track): l03r.null_risk(cell[1], at(hits, *cell, track))
            for cell, track in product(cells(HOLD), TRACKS)}


def build_table(role, opened, cohorts, hits, risks, links):
    """ARM rows of every track, then CONTRAST rows of both families; no row is filtered."""
    cut, transforms = opened.cuts[(*TRACKS[0], pc.PLUS)], {
        (row["input"], row["arm"]): row["transform_sha256"] for row in opened.norm["transforms"]}
    shared = {
        "schema": SCHEMA, **links, "scope": l04.SCOPE, "cell": LINEAR_SHARED, "seed": e0.SEED,
        "world_id": opened.world_id, "init_id": l04.INIT_ID, **l12.HORIZON,
        "detector": COMPARISON["detector"], "windows": " ".join(map(str, COMPARISON["windows"])),
        "alpha": cut.alpha, "rank_level": cut.rank_level, "n_cal": cut.n_base,
        "crossing": COMPARISON["crossing"], "clock_restart": "NONE",
        "event_times_used_by": "OUTCOME_SCORING_ONLY", "independent_unit": risk.BASE,
        "interval_scope": INTERVALS, "operational_finalist": risk.NO_TARGET,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED}

    def place(condition, endpoint):
        """Null or episode role, cohort, condition and endpoint of one row."""
        found, design = cohorts[condition], COMPARISON["scales"][condition]
        names = ("role", "path_role", "cohort", "condition", "private_scale", "target",
                 "kl_alt_null", "target_first_tick", "target_last_tick", *DIGESTED)
        return {
            **shared, **{name: found[name] for name in names}, "cutoff": design["cutoff"],
            "nuisance_first_tick": design["first_tick"],
            "first_replicate": found["generator"]["first"],
            "n_base": found["generator"]["n_base"], "endpoint": endpoint,
            "endpoint_rank": ENDPOINTS[endpoint], "calibrated_event": pc.ENDPOINTS[endpoint],
            "reading": pr.READINGS[role, endpoint]}

    def side(condition, endpoint, track):
        """Input, arm, truth access, sealed cutoff and attained risk of one track."""
        (label, name), own = track, opened.cuts[(*track, endpoint)]
        (view, width), (arm_role, access) = l04.INPUTS[label], l04.ARMS[name]
        center, latent = ic.ARMS[name]
        return {
            "input": label, "view": view, "width": width, "dim_matched": width == l24.WIDTH,
            "control": e0.CONTROLS[view][0], "arm": name, "arm_role": arm_role, "access": access,
            "depends_on_truth": access == ic.PRIVILEGED, "input_center": center or risk.NO_TARGET,
            "center_sha256": opened.norm["centers"].get(center, {}).get("center_sha256"),
            "latent_center": latent, "encoder_passes": 1 if center is None else 2,
            "state_sha256": opened.norm["states"][view],
            "codes_sha256": cohorts[condition]["codes_sha256"][view],
            "transform_sha256": transforms[track], "boundary": own.boundary,
            "binding_strata": " ".join(own.binding), **risks[condition, endpoint, track]}

    rows = [{**place(*cell), "record": r0.ARM, **side(*cell, track),
             **arm_reading(role, cell[1], at(hits, *cell, track))}
            for cell, track in product(cells(role), TRACKS)]
    for cell, (family, left, right) in product(cells(role), PAIRS):
        values, reference = (base_values(role, cell[1], at(hits, *cell, track))
                             for track in (left, right))
        row = {**place(*cell), "record": r0.CONTRAST, "family": family, **side(*cell, left),
               **{f"reference_{name}": value for name, value in side(*cell, right).items()}}
        rows.extend({
            **row, "metric": metric, "delta_favoring_arm": FAVORING[metric],
            **b03.contrast(b03.ALARM_ANY if metric == r0.ALARM else metric,
                           values[metric], reference[metric])} for metric in METRICS[role])
    return pd.DataFrame(rows)


def arm_reading(role, endpoint, part):
    """Accepted counts and readings of one track; the attained risk is a field of its side."""
    if role == ALT:
        return l03r.arm_fields(l04.EPISODE, endpoint, part)
    fields = pr.arm_fields(HOLD, endpoint, part)
    del fields["hold_risk"]
    return fields


def base_values(role, endpoint, part):
    """{metric: (base,) values} of the signs that one endpoint reads, NaN for an invalid base."""
    if role == ALT:
        return l03r.base_values(l04.EPISODE, endpoint, part)
    values = b03.base_values(HOLD, pr.read_signs(endpoint, part))
    return {r0.ALARM: values[b03.ALARM_ANY]}


def direct_values(role, endpoint, part):
    """({metric: value of every base}, mean delay or None) by a plain loop over first hits."""
    (first, last), cap = (l04.EPISODE.first, l04.EPISODE.last), float(monitor.LOSS_CAP)
    found, delays = [], []
    for signs in part.tolist():
        read = signs if endpoint == pc.BASE_ANY else signs[:1]
        if role == HOLD:
            alarm = any(hit > 0 for hit in read)
            found.append([math.nan if 0 in read and not alarm else float(alarm)])
            continue
        sides = [[math.nan] * 4 if hit == 0 else [
            float(first <= hit <= last), hit - first + 1.0 if first <= hit <= last else cap,
            hit - first + 1.0 if first <= hit < first + cap else cap, float(0 < hit < first)]
            for hit in read]
        found.append([sum(values) / len(read) for values in zip(*sides)])
        useful = [hit - first + 1.0 for hit in read if first <= hit <= last]
        delays += [sum(useful) / len(useful)] if useful else []
    values = dict(zip(METRICS[role], zip(*found)))
    withheld = not delays or any(map(math.isnan, values[METRICS[role][0]]))
    return values, None if withheld else math.fsum(delays) / len(delays)


def check_direct(role, hits, table):
    """Raise unless every mean, delay and paired interval follows from plain arithmetic."""
    rows, values = iter(table.to_dict("records")), {}
    for cell, track in product(cells(role), TRACKS):
        row, place = next(rows), (*cell, track)
        values[place], delay = direct_values(role, cell[1], at(hits, *cell, track))
        expected = {READ[metric]: math.fsum(part) / len(part)
                    for metric, part in values[place].items()}
        for name, value in {**expected, **({"mean_delay": delay} if role == ALT else {})}.items():
            l12._match(f"direct {role} {' '.join((*cell, *track))} {name} agreement",
                       co.agree(row.get(name), value), True)
    for cell, (_, left, right), metric in product(cells(role), PAIRS, METRICS[role]):
        row, expected = next(rows), [None] * len(co.INTERVAL)
        gaps = [one - two for one, two in zip(
            values[(*cell, left)][metric], values[(*cell, right)][metric])]
        n_base, n_pairs = len(gaps), sum(not math.isnan(gap) for gap in gaps)
        if n_pairs == n_base:
            delta = math.fsum(gaps) / n_base
            se = math.sqrt(math.fsum((gap - delta) ** 2 for gap in gaps) / (n_base - 1) / n_base)
            expected = [delta, se, delta - co.Z95 * se, delta + co.Z95 * se]
            if se == 0.0:
                expected[1:] = [None] * 3
        agrees = all(map(co.agree, [row.get(name) for name in co.INTERVAL], expected))
        l12._match(f"direct {role} {' '.join((*cell, *left))} minus {' '.join(right)} {metric}",
                   (row["metric"], row["n_pairs"], agrees), (metric, n_pairs, True))
    l12._match("rows after the last contrast", next(rows, None), None)


def hits_file(args, role):
    """Private signed first hits of one role."""
    return home(args.private_root, args.world_id) / f"{role.lower()}_hits.npz"


def make_links(args, role, opened, code_commit):
    """Approved digests and the declared checkout, which every row of one table names."""
    return {
        "design_sha256": DESIGN_SHA256, "stage_sha256": STAGE_SHA256[args.world_id],
        "norm_sha256": opened.norm_sha256, "seal_sha256": args.seal_sha256,
        "hold_sha256": args.hold_sha256 if role == ALT else None, "code_commit": code_commit}


def publish(args, role, opened, codes, cohorts, risks=None):
    """Score one role, save its private hits, then publish its table and last its record."""
    hits = first_hits(codes, opened.fits, opened.cuts)
    links = make_links(args, role, opened, args.code_commit)
    table = build_table(role, opened, cohorts, hits, risks or attained(hits), links)
    check_direct(role, hits, table)
    co.save_hits(hits, hits_file(args, role))
    digest = e0.publish(table, home(args.results, args.world_id) / f"{role}.csv")
    write_record(args, role, links=links, cohorts=cohorts, csv_sha256=digest, rows=len(table),
                 first_hits_sha256=co.hits_sha256(hits))


def read_role(args, role, opened, approved, risks=None):
    """(record, hits) of a published role, if its table follows exactly from the private hits."""
    record = read_record(args, role, approved)
    links = make_links(args, role, opened, record["code_commit"])
    l12._match(f"{role}.json links", record["links"], links)
    check_cohorts(role, opened, record["cohorts"])
    with np.load(hits_file(args, role), allow_pickle=False) as file:
        hits = {tuple(key.split("/")): file[key] for key in file.files}
    l12._match(f"{role} first_hits_sha256", co.hits_sha256(hits), record["first_hits_sha256"])
    data = (home(args.results, args.world_id) / f"{role}.csv").read_bytes()
    l12._match(f"{role}.csv sha256", e0._sha256(data), record["csv_sha256"])
    table = build_table(role, opened, record["cohorts"], hits, risks or attained(hits), links)
    check_direct(role, hits, table)
    with tempfile.TemporaryDirectory() as folder:
        digest = e0.publish(table, Path(folder) / f"{role}.csv")
    l12._match(f"{role}.csv rebuilt from the first hits", digest, record["csv_sha256"])
    return record, hits


def run_norm(args):
    """Fit the input center and, on separate rows, the NORM transforms of one world."""
    stages = approve(args.published)
    check_closed(args, *STAGES)
    views = load_views(args, stages)
    for root, mode in ((args.private_root, 0o700), (args.results, 0o755)):
        root.mkdir(mode=mode, exist_ok=True)
        home(root, args.world_id).mkdir(mode=mode, exist_ok=True)
    (home(args.private_root, args.world_id) / ".gitignore").write_text("*\n")
    fitted, centers = fit_centers(args.world_id)
    opened = World(args.world_id, "", {}, centers, {}, make_source(args.world_id))
    codes, cohorts = encode_role(args, NORM, opened, views)
    write_record(args, NORM, centers=fitted, states=view_states(views), cohorts=cohorts,
                 transforms=transform_rows(fit_arms(codes[CLEAN])))


def run_cal(args):
    """Draw CAL after the approved NORM record, and seal every composite cutoff."""
    stages = approve(args.published)
    check_closed(args, CAL, HOLD, ALT)
    opened = open_world(args, args.norm_sha256)
    views = load_views(args, stages, opened.norm["states"])
    codes, cohorts = encode_role(args, CAL, opened, views)
    rows = cut_rows(calibrate(opened, codes))
    read_cuts(rows, l04.CLOSED_KEYS[args.world_id][CAL].n_base)
    write_record(args, CAL, norm_sha256=args.norm_sha256, cohorts=cohorts, cuts=rows)


def run_hold(args):
    """Draw and score HOLD in all four conditions after the approved seal."""
    stages = approve(args.published)
    check_closed(args, HOLD, ALT)
    opened = reopen(args)
    views = load_views(args, stages, opened.norm["states"])
    publish(args, HOLD, opened, *encode_role(args, HOLD, opened, views))


def run_alt(args):
    """Draw and score ALT in all four conditions after the approved seal and HOLD aggregate."""
    stages = approve(args.published)
    check_closed(args, ALT)
    opened = reopen(args)
    risks = attained(read_role(args, HOLD, opened, args.hold_sha256)[1])
    views = load_views(args, stages, opened.norm["states"])
    publish(args, ALT, opened, *encode_role(args, ALT, opened, views), risks)


def replay_codes(args, role, opened, cohorts):
    """Verified private codes of one role whose raw rows, drawn again, have their digests."""
    for condition, cohort in check_cohorts(role, opened, cohorts).items():
        found = {}
        for _ in streamed(cohort, opened.source, found):
            pass
        expected = {name: cohorts[condition][name] for name in DIGESTED}
        l12._match(f"{role} {condition} raw rows", found, expected)
    return open_codes(args, role, opened, cohorts)


def run_replay(args):
    """Rescore the private codes of the seal and of every role whose digest is given."""
    approve(args.published)
    opened, risks = reopen(args), None
    replay_codes(args, NORM, opened, opened.norm["cohorts"])
    codes = replay_codes(args, CAL, opened, opened.seal["cohorts"])
    l03r._agree("replayed cutoffs", cut_rows(calibrate(opened, codes)), opened.seal["cuts"])
    print(f"W{args.world_id} {CAL} replayed cutoffs={len(opened.cuts)}")
    for role, approved in ((HOLD, args.hold_sha256), (ALT, args.alt_sha256)):
        if approved is None:
            return
        record, hits = read_role(args, role, opened, approved, risks)
        codes = replay_codes(args, role, opened, record["cohorts"])
        again = first_hits(codes, opened.fits, opened.cuts, co.direct_alarms)
        l12._match(f"{role} replayed first hits", co.hits_sha256(again),
                   record["first_hits_sha256"])
        risks = risks or attained(hits)
        print(f"W{args.world_id} {role} replayed rows={record['rows']}")


def readings(role, table):
    """{place: value, interval, status and attained risks} of every reading of one table."""
    found, table = {}, table.astype(object).where(table.notna(), None)
    for row in table.to_dict("records"):
        parts = [(row.get("metric"), "delta", "")]
        if row["record"] == r0.ARM:
            parts = [(metric, READ[metric], f"{READ[metric]}_") for metric in METRICS[role]]
            parts += [(DELAY, "mean_delay", "mean_delay_")] if role == ALT else []
        for metric, value, prefix in parts:
            own = {**row, "metric": metric}
            found[tuple(own.get(name) for name in PLACE)] = {
                "value": row.get(value), "lo95": row.get(f"{prefix}lo95"),
                "hi95": row.get(f"{prefix}hi95"), "status": row["status"],
                "attained_risk": row["attained_risk"],
                "reference_attained_risk": row.get("reference_attained_risk")}
    return found


def direction(favoring, value):
    """What the point estimate of one contrast favors in one world."""
    if value is None:
        return "NOT_AVAILABLE"
    if value == 0.0:
        return "EQUAL"
    return "FAVORS_ARM" if (value > 0.0) == (favoring == "POSITIVE") else "FAVORS_REFERENCE"


def worlds_table(role, tables):
    """One row per reading with both worlds side by side, their range and no average."""
    found = {world_id: readings(role, table) for world_id, table in tables.items()}
    first, *others = found.values()
    for other in others:
        l03r._agree(f"{role} readings of both worlds", list(other), list(first))
    rows = []
    for place in first:
        row = {"schema": REPORT_SCHEMA, "design_sha256": DESIGN_SHA256,
               "summary": COMPARISON["summary"], **dict(zip(PLACE, place))}
        sides = {world_id: part[place] for world_id, part in found.items()}
        if row["record"] == r0.CONTRAST:
            for own in sides.values():
                own["direction"] = direction(row["delta_favoring_arm"], own["value"])
        for world_id, own in sides.items():
            row.update({f"{name}_w{world_id}": value for name, value in own.items()})
        values = [own["value"] for own in sides.values()]
        if None not in values:
            row.update(range_low=min(values), range_high=max(values))
        rows.append(row)
    return pd.DataFrame(rows)


def run_report(args):
    """Publish every reading of both worlds, from two approved ALT records and their HOLD."""
    approve(args.published)
    outputs = [args.results / name for name in ("WORLDS.csv", "WORLDS.json")]
    for path in outputs:
        e0._check_new(path)
    tables, records = {HOLD: {}, ALT: {}}, {}
    for world_id, approved in zip(l04.WORLD_IDS, args.alt_sha256):
        own = argparse.Namespace(results=args.results, world_id=world_id)
        alt = read_record(own, ALT, approved)
        held = read_record(own, HOLD, alt["links"]["hold_sha256"])
        l12._match(f"W{world_id} seal", held["links"]["seal_sha256"], alt["links"]["seal_sha256"])
        records[f"w{world_id}"] = {**alt["links"], "alt_sha256": approved}
        for role, record in ((HOLD, held), (ALT, alt)):
            data = (home(args.results, world_id) / f"{role}.csv").read_bytes()
            l12._match(f"W{world_id} {role}.csv", e0._sha256(data), record["csv_sha256"])
            tables[role][world_id] = co.read_table(data)
    table = pd.concat([worlds_table(role, part) for role, part in tables.items()],
                      ignore_index=True)
    digest = e0.publish(table, outputs[0])
    b03.write_seal(b03._plain({
        "schema": REPORT_SCHEMA, "worlds": records, "pooling": "NONE", "rows": len(table),
        "csv_sha256": digest, "code_commit": args.code_commit, "versions": versions()}), outputs[1])
    print(f"{outputs[1].name} sha256={e0._sha256(outputs[1].read_bytes())}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L04 staged outcomes of worlds 121 and 122")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"norm": [], "cal": ["norm"], "hold": ["seal"], "alt": ["seal", "hold"],
               "replay": ["seal"], "report": []}
    for stage, needed in digests.items():
        options = stages.add_parser(stage)
        paths = {"published": "results directory of DESIGN.json, w121 and w122",
                 "results": "directory of the outcome records, one folder per world"}
        if stage != "report":
            options.add_argument("--world-id", type=int, choices=l04.WORLD_IDS, required=True)
            paths["private-root"] = "local directory of codes and first hits, outside --results"
        if stage not in ("replay", "report"):
            options.add_argument("--device", required=True, help="cuda:0")
            paths["checkpoint-dir"] = "private directory of the fitted states of this world"
        if stage != "replay":
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        for name, text in paths.items():
            options.add_argument(f"--{name}", type=Path, required=True, help=text)
        for name in needed:
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of its JSON record")
        if stage == "replay":
            for name in ("hold", "alt"):
                options.add_argument(f"--{name}-sha256", type=pc._digest,
                                     help="approved file SHA-256 of its JSON record")
        if stage == "report":
            options.add_argument("--alt-sha256", type=pc._digest, nargs=2, required=True,
                                 metavar=tuple(f"W{world}" for world in l04.WORLD_IDS),
                                 help="approved file SHA-256 of both ALT.json records")
    return parser


RUNS = {"norm": run_norm, "cal": run_cal, "hold": run_hold, "alt": run_alt, "replay": run_replay,
        "report": run_report}


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    args.started = time.perf_counter()
    if args.stage != "report":
        private, results = args.private_root.resolve(), args.results.resolve()
        if results in (private, *private.parents):
            parser.error("--private-root must be outside --results")
    if args.stage == "replay" and args.alt_sha256 and not args.hold_sha256:
        parser.error("--alt-sha256 needs --hold-sha256")
    RUNS[args.stage](args)
    print(f"stage={args.stage} seconds={time.perf_counter() - args.started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

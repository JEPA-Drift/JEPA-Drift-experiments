"""F28-L03-R: staged CAL, HOLD and ALT outcomes of odd codes in short episodes.

CLI: python -m experiments.dec28_l4_f28_l03_outcomes STAGE --published DIR --norm-root DIR
     --private-root DIR --results DIR [...]
    cal     encoder options: the seal CAL.json
    hold    encoder options, --seal-sha256 HEX: HOLD.csv and HOLD.json
    alt     the options of hold, --hold-sha256 HEX: ALT.csv and ALT.json
    replay  --seal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]: rescores the private codes
            of each named stage on the CPU, writes nothing and raises on any difference
Encoder options are --source-csv CSV --checkpoint-dir DIR --lineage-root DIR --device cuda:0
--code-commit SHA. Exit status is 0 for a complete stage. Nothing is trained or overwritten.

Gates: every stage first checks the published contract and DEV receipt at the digests fixed below,
and every source file that the contract names. hold then needs the approved file digest of
CAL.json, and alt those of CAL.json and HOLD.json, before an encoder is loaded or a row is drawn.
The caller takes them from the published record. HOLD.json names the digest of HOLD.csv.

Seal: NORM is the DEV cohort, read from --norm-root and never drawn again. Each track and endpoint
ranks the 25th largest of 512 CAL base maxima per condition. Its boundary is the larger of both.

Invalid paths: a score that overflows is invalid from that tick on. A path that fails before an
alarm is counted, and every mean, risk or contrast that needs it is withheld, never capped. An
invalid CAL path or a nonfinite code stops the stage.

Tables: HOLD has one row per track, endpoint and condition, ALT the ARM and CONTRAST rows of the
DEV table. useful_loss charges 125 to a valid path without a hit before the offset. mean_loss is
the historical B15 capped delay, which ignores the offset. memory_* are the largest row windows.

Private: --private-root keeps the codes and the first hits (track by endpoint by cell, base, sign).
ORIENTATION_PLUS reads sign +1 only. Rows share bases and are dependent.
"""
import argparse
import io
import json
import time
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as reconstruction
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, ONSET, TICKS
from experiments.masked_night_train import COMPLETE

SCHEMA, RANK, STAGES = "F28_L03_OUTCOMES_V1", 25, (CAL, HOLD, ALT)
CONTRACT_SHA256 = "4cb346154165271dcfa1adaf6417f3aeec60f3387a0a775ad4a7893f400c4bf4"
DEV_CSV_SHA256 = "73c65e4834be304cebb19e23bb915f080f32bbe3c4110010e0c64c8ef116b2d7"
# File digests of the published qualification.
PUBLISHED = {
    "CONTRACT.json": "d97026b5d2f33ae63cbb297a8b06115f156978851312e27dc243f974de592a8d",
    "DEV.json": "524bd7dcef0c1e1251a8f4664eeb42a77a2a6c13c1b7d0f677223460d516ad72"}
ARMS = tuple(product(f28.TRACKS, f28.ENDPOINTS))
EPISODES = tuple((case, stratum) for stratum, case in product(
    b01.STRATA, (f28.TWIN, *f28.CASES)))
COUNTS = ("risk_n_base", "risk_n_alarm_base", "risk_n_invalid_base")


class Seal(NamedTuple):
    """Approved CAL seal: its file digest, its content and {track: {endpoint: Threshold}}."""
    sha256: str
    body: dict
    cuts: dict


def _agree(name, found, expected):
    """Raise on a difference, without printing two long identities."""
    l12._match(f"{name} agreement", found == expected, True)


def design():
    """What the seal fixes beyond the published contract, with this source file."""
    files = [Path(part) for part in (__file__, e0.__file__, reconstruction.__file__)]
    return b03._plain({
        "contract_sha256": CONTRACT_SHA256, "published": PUBLISHED, "rank": RANK,
        "alpha": pc.ALPHA, "roles": {role: f28.KEYS[role]._asdict() for role in STAGES},
        "strata": b01.STRATA, "cells": [b15.label(cell) for cell in EPISODES],
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "invalid_paths": "WITHHELD_NEVER_CAPPED",
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def read_published(folder):
    """DEV receipt, if both published files are exact and this code repeats the contract."""
    found = {}
    for name, digest in PUBLISHED.items():
        data = (folder / name).read_bytes()
        l12._match(f"published {name} sha256", e0._sha256(data), digest)
        found[name] = json.loads(data)
    fixed, dev = found.values()
    l12._match("contract_sha256", fixed.pop("contract_sha256"), CONTRACT_SHA256)
    l12._match("contract content sha256", risk._json_sha256(fixed), CONTRACT_SHA256)
    here = f28.contract()
    for name in dict.fromkeys((*here, *fixed)):
        l12._match(f"contract {name}", here.get(name), fixed.get(name))
    names = "schema", "scope", "contract_sha256", "csv_sha256"
    l12._match("DEV receipt", [dev[name] for name in names],
               [f28.SCHEMA, f28.WITNESS, CONTRACT_SHA256, DEV_CSV_SHA256])
    return dev


def check_cohorts(role, cohorts):
    """Raise unless these are both conditions of one null role at its reserved keys."""
    key = f28.KEYS[role]
    l12._match(f"{role} conditions", list(cohorts), list(b01.STRATA))
    for stratum, part in cohorts.items():
        expected = {
            "role": role, "stratum": stratum, "target": b01.NO_TARGET,
            "base_range": [key.first, key.first + key.n_base],
            "prefix_sha256": cohorts[CLEAN]["prefix_sha256"],
            "generator": {"seed": e0.SEED, "world_id": b01.UNIT.world_id, **key._asdict()}}
        l12._match(f"{role} {stratum} identity", {name: part[name] for name in expected}, expected)


def open_role(root, role, cohorts):
    """{stratum: b02.Cache} of private codes, if each directory holds the recorded cohort."""
    caches = {}
    for stratum, identity in cohorts.items():
        name = f"{role}-{stratum}".lower()
        manifest = json.loads((root / name / b01.READY_FILE).read_text())
        _agree(f"{role} {stratum} cohort", b03._plain(pc.identity(manifest)), identity)
        caches[stratum] = b03.open_arrays(root, name, manifest)
    return caches


def load_norm(root, dev):
    """(lineage, {arm: Fit}) of the DEV NORM cohort, if it repeats the published transforms."""
    cache = open_role(root, NORM, dev["cohorts"][NORM])[CLEAN]
    fits = f28.fit_arms(cache)
    found = {arm: b02.transform_sha256(fit, b02.DIAGONAL) for arm, fit in fits.items()}
    l12._match("NORM transforms", found, dev["transforms"])
    return b03._plain(b03.lineage(cache.manifest)), fits


def load_encoders(args, lineage, norm):
    """Verified encoders of this lineage, in the library versions that encoded NORM."""
    versions = {"torch": str(torch.__version__), "numpy": np.__version__}
    l12._match("library versions", versions, norm[CLEAN]["versions"])
    found = b03.lineage(b03.read_manifest(args.lineage_root, "norm"))
    _agree("B03 lineage", b03._plain(found), lineage)
    return f28.load_encoders(
        args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)


def cut_rows(cuts):
    """Seal rows of {track: {endpoint: Threshold}}, with both condition cutoffs."""
    return b03._plain([
        {**track._asdict(), "endpoint": endpoint, "cut": asdict(cuts[track][endpoint])}
        for track, endpoint in ARMS])


def read_cuts(rows):
    """{track: {endpoint: Threshold}}, if each is the locked rank and larger condition cutoff."""
    places = [(row["arm"], row["detector"], row["endpoint"]) for row in rows]
    l12._match("seal tracks", places, [(*track, endpoint) for track, endpoint in ARMS])
    cuts, n_base = {track: {} for track in f28.TRACKS}, f28.KEYS[CAL].n_base
    for (track, endpoint), row in zip(ARMS, rows):
        cut = monitor.Threshold(**{**row["cut"], "binding": tuple(row["cut"]["binding"])})
        parts = cut.stratum_boundaries
        top = max(parts[stratum] for stratum in b01.STRATA)
        binding = tuple(stratum for stratum in b01.STRATA if parts[stratum] == top)
        fixed = replace(cut, boundary=top, binding=binding, alpha=pc.ALPHA,
                        rank_level=RANK / (n_base + 1), n_base=n_base, ticks=TICKS)
        l12._match(f"seal {track.arm} {track.detector} {endpoint} composite", cut, fixed)
        cuts[track][endpoint] = cut
    return cuts


def read_record(args, stage, approved):
    """Content of one published JSON file, if its file digest is the approved one."""
    data = (args.results / f"{stage}.json").read_bytes()
    l12._match(f"approved {stage}.json sha256", e0._sha256(data), approved)
    record = json.loads(data)
    l12._match(f"{stage}.json stage", (record["schema"], record["stage"]), (SCHEMA, stage))
    return record


def reopen(args):
    """(Seal, {arm: Fit}) once the published files, the approved seal and NORM all agree."""
    dev = read_published(args.published)
    body = read_record(args, CAL, args.seal_sha256)
    here = design()
    for name in dict.fromkeys((*here, *body["design"])):
        l12._match(f"seal {name}", body["design"].get(name), here.get(name))
    _agree("sealed NORM", (body["norm"], body["transforms"]),
           (dev["cohorts"][NORM], dev["transforms"]))
    check_cohorts(CAL, body["cohorts"])
    cuts = read_cuts(body["cuts"])
    lineage, fits = load_norm(args.norm_root, dev)
    _agree("sealed lineage", body["lineage"], lineage)
    return Seal(args.seal_sha256, body, cuts), fits


def check_closed(args, *stages):
    """Raise if any file of these stages exists, private or published."""
    found = [path.name for stage in stages for path in (
        *args.private_root.glob(f"{stage.lower()}*"), *args.results.glob(f"{stage}.*"))]
    l12._match("files of a stage that must still be closed", found, [])


def draw_nulls(args, encoders, role, lineage):
    """(caches, recorded identities) of a null role that the caller may open."""
    caches = f28.encode_null(
        encoders, role, args.private_root, args.code_commit, opened=(role,))
    for stratum, cache in caches.items():
        _agree(f"{role} {stratum} lineage", b03._plain(b03.lineage(cache.manifest)), lineage)
    cohorts = b03._plain({name: pc.identity(cache.manifest) for name, cache in caches.items()})
    check_cohorts(role, cohorts)
    return caches, cohorts


def scan(track, fit, codes):
    """(base, sign, tick) scores of one track, NaN from the first failed tick of a path on.

    f28.scan has the same checks but raises on a failed path.
    """
    odd, parts = pc.ARMS[track.arm].component == pc.ODD, []
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, pc.arm_codes(track.arm, codes[start:start + b03.CHUNK]))
        scores = b03.score(track.detector, fit, paths)
        scored = scores[:, f28.START:]
        if (scores.shape[1] != TICKS or (scores[:, :f28.START] > 0.0).any()
                or np.isinf(scored).any()):
            raise ValueError(f"{track} needs scores from tick {f28.START + 1} to {TICKS} only")
        if odd:
            failed, filled = np.isnan(scored), np.nan_to_num(scored)
            gap = float(np.abs(filled[::2] - filled[1::2]).max())
            if not (np.array_equal(paths[1::2], -paths[::2])
                    and np.array_equal(failed[1::2], failed[::2])
                    and gap <= pc.REFLECTION_RTOL * float(filled.max())):
                raise ValueError(f"{track} signs are not exact reflections, gap {gap:.3g}")
        parts.append(scores.reshape(-1, len(b01.SIGNS), TICKS))
    return np.concatenate(parts)


def read_nulls(caches, fits, cuts):
    """{(track, endpoint, stratum): (base, sign) first hits} of one null role."""
    hits = {}
    for track, (stratum, cache) in product(f28.TRACKS, caches.items()):
        scores = scan(track, fits[track.arm], cache.arrays[track.view])
        for endpoint, first in f28.first_hits(scores, cuts[track]).items():
            hits[track, endpoint, stratum] = first
    return hits


def read_episodes(source, fits, cuts):
    """({(track, endpoint, cell): (base, sign) first hits}, {label: cell identity}).

    source(cell) gives codes and digests. The twin checks are those of f28.audit_episodes, with
    infinity for a failed score, so that two equal failures agree.
    """
    hits, identities, twins = {}, {}, {}
    for cell in EPISODES:
        (case, stratum), (codes, digests) = cell, source(cell)
        other = CLEAN if case == f28.TWIN else stratum
        scores = {track: scan(track, fits[track.arm], codes[track.view]) for track in f28.TRACKS}
        marked = {track: np.where(np.isnan(part), np.inf, part) for track, part in scores.items()}
        found = codes, marked, digests
        lead = f28.check_twin(cell, found, (f28.TWIN, other), twins.get(other, found))
        identities[b15.label(cell)] = {**digests, "equal_score_ticks": lead}
        if case == f28.TWIN:
            twins[stratum] = found
            continue
        for track, part in scores.items():
            for endpoint, first in f28.first_hits(part, cuts[track]).items():
                hits[track, endpoint, cell] = first
    return hits, identities


def encode_cells(encoders, folder):
    """source of read_episodes that encodes each ALT cell and keeps its codes private."""
    key = f28.KEYS[ALT]
    l12._match("ALT generator role", key.role, ALT)
    folder.mkdir(mode=0o700)

    def read(cell):
        """Fresh codes and digests of one cell."""
        codes, digests = b15.encode_cell(encoders, key, cell)
        (folder / b15.label(cell)).mkdir()
        for view, array in codes.items():
            np.save(folder / b15.label(cell) / f"{view}.npy", array)
        return codes, digests
    return read


def stored_cells(folder, identities):
    """source of read_episodes that reads the private codes of a recorded ALT stage."""
    def read(cell):
        """Stored codes of one cell, if they have the recorded digests."""
        name, codes = b15.label(cell), {}
        for view, digest in identities[name]["codes_sha256"].items():
            codes[view] = np.load(folder / name / f"{view}.npy", allow_pickle=False)
            found = reconstruction.array_sha256(codes[view])
            l12._match(f"{name} {view} codes_sha256", found, digest)
        fields = dict(identities[name])
        del fields["equal_score_ticks"]
        return codes, fields
    return read


def stack(hits, cells):
    """(track by endpoint by cell, base, sign) private array of first hits."""
    return np.stack([hits[(*arm, cell)] for arm, cell in product(ARMS, cells)]).astype(np.int64)


def risk_fields(n_base, n_alarm, n_invalid):
    """HOLD counts of the calibrated event and its risk, withheld if a base is invalid."""
    return {**dict(zip(COUNTS, (n_base, n_alarm, n_invalid))), "risk_role": HOLD,
            "risk_status": risk.WITHHELD if n_invalid else COMPLETE,
            "attained_risk": None if n_invalid else n_alarm / n_base}


def null_risk(endpoint, hits):
    """risk_fields of (base, sign) HOLD hits; an alarm of a read sign decides its base."""
    read = pr.read_signs(endpoint, hits)
    alarm = (read > 0).any(axis=1)
    invalid = (read == monitor.INVALID).any(axis=1) & ~alarm
    return risk_fields(len(read), int(alarm.sum()), int(invalid.sum()))


def base_values(case, endpoint, hits):
    """f28.base_values with NaN in every metric, useful loss included, for an invalid base."""
    invalid = (pr.read_signs(endpoint, hits) == monitor.INVALID).any(axis=1)
    return {metric: np.where(invalid, np.nan, values)
            for metric, values in f28.base_values(case, endpoint, hits).items()}


def arm_fields(case, endpoint, hits):
    """f28.arm_fields with the useful loss withheld beside an invalid path, and its interval."""
    useful = base_values(case, endpoint, hits)[f28.USEFUL_LOSS]
    found = b03.contrast(f28.USEFUL_LOSS, useful, np.zeros(len(useful)))
    return {**f28.arm_fields(case, endpoint, hits), "useful_loss": found.get("delta"),
            **{f"useful_loss_{end}": found.get(end) for end in ("se", "lo95", "hi95")}}


def shared_fields(seal, record):
    """Provenance, clock and keys of every row of one stage."""
    stage, source = record["stage"], seal.body["lineage"]["source"]
    key = f28.KEYS[stage]
    return {
        "schema": SCHEMA, "contract_sha256": CONTRACT_SHA256, "seal_sha256": seal.sha256,
        "hold_sha256": record.get("hold_sha256"), "code_commit": record["code_commit"],
        **{name: source[name] for name in b02.SOURCE}, "role": stage,
        "generator_role": key.role, "first_replicate": key.first, "n_base": key.n_base,
        **f28.CLOCK, "nuisance_first_tick": ONSET + 1, "loss_cap": monitor.LOSS_CAP,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED}


def event(stage, endpoint):
    """Name, rank and reading of one endpoint."""
    return {"endpoint": endpoint, "endpoint_rank": f28.ENDPOINTS[endpoint],
            "reading": pr.READINGS[stage, endpoint]}


def side(seal, track, endpoint, stratum, codes):
    """Arm, lineage, memory and sealed cutoffs of one track; codes is {view: digest}."""
    cut, arm = seal.cuts[track][endpoint], pc.ARMS[track.arm]
    return {
        **track._asdict(), **arm._asdict(), "center": pc.CENTERS[arm.component],
        "state_sha256": seal.body["lineage"]["views"][arm.view]["state_sha256"],
        "transform_sha256": seal.body["transforms"][track.arm], "codes_sha256": codes[arm.view],
        "windows": " ".join(map(str, b03.WINDOWS[track.detector])),
        **{f"memory_{name}": value for name, value in f28.MEMORY[track.detector].items()},
        "boundary": cut.boundary, "stratum_boundary": cut.stratum_boundaries[stratum],
        "binding_strata": " ".join(cut.binding), "rank_level": cut.rank_level,
        "n_rank_base": cut.n_base}


def hold_table(seal, record, hits):
    """One attained-risk row for every track, endpoint and condition."""
    shared, rows = shared_fields(seal, record), []
    for (track, endpoint), stratum in product(ARMS, b01.STRATA):
        cohort = record["cohorts"][stratum]
        rows.append({
            **shared, **event(HOLD, endpoint), "condition": stratum,
            "input_sha256": cohort["input_sha256"],
            **side(seal, track, endpoint, stratum, cohort["codes_sha256"]),
            **null_risk(endpoint, hits[track, endpoint, stratum])})
    return pd.DataFrame(rows)


def alt_table(seal, record, hits, risks):
    """ARM rows of every track, then CONTRAST rows of every pair; no row is filtered."""
    shared = shared_fields(seal, record)

    def place(endpoint, cell):
        """Endpoint, episode and condition of one row."""
        case, stratum = cell
        return {**shared, **event(ALT, endpoint), "case": case.name,
                "case_rank": f28.case_role(case), "target_first_tick": case.first,
                "target_last_tick": case.last, "n_changed": case.n_changed, "condition": stratum,
                "input_sha256": record["cohorts"][b15.label(cell)]["input_sha256"]}

    def arm(track, endpoint, cell):
        """Side of one track with its attained HOLD risk."""
        codes = record["cohorts"][b15.label(cell)]["codes_sha256"]
        return {**side(seal, track, endpoint, cell[1], codes), **risks[track, endpoint, cell[1]]}

    rows = [{**place(endpoint, cell), "record": r0.ARM, **arm(track, endpoint, cell),
             **arm_fields(cell[0], endpoint, hits[track, endpoint, cell])}
            for (track, endpoint), cell in product(ARMS, f28.CELLS)]
    for pair, endpoint, cell in product(f28.PAIRS, f28.ENDPOINTS, f28.CELLS):
        left, right = (arm(track, endpoint, cell) for track in pair)
        values, reference = (base_values(cell[0], endpoint, hits[track, endpoint, cell])
                             for track in pair)
        row = {**place(endpoint, cell), "record": r0.CONTRAST, **left,
               **{f"reference_{name}": value for name, value in right.items()},
               "dim_matched": left["width"] == right["width"]}
        rows.extend({**row, "metric": metric,
                     **b03.contrast(metric, values[metric], reference[metric])}
                    for metric in f28.METRICS)
    return pd.DataFrame(rows)


def read_table(args, record):
    """Published table that this approved record names by digest."""
    name = f"{record['stage']}.csv"
    data = (args.results / name).read_bytes()
    l12._match(f"{name} sha256", e0._sha256(data), record["csv_sha256"])
    return pd.read_csv(io.BytesIO(data), float_precision="round_trip")


def read_hold(args, seal):
    """(record, {(track, endpoint, stratum): risk fields}) of the approved HOLD of this seal."""
    record, risks = read_record(args, HOLD, args.hold_sha256), {}
    l12._match("HOLD seal_sha256", record["seal_sha256"], seal.sha256)
    check_cohorts(HOLD, record["cohorts"])
    table, names = read_table(args, record), ["arm", "detector", "endpoint", "condition"]
    places = [(*arm, stratum) for arm, stratum in product(ARMS, b01.STRATA)]
    l12._match("HOLD rows", [tuple(row) for row in table[names].to_numpy()],
               [(*track, endpoint, stratum) for track, endpoint, stratum in places])
    for place, row in zip(places, table.to_dict("records")):
        found = risk_fields(*(int(row[name]) for name in COUNTS))
        attained = None if pd.isna(row["attained_risk"]) else row["attained_risk"]
        l12._match(f"HOLD {' '.join(place[0])} {place[1]} {place[2]} risk",
                   (row["risk_n_base"], row["boundary"], attained),
                   (f28.KEYS[HOLD].n_base, seal.cuts[place[0]][place[1]].boundary,
                    found["attained_risk"]))
        risks[place] = found
    return record, risks


def make_record(args, stage, seal, cohorts, hits, **extra):
    """Published JSON content of one outcome stage, without its table."""
    return b03._plain({
        "schema": SCHEMA, "stage": stage, "contract_sha256": CONTRACT_SHA256,
        "seal_sha256": seal.sha256, **extra, "code_commit": args.code_commit, "cohorts": cohorts,
        "first_hits_sha256": reconstruction.array_sha256(hits)})


def hits_file(args, stage):
    """Private array of the first hits of one stage."""
    return args.private_root / f"{stage}-first-hits.npy".lower()


def publish(args, record, hits, table):
    """Save the private hits, then publish the table and last the record that names it."""
    stage = record["stage"]
    np.save(hits_file(args, stage), hits)
    digest = e0.publish(table, args.results / f"{stage}.csv")
    write_record(args, {**record, "csv": f"{stage}.csv", "csv_sha256": digest,
                        "rows": len(table)})


def write_record(args, record):
    """Write one JSON file once and print the digest that its approval must quote."""
    output = args.results / f"{record['stage']}.json"
    b03.write_seal(record, output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())}")


def check_replay(args, record, hits, table):
    """Raise unless the rescored hits and table are the recorded ones."""
    stage = record["stage"]
    stored = np.load(hits_file(args, stage), allow_pickle=False)
    for name, array in (("stored", stored), ("replayed", hits)):
        l12._match(f"{stage} {name} first hits", reconstruction.array_sha256(array),
                   record["first_hits_sha256"])
    again = pd.read_csv(io.StringIO(table.to_csv(index=False)), float_precision="round_trip")
    _agree(f"{stage} table", again.equals(read_table(args, record)), True)
    print(f"{stage} replayed rows={len(table)}")


def run_cal(args):
    """Draw CAL after the published gates, and seal every cutoff."""
    dev = read_published(args.published)
    check_closed(args, *STAGES)
    lineage, fits = load_norm(args.norm_root, dev)
    encoders = load_encoders(args, lineage, dev["cohorts"][NORM])
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    caches, cohorts = draw_nulls(args, encoders, CAL, lineage)
    cuts = cut_rows(f28.rank_tracks(caches, fits))
    read_cuts(cuts)
    write_record(args, {
        "schema": SCHEMA, "stage": CAL, "design": design(), "code_commit": args.code_commit,
        "lineage": lineage, "norm": dev["cohorts"][NORM], "transforms": dev["transforms"],
        "cohorts": cohorts, "cuts": cuts})


def run_hold(args):
    """Draw and score HOLD after the approved seal."""
    seal, fits = reopen(args)
    check_closed(args, HOLD, ALT)
    encoders = load_encoders(args, seal.body["lineage"], seal.body["norm"])
    caches, cohorts = draw_nulls(args, encoders, HOLD, seal.body["lineage"])
    hits = read_nulls(caches, fits, seal.cuts)
    stacked = stack(hits, b01.STRATA)
    record = make_record(args, HOLD, seal, cohorts, stacked)
    publish(args, record, stacked, hold_table(seal, record, hits))


def run_alt(args):
    """Draw and score ALT after the approved seal and the approved HOLD."""
    seal, fits = reopen(args)
    _, risks = read_hold(args, seal)
    check_closed(args, ALT)
    encoders = load_encoders(args, seal.body["lineage"], seal.body["norm"])
    source = encode_cells(encoders, args.private_root / "alt")
    hits, cells = read_episodes(source, fits, seal.cuts)
    stacked = stack(hits, f28.CELLS)
    record = make_record(args, ALT, seal, cells, stacked, hold_sha256=args.hold_sha256,
                         target_sha256=risk._json_sha256(asdict(encoders.source.target)))
    publish(args, record, stacked, alt_table(seal, record, hits, risks))


def run_replay(args):
    """Rescore the private codes of every stage whose digest is given."""
    seal, fits = reopen(args)
    cal = open_role(args.private_root, CAL, seal.body["cohorts"])
    _agree("CAL cuts", cut_rows(f28.rank_tracks(cal, fits)), seal.body["cuts"])
    print(f"CAL replayed cuts={len(ARMS)}")
    if args.hold_sha256 is None:
        return
    record, risks = read_hold(args, seal)
    hits = read_nulls(open_role(args.private_root, HOLD, record["cohorts"]), fits, seal.cuts)
    check_replay(args, record, stack(hits, b01.STRATA), hold_table(seal, record, hits))
    if args.alt_sha256 is None:
        return
    record = read_record(args, ALT, args.alt_sha256)
    l12._match("ALT gates", (record["seal_sha256"], record["hold_sha256"]),
               (seal.sha256, args.hold_sha256))
    source = stored_cells(args.private_root / "alt", record["cohorts"])
    hits, cells = read_episodes(source, fits, seal.cuts)
    _agree("ALT cells", b03._plain(cells), record["cohorts"])
    check_replay(args, record, stack(hits, f28.CELLS), alt_table(seal, record, hits, risks))


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    runs = {"cal": run_cal, "hold": run_hold, "alt": run_alt, "replay": run_replay}
    parser = argparse.ArgumentParser(description="F28-L03 staged CAL, HOLD and ALT outcomes")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in runs:
        options = stages.add_parser(stage)
        paths = {"--published": "directory of the published CONTRACT.json and DEV.json",
                 "--norm-root": "DEV cache root, of which only norm-clean is read",
                 "--private-root": "local directory of codes and first hits, outside --results",
                 "--results": "existing directory of the published files"}
        if stage != "replay":
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory",
                          "--lineage-root": "B03 cache root, of which only norm is read"})
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        if stage != "cal":
            options.add_argument("--seal-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of CAL.json")
        if stage in ("alt", "replay"):
            options.add_argument("--hold-sha256", type=pc._digest, required=stage == "alt",
                                 help="approved file SHA-256 of HOLD.json")
        if stage == "replay":
            options.add_argument("--alt-sha256", type=pc._digest,
                                 help="published file SHA-256 of ALT.json")
    args, started = parser.parse_args(argv), time.perf_counter()
    private, results = args.private_root.resolve(), args.results.resolve()
    if results in (private, *private.parents):
        parser.error("--private-root must be outside --results")
    if args.stage == "replay" and args.alt_sha256 and not args.hold_sha256:
        parser.error("--alt-sha256 needs --hold-sha256")
    runs[args.stage](args)
    print(f"stage={args.stage} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

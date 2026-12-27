"""F28-L03-K: odd codes and useful alarms before the end of a short W101 episode.

CLI: python -m experiments.dec27_l4_f28_l03 STAGE [...]
    contract  --output JSON: every fixed choice; nothing is loaded or drawn
    dev       --source-csv CSV --checkpoint-dir DIR --lineage-root DIR --cache-root DIR
              --device cuda:0 --code-commit SHA --output CSV --receipt JSON: the DEV witness
Exit status is 0 for a complete stage. Any mismatch raises and publishes no table. Nothing is
trained, selected or overwritten.

Roles: KEYS holds the generator role, first replicate and number of independent bases of every
logical role. DEV nulls draw DIAG keys, and DEV episodes ALT keys inside the DEV band. CAL, HOLD
and ALT are declared but closed: a function refuses them unless its caller passes the opened
roles, which an outcome module may do only after it has checked the seal and then HOLD.

Pairing: signs, conditions, arms and cases of one role share their bases. An odd pair is
(g(x) - g(-x)) / 2 and its negative, from real encodings of x and -x. Its center is exactly zero,
known from the symmetry of the synthetic null and not estimated.

Clock: every track is scored from tick 65 through 375, ranked by its maximum over all 375 ticks
and never restarted. scan takes no case, onset, offset or condition, so events enter only the
reading of finished first hits. The adjacent 64-tick windows join at tick 128, all others at 65.

Endpoints: ORIENTATION_PLUS, the primary one, ranks and reads sign +1 alone. BASE_ANY, the
historical secondary one, ranks the larger sign of a base and averages both signs of an episode.
Each has its own composite cutoff, the larger of its two condition cutoffs.

Outcomes: a first hit is a prealarm before the onset, useful from the onset through the last
changed tick, and late after that. n_full_horizon counts any alarm within 375 ticks, the event of
attained_risk. mean_loss is the B15 loss, capped at 125 from the onset, which ignores the offset
and so credits some late hits. useful_loss charges 125 to every path without a useful hit.
mean_delay is conditional on a useful hit.

Reading: one world, conditional on the fits and cutoffs. Rows share bases and are dependent.
Widths 4 and 8 are unmatched. The DEV table checks this code and is no evidence about an arm.
"""
import argparse
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, MEAN, NORM, ONSET, TICKS)
from experiments.masked_night_reconstruction import JEPA

SCHEMA, DESIGN = "F28_L03_V1", "ODD_CODES_IN_SHORT_EPISODES"
WITNESS = "DEV_WITNESS_NOT_EVIDENCE"
DEV_RANK, DEV_RISK, DEV_EPISODE = "DEV_RANK", "DEV_RISK", "DEV_EPISODE"
# Generator role, first replicate and number of independent bases of each logical role.
KEYS = {
    NORM: b01.Key(NORM, 4400000, 32), DEV_RANK: b01.Key(DIAG, 4401000, 40),
    DEV_RISK: b01.Key(DIAG, 4401100, 8), DEV_EPISODE: b01.Key(ALT, 4401200, 4),
    CAL: b01.Key(CAL, 4410000, 512), HOLD: b01.Key(HOLD, 4420000, 1024),
    ALT: b01.Key(ALT, 4430000, 128)}
OPEN = (NORM, DEV_RANK, DEV_RISK, DEV_EPISODE)
RANKED, AUDITED = (DEV_RANK, CAL), (DEV_RISK, HOLD)
PAGE, BANK = kernels.DIAGONAL, monitor.MEAN_BANK
ARMS = (
    "RAW_JEPA8", "ODD_JEPA8", "RAW_RECONSTRUCTION8", "ODD_RECONSTRUCTION8", "ODD_SHUFFLED_JEPA8",
    "RAW_PCA4", "RAW_PCA8")
CASES = tuple(b15.Case(f"EPISODE_{first}_{ticks}", first, ticks)
              for first, ticks in product((126, 189), (32, 64, 125)))
PRIMARY_DURATIONS, TWIN = (32, 64), b15.Case("NULL_TWIN", 1, 0)
CELLS = tuple(product(CASES, b01.STRATA))
ENDPOINTS = {pc.PLUS: "PRIMARY", pc.BASE_ANY: "SECONDARY_HISTORICAL"}
USEFUL_LOSS, START = "USEFUL_LOSS", monitor.FIRST_TICK - 1
METRICS = (b15.BEFORE_OFFSET, USEFUL_LOSS, r0.LOSS, r0.PREALARM)
CLOCK = {"first_score_tick": monitor.FIRST_TICK, "last_score_tick": TICKS,
         "null_horizon_ticks": TICKS, "clock_restart": "NONE"}
# Largest row windows behind one score; the Page state also carries every earlier increment.
MEMORY = {
    PAGE: {"mean_rows": max(kernels.WINDOWS), "variance_rows": kernels.MEMORY,
           "accumulator": "PAGE_SINCE_FIRST_SCORE_TICK"},
    BANK: {"mean_rows": 2 * max(monitor.WIDTHS), "variance_rows": 0, "accumulator": "NONE"}}


class Cohort(NamedTuple):
    """One null cohort in the form that the B01 writer takes."""
    role: str
    stratum: str

    @property
    def key(self):
        """Generator role, first replicate and number of bases."""
        return KEYS[self.role]

    @property
    def target(self):
        """A null cohort has no target."""
        return b01.NO_TARGET


class Track(NamedTuple):
    """One B-PARITY-2 arm read by one accepted detector."""
    arm: str
    detector: str

    @property
    def view(self):
        """Frozen view whose stored codes this track reads."""
        return pc.ARMS[self.arm].view


class Encoders(NamedTuple):
    """The four frozen views, and the B15 source of world 101."""
    views: dict
    source: b15.Source


TRACKS = (*(Track(arm, PAGE) for arm in ARMS), *(Track(arm, BANK) for arm in ARMS[:2]))
# Each contrasted track with its reference; only the JEPA pair has the adjacent windows.
PAIRS = (
    (Track("ODD_JEPA8", PAGE), Track("RAW_JEPA8", PAGE)),
    (Track("ODD_RECONSTRUCTION8", PAGE), Track("RAW_RECONSTRUCTION8", PAGE)),
    (Track("ODD_JEPA8", PAGE), Track("ODD_SHUFFLED_JEPA8", PAGE)),
    (Track("RAW_PCA4", PAGE), Track("RAW_PCA8", PAGE)),
    (Track("ODD_JEPA8", BANK), Track("RAW_JEPA8", BANK)),
    *((Track(arm, BANK), Track(arm, PAGE)) for arm in ARMS[:2]))


def contract():
    """Every fixed choice of the study, with the digests of the files behind it."""
    clocks = kernels.FIRST_TICK, monitor.FIRST_TICK, l12.HORIZON["first_score_tick"]
    l12._match("first score ticks", clocks, (CLOCK["first_score_tick"],) * 3)
    files = Path(__file__), Path(b15.__file__), Path(pr.__file__)
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "seed": e0.SEED, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "roles": {role: {
            "generator_role": key.role, "n_independent_bases": key.n_base,
            "replicates": [key.first, key.first + key.n_base],
            "state": "OPEN" if role in OPEN else "CLOSED_IN_THIS_STAGE"}
            for role, key in KEYS.items()},
        "strata": b01.STRATA, "nuisance_first_tick": ONSET + 1, "signs": b01.SIGNS,
        "target": MEAN, "kl_alt_null": b01.KL, "centers": pc.CENTERS,
        "arms": {arm: pc.ARMS[arm]._asdict() for arm in ARMS}, "tracks": TRACKS, "pairs": PAIRS,
        "windows": {name: b03.WINDOWS[name] for name in MEMORY}, "memory": MEMORY,
        "clock": CLOCK, "cases": [[*case, case.last, case_role(case)] for case in CASES],
        "endpoints": {name: [label, pc.ENDPOINTS[name]] for name, label in ENDPOINTS.items()},
        "alpha": pc.ALPHA, "policy": "COMPOSITE_WITHOUT_CONDITION_INPUT", "metrics": METRICS,
        "loss_cap": monitor.LOSS_CAP, "event_times_used_by": "OUTCOME_SCORING_ONLY",
        "sources": {**pc.design(pc.PRIMARY)["sources"], **{
            file.name: e0._sha256(file.read_bytes()) for file in files}}})


def case_role(case):
    """PRIMARY for both short durations, DIAGNOSTIC for the persistent 125 ticks."""
    return "PRIMARY" if case.n_changed in PRIMARY_DURATIONS else "DIAGNOSTIC"


def load_encoders(source_csv, checkpoint_dir, lineage_root, *, device):
    """Encoders whose verified states are those of the accepted B03 NORM manifest."""
    lineage = b03._plain(b03.lineage(b03.read_manifest(lineage_root, "norm")))
    views, source = l24.load_views(source_csv, checkpoint_dir, device=device), b15.make_source()
    l12._match("init_id", views[JEPA].fields["init_id"], b01.UNIT.init_id)
    shared, identities = b01._lineage(views, source.world)
    arrays = {arm: {"array": f"{arm}.npy", **fields} for arm, fields in identities.items()}
    for part, value in b03._plain({"source": shared, "views": arrays}).items():
        l12._match(f"loaded {part}", value, lineage[part])
    return Encoders(views, source)


def check_role(role, allowed, use):
    """Raise unless this role is open for this use."""
    if role not in allowed:
        raise ValueError(f"{role} is closed for {use} here")


def encode_null(encoders, role, root, code_commit, *, opened=OPEN):
    """{stratum: b02.Cache} of one null role, written by B01 and checked after reading."""
    check_role(role, opened, "drawing")
    caches = {}
    for stratum in (CLEAN,) if role == NORM else b01.STRATA:
        name = f"{role}-{stratum}".lower()
        manifest = b01.write_cohort(
            encoders.views, Cohort(role, stratum), Path(root) / name,
            world=encoders.source.world, code_commit=code_commit)
        caches[stratum] = b03.open_arrays(root, name, manifest)
    parity.check_finite(caches.values())
    clean = caches[CLEAN].manifest
    for stratum, (manifest, _) in caches.items():
        for field in ("base_range", "prefix_sha256"):
            l12._match(f"{role} {stratum} {field}", manifest[field], clean[field])
        for view in b03.VIEWS:
            found = [side["views"][view]["prefix_codes_sha256"] for side in (manifest, clean)]
            l12._match(f"{role} {stratum} {view} prefix_codes_sha256", *found)
    return caches


def fit_arms(norm):
    """{arm: b02.Fit} from the codes of a NORM Cache; odd arms have a center of exactly zero."""
    l12._match("fitted role", norm.manifest["role"], NORM)
    return {arm: pc.fit_arm(arm, norm.arrays[pc.ARMS[arm].view]) for arm in ARMS}


def scan(track, fit, codes, read=np.asarray):
    """(base, sign, ...) values that read keeps of the scores of one track.

    codes are the stored pairs (base, sign, tick, 8) of its view, and each path is scored once.
    """
    odd, parts = pc.ARMS[track.arm].component == pc.ODD, []
    for start in range(0, len(codes), b03.CHUNK):
        paths = b03.map_paths(fit, pc.arm_codes(track.arm, codes[start:start + b03.CHUNK]))
        if odd and not np.array_equal(paths[1::2], -paths[::2]):
            raise ValueError(f"{track.arm} mapped codes are not exact negatives")
        scores = b03.score(track.detector, fit, paths)
        early, scored = scores[:, :START], scores[:, START:]
        if scores.shape[1] != TICKS or not np.isfinite(scored).all() or (early > 0.0).any():
            raise ValueError(f"{track} needs finite scores from tick {START + 1} to {TICKS} only")
        gap = float(np.abs(scored[::2] - scored[1::2]).max())
        if odd and not gap <= pc.REFLECTION_RTOL * float(scored.max()):
            raise ValueError(f"{track} scores differ between signs by {gap:.3g}")
        values = read(scores)
        parts.append(values.reshape(-1, len(b01.SIGNS), *values.shape[1:]))
    return np.concatenate(parts)


def _path_maxima(scores):
    return scores.max(axis=1)


def rank_tracks(caches, fits):
    """{track: {endpoint: composite Threshold}}, one maximum per base, condition and endpoint."""
    manifest = caches[CLEAN].manifest
    check_role(manifest["role"], RANKED, "ranking")
    cuts, bases = {}, np.arange(*manifest["base_range"])
    for track in TRACKS:
        maxima = {stratum: scan(track, fits[track.arm], cache.arrays[track.view], _path_maxima)
                  for stratum, cache in caches.items()}
        cuts[track] = pc.calibrate(maxima, bases)
    return cuts


def first_hits(scores, cuts):
    """{endpoint: (base, sign) first strict crossings} of one track, without any condition."""
    paths = scores.reshape(-1, TICKS)
    return {endpoint: monitor.first_alarms(paths, cuts[endpoint]).reshape(-1, len(b01.SIGNS))
            for endpoint in ENDPOINTS}


def null_risks(caches, fits, cuts):
    """{(track, endpoint, stratum): attained risk fields} of an independent null role."""
    role, risks = caches[CLEAN].manifest["role"], {}
    check_role(role, AUDITED, "risk")
    for track, (stratum, cache) in product(TRACKS, caches.items()):
        scores = scan(track, fits[track.arm], cache.arrays[track.view])
        for endpoint, hits in first_hits(scores, cuts[track]).items():
            # HOLD selects the accepted null reading, whatever role was drawn here.
            found = pr.arm_fields(HOLD, endpoint, hits)
            risks[track, endpoint, stratum] = {
                "risk_role": role, "risk_n_base": len(hits),
                "risk_n_alarm_base": found["n_alarm_base"], "attained_risk": found["hold_risk"]}
    return risks


def check_twin(cell, found, twin_cell, twin):
    """Equal leading ticks, if rows, codes and scores agree wherever two cells must agree."""
    (codes, scores, digests), (twin_codes, twin_scores, twin_digests) = found, twin
    name, same = b15.label(cell), b15.same_rows(twin_cell, cell)
    lead = monitor._leading(same)
    for field in b15.DIGESTS:
        l12._match(f"{name} {field}", digests[field], twin_digests[field])
    for view, part in codes.items():
        if not np.array_equal(part[:, :, same], twin_codes[view][:, :, same]):
            raise ValueError(f"{name} {view} codes differ on equal rows")
    for track, part in scores.items():
        if not np.array_equal(part[..., :lead], twin_scores[track][..., :lead]):
            raise ValueError(f"{name} {track} scores differ before the first changed row")
    return lead


def audit_episodes(encoders, role, fits, cuts, *, opened=OPEN):
    """({(track, endpoint, cell): (base, sign) first hits}, cell identities) of one episode role.

    Every cell is checked against the null twin of its condition, and the twins with each other.
    """
    check_role(role, opened, "drawing")
    l12._match(f"{role} generator role", KEYS[role].role, ALT)
    hits, identities, twins = {}, {}, {}
    for stratum, case in product(b01.STRATA, (TWIN, *CASES)):
        cell, other = (case, stratum), CLEAN if case == TWIN else stratum
        codes, digests = b15.encode_cell(encoders, KEYS[role], cell)
        scores = {track: scan(track, fits[track.arm], codes[track.view]) for track in TRACKS}
        found = codes, scores, digests
        lead = check_twin(cell, found, (TWIN, other), twins.get(other, found))
        identities[b15.label(cell)] = {**digests, "equal_score_ticks": lead}
        if case == TWIN:
            twins[stratum] = found
            continue
        for track, part in scores.items():
            for endpoint, first in first_hits(part, cuts[track]).items():
                hits[track, endpoint, cell] = first
    return hits, identities


def base_values(case, endpoint, hits):
    """{metric: (base,) values} of the signs that one endpoint reads."""
    read = pr.read_signs(endpoint, hits)
    found = b15.outcomes(case, read)
    useful = np.where(found["before_offset"], found["loss"], float(monitor.LOSS_CAP))
    return {**b15.base_values(case, read), USEFUL_LOSS: useful.mean(axis=1)}


def arm_fields(case, endpoint, hits):
    """B15 counts, means and delay, beside the full-horizon alarms and the useful loss."""
    read = pr.read_signs(endpoint, hits)
    fields = b15.arm_fields(case, read)
    fields.update({f"n_full_horizon_{side}": int((read[:, column] > 0).sum())
                   for column, side in enumerate(b03.SIDES)})
    fields["useful_loss"] = float(base_values(case, endpoint, hits)[USEFUL_LOSS].mean())
    if endpoint == pc.PLUS:
        fields = {name: value for name, value in fields.items() if not name.endswith("_neg")}
    return fields


def build_table(shared, hits, cuts, risks):
    """ARM rows of every track, then CONTRAST rows of every pair; no row is filtered."""
    def place(endpoint, cell):
        """Endpoint, case and condition of one row."""
        case, stratum = cell
        return {**shared, "endpoint": endpoint, "endpoint_rank": ENDPOINTS[endpoint],
                "reading": pr.READINGS[ALT, endpoint], "case": case.name,
                "case_rank": case_role(case), "target_first_tick": case.first,
                "target_last_tick": case.last, "n_changed": case.n_changed, "condition": stratum}

    def side(track, endpoint, stratum):
        """Arm, cutoff and attained risk of one track."""
        cut = cuts[track][endpoint]
        return {**track._asdict(), **pc.ARMS[track.arm]._asdict(),
                "windows": " ".join(map(str, b03.WINDOWS[track.detector])),
                "boundary": cut.boundary, "binding_strata": " ".join(cut.binding),
                "rank_level": cut.rank_level, "n_rank_base": cut.n_base,
                **risks[track, endpoint, stratum]}

    rows = [{**place(endpoint, cell), "record": r0.ARM, **side(track, endpoint, cell[1]),
             **arm_fields(cell[0], endpoint, hits[track, endpoint, cell])}
            for track, endpoint, cell in product(TRACKS, ENDPOINTS, CELLS)]
    for pair, endpoint, cell in product(PAIRS, ENDPOINTS, CELLS):
        left, right = (side(track, endpoint, cell[1]) for track in pair)
        values, reference = (base_values(cell[0], endpoint, hits[track, endpoint, cell])
                             for track in pair)
        row = {**place(endpoint, cell), "record": r0.CONTRAST, **left,
               **{f"reference_{name}": value for name, value in right.items()},
               "dim_matched": left["width"] == right["width"]}
        rows.extend({**row, "metric": metric,
                     **b03.contrast(metric, values[metric], reference[metric])}
                    for metric in METRICS)
    return pd.DataFrame(rows)


def witness(encoders, root, code_commit, digest):
    """(DEV table, receipt) from one pass through every function that an outcome run needs."""
    caches = {role: encode_null(encoders, role, root, code_commit) for role in OPEN[:3]}
    fits = fit_arms(caches[NORM][CLEAN])
    cuts = rank_tracks(caches[DEV_RANK], fits)
    risks = null_risks(caches[DEV_RISK], fits, cuts)
    hits, episodes = audit_episodes(encoders, DEV_EPISODE, fits, cuts)
    key = KEYS[DEV_EPISODE]
    shared = {
        "schema": SCHEMA, "scope": WITNESS, "contract_sha256": digest, "code_commit": code_commit,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        **CLOCK, "role": DEV_EPISODE, "generator_role": key.role,
        "first_replicate": key.first, "n_base": key.n_base}
    receipt = b03._plain({
        "schema": SCHEMA, "scope": WITNESS, "contract_sha256": digest, "code_commit": code_commit,
        "cohorts": {role: {stratum: pc.identity(cache.manifest) for stratum, cache in part.items()}
                    for role, part in caches.items()},
        "transforms": {arm: b02.transform_sha256(fit, b02.DIAGONAL) for arm, fit in fits.items()},
        "cuts": [{**track._asdict(), "endpoint": endpoint, "cut": asdict(cut)}
                 for track, part in cuts.items() for endpoint, cut in part.items()],
        "episodes": {"generator": key._asdict(), "cells": episodes}})
    return build_table(shared, hits, cuts, risks), receipt


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="F28-L03 contract and DEV witness")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("contract").add_argument(
        "--output", type=Path, required=True, help="new JSON file of the contract")
    options = stages.add_parser("dev")
    for flag, text in (
            ("--source-csv", "original L05 table"), ("--checkpoint-dir", "private L13 directory"),
            ("--lineage-root", "B03 cache root, of which only norm/READY.json is read"),
            ("--cache-root", "existing local directory for the new cohorts"),
            ("--output", "new DEV table"), ("--receipt", "new DEV receipt")):
        options.add_argument(flag, type=Path, required=True, help=text)
    options.add_argument("--device", required=True, help="cuda:0")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    args, started = parser.parse_args(argv), time.perf_counter()
    e0._check_new(args.output)
    fixed = contract()
    digest = risk._json_sha256(fixed)
    if args.stage == "contract":
        b03.write_seal({**fixed, "contract_sha256": digest}, args.output)
    else:
        if args.cache_root.resolve() == args.lineage_root.resolve():
            parser.error("--cache-root must differ from the B03 root")
        if args.output.resolve() == args.receipt.resolve():
            parser.error("--output and --receipt must differ")
        e0._check_new(args.receipt)
        encoders = load_encoders(
            args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)
        table, receipt = witness(encoders, args.cache_root, args.code_commit, digest)
        published = e0.publish(table, args.output)
        b03.write_seal({**receipt, "csv": args.output.name, "csv_sha256": published}, args.receipt)
        print(f"{WITNESS} rows={len(table)} csv_sha256={published}")
    print(f"contract_sha256={digest} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

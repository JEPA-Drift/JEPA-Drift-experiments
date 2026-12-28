"""R29-L06: two locked odd versus tangent contrasts on a fixed grid of nominal risks.

CLI: python -m experiments.dec28_l4_frontier STAGE
    synthetic  toy views in the toy world through every stage; nothing is kept
    lock       --output JSON: every fixed choice, on the CPU; no NORM, CAL, HOLD or ALT row
    dev        RUN: all stages at the small DEV keys, after a causal witness
    final      RUN --dev-run JSON: NORM and CAL, the frozen cuts, HOLD, then ALT, in one call
RUN is --lock JSON --lock-sha256 HEX --source-csv CSV --checkpoint-dir DIR --tangents NPZ
--device cuda:0 --code-commit SHA --results-dir DIR --private-dir DIR, with two new directories.
The --dev-run file is the RUN.json of stage dev under the same lock and on the same device, and
its projected time of the final job must be within LIMIT_SECONDS. Exit status is 0 for a complete
run, which writes RUN.json last. Any mismatch raises. Nothing is trained, selected or overwritten.

Contrasts: ODD minus TANGENT at width 8, for JEPA as the primary mechanism and for RECONSTRUCTION
as the matched comparison. Codes, centers, NORM scales, Page score, episode and outcomes are those
of R29-L02, whose functions are used as published. Only these two fits are encoded.

Selection: SELECTION names the evidence behind the two contrasts. The R29-L02 final values were
public before this lock and set no arm, level or threshold. F28-L02 keeps its promotion statuses,
since an absolute nominal risk is another question than its one-point allowance against raw codes.

Levels: one CAL pass gives every cut. At each level an arm takes the larger of its two strict
condition ranks, without a condition input. 0.05 is primary and 0.025 secondary. 0.01 and 0.10
only describe the frontier. No level, arm or cut is chosen from HOLD or ALT.

Order: CAL.json is written and ranked again from the stored maxima before a HOLD row is drawn,
and HOLD.json is read back before an ALT row is drawn.

Reading: one world and initialization, conditional on the fits, NORM and CAL. Every row shows the
attained HOLD risk of both conditions and their maximum. Levels share all paths, so their rows
are dependent, and intervals are pointwise. mean_delay is conditional on a useful hit, so it has
no paired contrast. Unequal attained risks leave an equal-risk ordering open.
"""
import argparse
import json
import resource
import tempfile
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path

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
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, WORK = "R29_L06_FRONTIER_V1", "R29-L06"
DESIGN = "TWO_ODD_VERSUS_TANGENT_CONTRASTS_ON_ONE_NOMINAL_RISK_GRID"
BASE_FILE = tp.ROOT / "results" / "dec28_l4_r29_l02" / "LOCK.json"
BASE_LOCK = "267eda80e4b11014f0bfff27d014b73f415f24e4ed036c4dfe60312621ba6369"
VIEWS = (JEPA, RECONSTRUCTION)
PAIRS = {
    ("ODD_JEPA8", "TANGENT_JEPA8"): "PRIMARY_MECHANISM",
    ("ODD_RECONSTRUCTION8", "TANGENT_RECONSTRUCTION8"): "MATCHED_NON_JEPA"}
ARMS = {name: tp.ARMS[name] for pair in PAIRS for name in pair}
PRIMARY, SECONDARY, DESCRIPTIVE = "PRIMARY", "SECONDARY", "DESCRIPTIVE"
LEVELS = {0.01: DESCRIPTIVE, 0.025: SECONDARY, 0.05: PRIMARY, 0.10: DESCRIPTIVE}
BAND, LIMIT_SECONDS = range(4980000, 4990000), 3600.0
SCOPES = {**tp.SCOPES, tp.FINAL: "TWO_LOCKED_CONTRASTS_IN_ONE_WORLD_AND_ONE_INITIALIZATION"}
EVIDENCE = (
    "dec28_l4_r29_l01/REPORT.md", "dec28_l4_r29_l01/TANGENT_DIAGNOSTICS.csv",
    "dec28_l4_f28_l14/REPORT.md")
SELECTION = {
    "rule": "TWO_CONTRASTS_FIXED_AT_ADMISSION",
    "jepa_question": "PRESPECIFIED_ODD_VERSUS_TANGENT_OF_THE_SAME_FROZEN_ENCODER",
    "r29_l01": "DEV_GEOMETRY_ONLY",
    "f28": "HISTORICAL_MATCHED_NEURAL_AND_CAL_PANEL_SENSITIVITY",
    "r29_l02": "IMPLEMENTATION_TANGENT_LINEAGE_AND_RUNTIME_ONLY",
    "r29_l02_final_values": "PUBLIC_BEFORE_THIS_LOCK_AND_NOT_USED_FOR_ARMS_LEVELS_OR_CUTS",
    "f28_l02": "PROMOTION_STATUSES_UNCHANGED",
    "question": "ABSOLUTE_NOMINAL_RISK_NOT_THE_RAW_RELATIVE_ONE_POINT_ALLOWANCE",
    "r29_i07": "NO_ACCEPTED_ARTIFACT_R29_L02_AGGREGATION_USED",
    "final_selection": "NO_LEVEL_ARM_OR_CUT_FROM_HOLD_OR_ALT"}
REUSED = (
    "stage_order", "retuning", "reuse", "conditions", "nuisance_first_tick", "kl_alt_null",
    "episode", "normalization", "geometry", "metrics", "loss_caps", "detector", "windows",
    "clock", "endpoint", "policy", "crossing", "cost_scope", "tangent", "versions")
PLANS = {
    tp.FINAL: ic.Plan(tp.FINAL, b01.UNIT.world_id, {
        NORM: b01.Key(NORM, 4980000, 32), CAL: b01.Key(CAL, 4981000, 2048),
        HOLD: b01.Key(HOLD, 4984000, 4096), ALT: b01.Key(ALT, 4988500, 256)}),
    tp.DEV: ic.Plan(tp.DEV, b01.UNIT.world_id, {
        NORM: b01.Key(NORM, 4980100, 32), CAL: b01.Key(DIAG, 4980200, 128),
        HOLD: b01.Key(DIAG, 4980400, 32), ALT: b01.Key(ALT, 4980500, 32),
        tp.WITNESS: b01.Key(ALT, 4980600, 2)}),
    tp.SYNTHETIC: ic.Plan(tp.SYNTHETIC, e0.SMOKE.world_id, {
        NORM: b01.Key(NORM, 4989000, 4), CAL: b01.Key(DIAG, 4989100, 128),
        HOLD: b01.Key(DIAG, 4989300, 8), ALT: b01.Key(ALT, 4989400, 6),
        tp.WITNESS: b01.Key(ALT, 4989500, 2)})}


def check_domains():
    """Raise if two roles of any plans share a replicate or one leaves the band."""
    used = [base for plan in PLANS.values() for key in plan.keys.values()
            for base in range(key.first, key.first + key.n_base)]
    if len(set(used)) < len(used) or not set(used) <= set(BAND):
        raise ValueError("R29-L06 roles share a replicate or leave their band")


def rank_of(n_base, alpha):
    """Strict rank from the top of n_base CAL maxima at one level."""
    return round(audit_metrics.rank_boundary(np.arange(n_base), alpha)[1] * (n_base + 1))


def make_lock(ready):
    """Every choice fixed before a final row; common fields are those of the R29-L02 lock."""
    check_domains()
    shared, source = tp.make_lock(ready), Path(__file__)
    body = b03._plain({
        "schema": SCHEMA, "work_item": WORK, "design": DESIGN, "scopes": SCOPES,
        "status": "LOCKED_BEFORE_NORM_CAL_HOLD_AND_ALT", "selection": SELECTION,
        "evidence_sha256": {name: e0._sha256((tp.ROOT / "results" / name).read_bytes())
                            for name in EVIDENCE},
        "base_lock_sha256": shared["lock_sha256"],
        "roles": {plan.name: {role: ic.identity(key, plan.world_id, TICKS)
                              for role, key in plan.keys.items()} for plan in PLANS.values()},
        "band": [BAND.start, BAND.stop], **{name: shared[name] for name in REUSED},
        "arms": {name: shared["arms"][name] for name in ARMS},
        "encoders": {view: shared["encoders"][view] for view in VIEWS},
        "pairs": [[*pair, pair_role] for pair, pair_role in PAIRS.items()],
        "levels": list(LEVELS.items()), "cal_passes": 1,
        "ranks": {plan.name: [rank_of(plan.keys[CAL].n_base, alpha) for alpha in LEVELS]
                  for plan in PLANS.values()},
        "profile_limit_seconds": LIMIT_SECONDS,
        "sources": {**shared["sources"], source.name: e0._sha256(source.read_bytes())}})
    return {**body, "lock_sha256": risk._json_sha256(body)}


def check_base(ready):
    """F28-L01 encoder lineage, if this code still gives the whole published R29-L02 lock."""
    lineage = tp.check_parent(ready)
    tp.read_lock(BASE_FILE, BASE_LOCK, ready)
    return lineage


def read_lock(path, digest, ready):
    """Raise unless the published lock has this digest and this code gives it again."""
    lock, expected = json.loads(Path(path).read_text()), make_lock(ready)
    l12._match("published lock sha256", lock.get("lock_sha256"), digest)
    for name in dict.fromkeys((*expected, *lock)):
        l12._match(f"lock {name}", lock.get(name), expected.get(name))


def check_profile(path, digest, device):
    """File digest of a complete DEV run of this lock whose projection is within the limit."""
    data = Path(path).read_bytes()
    run, expected = json.loads(data), {
        "schema": SCHEMA, "stage": tp.RUN, "plan": tp.DEV, "lock_sha256": digest,
        "status": COMPLETE, "device": device}
    for name, value in expected.items():
        l12._match(f"DEV run {name}", run.get(name), value)
    seconds = run["projected_final_seconds"]
    if not seconds <= LIMIT_SECONDS:
        raise ValueError(f"projected final job of {seconds:.0f} s exceeds {LIMIT_SECONDS:.0f} s")
    return e0._sha256(data)


def select(inputs):
    """Inputs of the two requested fits alone; no other view is encoded."""
    return tp.Inputs({view: inputs.views[view] for view in VIEWS},
                     {view: inputs.tangents[view] for view in VIEWS}, inputs.center)


def encode(inputs, rows):
    """({arm: (base, tick, 8) codes}, {view: largest code by column}) of raw paths."""
    stored, codes = ic.encode(inputs.views, rows, {tp.CENTER: inputs.center}), {}
    for name, (view, kind, _) in ARMS.items():
        if kind == tp.ODD:
            codes[name] = ic.odd(stored[view], 1)
        else:
            codes[name] = tg.tangent_codes(inputs.tangents[view], rows)
    return codes, {view: np.abs(part).max(axis=(0, 1, 2)) for view, part in stored.items()}


def prepare(plan, inputs, **identity):
    """tp.Job with one NORM fit per arm and the cost of one NORM batch; it draws NORM alone."""
    l12._match("encoded views", tuple(inputs.views), VIEWS)
    key, fits = plan.keys[NORM], {}
    rows = tp.draw(plan, NORM, CLEAN, range(key.first, key.first + key.n_base))
    codes, sizes = encode(inputs, rows)
    for name, arm in ARMS.items():
        fit = fits[name] = tg.fit_zero(codes[name], sizes[arm.view])
        if fit.status != COMPLETE or not fit.reference.active.all():
            raise ValueError(f"{name} has a constant column in NORM")
    norm = {**ic.identity(key, plan.world_id, TICKS), "condition": CLEAN,
            "input_sha256": array_sha256(rows),
            "transforms": {name: b02.transform_sha256(fit, b02.DIAGONAL)
                           for name, fit in fits.items()}}
    cost = tp.measure_cost(inputs, rows.reshape(-1, OBS_DIM)[:b01.ENCODE_ROWS])
    return tp.Job(plan, inputs, fits, b03._plain(norm), cost, **identity)


def stream(job, role, read):
    """tp.Found of one role, with the values that read(arm, scores) keeps of every path.

    Both conditions have equal rows through tick 125 and must have equal scores there.
    """
    key = job.plan.keys[role]
    bases = range(key.first, key.first + key.n_base)
    digests = {condition: b01._stream_digest((key.n_base, TICKS, OBS_DIM))
               for condition in b01.STRATA}
    parts, sample = {place: [] for place in product(ARMS, b01.STRATA)}, {}
    for start in range(0, key.n_base, b03.CHUNK):
        prefix = {}
        for condition in b01.STRATA:
            rows = tp.draw(job.plan, role, condition, bases[start:start + b03.CHUNK])
            digests[condition].update(rows.tobytes())
            codes = encode(job.inputs, rows)[0]
            for name, fit in job.fits.items():
                scores = tp.score(name, fit, codes[name])
                early = prefix.setdefault(name, scores[:, :ONSET])
                if not np.array_equal(scores[:, :ONSET], early, equal_nan=True):
                    raise ValueError(f"{role} {name} scores differ before the first changed row")
                parts[name, condition].append(read(name, scores))
                sample.setdefault((name, condition), (codes[name][:tp.SAMPLE], scores[:tp.SAMPLE]))
    return tp.Found({place: np.concatenate(part) for place, part in parts.items()},
                    {condition: digest.hexdigest() for condition, digest in digests.items()},
                    sample)


def witness(job):
    """Equal leading ticks by condition, if an episode agrees with its null twin on equal rows."""
    key, leads = job.plan.keys[tp.WITNESS], {}
    bases = range(key.first, key.first + key.n_base)
    for condition in b01.STRATA:
        same = b15.same_rows((tp.CASE, condition), (f28.TWIN, condition))
        lead = leads[condition] = monitor._leading(same)
        episode, twin = (
            encode(job.inputs, tp.draw(job.plan, tp.WITNESS, condition, bases, case))[0]
            for case in (tp.CASE, f28.TWIN))
        for name, fit in job.fits.items():
            scores = [tp.score(name, fit, codes[name])[:, :lead] for codes in (episode, twin)]
            if not (np.array_equal(episode[name][:, same], twin[name][:, same])
                    and np.array_equal(*scores)):
                raise ValueError(f"{condition} {name} reads rows outside its own past")
    return leads


def write_record(job, stage, body):
    """Write one published JSON file once; returns its file digest."""
    path = job.results / f"{stage}.json"
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "work_item": WORK, "stage": stage, "plan": job.plan.name,
        "scope": SCOPES[job.plan.name], "lock_sha256": job.lock_sha256,
        "code_commit": job.code_commit, **body}), path)
    digest = e0._sha256(path.read_bytes())
    print(f"{job.plan.name} {path.name} sha256={digest}", flush=True)
    return digest


def read_record(job, stage, digest):
    """Content of one published JSON file of this run, if its file digest is the given one."""
    data = (job.results / f"{stage}.json").read_bytes()
    l12._match(f"{stage}.json sha256", e0._sha256(data), digest)
    body, names = json.loads(data), ("schema", "stage", "plan", "lock_sha256")
    l12._match(f"{stage}.json identity", [body[name] for name in names],
               [SCHEMA, stage, job.plan.name, job.lock_sha256])
    return body


def rank_cuts(plan, maxima):
    """{(level, arm): composite Threshold} of every level from one set of CAL maxima."""
    key, cuts = plan.keys[CAL], {}
    bases = np.arange(key.first, key.first + key.n_base)
    for alpha, name in product(LEVELS, ARMS):
        own = {condition: maxima[name, condition] for condition in b01.STRATA}
        cut = cuts[alpha, name] = monitor.calibrate(own, bases, role=CAL, alpha=alpha)
        if not min(cut.stratum_boundaries.values()) > 0.0:
            raise ValueError(f"{name} needs a positive CAL cut at level {alpha}")
    return cuts


def cut_rows(cuts):
    """Rows of CAL.json, with both condition ranks behind every composite cut."""
    return b03._plain([
        {"alpha": alpha, "level_role": LEVELS[alpha], "arm": name,
         "rank": rank_of(cut.n_base, alpha), "cut": asdict(cut)}
        for (alpha, name), cut in cuts.items()])


def read_cuts(job, digest):
    """Cuts of CAL.json, if its stored maxima, ranked again, give every one of them."""
    body, path = read_record(job, CAL, digest), job.private / f"{CAL}.npz"
    l12._match("CAL NORM", body["norm"], job.norm)
    l12._match("CAL maxima sha256", e0._sha256(path.read_bytes()), body["private_sha256"])
    with np.load(path, allow_pickle=False) as stored:
        maxima = {(name, condition): stored[f"{name}-{condition}-values"]
                  for name, condition in product(ARMS, b01.STRATA)}
    cuts = rank_cuts(job.plan, maxima)
    f28r._agree("CAL cuts", body["cuts"], cut_rows(cuts))
    return cuts


def run_cal(job):
    """Rank every level on one CAL pass, write the cuts and verify them; returns the digest."""
    found = stream(job, CAL, b03._maxima)
    cuts = rank_cuts(job.plan, found.values)
    digest = write_record(job, CAL, {
        "norm": job.norm, "cohort": tp.cohort(job, CAL, found), "cost": job.cost,
        "cost_scope": tp.COST_SCOPE, "private_sha256": tp.save_private(job, CAL, found),
        "cuts": cut_rows(cuts)})
    l12._match("cuts read back", read_cuts(job, digest), cuts)
    return digest


def _hits(cuts, name, scores):
    return np.stack(
        [monitor.first_alarms(scores, cuts[alpha, name]) for alpha in LEVELS], axis=1)


def run_hold(job, cal):
    """Score HOLD once at every cut of CAL.json and publish the risks; returns the digest."""
    cuts = read_cuts(job, cal)
    found = stream(job, HOLD, partial(_hits, cuts))
    risks = {(alpha, *place): tp.alarm_fields(hits[:, column])
             for column, alpha in enumerate(LEVELS) for place, hits in found.values.items()}
    table = build_table(job, HOLD, found, cuts, risks, cal_sha256=cal)
    private = tp.save_private(job, HOLD, found)
    return write_record(job, HOLD, {
        "cal_sha256": cal, "cohort": tp.cohort(job, HOLD, found), "private_sha256": private,
        "csv_sha256": e0.publish(table, job.results / f"{HOLD}.csv"), "rows": len(table),
        "risks": [{"alpha": alpha, "arm": name, "condition": condition, **fields}
                  for (alpha, name, condition), fields in risks.items()]})


def run_alt(job, cal, hold):
    """(file digest, table) of ALT at the cuts of CAL.json, beside the risks of HOLD.json."""
    cuts, record = read_cuts(job, cal), read_record(job, HOLD, hold)
    l12._match("HOLD cal_sha256", record["cal_sha256"], cal)
    risks = {(row.pop("alpha"), row.pop("arm"), row.pop("condition")): row
             for row in record["risks"]}
    l12._match("HOLD places", list(risks), list(product(LEVELS, ARMS, b01.STRATA)))
    found = stream(job, ALT, partial(_hits, cuts))
    table = build_table(job, ALT, found, cuts, risks, cal_sha256=cal, hold_sha256=hold)
    private = tp.save_private(job, ALT, found)
    return write_record(job, ALT, {
        "cal_sha256": cal, "hold_sha256": hold, "cohort": tp.cohort(job, ALT, found),
        "target_sha256": risk._json_sha256(asdict(tg.target_shift(job.plan)[0])),
        "private_sha256": private, "rows": len(table),
        "csv_sha256": e0.publish(table, job.results / f"{ALT}.csv")}), table


def risk_fields(hits):
    """Attained-risk counts of HOLD first hits with the interval of the risk over bases."""
    alarms = tp.alarm_values(hits)[r0.ALARM]
    found = b03.contrast(b03.ALARM_ANY, alarms, np.zeros(len(alarms)))
    return {**tp.alarm_fields(hits),
            **{f"attained_risk_{end}": found.get(end) for end in ("se", "lo95", "hi95")}}


def side(job, cuts, risks, alpha, name):
    """R29-L02 side fields of one arm at one level, with the larger of its two HOLD risks."""
    own = {(name, condition): risks[alpha, name, condition] for condition in cr.TAGS}
    fields = tp.side(job, {name: cuts[alpha, name]}, own, name)
    both = [fields[f"hold_risk_{tag}"] for tag in cr.TAGS.values()]
    return {**fields, "hold_risk_max": None if None in both else max(both)}


def build_table(job, role, found, cuts, risks, **provenance):
    """ARM and CONTRAST rows of every level and condition; no row is filtered or ranked."""
    key, n_cal, rows = job.plan.keys[role], job.plan.keys[CAL].n_base, []
    read, describe = tp.base_values, tp.arm_fields
    if role == HOLD:
        read, describe = tp.alarm_values, risk_fields
    shared = {
        "schema": SCHEMA, "plan": job.plan.name, "scope": SCOPES[job.plan.name],
        "lock_sha256": job.lock_sha256, "code_commit": job.code_commit, **provenance,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "detector": tp.PAGE, "endpoint": pc.PLUS, "reading": pr.READINGS[role, pc.PLUS],
        **f28.CLOCK, "cost_scope": tp.COST_SCOPE, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}
    if role == ALT:
        shared.update(target_first_tick=tp.CASE.first, target_last_tick=tp.CASE.last)
    for (column, alpha), condition in product(enumerate(LEVELS), b01.STRATA):
        place = {**shared, "alpha": alpha, "level_role": LEVELS[alpha],
                 "rank": rank_of(n_cal, alpha), "n_cal": n_cal, "condition": condition}
        sides = {name: side(job, cuts, risks, alpha, name) for name in ARMS}
        hits = {name: found.values[name, condition][:, column] for name in ARMS}
        rows.extend({**place, "record": r0.ARM, **sides[name], **describe(hits[name])}
                    for name in ARMS)
        for (left, right), pair_role in PAIRS.items():
            row = {**place, "record": r0.CONTRAST, "pair_role": pair_role, **sides[left],
                   **{f"reference_{name}": value for name, value in sides[right].items()}}
            rows.extend({**row, **fields}
                        for fields in tp.contrast_fields(read, hits[left], hits[right]))
    return pd.DataFrame(rows)


def project(plan, usage):
    """Seconds of the final job from the setup and the time per base of a DEV run."""
    # ponytail: linear in bases, measure a larger DEV run if the final roles grow
    final, stages = PLANS[tp.FINAL].keys, usage["stage_seconds"]
    return usage["seconds"] - sum(stages.values()) + sum(
        seconds * final[stage].n_base / plan.keys[stage].n_base
        for stage, seconds in stages.items())


def run_job(plan, inputs, *, results, private, dev_run=None, **identity):
    """Run every stage of one plan in its fixed order; returns the ALT table."""
    started = time.perf_counter()
    results.mkdir()
    private.mkdir(mode=0o700)
    (private / ".gitignore").write_text("*\n")
    job = prepare(plan, inputs, results=results, private=private, **identity)
    leads = witness(job) if tp.WITNESS in plan.keys else None
    marks = [time.perf_counter()]
    cal = run_cal(job)
    marks.append(time.perf_counter())
    hold = run_hold(job, cal)
    marks.append(time.perf_counter())
    alt, table = run_alt(job, cal, hold)
    marks.append(time.perf_counter())
    usage = {"seconds": marks[-1] - started,
             "stage_seconds": dict(zip((CAL, HOLD, ALT), np.diff(marks).tolist())),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if job.device.startswith("cuda") and torch.cuda.is_available():
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(job.device)
    write_record(job, tp.RUN, {
        "status": COMPLETE, "cal_sha256": cal, "hold_sha256": hold, "alt_sha256": alt,
        "device": job.device, "dev_run_sha256": dev_run, "witness_equal_ticks": leads,
        "usage": usage,
        "projected_final_seconds": project(plan, usage) if plan.name == tp.DEV else None,
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__}})
    return table


def report(table):
    """Print every contrast at the primary level beside the attained risks of both arms."""
    rows = table[(table["record"] == r0.CONTRAST) & (table["level_role"] == PRIMARY)]
    for row in rows.itertuples():
        print(f"alpha={row.alpha} {row.condition} {row.arm} minus {row.reference_arm} "
              f"{row.metric} delta={row.delta} lo95={row.lo95} hi95={row.hi95} hold_risk_clean="
              f"{row.hold_risk_clean}/{row.reference_hold_risk_clean} hold_risk_x2="
              f"{row.hold_risk_x2}/{row.reference_hold_risk_x2}")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="R29-L06 locked risk and loss frontier")
    stages = parser.add_subparsers(dest="stage", required=True)
    stages.add_parser("synthetic")
    stages.add_parser("lock").add_argument("--output", type=Path, required=True, help="new file")
    paths = {"--lock": "file of stage lock", "--source-csv": "L05 table",
             "--checkpoint-dir": "private L13 directory",
             "--tangents": "private R29-L01 array file",
             "--results-dir": "new directory of the small tables and records",
             "--private-dir": "new local directory of maxima, first hits and sample paths"}
    for stage in (tp.DEV, tp.FINAL):
        options = stages.add_parser(stage.lower())
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
        options.add_argument("--lock-sha256", type=pc._digest, required=True,
                             help="its published lock_sha256")
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
    options.add_argument("--dev-run", type=Path, required=True, help="RUN.json of stage dev")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    ready = tp.read_ready()
    if args.stage == "synthetic":
        digest = make_lock(ready)["lock_sha256"]
        with tempfile.TemporaryDirectory(prefix="r29-l06-") as folder:
            report(run_job(
                PLANS[tp.SYNTHETIC], select(tp.toy_inputs()), lock_sha256=digest,
                code_commit=tp.SYNTHETIC, device="cpu", results=Path(folder) / "results",
                private=Path(folder) / "private"))
    elif args.stage == "lock":
        e0._check_new(args.output)
        check_base(ready)
        lock = make_lock(ready)
        b03.write_seal(lock, args.output)
        digest = lock["lock_sha256"]
    else:
        tp.check_places(parser, args.results_dir, args.private_dir)
        digest, lineage = args.lock_sha256, check_base(ready)
        read_lock(args.lock, digest, ready)
        dev_run = None
        if args.stage == "final":
            dev_run = check_profile(args.dev_run, digest, args.device)
        inputs = select(tp.load_inputs(
            args.source_csv, args.checkpoint_dir, args.tangents, device=args.device,
            ready=ready, lineage=lineage))
        report(run_job(
            PLANS[args.stage.upper()], inputs, lock_sha256=digest, code_commit=args.code_commit,
            device=args.device, results=args.results_dir, private=args.private_dir,
            dev_run=dev_run))
    print(f"stage={args.stage} lock_sha256={digest}")
    print(f"torch={torch.__version__} numpy={np.__version__} "
          f"seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

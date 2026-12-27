"""C14 pilot: known-family against broad composite calibration of the C02 identity, diagonal and full LR-JS scores.

Question: does the calibration scope change the risk, the power or the order of three fixed scores on the same paths?
Scopes: KNOWN_FAMILY takes the larger CLEAN or QUARTER_X2 cutoff of the source family, BROAD the largest of all four
family-by-stratum cutoffs. The family is read by that lookup alone; it never reaches a score, nor does any truth.
Rows: every case is in the canonical units of one clean Gaussian FIT, GARCH-t7 rows included. C02 scores these rows
directly, without the FIT whitening map of IA-RISK, so neither the scores nor the keys are those of IA-RISK.
Modes: "profile" times DEV roles only. "final" needs that reviewed profile, its SHA-256, the same sizes and a ceiling,
and writes CALIBRATION, then the HOLD tables, before any ALT path is drawn. Nothing is selected on HOLD or ALT.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import math
import sys
import time
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import binding_stratum, endpoint, mean_interval
from experiments.dec26_ia_risk import target_columns
from experiments.ia_day_design import K20, RAW_FIXED, STREAMS, STRONG_J, describe, root_seed
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition_run import NULL_CELLS, TRUTH_ACCESS, declared_cells
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import (
    CONVENTIONS, GARCH_T7, GAUSSIAN, MEANING, latent_paths, make_worlds, realize)
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, day_counts, path_maxima)
from experiments.pca_info_direction_transfer import FIT_DAYS, first_hits
from jepadrift.monitors import bridge_scores
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, FAMILIES, STRATA = 2026122714, (GAUSSIAN, GARCH_T7), tuple(NULL_CELLS)
SIZES = MappingProxyType(dict(CAL=512, HOLD=1024, ALT=128))
LEVELS = (0.01, 0.025, 0.05)
ARMS = MappingProxyType({f"C02_{metric.upper()}": metric for metric in ("identity", "diagonal", "full")})
KNOWN, BROAD = "KNOWN_FAMILY", "BROAD"
SCOPES = MappingProxyType({KNOWN: "SOURCE_FAMILY_SELECTS_THE_CUTOFF_ONLY", BROAD: "NO_SOURCE_LABEL"})
DECISIONS = tuple(product(SCOPES, LEVELS))
OUTCOMES = MappingProxyType(dict(HOLD=("FALSE_ALARM",), ALT=("PREALARM", "USEFUL_RECALL", "CAPPED_LOSS")))
FIRST = MappingProxyType(dict(FALSE_ALARM="LOWEST", PREALARM="LOWEST", USEFUL_RECALL="HIGHEST", CAPPED_LOSS="LOWEST"))
SIGNS, CONTRAST = ("plus", "minus"), "BROAD_MINUS_KNOWN_FAMILY"
PROBES = MappingProxyType(dict(CAL="DEV_NULL", HOLD="DEV_NULL", ALT="DEV_ALT"))
PROBE_BATCHES, PROBE_CUTOFF = 4, 1.0
KEY_ROLES = ("FRAME", "FIT", "DEV_NULL", "DEV_ALT", *SIZES)
NULL_KEY = ("background", "stratum", "arm", "scope", "nominal_alpha")


class GateError(ValueError):
    """A final run without an approved profile of the same design, sizes and budget."""


def make_inputs(seed):
    """({family: World}, {stratum: Cell}); both families keep their noise but share the clean Gaussian FIT units."""
    worlds, declared = make_worlds(seed, K20), declared_cells(K20)
    fit = worlds[GAUSSIAN].fit
    return (MappingProxyType({family: replace(worlds[family], fit=fit) for family in FAMILIES}),
            MappingProxyType({stratum: declared[scenario] for stratum, scenario in NULL_CELLS.items()}))


def score_arms(rows):
    """{arm: (paths, days) C02 path} of canonical rows alone, hence a neutral centre and scale in the C02 call."""
    centre, scale = np.zeros(rows.shape[2]), np.ones(rows.shape[2])
    expected, paths = np.arange(1, rows.shape[1] + 1) >= SCORE_START, {}
    for arm, metric in ARMS.items():
        paths[arm], valid = bridge_scores.lr_js_scores(rows, centre=centre, scale=scale, metric=metric)
        if not (valid == expected).all():
            raise ValueError(f"{arm} must be valid exactly from day {SCORE_START}")
    return paths


def cohort(inputs, role, n, reduce, ledger):
    """({(family, stratum, arm): reduce(family, arm, path)}, {(family, stratum): J of each base}), bases last.

    Each arm scores a batch once; strata share the latent rows, and their drawing time is split between them.
    """
    (worlds, cells), size, parts, information = inputs, batch_size(role), {}, {}
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for family, world in worlds.items():
            clock = time.perf_counter()
            latent = latent_paths(world, role, bases)
            shared = (time.perf_counter() - clock) / len(cells)
            for stratum, cell in cells.items():
                clock = time.perf_counter()
                observed, truth = realize(world, cell, role, bases, latent)
                for arm, path in score_arms(observed.rows).items():
                    parts.setdefault((family, stratum, arm), []).append(reduce(family, arm, path))
                information.setdefault((family, stratum), []).append(truth.daily_j[:, -1])
                ledger.append(dict(
                    role=role, background=family, stratum=stratum, n_base=len(bases),
                    seconds=shared + time.perf_counter() - clock))
    return joined(parts), joined(information)


def maxima(family, arm, path):
    """(paths,) epoch maxima over days 65..375."""
    return path_maxima(path)


def hit_days(cuts, *signs):
    """Reducer to the (DECISIONS, *signs, bases) first strict hit days of one path block at both scopes."""
    def reduce(family, arm, path):
        days = first_hits(path, cuts[family, arm])
        return days.reshape(len(days), *signs, -1)
    return reduce


def composite(cal, family, arm, scope, alpha):
    """Read-only cut record: the largest strict cell cutoff of the scope, every cell fit and all tied binding cells."""
    members = product(FAMILIES if scope == BROAD else (family,), STRATA)
    fitted = {cell: strict_cutoff(cal[(*cell, arm)], alpha) for cell in members}
    _, binding = binding_stratum({cell: cutoff for cell, (cutoff, _) in fitted.items()})
    cutoff = fitted[binding[0]][0]
    return MappingProxyType(dict(
        scope=scope, applies_to="+".join(FAMILIES) if scope == BROAD else family, nominal_alpha=alpha, cutoff=cutoff,
        attainable=math.isfinite(cutoff), binding=tuple(binding), fitted=MappingProxyType(fitted)))


def freeze_cuts(cal):
    """Read-only {(family, arm): one record per scope and level, in DECISIONS order}; reads CAL maxima only."""
    return MappingProxyType({
        (family, arm): tuple(composite(cal, family, arm, scope, alpha) for scope, alpha in DECISIONS)
        for family, arm in product(FAMILIES, ARMS)})


def cut_columns(record):
    """Scope, level, cutoff and binding provenance columns of one cut record."""
    return dict(
        scope=record["scope"], family_access=SCOPES[record["scope"]], applies_to=record["applies_to"],
        nominal_alpha=record["nominal_alpha"], cutoff=record["cutoff"], attainable=record["attainable"],
        n_binding=len(record["binding"]), binding_cells=";".join("/".join(cell) for cell in record["binding"]))


def calibration_rows(cuts, cal):
    """One row per composite and member cell: its rank, own cutoff and CAL exceedances at both cutoffs."""
    composites = {(record["applies_to"], arm, record["nominal_alpha"]): record
                  for (_, arm), records in cuts.items() for record in records}
    return [dict(
        arm=arm, **cut_columns(record), cell_family=cell[0], cell_stratum=cell[1], n_cal=len(cal[(*cell, arm)]),
        cell_rank_k=rank, cell_cutoff=cutoff, cell_binding=cell in record["binding"],
        cell_events_own_cutoff=quiet_risk(cal[(*cell, arm)], cutoff)[0],
        cell_events_composite=quiet_risk(cal[(*cell, arm)], record["cutoff"])[0])
        for (_, arm, _), record in composites.items() for cell, (cutoff, rank) in record["fitted"].items()]


def path_outcomes(role, days):
    """{outcome: integer value per path}: any alarm on HOLD; early alarm, useful hit and capped loss on ALT."""
    category, loss = endpoint(days)
    if role == "HOLD":
        return dict(FALSE_ALARM=(days > 0).astype(int))
    return dict(
        PREALARM=(category == "PRE_ONSET").astype(int), USEFUL_RECALL=(category == "USEFUL").astype(int),
        CAPPED_LOSS=loss)


def base_means(values):
    """(bases,) values after averaging the signs of one base, if any."""
    return np.atleast_2d(values).mean(axis=0)


def by_scope(blocks):
    """(SCOPES, LEVELS, ...) view of hit days stored in DECISIONS order."""
    return blocks.reshape(len(SCOPES), len(LEVELS), *blocks.shape[1:])


def hold_rows(cuts, hold):
    """One HOLD row per family, stratum, arm, scope and level: false alarms, their denominator and Wilson bounds."""
    rows = []
    for (family, stratum, arm), blocks in hold.items():
        for record, days in zip(cuts[family, arm], blocks):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                background=family, stratum=stratum, arm=arm, **cut_columns(record), n_hold=n, false_alarms=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def alt_rows(cuts, hits, information, risk):
    """One ALT row per family, stratum, arm, scope and level: signed counts, base intervals, J and HOLD risk."""
    null, rows = {tuple(row[name] for name in NULL_KEY): row for row in risk}, []
    for (family, stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[family, arm], blocks):
            held = null[family, stratum, arm, record["scope"], record["nominal_alpha"]]
            (category, loss), values = endpoint(days), path_outcomes("ALT", days)
            useful = category == "USEFUL"
            rows.append(dict(
                background=family, stratum=stratum, arm=arm, **cut_columns(record), **target_columns(family, "ALT"),
                j_true_scale_mean=float(information[family, stratum].mean()), j_true_scale_access=TRUTH_ACCESS,
                hold_risk=held["risk"], hold_false_alarms=held["false_alarms"], n_hold=held["n_hold"],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_total_{sign}": int(signed.sum())
                   for outcome, group in values.items() for sign, signed in zip(SIGNS, group)},
                **{f"{outcome.lower()}_{name}": value for outcome, group in values.items()
                   for name, value in mean_interval(base_means(group)).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def scope_rows(role, cuts, hits):
    """Paired BROAD minus KNOWN_FAMILY effect of each arm on the same paths, per case, level and outcome."""
    rows = []
    for (family, stratum, arm), blocks in hits.items():
        cutoffs = np.reshape([record["cutoff"] for record in cuts[family, arm]], (len(SCOPES), -1))
        for a, (alpha, known, broad) in enumerate(zip(LEVELS, *by_scope(blocks))):
            reference = path_outcomes(role, known)
            for outcome, values in path_outcomes(role, broad).items():
                rows.append(dict(
                    cohort=role, background=family, stratum=stratum, arm=arm, nominal_alpha=alpha, contrast=CONTRAST,
                    outcome=outcome, n_base=known.shape[-1], n_paths=known.size, known_family_cutoff=cutoffs[0, a],
                    broad_cutoff=cutoffs[1, a], known_family_total=int(reference[outcome].sum()),
                    broad_total=int(values.sum()), paths_changed=int((known != broad).sum()),
                    **mean_interval(base_means(values - reference[outcome])), status="EXPLORATORY"))
    return rows


def ordering(totals, first):
    """Arms chained from first to last by integer total, with every tie kept as an equality."""
    values = sorted(set(totals.values()), reverse=first == "HIGHEST")
    return " > ".join(" = ".join(arm for arm in totals if totals[arm] == value) for value in values)


def ordering_rows(role, hits):
    """One row per case, level, outcome and scope with every arm total, the arm order and whether scopes agree."""
    rows = []
    for (family, stratum), (a, alpha) in product(dict.fromkeys(key[:2] for key in hits), enumerate(LEVELS)):
        blocks = {arm: by_scope(hits[family, stratum, arm])[:, a] for arm in ARMS}
        n_paths = next(iter(blocks.values()))[0].size
        for outcome in OUTCOMES[role]:
            totals = [{arm: int(path_outcomes(role, days[s])[outcome].sum()) for arm, days in blocks.items()}
                      for s in range(len(SCOPES))]
            orders = [ordering(group, FIRST[outcome]) for group in totals]
            rows += [dict(
                cohort=role, background=family, stratum=stratum, nominal_alpha=alpha, scope=scope,
                outcome=outcome, n_paths=n_paths, first_is=FIRST[outcome], ordering=order,
                same_order_in_both_scopes=orders[0] == orders[1],
                **{f"total_{arm.lower()}": total for arm, total in group.items()}, use="DESCRIPTIVE_NO_SELECTION")
                for scope, group, order in zip(SCOPES, totals, orders)]
    return rows


def file_digest(path):
    """SHA-256 of one file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def design(seed, sizes):
    """JSON-ready frozen plan of one seed and size choice, shared by both modes and checked by the gate."""
    cells = tuple(declared_cells(K20)[scenario] for scenario in NULL_CELLS.values())
    base = describe(seed, cells)
    roots = {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS} for role in KEY_ROLES}
    distinct = {root for group in roots.values() for root in group.values()}
    return dict(
        stage="IA_DEC27_C14_CALIBRATION_SCOPE", status="EXPLORATORY_PILOT", seed=seed, width=K20, sizes=dict(sizes),
        size_profile="PRESPECIFIED" if dict(sizes) == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        code={Path(path).name: file_digest(path) for path in (__file__, bridge_scores.__file__)},
        keys=dict(
            rule=base["key"], namespace=base["namespace"], codes=base["codes"], roots=roots,
            all_roots_distinct=len(distinct) == len(KEY_ROLES) * len(STREAMS),
            pairing="FAMILY, STRATUM, ARM, SCOPE AND SIGN ARE ABSENT FROM EVERY KEY; FAMILIES ARE NOT CONTRASTED"),
        families={family: dict(noise=CONVENTIONS[family], j_meaning=MEANING[family]) for family in FAMILIES},
        strata=dict(zip(NULL_CELLS, base["cells"])),
        fit=dict(
            days=FIT_DAYS, draw="ONE CLEAN GAUSSIAN FIT ON ITS OWN ROLE KEY, USED BY BOTH FAMILIES AND NEVER UPDATED",
            map="COORDINATE CENTRE AND SCALE ONLY; NO PCA, WHITENING OR CAUSAL RMS"),
        arms=dict(ARMS), score="C02 lr_js_scores ON CANONICAL ROWS ALONE, ONCE PER ARM AND PATH",
        target=dict(
            rule=RAW_FIXED, j=STRONG_J, first_day=ONSET, last_day=LENGTH, nuisance_first_day=ONSET,
            j_under_nuisance="THE SHIFT IS NOT RESCALED; ITS J UNDER THE TRUE SCALE IS REPORTED APART"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        loss=f"DAY - {ONSET - 1} ON DAYS {ONSET}..{USEFUL_LAST}, ELSE {LOSS_CAP}",
        calibration=dict(
            levels=LEVELS, scopes=dict(SCOPES), cells="FAMILY BY STRATUM, SAME N AND RANK RULE",
            rule="K = CEIL((N + 1)(1 - ALPHA)), K-TH SMALLEST CAL EPOCH MAXIMUM, ALARM IF SCORE > CUTOFF",
            composite="MAXIMUM CELL CUTOFF OF THE SCOPE; EVERY TIED BINDING CELL IS KEPT",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        profile=dict(roles=dict(PROBES), warmup_batches=1, probe_batches=PROBE_BATCHES, probe_cutoff=PROBE_CUTOFF),
        order="CAL, CALIBRATION, HOLD, HOLD TABLES, ALT, ALT TABLES, COST",
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE",
            paired="NORMAL 95 OVER BASES; ZERO WIDTH WHEN NO PATH CHANGES IS NOT CERTAINTY",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        selection="NONE; NO ARM, LEVEL OR CUTOFF IS CHOSEN OR INTERPOLATED FROM HOLD OR ALT",
        not_run=("IID_T7", "K97", "WEAK_J", "EQUAL_J", "FAMILY_CLASSIFIER", "RISK_MATCHING"))


def design_hash(seed, sizes):
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(seed, sizes), sort_keys=True).encode("utf-8")).hexdigest()


def planned_batches(role, n):
    """Batches of n bases in one role; both signs of an ALT base count as paths."""
    return -(-n // batch_size(role))


def profile_rows(inputs, seed, sizes, setup):
    """One projection per final role, family and stratum from DEV batches; no cutoff is fitted on DEV."""
    cuts = {key: (dict(cutoff=PROBE_CUTOFF),) * len(DECISIONS) for key in product(FAMILIES, ARMS)}
    rows, digest = [], design_hash(seed, sizes)
    for role, probe in PROBES.items():
        ledger, batches = [], planned_batches(role, sizes[role])
        signs, n = BATCH_PATHS // batch_size(role), (1 + PROBE_BATCHES) * batch_size(probe)
        cohort(inputs, probe, n, maxima if role == "CAL" else hit_days(cuts), ledger)
        for cell in product(FAMILIES, STRATA):
            warmup, *seconds = (item["seconds"] for item in ledger if (item["background"], item["stratum"]) == cell)
            per_batch = sum(seconds) / len(seconds)
            rows.append(dict(
                planned_role=role, probe_role=probe, background=cell[0], stratum=cell[1], planned_bases=sizes[role],
                signs_per_base=signs, planned_paths=signs * sizes[role], planned_batches=batches,
                probe_batches=len(seconds), warmup_seconds=warmup, seconds_per_batch=per_batch,
                projected_seconds=per_batch * batches))
    total = setup + sum(row["projected_seconds"] for row in rows)
    return [dict(row, setup_seconds=setup, plan_projected_seconds=total, design_hash=digest) for row in rows]


def reviewed_projection(path, digest, seed, sizes, ceiling):
    """Projected seconds of the reviewed PROFILE.csv; GateError if its bytes, plan, sizes or cost do not match."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the profile is missing or is not the reviewed file")
    table = pd.read_csv(path, float_precision="round_trip")
    if set(table.get("design_hash", ())) != {design_hash(seed, sizes)}:
        raise GateError("the reviewed profile has another design, code or size plan")
    projected = float(table["plan_projected_seconds"].iloc[0])
    if not projected <= ceiling:
        raise GateError(f"the projected {projected:.0f} s exceed the approved ceiling")
    return projected


def run_profile(seed, sizes, save):
    """Draw DEV roles only and save PROFILE."""
    start = time.perf_counter()
    inputs = make_inputs(seed)
    save("PROFILE", profile_rows(inputs, seed, sizes, time.perf_counter() - start))


def run_final(seed, sizes, save):
    """Save CALIBRATION before HOLD is drawn and every HOLD table before ALT is drawn."""
    inputs, ledger = make_inputs(seed), []
    cal, _ = cohort(inputs, "CAL", sizes["CAL"], maxima, ledger)
    cuts = freeze_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold, _ = cohort(inputs, "HOLD", sizes["HOLD"], hit_days(cuts), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    save("HOLD_SCOPE", scope_rows("HOLD", cuts, hold))
    save("HOLD_ORDERING", ordering_rows("HOLD", hold))
    hits, information = cohort(inputs, "ALT", sizes["ALT"], hit_days(cuts, len(SIGNS)), ledger)
    save("ALT", alt_rows(cuts, hits, information, risk))
    save("ALT_SCOPE", scope_rows("ALT", cuts, hits))
    save("ALT_ORDERING", ordering_rows("ALT", hits))
    cells = ["role", "background", "stratum"]
    save("COST", pd.DataFrame(ledger).groupby(cells, sort=False, as_index=False)[["n_base", "seconds"]].sum())


def main(argv=None):
    """Command-line entry point: a DEV-only profile, or the gated final roles, in a new directory."""
    parser = argparse.ArgumentParser(description="C14 calibration-scope pilot of the C02 LR-JS scores.")
    modes = parser.add_subparsers(dest="mode", required=True)
    profile = modes.add_parser("profile", help="time DEV roles and project the final plan")
    final = modes.add_parser("final", help="draw CAL, HOLD and ALT under a reviewed profile")
    for command in (profile, final):
        command.add_argument("--output", type=Path, required=True)
        for role, default in SIZES.items():
            options = dict(required=True) if command is final else dict(default=default)
            command.add_argument(f"--n-{role.lower()}", type=int, **options)
    final.add_argument("--reviewed-profile", type=Path, required=True, help="PROFILE.csv of the profile mode")
    final.add_argument("--profile-sha256", required=True, help="digest of the file that was reviewed")
    final.add_argument("--max-seconds", type=float, required=True, help="approved ceiling of its projection")
    args = parser.parse_args(argv)
    sizes, invocation = {role: getattr(args, f"n_{role.lower()}") for role in SIZES}, dict(mode=args.mode)
    if args.output.exists() or min(sizes.values()) < 2:
        parser.error("need a new output directory and at least two bases per role")
    if args.mode == "final":
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            projected = reviewed_projection(args.reviewed_profile, args.profile_sha256, SEED, sizes, args.max_seconds)
        except GateError as error:
            parser.error(str(error))
        invocation.update(
            profile_sha256=args.profile_sha256, projected_seconds=projected, max_seconds=args.max_seconds)
    args.output.mkdir(parents=True)
    record = dict(
        design(SEED, sizes), design_hash=design_hash(SEED, sizes), invocation=invocation, numpy=np.__version__)
    (args.output / "DESIGN.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    if args.mode == "final":
        run_final(SEED, sizes, save)
    else:
        run_profile(SEED, sizes, save)
        print(f"PROFILE sha256 {file_digest(args.output / 'PROFILE.csv')}", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

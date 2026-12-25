"""IA-day Q0: at most three DEV-frozen finalists and the raw LR-JS reference on one larger fresh cohort.

Stages: DEV and EVALUATION have separate seeds, so frame, FIT, NORM scales, cutoffs and paths are all drawn again.
Freeze: a nominee is kept only if it beats the reference in DEV on the cells it claims. SELECTION is saved before any
evaluation draw, and the evaluation receives finalist names only.
Order: NORM scales, CAL cutoffs, HOLD risk, then ALT; each table is saved before the next role is drawn.
Curves: the points of an arm are its CAL cutoffs at .01, .025 and .05, with HOLD risk per stratum beside recall. No
point is interpolated, and no arm, cutoff or cell is chosen on HOLD or ALT.
Access: arms read canonical rows and the frozen FIT of their background; supports, shifts, scales and J stay offline.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    ALT_ROLES, K20, K97, NORM_ROLE, STRONG_J, Observed, apply_method, daily_j, describe, root_seed)
from experiments.ia_day_joint import (
    BALANCED, DESIGNATED, JOINTS, MIN_NORM, TARGETS, market_paths, member_paths, norm_scales, strata_cells)
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, calibrate, spread
from experiments.ia_day_tail_transport import (
    CONVENTIONS, GARCH_T7, GAUSSIAN, MEANING, World, hit_days, latent_paths, make_worlds, realize)
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction_run import (
    BATCH_PATHS, ONSET, base_outcomes, cost_rows, day_counts, make_world, path_maxima, timed)
from experiments.pca_info_direction_run import World as Budget
from experiments.pca_info_direction_transfer import mixture_scan
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE, DEV_ALPHA, TIME_LIMIT = 2026123001, 0x5130, 0.05, 1200.0
SIZES = MappingProxyType(dict(n_norm=128, n_dev_null=128, n_dev_alt=32, n_cal=512, n_hold=1024, n_alt=256))
STAGE_ROLES = MappingProxyType({
    "DEV": ("FIT", "NORM", "DEV_NULL", "DEV_ALT"), "EVALUATION": ("FIT", "NORM", "CAL", "HOLD", "ALT")})
STAGES = DEV, EVALUATION = tuple(STAGE_ROLES)
MARKET, SPARSE = TARGETS
REFERENCE, RMS_ARM, FULL_MIX = "RAW_LR_JS", "PHYSICAL_RMS_LR_JS", "FULL_MIX"
CELLS = (
    *((GAUSSIAN, target, stratum) for target, stratum in product(TARGETS, NULL_CELLS)),
    *((GARCH_T7, SPARSE, stratum) for stratum in NULL_CELLS))
BACKGROUNDS = tuple(dict.fromkeys(background for background, _, _ in CELLS))
CLAIMS = MappingProxyType({
    BALANCED: tuple(cell for cell in CELLS if cell[1] == MARKET),
    RMS_ARM: tuple(cell for cell in CELLS if cell[0] == GARCH_T7),
    FULL_MIX: tuple(cell for cell in CELLS if cell[:2] == (GAUSSIAN, SPARSE))})
ARMS = MappingProxyType({
    REFERENCE: dict(role="FROZEN_REFERENCE", nominated_by="NONE"),
    BALANCED: dict(role="NOMINEE", nominated_by="C1"),
    RMS_ARM: dict(role="NOMINEE", nominated_by="P4"),
    FULL_MIX: dict(role="NOMINEE", nominated_by="D2")})
RULE = "DEV CAPPED LOSS MINUS REFERENCE, AVERAGED OVER CLAIMED CELLS, IS < 0 WITH ATTAINABLE CUTOFFS"
UNMATCHED = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"


@dataclass(frozen=True)
class Setup:
    """One background in one stage: its generator world, the frozen method state and a timing ledger."""
    world: World
    operators: Operators
    budget: Budget
    scales: MappingProxyType
    ledger: list


def stage_seed(seed, stage):
    """128-bit seed of one stage, apart from the other stage and from every earlier IA-day stream."""
    words = np.random.SeedSequence([seed, NAMESPACE, STAGES.index(stage) + 1]).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def make_setups(seed, stage, width):
    """{background: Setup} of one stage with unit bank scales, to be replaced by its NORM scales."""
    root, unit = stage_seed(seed, stage), MappingProxyType(dict.fromkeys(JOINTS[DESIGNATED], 1.0))
    worlds = make_worlds(root, width)
    return {name: Setup(worlds[name], fit_operators(worlds[name].fit), make_world(root, width), unit, [])
            for name in BACKGROUNDS}


def member_path(member, setup, rows, fit):
    """(paths, LENGTH) path of one unscaled bank member of the C1 joint."""
    return member_paths(setup.operators, Observed(rows, fit), NORM_ROLE, [], (member,))[member]


def balanced_path(setup, rows, fit):
    """(paths, LENGTH) maximum of the market and residual members, each in units of its frozen NORM scale."""
    return np.maximum.reduce([member_path(member, setup, rows, fit) / scale
                              for member, scale in setup.scales.items()])


def mixture_path(setup, rows, fit):
    """(paths, LENGTH) full mixture over every FIT-whitened axis; it uses no mask, support or information order."""
    if fit is not setup.operators.fit:
        raise ValueError("operators were fitted on another FIT")
    return mixture_scan(setup.budget, setup.operators.transform("STATIC_G0", rows)[0])


SCORERS = MappingProxyType({
    REFERENCE: lambda setup, rows, fit: setup.operators.path("STATIC_G0", rows, fit),
    BALANCED: balanced_path,
    RMS_ARM: lambda setup, rows, fit: setup.operators.path("DYNAMIC_G0", rows, fit),
    FULL_MIX: mixture_path,
    **{member: partial(member_path, member) for member in JOINTS[DESIGNATED]}})


def score(setup, observed, arms, role):
    """{arm: (paths, LENGTH) path} of the named arms on the same observed rows and FIT."""
    paths = {}
    for arm in arms:
        with timed(setup.ledger, observed.rows.shape[2], role, arm, len(observed.rows)):
            paths[arm] = apply_method(partial(SCORERS[arm], setup), observed)
    return paths


def batches(setup, role, n):
    """Yield (stratum, Observed, Truth) over bounded batches of n bases; strata share the latent rows of a base."""
    world, signs = setup.world, 2 if role in ALT_ROLES else 1
    cells, size = strata_cells(world.width), BATCH_PATHS // signs
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        with timed(setup.ledger, world.width, role, "SOURCE", len(cells) * signs * len(bases)):
            latent = latent_paths(world, role, bases)
            drawn = [(stratum, *realize(world, cell, role, bases, latent)) for stratum, cell in cells.items()]
        yield from drawn


def null_cohort(setup, role, n, arms, reduce):
    """{(stratum, arm): reduce(arm, path), bases last}; every arm and stratum shares every base."""
    parts = {}
    for stratum, observed, _ in batches(setup, role, n):
        for arm, path in score(setup, observed, arms, role).items():
            parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def alt_cohort(setup, role, n, arms, cuts):
    """({(cell, arm): hit days (alphas, 2 signs, n)}, {cell: (n,) Gaussian J under D Sigma D}) of one background."""
    world, cells, hits, information = setup.world, strata_cells(setup.world.width), {}, {}
    for stratum, observed, truth in batches(setup, role, n):
        for cell in (cell for cell in CELLS if (cell[0], cell[2]) == (world.background, stratum)):
            delivered, delta = observed, truth.delta
            if cell[1] == MARKET:
                delivered, delta = market_paths(world, cells[stratum], observed, truth)
            information.setdefault(cell, []).append(daily_j(world.population, delta, truth.scale)[:, ONSET - 1])
            for arm, path in score(setup, delivered, arms, role).items():
                days = hit_days(cuts, arm, path).reshape(-1, 2, len(truth.bases))
                hits.setdefault((cell, arm), []).append(days)
    return ({key: np.concatenate(values, axis=-1) for key, values in hits.items()},
            {cell: np.concatenate(values) for cell, values in information.items()})


def epoch_maxima(arm, path):
    """Epoch maxima of one path as a reducer of null_cohort, which also passes the arm."""
    return path_maxima(path)


def frozen_cuts(maxima, arms):
    """Read-only {arm: cut records}, each record one strict cutoff that covers every null stratum."""
    return MappingProxyType({arm: calibrate({stratum: maxima[stratum, arm] for stratum in NULL_CELLS})
                             for arm in arms})


def with_norm_scales(setups, stage, n):
    """({background: Setup with its NORM scales}, rows) by the C1 rule on the NORM bases of this stage."""
    scaled, table = {}, []
    for background, setup in setups.items():
        scales, rows = norm_scales(null_cohort(setup, NORM_ROLE, n, JOINTS[DESIGNATED], epoch_maxima))
        scaled[background] = replace(setup, scales=scales)
        table += [dict(stage=stage, background=background, **row) for row in rows]
    return scaled, table


def labels(arm):
    """Identity columns of one arm."""
    return dict(arm=arm, **ARMS[arm])


def cell_columns(cell):
    """Identity columns of one cell."""
    return dict(zip(("background", "target", "stratum"), cell))


def dev_rows(setups, n_null, n_alt):
    """One DEV row per cell and nominee: its paired capped-loss change against the reference at DEV_ALPHA."""
    rows = []
    for setup in setups.values():
        fitted = frozen_cuts(null_cohort(setup, "DEV_NULL", n_null, tuple(ARMS), epoch_maxima), ARMS)
        cuts = {arm: [record for record in records if record["nominal_alpha"] == DEV_ALPHA]
                for arm, records in fitted.items()}
        hits, _ = alt_cohort(setup, "DEV_ALT", n_alt, tuple(ARMS), cuts)
        for cell, arm in product(dict.fromkeys(cell for cell, _ in hits), CLAIMS):
            loss, other = (base_outcomes(hits[cell, name][0])["CAPPED_LOSS"] for name in (arm, REFERENCE))
            (record,), (base,) = cuts[arm], cuts[REFERENCE]
            rows.append(dict(
                **cell_columns(cell), **labels(arm), reference=REFERENCE, claimed=cell in CLAIMS[arm],
                nominal_alpha=DEV_ALPHA, n_dev_null=n_null, cutoff=record["cutoff"], reference_cutoff=base["cutoff"],
                attainable=record["attainable"] and base["attainable"], n_base=len(loss),
                capped_loss=float(loss.mean()), reference_capped_loss=float(other.mean()),
                **{f"difference_{name}": value for name, value in mean_interval(loss - other).items()}))
    return rows


def select(rows):
    """One row per nominee; it is selected iff its mean DEV change over its claimed cells is strictly negative."""
    table = []
    for arm, cells in CLAIMS.items():
        claimed = [row for row in rows if row["arm"] == arm and row["claimed"]]
        change = float(np.mean([row["difference_estimate"] for row in claimed]))
        attainable = all(row["attainable"] for row in claimed)
        table.append(dict(
            **labels(arm), reference=REFERENCE, claimed_cells=";".join("/".join(cell) for cell in cells),
            nominal_alpha=DEV_ALPHA, mean_capped_loss_change=change, cutoffs_attainable=attainable,
            selected=attainable and change < 0.0, rule=RULE, status="DEV_ONLY"))
    return table


def calibration_rows(background, cuts, cal):
    """One CAL row per arm and alpha with its stratum cutoffs and the CAL exceedances of the binding cutoff."""
    return [dict(background=background, **labels(arm), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0] for stratum in NULL_CELLS})
        for arm, records in cuts.items() for record in records]


def hold_rows(background, cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in NULL_CELLS:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                background=background, **labels(arm), stratum=stratum, **{name: record[name] for name in CUT},
                n_hold=n, events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def hold_paired_rows(background, cuts, hold):
    """Discordant HOLD alarm counts of each finalist and the reference on the same bases, per stratum and alpha."""
    rows = []
    for arm, stratum in product((arm for arm in cuts if arm != REFERENCE), NULL_CELLS):
        for m, record in enumerate(cuts[arm]):
            own, other = (hold[stratum, name][m] > 0 for name in (arm, REFERENCE))
            rows.append(dict(
                background=background, stratum=stratum, arm=arm, reference=REFERENCE,
                nominal_alpha=record["nominal_alpha"], n_hold=len(own), both=int((own & other).sum()),
                arm_only=int((own & ~other).sum()), reference_only=int((~own & other).sum()),
                risk_difference=float(own.mean() - other.mean())))
    return rows


def outcome_rows(cuts, hits, information, risk):
    """One curve point per cell, arm and alpha: recall and capped loss beside the HOLD risk of every stratum."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (cell, arm), values in hits.items():
        for record, days in zip(cuts[arm], values):
            held = {stratum: null[arm, record["nominal_alpha"], stratum] for stratum in NULL_CELLS}
            matched, (category, loss) = held[cell[2]], endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **cell_columns(cell), **labels(arm), **{name: record[name] for name in CUT},
                raw_fixed_j=STRONG_J, **spread("j_under_d_sigma_d", information[cell]), j_meaning=MEANING[cell[0]],
                n_hold=matched["n_hold"], hold_events=matched["events"], hold_risk=matched["risk"],
                hold_wilson_lower=matched["wilson_lower"], hold_wilson_upper=matched["wilson_upper"],
                **{f"hold_risk_{stratum.lower()}": row["risk"] for stratum, row in held.items()},
                max_stratum_hold_risk=matched["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, base in base_outcomes(days).items()
                   for name, value in mean_interval(base).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base finalist-minus-reference differences at a common nominal alpha, signs averaged first."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for cell, arm in ((cell, arm) for cell, arm in hits if arm != REFERENCE):
        for m, record in enumerate(cuts[arm]):
            alpha = record["nominal_alpha"]
            values, reference = (base_outcomes(hits[cell, name][m]) for name in (arm, REFERENCE))
            rows += [dict(
                **cell_columns(cell), arm=arm, reference=REFERENCE, claimed=cell in CLAIMS[arm], nominal_alpha=alpha,
                attainable=record["attainable"], outcome=outcome, n_base=len(values[outcome]),
                **mean_interval(values[outcome] - reference[outcome]), arm_hold_risk=null[arm, alpha, cell[2]],
                reference_hold_risk=null[REFERENCE, alpha, cell[2]], comparison=UNMATCHED, status="EXPLORATORY")
                for outcome in values]
    return rows


def planned_paths(background, sizes):
    """Scored paths of both stages in one background, NORM counted as if every arm were scored on it."""
    nulls = 2 * sizes["n_norm"] + sizes["n_dev_null"] + sizes["n_cal"] + sizes["n_hold"]
    cells = sum(cell[0] == background for cell in CELLS)
    return len(NULL_CELLS) * nulls + 2 * cells * (sizes["n_dev_alt"] + sizes["n_alt"])


def profile_rows(setups, sizes, limit):
    """One row per background and suite from one timed DEV_NULL batch, with the projected seconds of the plan."""
    rows = []
    for background, setup in setups.items():
        probe, planned = replace(setup, ledger=[]), planned_paths(background, sizes)
        null_cohort(probe, "DEV_NULL", BATCH_PATHS, tuple(ARMS), epoch_maxima)
        rows += [dict(background=background, **row, planned_paths=planned,
                      projected_seconds=planned * row["seconds_per_path"]) for row in cost_rows(probe.ledger)]
    total = sum(row["projected_seconds"] for row in rows)
    return [dict(row, projected_total_seconds=total, limit_seconds=limit, within_limit=total <= limit) for row in rows]


def evaluate(setups, finalists, save, sizes):
    """Save each table of the frozen finalists and the reference as it completes; the arms never change here."""
    arms = (REFERENCE, *finalists)
    if BALANCED in arms:
        setups, rows = with_norm_scales(setups, EVALUATION, sizes["n_norm"])
        save("NORM", rows)
    cal = {name: null_cohort(setup, "CAL", sizes["n_cal"], arms, epoch_maxima) for name, setup in setups.items()}
    cuts = MappingProxyType({name: frozen_cuts(maxima, arms) for name, maxima in cal.items()})
    save("CALIBRATION", [row for name in cal for row in calibration_rows(name, cuts[name], cal[name])])
    hold = {name: null_cohort(setup, "HOLD", sizes["n_hold"], arms, partial(hit_days, cuts[name]))
            for name, setup in setups.items()}
    risk = {name: hold_rows(name, cuts[name], hold[name]) for name in hold}
    save("HOLD", [row for rows in risk.values() for row in rows])
    save("HOLD_PAIRED", [row for name in hold for row in hold_paired_rows(name, cuts[name], hold[name])])
    outcomes, paired = [], []
    for name, setup in setups.items():
        hits, information = alt_cohort(setup, "ALT", sizes["n_alt"], arms, cuts[name])
        outcomes += outcome_rows(cuts[name], hits, information, risk[name])
        paired += paired_rows(cuts[name], hits, risk[name])
    save("OUTCOMES", outcomes)
    save("PAIRED", paired)


def run_matrix(seed, width, save, sizes, limit=TIME_LIMIT, profile_only=False):
    """Run DEV, save the frozen selection, then evaluate it on a fresh source; return the status of the run."""
    stages = {DEV: make_setups(seed, DEV, width)}
    profile = profile_rows(stages[DEV], sizes, limit)
    save("PROFILE", profile)
    if profile_only or not profile[0]["within_limit"]:
        return "PROFILE_ONLY" if profile_only else "OVER_TIME_LIMIT"
    stages[DEV], norm = with_norm_scales(stages[DEV], DEV, sizes["n_norm"])
    save("DEV_NORM", norm)
    dev = dev_rows(stages[DEV], sizes["n_dev_null"], sizes["n_dev_alt"])
    save("DEV", dev)
    selection = select(dev)
    save("SELECTION", selection)
    finalists = tuple(row["arm"] for row in selection if row["selected"])
    if finalists:
        stages[EVALUATION] = make_setups(seed, EVALUATION, width)
        evaluate(stages[EVALUATION], finalists, save, sizes)
    save("COST", [dict(stage=stage, background=name, **row) for stage, setups in stages.items()
                  for name, setup in setups.items() for row in cost_rows(setup.ledger)])
    return "COMPLETE" if finalists else "NO_FINALIST"


def design_record(seed, width, sizes, limit):
    """JSON-ready plan of one run, written before any path is drawn."""
    cells, seeds = strata_cells(width), {stage: stage_seed(seed, stage) for stage in STAGES}
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_Q0_FINALISTS", status="EXPLORATORY", initial=cells["QUARTER_X2"].name, dimension=width,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", seconds_limit=limit,
        batch_paths=BATCH_PATHS, numpy=np.__version__, stage_namespace=NAMESPACE,
        role_roots={stage: {role: str(root_seed(seeds[stage], width, role, "NOISE")) for role in roles}
                    for stage, roles in STAGE_ROLES.items()},
        key="STAGE SEED = SEEDSEQUENCE([SEED, STAGE_NAMESPACE, STAGE]); IT REPLACES SEED IN THE P0 KEY OF EVERY ROLE",
        data=dict(base["data"], noise={name: CONVENTIONS[name] for name in BACKGROUNDS}),
        matrix=[cell_columns(cell) for cell in CELLS], arms={arm: labels(arm) for arm in ARMS},
        scores={
            REFERENCE: "LR_JS PAGE BANK ON STATIC G0 ROWS",
            BALANCED: "MAX OF PC1 AND RESIDUAL PAGE PATHS, EACH DIVIDED BY ITS NORM SCALE; ONE JOINT CUTOFF",
            RMS_ARM: "LR_JS PAGE BANK AFTER CAUSAL PHYSICAL RMS AND THE SAME STATIC G0 MAP",
            FULL_MIX: "GAUSSIAN MIXTURE OVER EVERY G0 AXIS; NO INFORMATION MASK"},
        selection=dict(
            alpha=DEV_ALPHA, rule=RULE,
            claims={arm: ["/".join(cell) for cell in claim] for arm, claim in CLAIMS.items()},
            reading="A POINT-ESTIMATE SCREEN, NOT A TEST; WITHOUT A FINALIST THE EVALUATION IS NOT DRAWN"),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE CUTOFF PER BACKGROUND, ARM AND ALPHA",
            curve="THREE CAL POINTS WITH HOLD RISK PER STRATUM; NO INTERPOLATION AND NO RISK MATCHING ON HOLD"),
        j=dict(raw_fixed=STRONG_J, rule="SHIFT SET TO J UNDER SIGMA; J UNDER D SIGMA D IS REPORTED",
               meaning={name: MEANING[name] for name in BACKGROUNDS}),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM, POINTWISE", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="FINALIST MINUS REFERENCE ON SHARED BASES AT A COMMON NOMINAL ALPHA; NO MULTIPLICITY CORRECTION",
            scope="CONDITIONAL ON ONE EVALUATION FRAME, ONE FIT PER BACKGROUND, THE NORM SCALES AND THE CUTOFFS"),
        nomination_caveat="D2 NOMINATED FULL_MIX AT K20 AND WEAK J; HERE IT IS TESTED AT STRONG J",
        not_run=("WEAK_J", "MARKET_UNDER_GARCH", "IID_T7", "OTHER_NUISANCES", "K239", "SEVERAL_FITS", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day DEV-frozen finalists on one fresh cohort.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimension", type=int, choices=(K20, K97), default=K97)
    parser.add_argument("--profile-only", action="store_true", help="time one DEV_NULL batch per background and stop")
    parser.add_argument("--max-seconds", type=float, default=TIME_LIMIT)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or not args.max_seconds > 0.0 or min(sizes.values()) < 1:
        parser.error("need a new output directory, seed >= 0, a positive limit and positive counts")
    if min(sizes["n_norm"], sizes["n_dev_null"]) < MIN_NORM or min(sizes["n_dev_alt"], sizes["n_alt"]) < 2:
        parser.error(f"need at least {MIN_NORM} NORM and DEV_NULL bases and two DEV_ALT and ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, args.dimension, sizes, args.max_seconds), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status = run_matrix(args.seed, args.dimension, save, sizes, args.max_seconds, args.profile_only)
    print(status, file=sys.stderr, flush=True)
    return int(status == "OVER_TIME_LIMIT")


if __name__ == "__main__":
    raise SystemExit(main())

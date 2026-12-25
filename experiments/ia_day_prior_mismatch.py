"""IA-day I2 runner: prior concentration and held-out mismatch of finite direction banks in known N(0, I) units.

Reading limits:
- Known-onset one-look results are a diagnostic apart from the causal scan; their risks cover different exposures.
- A MATCHED cell averages over the bank's own law and estimates mixture information. A mismatched cell gives a working
  gain that can be negative; it is neither mixture nor index information.
- Results hold for these named finite laws and one held-out draw. They give no minimax statement and no delay theorem.
- Held-out directions follow the generating law of the bank under another seed; only named oracles read them.
- One-look laws depend on the horizon and J through n J only, so one J with several horizons is enough.
- Cells share their noise bases, so they are dependent on each other.
"""
import argparse
import json
import math
import sys
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_information_run as ladder
from experiments import ia_day_prior_lr as kernel
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import ALPHAS, K97, STRONG_J
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv

SEED, HELD_OUT_SEED = 20261231, 20270101
WIDTH, J = K97, STRONG_J
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=256))
HORIZONS, PRIMARY_HORIZON = ladder.HORIZONS, 33
CORE_MASS, DISTINCT = 0.9, 1e-6
UNIFORM_64, UNIFORM_256, CONCENTRATED, HELD_OUT = "UNIFORM_64", "UNIFORM_256", "CONCENTRATED_256", "HELD_OUT_64"
BANKS = (UNIFORM_64, UNIFORM_256, CONCENTRATED)
TRUTHS = (*BANKS, HELD_OUT)
ENERGY, DIRECTION = "ENERGY", "KNOWN_DIRECTION"
ONE_LOOK, SCAN = "KNOWN_ONSET_ONE_LOOK", "SCANNED_ONSET_CAUSAL"
MATCHED, WRONG_WEIGHTS, WRONG_SUPPORT = "MATCHED", "MISMATCHED_WEIGHTS", "MISMATCHED_SUPPORT"
CELLS = MappingProxyType({
    **{(bank, bank): MATCHED for bank in BANKS}, (UNIFORM_256, CONCENTRATED): WRONG_WEIGHTS,
    **{(bank, HELD_OUT): WRONG_SUPPORT for bank in BANKS}})
CONTROLS = tuple((ENERGY, truth) for truth in TRUTHS)
ORACLES = ((HELD_OUT, HELD_OUT), *((DIRECTION, truth) for truth in TRUTHS))
SCAN_CELLS = tuple((bank, truth) for bank in (UNIFORM_64, UNIFORM_256) for truth in (bank, HELD_OUT))
RELATIONS = MappingProxyType({**CELLS, **dict.fromkeys(CONTROLS, "NO_PRIOR"), **dict.fromkeys(ORACLES, "ORACLE")})
HELD_OUT_ACCESS = (
    "ORACLE FOR THE HELD-OUT LAW: KNOWN ONSET, NULL GEOMETRY, J AND THE HELD-OUT DICTIONARY; "
    "NEVER THE REALIZED INDEX OR SHIFT")
ACCESS = MappingProxyType({
    **{(ONE_LOOK, bank): kernel.ACCESS["PRIOR_MIXTURE"] for bank in BANKS},
    **{(SCAN, bank): ladder.LADDER[ladder.SCAN]["access"] for bank in BANKS},
    (ONE_LOOK, ENERGY): kernel.ACCESS["ENERGY"], (ONE_LOOK, HELD_OUT): HELD_OUT_ACCESS,
    (ONE_LOOK, DIRECTION): kernel.ACCESS["KNOWN_DIRECTION"]})
READINGS = MappingProxyType({
    MATCHED: "AVERAGE OVER THE BANK'S OWN LAW; EMPIRICAL REFERENCE FOR THIS PRIOR ONLY",
    WRONG_WEIGHTS: "WORKING SCORE UNDER OTHER TRUE WEIGHTS ON THE SAME ATOMS; NOT MIXTURE INFORMATION",
    WRONG_SUPPORT: "WORKING SCORE ON DIRECTIONS ABSENT FROM THE BANK; NOT MIXTURE INFORMATION",
    "NO_PRIOR": "DIRECTION-FREE CONTROL",
    "ORACLE": "REFERENCE UNDER ITS OWN ACCESS ONLY; ITS GAP IS NOT ATTRIBUTED TO LEARNABLE INFORMATION"})
LAW, MONITOR, BOTH = "TRUE LAW ONLY; SAME MONITOR AND CUTOFF", "MONITOR ONLY; SAME TRUE LAW", "MONITOR AND TRUE LAW"
CONTRASTS = MappingProxyType({
    "MATCHED_256_MINUS_64": ((UNIFORM_256, UNIFORM_256), (UNIFORM_64, UNIFORM_64), BOTH),
    "MATCHED_CONCENTRATED_MINUS_UNIFORM_SAME_ATOMS": (
        (CONCENTRATED, CONCENTRATED), (UNIFORM_256, UNIFORM_256), BOTH),
    "WRONG_MINUS_RIGHT_WEIGHTS": ((UNIFORM_256, CONCENTRATED), (CONCENTRATED, CONCENTRATED), MONITOR),
    "HELD_OUT_256_MINUS_64": ((UNIFORM_256, HELD_OUT), (UNIFORM_64, HELD_OUT), MONITOR),
    **{f"HELD_OUT_MINUS_MATCHED_{bank}": ((bank, HELD_OUT), (bank, bank), LAW) for bank in BANKS},
    **{f"HELD_OUT_{bank}_MINUS_ENERGY": ((bank, HELD_OUT), (ENERGY, HELD_OUT), MONITOR) for bank in BANKS}})
SCOPE = "NAMED FINITE LAWS AND ONE HELD-OUT DRAW; NO MINIMAX CLAIM, NO UNKNOWN-SUPPORT GUARANTEE, NO DELAY THEOREM"


def entropy(prior):
    """Discrete entropy of the prior weights in nats; it ignores the geometry of the directions."""
    return -float(np.sum(prior.weights * np.log(prior.weights)))


def alignment(truth, bank):
    """(T, M) signed cosines between the directions of two priors."""
    return truth.shifts @ bank.shifts.T / (2.0 * math.sqrt(truth.j * bank.j))


def make_priors(width=WIDTH, j=J):
    """{name: FinitePrior} of the three banks and the held-out law at one J per day.

    UNIFORM_256 extends the atoms of UNIFORM_64. CONCENTRATED keeps the atoms of UNIFORM_256 and puts CORE_MASS on the
    first 64, so that pair differs in weights only.
    """
    small, large = (kernel.make_prior(width, j, size) for size in kernel.SIZES)
    core, size = len(small.weights), len(large.weights)
    weights = np.where(np.arange(size) < core, CORE_MASS / core, (1.0 - CORE_MASS) / (size - core))
    held_out = kernel.make_prior(width, j, core, seed=HELD_OUT_SEED)
    if np.abs(alignment(held_out, large)).max() > 1.0 - DISTINCT:
        raise ValueError("a held-out direction equals a bank atom up to sign")
    return {UNIFORM_64: small, UNIFORM_256: large, CONCENTRATED: kernel.FinitePrior(large.shifts, weights),
            HELD_OUT: held_out}


def prior_rows(priors):
    """One row per law: entropy and, for banks, the alignment of the held-out directions to the nearest atoms.

    best_atom_gain is J - |a - theta|^2 / 2 = J (2 cosine - 1) per day of the closest signed atom, before prior cost.
    """
    rows = []
    for name, prior in priors.items():
        row = dict(law=name, role="BANK" if name in BANKS else "HELD_OUT", n_atoms=len(prior.weights), j=prior.j,
                   entropy_nats=entropy(prior), effective_atoms=math.exp(entropy(prior)))
        if name in BANKS:
            cosine = alignment(priors[HELD_OUT], prior)
            best = cosine.max(axis=1)
            row.update(
                held_out_max_abs_alignment=float(np.abs(cosine).max()),
                held_out_mean_best_signed_alignment=float(best.mean()),
                held_out_mean_best_atom_gain=float(prior.j * (2.0 * best.mean() - 1.0)),
                held_out_share_positive_best_atom_gain=float((best > 0.5 + DISTINCT).mean()))
        rows.append(row)
    return rows


def one_look_scores(rows, shift, priors):
    """{(ONE_LOOK, arm): (horizons, B)} known-onset statistics; only DIRECTION reads the realized shift (B, 1, K)."""
    sums, days = ladder.horizon_sums(rows)
    scores = {name: kernel.mixture_log_lr(sums, days, prior) for name, prior in priors.items()}
    scores[ENERGY] = kernel.energy_statistic(sums, days)
    scores[DIRECTION] = kernel.known_direction_log_lr(sums, days, shift)
    return {(ONE_LOOK, arm): values.T for arm, values in scores.items()}


def cohort(seed, priors, role, n, ledger, truth=UNIFORM_64, cuts=None):
    """{(kind, arm): values, bases last} over keyed batches; one base keeps its noise under every truth.

    ONE_LOOK gives (horizons, n) statistics. SCAN gives (1, n) epoch maxima, or (alphas, n) hit days of the cells of
    truth at cuts. Null roles use truth only for a dummy oracle direction, on which its null law does not depend.
    """
    parts, law, label = {}, priors[truth], role if cuts is None else f"{role}_{truth}"
    banks = dict.fromkeys(bank for bank, target in SCAN_CELLS if cuts is None or target == truth)
    for start in range(0, n, BATCH_PATHS):
        bases = range(start, min(start + BATCH_PATHS, n))
        index = ladder.draw_index(seed, law, role, bases)
        rows, shift = ladder.draw_rows(seed, law, role, index, bases), law.shifts[index, None]
        with timed(ledger, rows.shape[2], label, ONE_LOOK, len(rows)):
            scores = one_look_scores(rows, shift, priors)
        for bank in banks:
            with timed(ledger, rows.shape[2], label, f"{SCAN}_{bank}", len(rows)):
                path = ladder.scan_path(rows, priors[bank])
            scores[SCAN, bank] = path_maxima(path)[None] if cuts is None else first_hits(path, cuts[SCAN, bank, None])
        for key, values in scores.items():
            parts.setdefault(key, []).append(values)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def looks(kind):
    """Horizons of one kind; a scan has the single entry None."""
    return HORIZONS if kind == ONE_LOOK else (None,)


def calibrate(cal):
    """{(kind, arm, horizon): cut records, one per alpha} from CAL values only."""
    cuts = {}
    for (kind, arm), values in cal.items():
        for horizon, sample in zip(looks(kind), values):
            fitted = [(alpha, *strict_cutoff(sample, alpha)) for alpha in ALPHAS]
            cuts[kind, arm, horizon] = [
                dict(nominal_alpha=alpha, cutoff=cutoff, n_cal=len(sample), rank_k=rank, attainable=rank <= len(sample))
                for alpha, cutoff, rank in fitted]
    return cuts


def labels(arm, truth, kind):
    """Identity columns of one cell: relation of the monitor to the true law, onset privilege, access and reading."""
    relation = RELATIONS[arm, truth]
    return dict(arm=arm, truth=truth, relation=relation, onset=kind, access=ACCESS[kind, arm],
                reading=READINGS[relation])


def evidence_rows(bank, truth, alt, priors):
    """(rows, per-base log LR) of one bank cell, in nats; matched and mismatched cells have different columns.

    Matched: KL(P_mix || P0) and I(index; Y). Mismatched: the working gain E log Q / P0, the mean of KL(P_theta || Q)
    over the true law, and KL(P_truth || Q) between the two mixtures.
    """
    value, direction, law = (alt[ONE_LOOK, arm] for arm in (bank, DIRECTION, truth))
    if RELATIONS[bank, truth] == MATCHED:
        terms = dict(mixture_kl=value, index_information=direction - value)
    else:
        terms = dict(working_gain=value, direction_kl_to_bank=direction - value, law_kl_to_bank=law - value)
    rows, base = [], {}
    for h, horizon in enumerate(HORIZONS):
        base[bank, truth, ONE_LOOK, horizon, None, "LOG_LR"] = value[h]
        rows.append(dict(
            **labels(bank, truth, ONE_LOOK), horizon=horizon, primary=horizon == PRIMARY_HORIZON,
            n_base=value.shape[1], n_j=horizon * priors[truth].j, bank_entropy_nats=entropy(priors[bank]),
            truth_entropy_nats=entropy(priors[truth]),
            **{f"{name}_{key}": item for name, values in terms.items()
               for key, item in mean_interval(values[h]).items()}, status="MONTE CARLO ESTIMATE"))
    return rows, base


def outcome_rows(arm, truth, kind, cuts, hold, alt):
    """(rows, per-base ALT outcomes) of one cell; HOLD risk covers the exposure of its own kind."""
    rows, base = [], {}
    for h, horizon in enumerate(looks(kind)):
        for m, record in enumerate(cuts[kind, arm, horizon]):
            key = (arm, truth, kind, horizon, record["nominal_alpha"])
            if kind == ONE_LOOK:
                detected = alt[kind, arm][h] > record["cutoff"]
                extra = dict(ladder.ONE_LOOK, horizon=horizon, primary=horizon == PRIMARY_HORIZON)
            else:
                category, loss = endpoint(alt[kind, arm][m])
                detected, base[(*key, "CAPPED_LOSS")] = category == "USEFUL", loss
                extra = dict(
                    ladder.EVERY_DAY, **day_counts(category),
                    **{f"capped_loss_{name}": value for name, value in mean_interval(loss).items()},
                    mean_useful_delay=float(loss[detected].mean()) if detected.any() else math.nan)
            base[(*key, "DETECTION")] = detected.astype(float)
            rows.append(dict(
                **labels(arm, truth, kind), **record, **extra,
                **ladder.proportion("hold_risk", hold[kind, arm][h] > record["cutoff"]),
                **ladder.proportion("detection", detected)))
    return rows, base


def contrast_rows(base):
    """Paired differences of the declared CONTRASTS over shared bases, at one onset privilege, horizon and alpha."""
    rows = []
    for name, (first, second, varies) in CONTRASTS.items():
        for (arm, truth, *key), values in base.items():
            other = base.get((*second, *key))
            if (arm, truth) != first or other is None:
                continue
            kind, horizon, alpha, outcome = key
            rows.append(dict(
                contrast=name, varies=varies, arm=arm, truth=truth, reference_arm=second[0], reference_truth=second[1],
                onset=kind, horizon=horizon, primary=horizon == PRIMARY_HORIZON, nominal_alpha=alpha, outcome=outcome,
                n_base=len(values), **mean_interval(values - other), uncertainty="PAIRED_BASES",
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY"))
    return rows


def run_study(seed, save, n_cal, n_hold, n_alt, width=WIDTH, j=J):
    """Call save(name, rows) per table; PRIORS and CALIBRATION are saved before any HOLD or ALT draw."""
    priors, ledger, base = make_priors(width, j), [], {}
    save("PRIORS", prior_rows(priors))
    cuts = calibrate(cohort(seed, priors, "CAL", n_cal, ledger))
    save("CALIBRATION", [dict(onset=kind, arm=arm, horizon=horizon, **record)
                         for (kind, arm, horizon), records in cuts.items() for record in records])
    hold = cohort(seed, priors, "HOLD", n_hold, ledger)
    tables = {name: [] for name in ("MATCHED_EVIDENCE", "MISMATCHED_EVIDENCE", "KNOWN_ONSET", "SCANNED", "ORACLES")}
    for truth in TRUTHS:
        alt = cohort(seed, priors, "ALT", n_alt, ledger, truth, cuts)
        for bank in (arm for arm, target in CELLS if target == truth):
            rows, values = evidence_rows(bank, truth, alt, priors)
            tables["MATCHED_EVIDENCE" if bank == truth else "MISMATCHED_EVIDENCE"] += rows
            base.update(values)
        for name, kind, cells in (("KNOWN_ONSET", ONE_LOOK, (*CELLS, *CONTROLS)), ("SCANNED", SCAN, SCAN_CELLS),
                                  ("ORACLES", ONE_LOOK, ORACLES)):
            for arm in (arm for arm, target in cells if target == truth):
                rows, values = outcome_rows(arm, truth, kind, cuts, hold, alt)
                tables[name] += rows
                base.update(values)
    for name, rows in {**tables, "CONTRASTS": contrast_rows(base), "COST": cost_rows(ledger)}.items():
        save(name, rows)


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before CAL."""
    return dict(
        stage="IA_DAY_I2_PRIOR_MISMATCH", status="EXPLORATORY", scope=SCOPE, seed=seed, namespace=ladder.NAMESPACE,
        sizes=dict(sizes), batch_paths=BATCH_PATHS, numpy=np.__version__, width=WIDTH, j=J,
        key="I1 KEY ([SEED, NAMESPACE], (K, ROLE, STREAM, BASE)) UNDER A DIFFERENT SEED; TRUE LAW ABSENT",
        laws=dict(
            bank_seed=kernel.SEED, held_out_seed=HELD_OUT_SEED, core_mass=CORE_MASS, namespace=kernel.NAMESPACE,
            uniform="64 ATOMS NESTED IN 256", concentrated="ATOMS OF UNIFORM_256; CORE_MASS ON THE FIRST 64",
            held_out="64 UNIFORM DIRECTIONS FROM THE SAME GENERATING LAW; NO BANK ATOM UP TO SIGN"),
        cells=[dict(monitor=arm, truth=truth, relation=relation, access=ACCESS[ONE_LOOK, arm])
               for (arm, truth), relation in RELATIONS.items()],
        scanned=[dict(monitor=bank, truth=truth, relation=CELLS[bank, truth], access=ACCESS[SCAN, bank])
                 for bank, truth in SCAN_CELLS],
        readings=dict(READINGS), contrasts=dict(CONTRASTS), horizons=HORIZONS, primary_horizon=PRIMARY_HORIZON,
        primary_rule="FIRST HORIZON WHERE N J EXCEEDS THE LARGEST BANK ENTROPY; FIXED FROM THE DESIGN ALONE",
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP),
        calibration=dict(alphas=ALPHAS, one_look="STRICT CAL CUTOFF PER HORIZON", scan="STRICT CUTOFF OF CAL MAXIMA",
                         unattainable="INFINITE CUTOFF, NO ALARM; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty="ONE ALT BASE IS ONE UNIT; INTERVALS ARE CONDITIONAL ON THE LAWS AND THE CAL CUTOFFS")


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day prior concentration and held-out mismatch.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    valid = min(sizes.values()) >= 1 and sizes["n_alt"] >= 2 and args.seed >= 0 and args.seed != ladder.SEED
    if args.output.exists() or not valid:
        parser.error("need a new output, a seed >= 0 other than the I1 seed, positive counts and two ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

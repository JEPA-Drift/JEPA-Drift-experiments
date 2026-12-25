"""IA-day P6: self-attenuation of a mean shift by fixed-centre RMS, against a privileged variance-only state.

Target: a strong residual shift in raw units on K20, persistent from day 126 or removed after 32 or 64 days.
Arms: STATIC_G0, DYNAMIC_G0, and an oracle whose past RMS is taken on rows without the injected shift. Both RMS arms
divide the same observed rows, shift included, about the frozen FIT mean; no mean is estimated or removed.
Access: only ORACLE_VARIANCE_G0 and the offline diagnostics read the injected shift; the oracle is not deployable.
Clock: one-based days; states use strictly earlier rows and nothing is reset at the onset or at the offset.
Order: the design record, CAL cutoffs and HOLD risk are written before any ALT path is drawn.
Nulls: with no shift both RMS arms have the same paths, hence the same cutoffs and HOLD risk.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import K20, Observed, apply_method, describe, make_source, read_only, realize
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import DYNAMIC, fit_operators, rms_divisors
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, TRUTH_ACCESS, calibrate, declared_cells, spread
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LR_FAMILIES, ONSET, USEFUL_LAST, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima,
    timed)
from experiments.pca_info_direction_transfer import first_hits
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import KERNELS, RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED = 2026123106
SIZES = MappingProxyType(dict(n_cal=512, n_hold=1024, n_alt=256))
STATIC_ARM, OBSERVED_ARM, ORACLE_ARM = "STATIC_G0", "DYNAMIC_G0", "ORACLE_VARIANCE_G0"
ARMS = MappingProxyType({
    STATIC_ARM: ("NONE", "OBSERVED_ROWS_AND_FIT"),
    OBSERVED_ARM: ("PAST_RMS_OF_OBSERVED_ROWS", "OBSERVED_ROWS_AND_FIT"),
    ORACLE_ARM: ("PAST_RMS_OF_ROWS_WITHOUT_THE_SHIFT", "READS_THE_INJECTED_SHIFT_FOR_THE_VARIANCE_STATE")})
PERSISTENT = "PERSISTENT"
EPISODES = MappingProxyType({PERSISTENT: LENGTH - ONSET + 1, "EPISODE_32": 32, "EPISODE_64": 64})
EDGES = MappingProxyType({
    "SELF_ATTENUATION": (OBSERVED_ARM, ORACLE_ARM), "RMS_MINUS_STATIC": (OBSERVED_ARM, STATIC_ARM),
    "VARIANCE_ONLY_MINUS_STATIC": (ORACLE_ARM, STATIC_ARM)})
MATCHED, UNMATCHED = "SAME_NULL_PATHS_AND_CUTOFFS", "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
BY_OFFSET, DAYS = "DETECTED_BY_OFFSET", (126, 142, 158, 174, 190, 222, 250)


@dataclass(frozen=True)
class Injected:
    """Observed rows and the canonical shift (paths, LENGTH, K) inside them, which deployable arms never receive."""
    observed: Observed
    shift: np.ndarray


def declared_strata():
    """{null stratum: K20 strong raw-fixed cell}: clean paths and a random quarter of doubled scales from day 126."""
    cells = declared_cells(K20)
    return MappingProxyType({stratum: cells[scenario] for stratum, scenario in NULL_CELLS.items()})


def inject(observed, delta, duration):
    """Injected paths whose raw shifts delta (B, K), plus then minus on ALT, last duration days; noise is kept."""
    signed = delta / observed.fit.scale
    if len(observed.rows) == 2 * len(delta):
        signed = np.concatenate([signed, -signed])
    rows, shift, end = observed.rows.copy(), np.zeros_like(observed.rows), ONSET - 1 + duration
    rows[:, end:] -= signed[:, None]
    shift[:, ONSET - 1:end] = signed[:, None]
    return Injected(Observed(read_only(rows), observed.fit), read_only(shift))


def oracle_transform(operators, item):
    """(rows, divisors) of the PRIVILEGED arm: observed rows over the past RMS of the same rows without the shift."""
    rows = item.observed.rows
    divisors = rms_divisors(rows - item.shift, operators.initial[DYNAMIC])
    return (rows / divisors) @ operators.fitted["G0"].whitener.T, divisors


def score(operators, item, role, ledger):
    """{arm: (paths, LENGTH) path} on the same observed rows; the injected shift reaches the oracle only."""
    rows, paths = item.observed.rows, {}
    for arm in ARMS:
        with timed(ledger, rows.shape[2], role, arm, len(rows)):
            if arm == ORACLE_ARM:
                paths[arm] = KERNELS["RAW_LR_JS"](oracle_transform(operators, item)[0])
            else:
                paths[arm] = apply_method(partial(operators.path, arm), item.observed)
    return paths


def batches(source, cells, role, n):
    """Yield (stratum, Observed, Truth) over bounded batches; strata share noise, supports and shifts."""
    size = BATCH_PATHS // 2 if role == "ALT" else BATCH_PATHS
    for start in range(0, n, size):
        for stratum, cell in cells.items():
            yield (stratum, *realize(source, cell, role, range(start, min(start + size, n))))


def null_cohort(source, operators, cells, role, n, reduce, ledger):
    """{(stratum, arm): reduce(arm, path), bases last} of null paths, whose injected shift is zero."""
    parts = {}
    for stratum, observed, truth in batches(source, cells, role, n):
        item = inject(observed, truth.delta, EPISODES[PERSISTENT])
        for arm, path in score(operators, item, role, ledger).items():
            parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return joined(parts)


def alt_cohort(source, operators, cells, n, cuts, ledger):
    """({(stratum, episode, arm): hit days (alphas, 2 signs, n)}, {stratum: {fact: per-base array}})."""
    hits, facts = {}, {stratum: {} for stratum in cells}
    for stratum, observed, truth in batches(source, cells, "ALT", n):
        for episode, duration in EPISODES.items():
            for arm, path in score(operators, inject(observed, truth.delta, duration), "ALT", ledger).items():
                days = first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1)
                hits.setdefault((stratum, episode, arm), []).append(days)
        norms = dict(raw_shift_norm=truth.delta, canonical_shift_norm=truth.delta / source.fit.scale)
        for fact, values in norms.items():
            facts[stratum].setdefault(fact, []).append(np.linalg.norm(values, axis=1))
        facts[stratum].setdefault("onset_j", []).append(truth.daily_j[:, ONSET - 1])
    return joined(hits), {stratum: joined(parts) for stratum, parts in facts.items()}


def labels(arm):
    """Identity columns of one arm with its information access."""
    state, access = ARMS[arm]
    return dict(arm=arm, variance_state=state, access=access, deployable=arm != ORACLE_ARM)


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha with its stratum cutoffs and the CAL exceedances of the binding cutoff."""
    return [dict(**labels(arm), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[stratum, arm], record["cutoff"])[0] for stratum in NULL_CELLS})
        for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per arm, alpha and stratum: attained epoch risk, Wilson bounds and first-hit class counts."""
    rows = []
    for arm, (m, record) in ((arm, item) for arm, records in cuts.items() for item in enumerate(records)):
        group = []
        for stratum in NULL_CELLS:
            days = hold[stratum, arm][m]
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            group.append(dict(
                **labels(arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
        worst = max(row["risk"] for row in group)
        rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def outcomes(days, duration):
    """{outcome: (n,) per-base value} of hit days (2, n); detection by the offset exists for episodes only."""
    values = base_outcomes(days)
    if duration < EPISODES[PERSISTENT]:
        values[BY_OFFSET] = ((days >= ONSET) & (days < ONSET + duration)).mean(axis=0)
    return values


def outcome_rows(cuts, hits, facts, risk):
    """One ALT row per stratum, episode, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}, []
    for (stratum, episode, arm), blocks in hits.items():
        duration = EPISODES[episode]
        useful_days = min(duration, USEFUL_LAST - ONSET + 1)
        for record, days in zip(cuts[arm], blocks):
            held = null[arm, record["nominal_alpha"], stratum]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                stratum=stratum, episode=episode, duration=duration, last_shift_day=ONSET - 1 + duration,
                **labels(arm), **{name: record[name] for name in CUT}, hold_risk=held["risk"],
                hold_wilson_lower=held["wilson_lower"], hold_wilson_upper=held["wilson_upper"],
                max_stratum_hold_risk=held["max_stratum_risk"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category), count_useful_after_offset=int((useful & (days >= ONSET + duration)).sum()),
                **{f"{outcome.lower()}_{name}": value for outcome, values in outcomes(days, duration).items()
                   for name, value in mean_interval(values).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan,
                **{column: value for fact, values in facts[stratum].items()
                   for column, value in spread(fact, values).items()},
                useful_window_j_sum_mean=float(facts[stratum]["onset_j"].mean() * useful_days)))
    return rows


def effects(hits, stratum, episode, m):
    """{arm or edge: {outcome: (n,) values}} at one alpha, signs averaged before any difference."""
    own = {arm: outcomes(hits[stratum, episode, arm][m], EPISODES[episode]) for arm in ARMS}
    edges = {edge: {outcome: own[arm][outcome] - own[other][outcome] for outcome in own[arm]}
             for edge, (arm, other) in EDGES.items()}
    return own, edges


def paired_rows(cuts, hits, risk):
    """(PAIRED, EPISODE_CONTRASTS) rows: arm edges within an episode, then each effect minus its persistent value."""
    null = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}
    paired, contrasts = [], []
    for stratum, (m, record), episode in product(NULL_CELLS, enumerate(cuts[STATIC_ARM]), EPISODES):
        alpha = record["nominal_alpha"]
        key = dict(stratum=stratum, episode=episode, nominal_alpha=alpha, attainable=record["attainable"])
        own, edges = effects(hits, stratum, episode, m)
        paired += [dict(
            **key, edge=edge, arm=EDGES[edge][0], reference=EDGES[edge][1], outcome=outcome, n_base=len(values),
            **mean_interval(values), arm_hold_risk=null[EDGES[edge][0], alpha, stratum],
            reference_hold_risk=null[EDGES[edge][1], alpha, stratum], privileged=ORACLE_ARM in EDGES[edge],
            comparison=MATCHED if edge == "SELF_ATTENUATION" else UNMATCHED, status="EXPLORATORY")
            for edge, group in edges.items() for outcome, values in group.items()]
        if episode == PERSISTENT:
            reference = {**own, **edges}
            continue
        contrasts += [dict(
            **key, reference_episode=PERSISTENT, effect=effect, outcome=outcome, n_base=len(values),
            **mean_interval({**own, **edges}[effect][outcome] - values), status="EXPLORATORY")
            for effect, group in reference.items() for outcome, values in group.items()]
    return paired, contrasts


def past_mean(values):
    """(paths, LENGTH, K) mean over the RMS_WINDOW strictly earlier rows, with zeros before day 1."""
    padded = np.concatenate([np.zeros_like(values[:, :RMS_WINDOW]), values[:, :-1]], axis=1)
    return np.lib.stride_tricks.sliding_window_view(padded, RMS_WINDOW, axis=1).mean(axis=-1)


def state_terms(operators, item):
    """{term: (paths, LENGTH, K)} of the squared divisors: excess = shift_squared + noise_shift_cross + floor_gap."""
    noise, shift = item.observed.rows - item.shift, item.shift
    observed, oracle = (rms_divisors(rows, operators.initial[DYNAMIC]) ** 2 for rows in (item.observed.rows, noise))
    squared, cross = past_mean(shift * shift), past_mean(2.0 * noise * shift)
    return dict(
        observed_state=observed, oracle_state=oracle, excess=observed - oracle, shift_squared=squared,
        noise_shift_cross=cross, cross_magnitude=np.abs(cross), floor_gap=observed - oracle - squared - cross,
        relative_shift_squared=squared / oracle, relative_cross=cross / oracle,
        divisor_ratio=np.sqrt(observed / oracle))


def attenuations(operators, item, terms, day):
    """{measure: (paths,)} whitened size of the day's shift under each state relative to STATIC_G0, and their ratio."""
    whitener, shift = operators.fitted["G0"].whitener, item.shift[:, day - 1]
    static, observed, oracle = (np.linalg.norm((shift / divisor) @ whitener.T, axis=1) for divisor in (
        1.0, np.sqrt(terms["observed_state"][:, day - 1]), np.sqrt(terms["oracle_state"][:, day - 1])))
    return dict(observed_rms=observed / static, variance_only=oracle / static, self_attenuation=observed / oracle)


def diagnostic_cohort(source, operators, cells, n):
    """({(stratum, episode, region): {term: (DAYS, 2 signs, n)}}, {(stratum, episode, day): {measure: (n,)}})."""
    states, ratios, index = {}, {}, np.subtract(DAYS, 1)
    for stratum, observed, truth in batches(source, cells, "ALT", n):
        support = np.tile(truth.nuisance_support, (2, 1))
        regions = {"ALL": np.ones_like(support)}
        if support.any():
            regions.update(SCALED=support, UNSCALED=~support)
        for episode, duration in EPISODES.items():
            item = inject(observed, truth.delta, duration)
            terms = state_terms(operators, item)
            for (region, mask), (term, values) in product(regions.items(), terms.items()):
                means = (values[:, index] * mask[:, None]).sum(axis=-1) / mask.sum(axis=1)[:, None]
                group = states.setdefault((stratum, episode, region), {})
                group.setdefault(term, []).append(means.T.reshape(len(DAYS), 2, -1))
            for day in (day for day in DAYS if day < ONSET + duration):
                group = ratios.setdefault((stratum, episode, day), {})
                for measure, values in attenuations(operators, item, terms, day).items():
                    group.setdefault(measure, []).append(values.reshape(2, -1).mean(axis=0))
    return tuple({key: joined(group) for key, group in table.items()} for table in (states, ratios))


def signed_views(values):
    """{view: (n,)} of one term (2, n): both signs, then their even part (shift squared) and odd part (cross term)."""
    plus, minus = values
    return dict(PLUS=plus, MINUS=minus, HALF_SUM=(plus + minus) / 2.0, HALF_DIFFERENCE=(plus - minus) / 2.0)


def interval_columns(group):
    """Mean and 95% bounds over bases of every named per-base array."""
    return {f"{name}_{stat}": value for name, values in group.items()
            for stat, value in mean_interval(values).items()}


def diagnostic_rows(states, ratios):
    """(NORMALIZER, ATTENUATION) offline rows; coordinates, then signs where pooled, are averaged before intervals."""
    normalizer = []
    for (stratum, episode, region), terms in states.items():
        for i, day in enumerate(DAYS):
            views = {term: signed_views(values[i]) for term, values in terms.items()}
            normalizer += [dict(
                stratum=stratum, episode=episode, region=region, day=day, view=view,
                n_base=terms["excess"].shape[-1], access=TRUTH_ACCESS,
                **interval_columns({term: group[view] for term, group in views.items()}))
                for view in ("PLUS", "MINUS", "HALF_SUM", "HALF_DIFFERENCE")]
    attenuation = [dict(
        stratum=stratum, episode=episode, day=day, n_base=len(group["self_attenuation"]), access=TRUTH_ACCESS,
        **interval_columns(group)) for (stratum, episode, day), group in ratios.items()]
    return normalizer, attenuation


def run_study(source, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as tables complete: CALIBRATION before any HOLD draw and HOLD before any ALT draw."""
    operators, ledger = fit_operators(source.fit), []
    cal = null_cohort(source, operators, cells, "CAL", n_cal, lambda arm, path: path_maxima(path), ledger)
    cuts = MappingProxyType({arm: calibrate({name: cal[name, arm] for name in NULL_CELLS}) for arm in ARMS})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(source, operators, cells, "HOLD", n_hold, lambda arm, path: first_hits(path, cuts[arm]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, facts = alt_cohort(source, operators, cells, n_alt, cuts, ledger)
    save("OUTCOMES", outcome_rows(cuts, hits, facts, risk))
    paired, contrasts = paired_rows(cuts, hits, risk)
    normalizer, attenuation = diagnostic_rows(*diagnostic_cohort(source, operators, cells, n_alt))
    tables = dict(PAIRED=paired, EPISODE_CONTRASTS=contrasts, NORMALIZER=normalizer, ATTENUATION=attenuation)
    for name, rows in dict(tables, COST=cost_rows(ledger)).items():
        save(name, rows)


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before CAL."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_P6_SELF_ATTENUATION", status="EXPLORATORY", initial=cells["QUARTER_X2"].name,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, arms={arm: labels(arm) for arm in ARMS},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(
            window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED",
            center="FROZEN FIT MEAN; THE ORACLE DROPS THE SHIFT FROM ITS STATE ONLY, NEVER FROM ITS ROWS",
            split="OBSERVED STATE - ORACLE STATE = MEAN(SHIFT^2) + 2 MEAN(NOISE SHIFT), NOISE ABOUT THE FIT MEAN"),
        episodes=dict(
            durations=dict(EPISODES), unit="SAME RAW SHIFT PER BASE IN EVERY ARM, EPISODE AND STRATUM",
            pairing="EPISODES, SIGNS, ARMS AND STRATA SHARE NOISE, SUPPORTS AND SHIFTS",
            after_offset="SHIFT REMOVED, NUISANCE SCALE KEPT, RMS, DIRECTION AND PAGE STATES CARRIED TO DAY 375"),
        endpoints=dict(
            capped_loss="DAY - 125 ON DAYS 126..250, ELSE 125, FOR EVERY EPISODE; NOT A LORDEN DELAY",
            by_offset="FIRST HIT ON DAYS 126..125 + DURATION; UNDEFINED FOR PERSISTENT SHIFTS",
            delay="GIVEN A USEFUL FIRST HIT ONLY; SELECTION-DEPENDENT"),
        clock=dict(
            base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False, offset_reset=False),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE CUTOFF PER ARM AND ALPHA FOR EVERY EPISODE",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        diagnostics=dict(
            days=DAYS, cohort="ALL ALT BASES, OFFLINE", views="PLUS, MINUS, THEIR HALF SUM AND HALF DIFFERENCE",
            attenuation="||G0 (SHIFT / DIVISOR)|| / ||G0 SHIFT|| ON SHIFTED DAYS; A SIZE, NOT A KL"),
        not_run=("K97", "WEAK_J", "EQUAL_J", "G1_ARMS", "OTHER_DURATIONS", "OTHER_NUISANCES", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day mean self-attenuation under RMS at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_strata()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(make_source(args.seed, K20), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

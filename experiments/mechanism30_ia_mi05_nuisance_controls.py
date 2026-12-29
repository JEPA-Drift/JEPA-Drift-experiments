"""MI05 extension: past-only scalar RMS and a revealed-stratum cutoff oracle under the declared scale nuisance."""
import argparse
import functools
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi05 as mi05
from experiments import pca_info_online as intervals
from jepadrift.monitors import bridge_scores as kernel

PARENT = "a36db302861d7bfa96b9817fa45c1fbc8cea07e7"
SEED_ROOT, WORLD, DRAW = 2026122930051, 0, 0
ROLE_CODES = dict(PILOT=1, CAL=2, HOLD=3, ALT=4)
TIERS = dict(PREFERRED=(16384, 16384, 1024), INTERMEDIATE=(8192, 8192, 512), REDUCED=(2048, 4096, 256))
ALPHA, MULTIPLIER, RAW, ADJUSTED = mi02.PRIMARY_ALPHA, mi05.MULTIPLIER, mi05.RAW, mi05.ADJUSTED
RMS_MEMORY, RMS_FLOOR, MIDPOINT = 64, 1e-12, (1.0 + mi05.MULTIPLIER) / 2.0
STRESS, LONG_CAP = "STRESS_65_128", 125.0
SPANS = {"CLEAN": slice(0, 0), "NUISANCE": mi02.CHANGED, STRESS: slice(64, 128)}
STRATA = tuple(SPANS)
SCOPES = ("CLEAN", "NUISANCE", "MARGINAL", STRESS)
CAL_CELLS = ((0, 0.0), (1, 0.0))
HOLD_CELLS = (*CAL_CELLS, (2, 0.0))
ALT_CELLS = (*mi05.CELLS, (2, RAW), (2, -RAW), (2, 0.0))
SCORES = ("ORIGINAL", "PAST_RMS")
ARMS = dict(NO_NORMALIZATION=(0, "ORDINARY"), PAST_RMS=(1, "ORDINARY"), STRATUM_ORACLE=(0, "PRIVILEGED"))
PAIRS = (
    ("PAST_RMS", "NO_NORMALIZATION"), ("STRATUM_ORACLE", "NO_NORMALIZATION"), ("PAST_RMS", "STRATUM_ORACLE"))
STRATUM_PAIRS = (("NUISANCE", "CLEAN"), (STRESS, "CLEAN"), (STRESS, "NUISANCE"))
HOLD_PICKS = (
    ("CLEAN", "UNCHANGED", [0]), ("NUISANCE", "UNCHANGED", [1]), ("MARGINAL", "UNCHANGED", [0, 1]),
    (STRESS, "UNCHANGED", [2]))
ALT_PICKS = (
    *((scope, variant, list(mi05.LAYOUT[rows, column]))
      for scope, rows in (("CLEAN", [0]), ("NUISANCE", [1]), ("MARGINAL", [0, 1]))
      for column, variant in enumerate(mi05.VARIANTS)),
    (STRESS, "RAW_PLUS", [8]), (STRESS, "RAW_MINUS", [9]), (STRESS, "TWIN", [10]))
NOTES = dict(
    law="Synthetic N(0, I_26) ticks modeled on I05, first 8 coordinates scored, known centre; no native-risk claim",
    nuisance="Deviations times 1.5 on ticks 81 to 144; shifts are added on axis one after the scaling",
    normalizer="Row t over the RMS of raw rows max(1, t-64) to t-1, factor 1 at t=1, frozen on arrival",
    composite="Each ordinary arm uses the larger of its CLEAN and NUISANCE cutoffs; no single-stratum Beta law",
    oracle="Original score; the revealed stratum only selects its own cutoff; no sign, target label, onset or reset",
    nesting="The oracle cutoff never exceeds that of NO_NORMALIZATION, so its alarm paths contain that arm's",
    stress="Nuisance on ticks 65 to 128, target still 81 to 144, frozen cutoffs, no bound; excluded from MARGINAL",
    stress_oracle="Under stress the oracle keeps the NUISANCE cutoff calibrated on the 81 to 144 clock",
    marginal="Equal weights on the CLEAN and NUISANCE copies of each base; the base is the independent unit",
    conditioning="HOLD and ALT results are conditional on one CAL draw; repeated arms and strata share bases",
    chance="TWIN and HOLD useful rates are chance references; ARM_INCREMENT compares changed-minus-twin gains",
    loss="L64 and L125 equal T-80 for a useful alarm and 64 or 125 otherwise; neither is a conditional delay",
    adaptation="Lags read the mean divisor curve at the midpoint 1.25; descriptive, no standard error on a lag",
    invalid="An invalid CAL path aborts the run; invalid HOLD and ALT paths are counted, never dropped silently")


def generator(role, base):
    """Isolated PCG64 stream of one base in one role, shared by every arm and stratum."""
    key = WORLD, ROLE_CODES[role], DRAW, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 8) leading coordinates of the 26-dimensional standard normal ticks."""
    shape = mi02.HORIZON, mi02.DIMENSION
    return np.stack([generator(role, base).standard_normal(shape)[:, :mi05.WIDTH] for base in range(first, stop)])


def build(base, cells):
    """(cells, bases, 180, 8) paths: the stratum scales its span first, then the raw shift is added on axis one."""
    paths = np.repeat(base[None], len(cells), axis=0)
    for path, (stratum, amount) in zip(paths, cells):
        path[:, SPANS[STRATA[stratum]]] *= MULTIPLIER
        path[:, mi02.CHANGED, 0] += amount
    return paths


def past_divisors(paths):
    """(divisors, floored) per tick from the preceding min(64, t-1) raw rows only; the first divisor is one."""
    energy = np.mean(paths * paths, axis=-1)
    divisors = np.ones_like(energy)
    for tick in range(1, energy.shape[-1]):
        divisors[..., tick] = np.sqrt(energy[..., max(0, tick - RMS_MEMORY):tick].mean(axis=-1))
    return np.maximum(divisors, RMS_FLOOR), divisors < RMS_FLOOR


def score_both(paths):
    """((scores, cells, bases, ticks) original and RMS-normalized scores, divisors, floored); rows only."""
    divisors, floored = past_divisors(paths)
    return np.stack([mi05.score_cells(paths), mi05.score_cells(paths / divisors[..., None])]), divisors, floored


def evaluate(role, first, stop, cells, reduce):
    """(reduced scores with bases last, (3, cells, ticks) divisor sums, squares and floor counts)."""
    parts, totals = [], np.zeros((3, len(cells), mi02.HORIZON))
    for span in mi02.batches(first, stop):
        scores, divisors, floored = score_both(build(draw(role, *span), cells))
        parts.append(reduce(scores))
        totals += np.stack([divisors.sum(axis=1), (divisors * divisors).sum(axis=1), floored.sum(axis=1)])
    return np.concatenate(parts, axis=-1), totals


def path_maxima(scores):
    """(scores, cells, bases) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    return scores.max(axis=-1)


def arm_alarms(scores, cutoffs, cells):
    """(arms, cells, bases) first alarms; only the oracle row of the (arms, strata) cutoffs varies by stratum."""
    return np.stack([
        np.stack([mi02.first_alarms(scores[source, index], row[stratum]) for index, (stratum, _) in enumerate(cells)])
        for (source, _), row in zip(ARMS.values(), cutoffs)])


def fit(maxima):
    """((arms, strata) cutoffs, component table, bound table) from one CAL scoring of both strata."""
    n, cuts = maxima.shape[-1], np.empty(maxima.shape[:2])
    for index in np.ndindex(cuts.shape):
        cuts[index], k = mi02.strict_cutoff(maxima[index], ALPHA)
    bound, status = k / (n + 1), "ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL"
    low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
    components = [
        dict(
            score=score, stratum=stratum, alpha=ALPHA, n_cal=n, k=k, rank=n + 1 - k, cutoff=cuts[row, column],
            status=status, marginal_bound=bound, recalibration_beta_low=low, recalibration_beta_high=high)
        for row, score in enumerate(SCORES) for column, stratum in enumerate(STRATA[:2])]
    common = cuts.max(axis=1)
    cutoffs = np.array([[common[0]] * 3, [common[1]] * 3, [cuts[0, 0], cuts[0, 1], cuts[0, 1]]])
    bounds = []
    for (arm, (source, access)), row in zip(ARMS.items(), cutoffs):
        clean, noisy = cuts[source]
        oracle = access == "PRIVILEGED"
        binding = "TIE" if clean == noisy else "CLEAN" if clean > noisy else "NUISANCE"
        for scope in SCOPES:
            basis = {"MARGINAL": "MEAN_OF_STRATUM_BOUNDS", STRESS: "NO_BOUND"}.get(scope, "RANK")
            exact = oracle and basis == "RANK"
            bounds.append(dict(
                arm=arm, access=access, scope=scope, status=status,
                cutoff=row[0] if not oracle else math.nan if scope == "MARGINAL" else row[STRATA.index(scope)],
                marginal_bound=math.nan if scope == STRESS else bound, basis=basis,
                binding_stratum="NOT_APPLICABLE" if oracle else binding,
                recalibration_beta_low=low if exact else math.nan,
                recalibration_beta_high=high if exact else math.nan))
    return cutoffs, components, bounds


def endpoints(alarms):
    """L64, USEFUL and L125 per path, NaN for an invalid path."""
    values = mi02.endpoints(alarms)
    return dict(values, L125=values["L64"] + (LONG_CAP - mi02.LOSS_CAP) * (1.0 - values["USEFUL"]))


def partition_table(alarms, picks):
    """Complete first-alarm partition of (arms, cells, bases) alarms; MARGINAL pools both strata of each base."""
    table = []
    for arm, block in zip(ARMS, alarms):
        for scope, variant, cells in picks:
            ticks = block[cells]
            counts = {key: int(mask.sum()) for key, mask in mi02.partition(ticks).items()}
            table.append(dict(
                arm=arm, stratum=scope, variant=variant, bases=ticks.shape[1], paths=ticks.size, **counts,
                **{f"rate_{key}": count / ticks.size for key, count in counts.items()},
                **{f"mean_{key}": float(value.mean()) for key, value in endpoints(ticks).items()}))
    return table


def hold_tables(alarms):
    """(risk, paired Tango contrasts, base-level marginal contrasts) of (arms, strata, bases) HOLD first alarms."""
    alarmed = np.where(np.isnan(alarms), np.nan, np.isfinite(alarms))
    risks, contrasts, marginal = [], [], []
    pooled = dict(zip(ARMS, alarmed[:, :2].mean(axis=1)))
    blocks = {arm: dict(zip(STRATA, block)) for arm, block in zip(ARMS, alarmed)}
    for arm, block in blocks.items():
        for stratum, column in block.items():
            valid = column[~np.isnan(column)]
            count, n = int(valid.sum()), len(valid)
            low, high = intervals.cp_bounds(count, n, 0.025)
            risks.append(dict(
                arm=arm, stratum=stratum, bases=n, invalid=len(column) - n, attained_risk=count / n,
                fixed_cutoff_low95=low, fixed_cutoff_high95=high, interval="CLOPPER_PEARSON"))
        row = mi05.estimate(pooled[arm])
        risks.append(dict(
            arm=arm, stratum="MARGINAL", bases=row["bases"], invalid=int(np.isnan(pooled[arm]).sum()),
            attained_risk=row["mean"], fixed_cutoff_low95=row["low95"], fixed_cutoff_high95=row["high95"],
            interval="BASE_T"))
        for one, two in STRATUM_PAIRS:
            contrasts.append(dict(
                contrast="STRATUM", a=f"{arm}:{one}", b=f"{arm}:{two}", **mi02.risk_contrast(block[one], block[two])))
    for one, two in PAIRS:
        for stratum in STRATA:
            contrasts.append(dict(
                contrast="ARM", a=f"{one}:{stratum}", b=f"{two}:{stratum}",
                **mi02.risk_contrast(blocks[one][stratum], blocks[two][stratum])))
        marginal.append(dict(
            arm_a=one, arm_b=two, **mi02.paired_mean(pooled[one] - pooled[two]), equivalence="NOT_ASSESSED"))
    return risks, contrasts, marginal


def family_values(raw):
    """{(scope, family): {arm: one sign-averaged value per base}} of (arms, cells, bases) endpoint values."""
    main = mi05.by_family(mi05.with_marginal(raw[:, mi05.LAYOUT]))
    values = {
        (scope, family): main[:, row, column]
        for row, scope in enumerate(mi05.SCOPES) for column, family in enumerate(mi05.FAMILIES)}
    values[STRESS, "RAW_SHIFT"], values[STRESS, "TWIN"] = raw[:, 8:10].mean(axis=1), raw[:, 10]
    return {key: dict(zip(ARMS, block)) for key, block in values.items()}


def alternative_tables(alarms):
    """(estimates, paired contrasts) of (arms, cells, bases) ALT first alarms with base-level uncertainty."""
    estimates, contrasts = [], []
    for endpoint, raw in endpoints(alarms).items():
        values = family_values(raw)
        for (scope, family), block in values.items():
            labels = dict(stratum=scope, family=family, endpoint=endpoint)
            labels["role"] = "STRESS" if scope == STRESS else mi05.FAMILIES[family]
            twin, changed = values[scope, "TWIN"], family != "TWIN"
            for arm, row in block.items():
                estimates.append(dict(arm=arm, **labels, **mi05.estimate(row)))
                if changed:
                    contrasts.append(dict(
                        contrast="CHANGED_MINUS_TWIN", a=arm, b=arm, **labels, **mi02.paired_mean(row - twin[arm])))
            for one, two in PAIRS:
                change = block[one] - block[two]
                contrasts.append(dict(contrast="ARM", a=one, b=two, **labels, **mi02.paired_mean(change)))
                if changed:
                    gain = change - (twin[one] - twin[two])
                    contrasts.append(dict(contrast="ARM_INCREMENT", a=one, b=two, **labels, **mi02.paired_mean(gain)))
        for one, two in STRATUM_PAIRS:
            for family, role in mi05.FAMILIES.items():
                if (one, family) in values:
                    for arm in ARMS:
                        change = values[one, family][arm] - values[two, family][arm]
                        contrasts.append(dict(
                            contrast="STRATUM", a=f"{arm}:{one}", b=f"{arm}:{two}", stratum="BOTH", family=family,
                            endpoint=endpoint, role="STRESS" if one == STRESS else role, **mi02.paired_mean(change)))
    return estimates, contrasts


def reference_curve(stratum, amount):
    """Derived root of the expected past mean square at each tick, an upper reference for the mean divisor."""
    energy = np.ones(mi02.HORIZON)
    energy[SPANS[STRATA[stratum]]] = MULTIPLIER ** 2
    energy[mi02.CHANGED] += amount ** 2 / mi05.WIDTH
    return past_divisors(np.sqrt(energy)[:, None])[0]


def lags(curve, span):
    """Ticks from nuisance start to the midpoint and from its end back below it, NaN if unreached by the horizon."""
    rise = next((tick - span.start for tick in range(span.start, len(curve)) if curve[tick] >= MIDPOINT), math.nan)
    fall = next((tick - span.stop for tick in range(span.stop, len(curve)) if curve[tick] < MIDPOINT), math.nan)
    return dict(
        rise_lag=rise, fall_lag=fall, divisor_at_horizon=curve[-1],
        gap_closed_at_last_nuisance_tick=(curve[span.stop - 1] - 1.0) / (MULTIPLIER - 1.0))


def divisor_tables(role, cells, count, totals):
    """(per-tick divisor curve, adaptation lags, floor counts) of one role, aggregated over bases."""
    curves, delays, floors = [], [], []
    for index, (stratum, amount) in enumerate(cells):
        labels, span = dict(role=role, stratum=STRATA[stratum], shift=amount, bases=count), SPANS[STRATA[stratum]]
        mean, square = totals[:2, index] / count
        spread, derived = np.sqrt(np.maximum(square - mean * mean, 0.0)), reference_curve(stratum, amount)
        scale = np.ones(mi02.HORIZON)
        scale[span] = MULTIPLIER
        curves += [
            dict(labels, tick=tick + 1, current_scale=scale[tick], mean_divisor=mean[tick], sd_divisor=spread[tick],
                 derived_reference=derived[tick])
            for tick in range(mi02.HORIZON)]
        if span.stop:
            delays += [
                dict(labels, source=source, **lags(curve, span))
                for source, curve in (("OBSERVED", mean), ("DERIVED", derived))]
        floors.append(dict(labels, path_ticks=count * mi02.HORIZON, floored_ticks=int(totals[2, index].sum())))
    return curves, delays, floors


def information_table():
    """Derived nominal information per target tick, with the two target segments of the stress span."""
    table = [dict(row, ticks="81-144") for row in mi05.information_table()]
    for ticks, scale in (("81-128", MULTIPLIER), ("129-144", 1.0)):
        table.append(dict(
            stratum=STRESS, family="RAW_SHIFT", role="STRESS", shift=RAW, deviation_multiplier=scale,
            nominal_information=0.5 * (RAW / scale) ** 2, status="DERIVED", ticks=ticks))
    return table


def write_design(output, tier):
    """Freeze tier, parent, seeds, clocks, arms, exclusions and code digests before the first final draw."""
    modules = dict(adapter=__file__, intervals=intervals.__file__)
    modules.update(mi05=mi05.__file__, mi02=mi02.__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI05_NUISANCE_CONTROLS_V1", parent=PARENT, tier=tier, batch=mi02.BATCH, calibration_fits=1,
        counts=dict(zip(("CAL", "HOLD", "ALT"), TIERS[tier])), strata=STRATA, cell="(stratum index, raw shift)",
        cells=dict(CAL=CAL_CELLS, HOLD=HOLD_CELLS, ALT=ALT_CELLS), families=mi05.FAMILIES, notes=NOTES,
        arms={arm: dict(score=SCORES[source], access=access) for arm, (source, access) in ARMS.items()},
        arm_pairs=PAIRS, stratum_pairs=STRATUM_PAIRS,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, world=WORLD, calibration_draw=DRAW, role_codes=ROLE_CODES,
            spawn_key="(world, role code, calibration draw, base)", bases="0 to count-1 in every final role",
            training_draw="NONE", initialization="NONE", geometry="NONE"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            reset="NONE", nuisance_ticks={name: (span.start + 1, span.stop) for name, span in SPANS.items() if span.stop}),
        change=dict(raw_shift=RAW, scale_adjusted_shift=ADJUSTED, multiplier=MULTIPLIER),
        normalizer=dict(memory=RMS_MEMORY, floor=RMS_FLOOR, startup_factor=1.0, lag_midpoint=MIDPOINT),
        score=dict(
            width=mi05.WIDTH, metric="diagonal", windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP),
        alpha=ALPHA, deff=mi02.DEFF, loss_caps=dict(L64=mi02.LOSS_CAP, L125=LONG_CAP), numpy=np.__version__,
        primary=dict(contrast=PAIRS[0], family="RAW_SHIFT", endpoint="L64", scope="MARGINAL"),
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, estimation=0.95, sparse_below=mi02.SPARSE),
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in modules.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def write_manifest(output):
    """SHA256 of every file written by the run."""
    files = sorted(path for path in output.rglob("*") if path.is_file())
    digests = {str(path.relative_to(output)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
    with open(output / "MANIFEST.json", "x") as stream:
        json.dump(dict(algorithm="SHA256", files=digests), stream, indent=2, sort_keys=True)


def final(output, tier):
    """Freeze the design, save every cutoff, then score HOLD and ALT once."""
    write_design(output, tier)
    mi02.save(output, "INFORMATION", information_table())
    cal, hold, alt = TIERS[tier]
    clock = [time.perf_counter()]
    maxima, totals = evaluate("CAL", 0, cal, CAL_CELLS, path_maxima)
    cutoffs, *tables = fit(maxima)
    for name, table in zip(("CALIBRATION", "POLICY_BOUNDS"), tables):
        mi02.save(output, name, table)
    divisors = [divisor_tables("CAL", CAL_CELLS, cal, totals)]
    clock.append(time.perf_counter())
    for role, count, cells, picks in (("HOLD", hold, HOLD_CELLS, HOLD_PICKS), ("ALT", alt, ALT_CELLS, ALT_PICKS)):
        alarms, totals = evaluate(role, 0, count, cells, functools.partial(arm_alarms, cutoffs=cutoffs, cells=cells))
        mi02.save(output, f"{role}_PARTITION", partition_table(alarms, picks))
        if role == "HOLD":
            named = zip(("HOLD_RISK", "HOLD_CONTRASTS", "HOLD_MARGINAL_CONTRASTS"), hold_tables(alarms))
        else:
            named = zip(("ALT_ESTIMATES", "ALT_CONTRASTS"), alternative_tables(alarms))
        for name, table in named:
            mi02.save(output, name, table)
        divisors.append(divisor_tables(role, cells, count, totals))
        clock.append(time.perf_counter())
    for name, tables in zip(("DIVISOR_CURVES", "ADAPTATION_LAGS", "FLOOR_COUNTS"), zip(*divisors)):
        mi02.save(output, name, sum(tables, []))
    stages = zip(("CAL", "HOLD", "ALT"), (cal, hold, alt), np.diff(clock))
    mi02.save(output, "STAGE_COST", [dict(role=role, bases=n, seconds=seconds) for role, n, seconds in stages])
    write_manifest(output)


def pilot(output, bases):
    """Time the exact scoring of every stage on the excluded PILOT role; every score is discarded unread."""
    seconds, cutoffs = [], np.zeros((len(ARMS), len(STRATA)))
    for index, cells in enumerate((CAL_CELLS, HOLD_CELLS, ALT_CELLS)):
        reduce = functools.partial(arm_alarms, cutoffs=cutoffs, cells=cells) if index else path_maxima
        begun = time.perf_counter()
        evaluate("PILOT", index * bases, (index + 1) * bases, cells, reduce)
        seconds.append((time.perf_counter() - begun) / bases)
    mi02.save(output, "PILOT_COST", [
        dict(stage=stage, bases=bases, seconds_per_base=cost) for stage, cost in zip(("CAL", "HOLD", "ALT"), seconds)])
    mi02.save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=float(np.dot((cal, hold, alt), seconds)))
        for tier, (cal, hold, alt) in TIERS.items()])
    write_manifest(output)


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of one fixed tier."""
    parser = argparse.ArgumentParser(description="MI05 past-only RMS and stratum-oracle controls on synthetic paths.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own role")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="bases to time in each stage")
    scored = modes.add_parser("final", help="calibrate and score the final roles once")
    scored.add_argument("--tier", choices=tuple(TIERS), required=True, help="count tier chosen after the pilot")
    for entry in (timing, scored):
        entry.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = vars(parser.parse_args(argv))
    mode, output = options.pop("mode"), options.pop("output")
    if options.get("bases", 2) < 2:
        parser.error("--bases must be at least 2")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    (pilot if mode == "pilot" else final)(output, **options)


if __name__ == "__main__":
    main()

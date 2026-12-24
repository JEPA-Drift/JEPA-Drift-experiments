"""IA-M1B exact Gaussian pilot: DEV ranking, CAL cutoffs, HOLD risk and ALT outcomes on synthetic N(0, I) scores."""
import argparse
import json
import math
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_ia_real_next import topd_masks
from experiments.pca_info_direction import SCORE_START, first_hit, gaussian_increments, page_path, predictable_direction
from experiments.pca_info_online import cost_vectors, masked_scan, online_masks
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

DIMENSIONS, J_GRID, ALPHAS = (20, 97), (0.05, 0.2231435513), (0.025, 0.05)
LENGTH, ONSET, USEFUL_LAST, LOSS_CAP = 375, 126, 250, 125
WINDOWS, ANCHORS, RADIAL_CAP = (16, 32, 64, 128), (126, 142, 158, 190, 250), 1.0
MASK_WINDOW, TOP_D, DEV_ALPHA, EVIDENCE_ALPHA = 128, 8, 0.05, 0.05
GAMMA = LENGTH / EVIDENCE_ALPHA
DRIFTS = ("HEAD", "SPARSE_UNKNOWN", "DIFFUSE", "TAIL")
COHORTS = ("DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT")
STREAMS = ("BACKGROUND", "DIRECTION")
METRICS = ("mse", "nonzero_axes", "zero_fraction", "cosine", "projected_information_fraction", "drift_gain")
SEED, BATCH_PATHS = 20261224, 16

LR_CONTROL = "LR_MEAN_UNSHRUNK"
LR_FAMILIES = MappingProxyType({
    "LR_MEAN": dict(estimator="MEAN", cap=RADIAL_CAP),
    "LR_JS": dict(estimator="JS", cap=RADIAL_CAP),
    "LR_SOFT0.5": dict(estimator="SOFT", multiplier=0.5, cap=RADIAL_CAP),
    "LR_SOFT1": dict(estimator="SOFT", multiplier=1.0, cap=RADIAL_CAP),
    "LR_INFO": dict(estimator="INFO", cap=RADIAL_CAP),
    LR_CONTROL: dict(estimator="MEAN", cap=None)})
SUBSETS = MappingProxyType({"HEAD_MIX_D4": slice(4), "HEAD_MIX_D8": slice(8),
                            "TAIL_MIX_D4": slice(-4, None), "TAIL_MIX_D8": slice(-8, None)})
REFERENCES = ("INFO_MIX_W128", "PREFIX_MIX_W128")
MIXTURES = (*REFERENCES, "FULL_MIX", *SUBSETS, "HEADTAIL_BANK", "INFO_TOPD8_MIX_W128")
ORACLES = MappingProxyType({j: f"ORACLE_SIGNMAX_J{j:.4f}" for j in J_GRID})
ROLES = MappingProxyType({
    **dict.fromkeys(LR_FAMILIES, "LR_FAMILY"), LR_CONTROL: "UNSHRUNK_WLCUSUM_STYLE_CONTROL",
    **{f"{arm}_W{w}": "WINDOW_DIAGNOSTIC" for arm, w in product(LR_FAMILIES, WINDOWS)},
    **dict.fromkeys(MIXTURES, "MIXTURE_CONTROL"), **dict.fromkeys(ORACLES.values(), "ORACLE")})
DEPLOYABLE = tuple(arm for arm, role in ROLES.items() if role not in ("WINDOW_DIAGNOSTIC", "ORACLE"))
ORACLE_ACCESS = "TRUE_DIRECTION_UP_TO_SIGN_AND_TRUE_MAGNITUDE_NO_ONSET"


@dataclass(frozen=True)
class Sizes:
    """Independent bases per cohort; alt and dev_alt count bases per drift family, J and K."""
    cal: int = 128
    hold: int = 256
    alt: int = 64
    dev_null: int = 64
    dev_alt: int = 16


@dataclass(frozen=True)
class World:
    """One score dimension with its root seed, mask selection cost and common mixture prior variance."""
    seed: int
    K: int
    cost: np.ndarray
    s2: float


def prior_variance(K):
    """Common mixture prior variance 2 log(H / 0.05) / (H K) shared by every mixture control."""
    return 2.0 * math.log(LENGTH / EVIDENCE_ALPHA) / (LENGTH * K)


def make_world(seed, K):
    """World of one K with the read-only MIX cost at the fixed evidence budget GAMMA."""
    cost = cost_vectors(GAMMA, K)["MIX"]
    cost.setflags(write=False)
    return World(seed, K, cost, prior_variance(K))


def generator(seed, cohort, K, base, stream, drift=None, j=None):
    """Generator of one keyed stream; null cohorts use code 0 for the drift family and J."""
    key = (COHORTS.index(cohort) + 1, K, 0 if drift is None else DRIFTS.index(drift) + 1,
           0 if j is None else J_GRID.index(j) + 1, base, STREAMS.index(stream) + 1)
    return np.random.default_rng(np.random.SeedSequence(seed, spawn_key=key))


def unit_direction(rng, drift, K):
    """(K,) unit direction: isotropic for DIFFUSE, else equal magnitudes and random signs on K // 4 axes."""
    if drift == "DIFFUSE":
        normal = rng.standard_normal(K)
        return normal / np.linalg.norm(normal)
    size = K // 4
    support = (rng.choice(K, size, replace=False) if drift == "SPARSE_UNKNOWN"
               else np.arange(size) if drift == "HEAD" else np.arange(K - size, K))
    direction = np.zeros(K)
    direction[support] = rng.choice((-1.0, 1.0), size) / math.sqrt(size)
    return direction


def null_paths(seed, cohort, K, bases):
    """(noise (B, H, K), independent isotropic unit directions (B, K)); only the oracle reads the directions."""
    noise = np.stack([generator(seed, cohort, K, b, "BACKGROUND").standard_normal((LENGTH, K)) for b in bases])
    return noise, np.stack([unit_direction(generator(seed, cohort, K, b, "DIRECTION"), "DIFFUSE", K) for b in bases])


def alt_paths(seed, cohort, K, drift, j, bases):
    """(paths (2B, H, K), signed unit directions (2B, K)): all plus shifts, then the minus shifts on the same bases."""
    noise = np.stack([generator(seed, cohort, K, b, "BACKGROUND", drift, j).standard_normal((LENGTH, K))
                      for b in bases])
    unit = np.stack([unit_direction(generator(seed, cohort, K, b, "DIRECTION", drift, j), drift, K) for b in bases])
    signed = np.concatenate([unit, -unit])
    paths = np.concatenate([noise, noise])
    paths[:, ONSET - 1:] += math.sqrt(2.0 * j) * signed[:, None]
    return paths, signed


@contextmanager
def timed(ledger, K, cohort, suite, n_paths):
    """Append the wall time of one scoring block and the number of paths it scored."""
    start = time.perf_counter()
    yield
    ledger.append(dict(K=K, cohort=cohort, suite=suite, scored_paths=n_paths, seconds=time.perf_counter() - start))


def lr_scores(world, Y, timer):
    """({arm: Page path}, {(family, window): anchor-day directions}) of every window and joint family maximum."""
    scores, anchors = {}, {}
    for arm, spec in LR_FAMILIES.items():
        options = dict(spec, cost=world.cost) if spec["estimator"] == "INFO" else spec
        with timer(arm, len(Y)):
            for window in WINDOWS:
                theta = predictable_direction(Y, window, **options)
                anchors[arm, window] = theta[:, np.subtract(ANCHORS, 1)]
                scores[f"{arm}_W{window}"] = page_path(gaussian_increments(Y, theta))
            scores[arm] = np.maximum.reduce([scores[f"{arm}_W{window}"] for window in WINDOWS])
    return scores, anchors


def mixture_scores(world, Y, timer):
    """{arm: mixture path} with warm-up masks and candidate starts from day 65; zero before that day."""
    burn = SCORE_START - 1

    def scan(mask=None, axes=slice(None)):
        y = Y[:, burn:, axes]
        active = np.ones(y.shape, dtype=bool) if mask is None else mask[:, burn:]
        return np.pad(masked_scan(y, active, world.s2)[0], ((0, 0), (burn, 0)))

    scores = {}
    for arm, order in zip(REFERENCES, ("INFO", "PREFIX")):
        with timer(arm, len(Y)):
            scores[arm] = scan(online_masks(Y, MASK_WINDOW, world.cost, order))
    with timer("FULL_MIX", len(Y)):
        scores["FULL_MIX"] = scan()
    with timer("HEADTAIL_BANK", len(Y)):
        scores.update({arm: scan(axes=axes) for arm, axes in SUBSETS.items()})
        scores["HEADTAIL_BANK"] = np.maximum.reduce([scores[arm] for arm in SUBSETS])
    with timer("INFO_TOPD8_MIX_W128", len(Y)):
        scores["INFO_TOPD8_MIX_W128"] = scan(topd_masks(Y, TOP_D, MASK_WINDOW))
    return scores


def oracle_score(Y, directions, j):
    """(B, H) maximum of the two Page paths at +/- the true-magnitude shift, so the supplied sign is irrelevant."""
    theta = math.sqrt(2.0 * j) * directions[:, None]
    return np.maximum(page_path(gaussian_increments(Y, theta)), page_path(gaussian_increments(Y, -theta)))


def evaluate(world, Y, directions, js, controls, timer):
    """lr_scores of Y; controls also adds the mixture arms and the oracle of each J in js."""
    scores, anchors = lr_scores(world, Y, timer)
    if controls:
        scores.update(mixture_scores(world, Y, timer))
        for j in js:
            with timer("ORACLE_SIGNMAX", len(Y)):
                scores[ORACLES[j]] = oracle_score(Y, directions, j)
    return scores, anchors


def path_maxima(path):
    """(B,) path maxima over the scored days 65..375."""
    return path[:, SCORE_START - 1:].max(axis=1)


def fit_cutoffs(maxima, alphas):
    """{arm: {alpha: (strict cutoff, rank k)}} from null path maxima."""
    return {arm: {alpha: strict_cutoff(values, alpha) for alpha in alphas} for arm, values in maxima.items()}


def strict_first_hit(path, cutoff):
    """(B,) first strict hit day or -1; an unattainable rank gives an infinite cutoff and no hit on any path."""
    return np.full(len(path), -1) if cutoff == math.inf else first_hit(path, cutoff)


def first_hits(path, fitted):
    """(alphas, B) first strict hit days at the cutoffs of one arm."""
    return np.stack([strict_first_hit(path, cutoff) for cutoff, _ in fitted.values()])


def null_cohort(world, cohort, n, reduce, controls, ledger):
    """{arm: reduce(arm, path) joined on its last axis} over bounded batches of independent null bases."""
    parts, timer = {}, partial(timed, ledger, world.K, cohort)
    for start in range(0, n, BATCH_PATHS):
        Y, directions = null_paths(world.seed, cohort, world.K, range(start, min(start + BATCH_PATHS, n)))
        for arm, path in evaluate(world, Y, directions, J_GRID, controls, timer)[0].items():
            parts.setdefault(arm, []).append(reduce(arm, path))
    return {arm: np.concatenate(values, axis=-1) for arm, values in parts.items()}


def alt_cohort(world, cohort, drift, j, n, cuts, controls, ledger):
    """({arm: hit days (alphas, 2 signs, n)}, {(family, window): metrics (2n, anchors, 6)}) of one ALT cell."""
    hits, metrics, timer = {}, {}, partial(timed, ledger, world.K, cohort)
    for start in range(0, n, BATCH_PATHS // 2):
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        Y, signed = alt_paths(world.seed, cohort, world.K, drift, j, bases)
        scores, anchors = evaluate(world, Y, signed, (j,), controls, timer)
        for arm, path in scores.items():
            days = first_hits(path, cuts[arm])
            hits.setdefault(arm, []).append(days.reshape(len(days), 2, len(bases)))
        for key, theta in anchors.items():
            metrics.setdefault(key, []).append(direction_metrics(theta, signed, j))
    return ({arm: np.concatenate(values, axis=-1) for arm, values in hits.items()},
            {key: np.concatenate(values) for key, values in metrics.items()})


def direction_metrics(theta, signed, j):
    """(paths, anchors, METRICS) offline errors; a zero estimate has no cosine, projected fraction 0 and gain 0."""
    delta = math.sqrt(2.0 * j) * signed[:, None]
    mse, energy = np.sum((theta - delta) ** 2, axis=-1), np.sum(theta * theta, axis=-1)
    zero = energy == 0.0
    cosine = np.full(energy.shape, np.nan)
    np.divide(np.sum(theta * delta, axis=-1), np.sqrt(2.0 * j * energy), out=cosine, where=~zero)
    return np.stack([mse, np.count_nonzero(theta, axis=-1), zero, cosine, np.where(zero, 0.0, cosine ** 2),
                     j - 0.5 * mse], axis=-1)


def labels(arm):
    """Identity columns; only DEPLOYABLE arms enter paired comparisons."""
    role = ROLES[arm]
    return dict(arm=arm, role=role, deployable=arm in DEPLOYABLE,
                access=ORACLE_ACCESS if role == "ORACLE" else "OBSERVED_SCORES_ONLY")


def day_counts(category):
    """First-hit counts: early 65..125, useful 126..250, late 251..375 and absent."""
    names = dict(early="PRE_ONSET", useful="USEFUL", late="LATE", absent="NONE")
    return {f"count_{name}": int((category == code).sum()) for name, code in names.items()}


def base_outcomes(days):
    """{outcome: (n,) per-base value} after averaging the two signs of hit days shaped (2, n)."""
    category, loss = endpoint(days)
    return {"CAPPED_LOSS": loss.mean(axis=0), "USEFUL_RECALL": (category == "USEFUL").mean(axis=0)}


def cutoff_rows(K, cuts, maxima):
    """One CAL row per arm and nominal alpha: strict rank cutoff and attained CAL risk."""
    rows = []
    for arm, alpha in product(cuts, ALPHAS):
        cutoff, k = cuts[arm][alpha]
        events, n = quiet_risk(maxima[arm], cutoff)
        rows.append(dict(K=K, **labels(arm), nominal_alpha=alpha, n_cal=n, rank_k=k, attainable=k <= n, cutoff=cutoff,
                         cal_events=events, cal_risk=events / n))
    return rows


def hold_rows(K, cuts, hold):
    """One HOLD row per arm and nominal alpha: attained null risk over days 65..375 with its Wilson interval."""
    rows = []
    for arm, (i, alpha) in product(hold, enumerate(ALPHAS)):
        days = hold[arm][i]
        events, n = int((days > 0).sum()), len(days)
        lower, upper = wilson(events, n)
        rows.append(dict(K=K, **labels(arm), nominal_alpha=alpha, cutoff=cuts[arm][alpha][0], n_hold=n, events=events,
                         risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def outcome_rows(K, drift, j, cuts, hits):
    """One ALT row per arm and nominal alpha; intervals are over bases after averaging both signs."""
    rows = []
    for arm, (i, alpha) in product(hits, enumerate(ALPHAS)):
        category, loss = endpoint(hits[arm][i])
        useful, base = category == "USEFUL", base_outcomes(hits[arm][i])
        recall, capped = mean_interval(base["USEFUL_RECALL"]), mean_interval(base["CAPPED_LOSS"])
        rows.append(dict(K=K, drift=drift, j=j, **labels(arm), nominal_alpha=alpha, cutoff=cuts[arm][alpha][0],
                         n_base=useful.shape[1], n_paths=useful.size, **day_counts(category),
                         useful_plus=int(useful[0].sum()), useful_minus=int(useful[1].sum()),
                         **{f"recall_{name}": value for name, value in recall.items()},
                         **{f"capped_loss_{name}": value for name, value in capped.items()},
                         mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(K, drift, j, hits, risk):
    """Exploratory paired ALT differences of deployable arms minus INFO/PREFIX at a common nominal alpha."""
    rows = []
    for i, alpha in enumerate(ALPHAS):
        base = {arm: base_outcomes(hits[arm][i]) for arm in DEPLOYABLE}
        for arm, reference in product(DEPLOYABLE, REFERENCES):
            if arm == reference:
                continue
            rows += [dict(K=K, drift=drift, j=j, arm=arm, reference=reference, nominal_alpha=alpha, outcome=outcome,
                          n_base=len(values), **mean_interval(values - base[reference][outcome]), level=0.95,
                          arm_hold_risk=risk[arm, alpha], reference_hold_risk=risk[reference, alpha],
                          comparison="COMMON_NOMINAL_ALPHA", status="EXPLORATORY")
                     for outcome, values in base[arm].items()]
    return rows


def diagnostic_rows(K, drift, j, metrics):
    """One offline row per LR family, window and anchor day; cosine averages only the nonzero estimates."""
    rows = []
    for (arm, window), (a, day) in product(metrics, enumerate(ANCHORS)):
        values = metrics[arm, window][:, a]
        cosine = values[:, METRICS.index("cosine")]
        defined = cosine[~np.isnan(cosine)]
        means = dict(zip(METRICS, values.mean(axis=0).tolist()))
        rows.append(dict(K=K, drift=drift, j=j, arm=arm, window=window, day=day, n_paths=len(values),
                         **{**means, "cosine": float(defined.mean()) if defined.size else math.nan},
                         cosine_paths=defined.size))
    return rows


def dev_rows(K, drift, j, cuts, hits):
    """Base-averaged DEV capped loss of each LR family in one cell, at the DEV_NULL cutoff."""
    rows = []
    for arm in LR_FAMILIES:
        loss, (cutoff, _) = base_outcomes(hits[arm][0])["CAPPED_LOSS"], cuts[arm][DEV_ALPHA]
        rows.append(dict(K=K, drift=drift, j=j, arm=arm, role=ROLES[arm], dev_alpha=DEV_ALPHA, dev_cutoff=cutoff,
                         attainable=math.isfinite(cutoff), n_base=len(loss), capped_loss=float(loss.mean())))
    return rows


def rank_families(rows):
    """DEV-only ranking by equal-cell mean capped loss; ties keep declared order and the control is unranked."""
    scope = "_".join(f"K{K}" for K in sorted({row["K"] for row in rows}))
    cells = {arm: [row for row in rows if row["arm"] == arm] for arm in LR_FAMILIES}
    score = {arm: float(np.mean([row["capped_loss"] for row in group])) for arm, group in cells.items()}
    order = sorted((arm for arm in LR_FAMILIES if arm != LR_CONTROL), key=score.get)
    return [dict(scope=scope, arm=arm, role=ROLES[arm], n_cells=len(cells[arm]), mean_capped_loss=score[arm],
                 rank=order.index(arm) + 1 if arm in order else math.nan,
                 tied=arm in order and sum(score[other] == score[arm] for other in order) > 1,
                 cutoffs_attainable=all(row["attainable"] for row in cells[arm]), status="DEV_ONLY_DESCRIPTIVE")
            for arm in LR_FAMILIES]


def cost_rows(ledger):
    """Scoring seconds per K, cohort and suite, with the number of scored paths as denominator."""
    keys = ["K", "cohort", "suite"]
    table = pd.DataFrame(ledger).groupby(keys, sort=False, as_index=False)[["scored_paths", "seconds"]].sum()
    return table.assign(seconds_per_path=table["seconds"] / table["scored_paths"]).to_dict("records")


def run_dimension(seed, K, sizes):
    """{table: rows} of one K: DEV cells, then CAL cutoffs, HOLD risk and ALT outcomes on disjoint cohorts."""
    world, ledger, cells = make_world(seed, K), [], tuple(product(DRIFTS, J_GRID))

    def maxima(arm, path):
        return path_maxima(path)

    dev_cuts = fit_cutoffs(null_cohort(world, "DEV_NULL", sizes.dev_null, maxima, False, ledger), (DEV_ALPHA,))
    dev = []
    for drift, j in cells:
        hits, _ = alt_cohort(world, "DEV_ALT", drift, j, sizes.dev_alt, dev_cuts, False, ledger)
        dev += dev_rows(K, drift, j, dev_cuts, hits)
    print(f"K={K}: DEV done", file=sys.stderr, flush=True)
    cal = null_cohort(world, "CAL", sizes.cal, maxima, True, ledger)
    cuts = fit_cutoffs(cal, ALPHAS)
    hold = hold_rows(K, cuts, null_cohort(world, "HOLD", sizes.hold,
                                          lambda arm, path: first_hits(path, cuts[arm]), True, ledger))
    risk = {(row["arm"], row["nominal_alpha"]): row["risk"] for row in hold}
    print(f"K={K}: CAL and HOLD done", file=sys.stderr, flush=True)
    outcomes, paired, diagnostics = [], [], []
    for drift, j in cells:
        hits, metrics = alt_cohort(world, "ALT", drift, j, sizes.alt, cuts, True, ledger)
        outcomes += outcome_rows(K, drift, j, cuts, hits)
        paired += paired_rows(K, drift, j, hits, risk)
        diagnostics += diagnostic_rows(K, drift, j, metrics)
    print(f"K={K}: ALT done", file=sys.stderr, flush=True)
    return dict(DEV=dev, CUTOFFS=cutoff_rows(K, cuts, cal), HOLD=hold, OUTCOMES=outcomes, PAIRED=paired,
                DIAGNOSTICS=diagnostics, COST=cost_rows(ledger))


def design(seed, dimensions, sizes):
    """Deterministic design metadata of one run; wall times stay in COST.csv."""
    return dict(
        stage="IA_M1B_GAUSSIAN_PILOT", seed=seed, dimensions=dimensions, sizes=asdict(sizes),
        size_profile="PILOT" if sizes == Sizes() else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        key="SEEDSEQUENCE(SEED, SPAWN_KEY=(COHORT, K, DRIFT, J, BASE, STREAM)), CODES FROM 1, 0 FOR NULL DRIFT AND J",
        codes=dict(cohort=COHORTS, drift=DRIFTS, j=J_GRID, stream=STREAMS),
        data=dict(source="SYNTHETIC_ONLY", noise="KNOWN_WHITENED_IID_N(0,I)", j="SQUARED_SHIFT_NORM / 2",
                  support="K // 4 AXES, EQUAL MAGNITUDES, RANDOM SIGNS; DIFFUSE IS ISOTROPIC",
                  signs="PLUS AND MINUS SHIFTS SHARE BACKGROUND AND DIRECTION"),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   useful_loss="DAY - 125", hit="FIRST_STRICT_GT", onset_reset=False),
        lr=dict(families=dict(LR_FAMILIES), windows=WINDOWS, family_score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        mixture=dict(arms=MIXTURES, mask_window=MASK_WINDOW, top_d=TOP_D, prior="2 log(H / 0.05) / (H K)",
                     s2={str(K): prior_variance(K) for K in dimensions}),
        evidence=dict(gamma=GAMMA, role="FIXED_EVIDENCE_BUDGET_FOR_MASK_SELECTION_NOT_ATTAINED_RISK"),
        oracle=dict(arms=list(ORACLES.values()), access=ORACLE_ACCESS, score="MAX_OVER_TWO_SIGNS_CALIBRATED_JOINTLY",
                    null="INDEPENDENT ISOTROPIC UNIT DIRECTION PER NULL BASE", comparison="NEVER_DEPLOYABLE"),
        calibration=dict(alphas=ALPHAS, rule="STRICT_CUTOFF_OF_CAL_PATH_MAXIMA", unattainable="INFINITE_ALL_MISS"),
        selection=dict(alpha=DEV_ALPHA, rule="EQUAL_CELL_MEAN_OF_BASE_AVERAGED_CAPPED_LOSS", cohorts=COHORTS[:2]),
        diagnostics=dict(days=ANCHORS, gain="J - MSE / 2", zero="COSINE UNDEFINED, PROJECTED FRACTION 0, GAIN 0",
                         use="OFFLINE_ONLY"),
        timing="SCORING ONLY; SIMULATION, CUTOFFS AND DIAGNOSTICS EXCLUDED",
        roles=dict(ROLES), not_run=("HUBER_FULL", "MULTISCALE", "NUISANCE_STRATA"))


def main(argv=None):
    """Command-line entry point: run the requested dimensions and write aggregate tables to a new directory."""
    parser = argparse.ArgumentParser(description="IA-M1B exact Gaussian pilot.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dimension", type=int, choices=DIMENSIONS, help="one score dimension; default runs both")
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in asdict(Sizes()).items():
        parser.add_argument(f"--n-{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = Sizes(**{name: getattr(args, f"n_{name}") for name in asdict(Sizes())})
    if args.output.exists() or args.seed < 0 or min(asdict(sizes).values()) < 1:
        parser.error("need a new output directory, a non-negative seed and positive counts")
    dimensions = DIMENSIONS if args.dimension is None else (args.dimension,)
    args.output.mkdir(parents=True)
    runs = [run_dimension(args.seed, K, sizes) for K in dimensions]
    tables = {name: [row for run in runs for row in run[name]] for name in runs[0]}
    for name, rows in {**tables, "SELECTION": rank_families(tables["DEV"])}.items():
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
    metadata = json.dumps(design(args.seed, dimensions, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

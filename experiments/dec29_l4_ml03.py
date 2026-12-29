"""ML03 raw, odd and tangent codes of one frozen map at one center in common odd units.

encode_codes gives phi(x) - phi(c), [phi(x) - phi(2c - x)] / 2 and (x - c) J on the same rows. RAW
minus ODD is the even part of phi about c, and ODD minus TANGENT the odd nonlinear remainder. An
affine phi has three equal codes.

Recipes: COMMON_ZERO, the primary, divides all codes by the NORM population SD of the ODD code and
keeps latent center zero. COMMON_MEAN then subtracts the NORM mean of each code. NATIVE is the
R29 recipe, own mean and SD for RAW, zero and own SD for ODD and TANGENT. Every strategy, a recipe
with a code, gets its own CAL cut, so NATIVE contrasts compare full procedures.

Cuts: k = floor(alpha (n + 1)), ascending rank n + 1 - k of whole-path maxima, strict crossing, the
larger of the CLEAN and X2 cuts. k = 0 gives an infinite cut. The maxima are already joint over
the Page windows. Each condition bound is marginal over CAL and holds per strategy, not jointly.
The product alpha (n + 1) is exact in the decimal digits of alpha, without a tolerance.

Access: affine probes of a verified null location score, fitted on one null sample and judged on
another. The expected explained energy of a fixed probe is at most J = b' C^+ b. ODD has J at
least that of RAW only at the true center of a symmetric null with an odd score, and not after a
truncation of rank. Without a score only the finite mean response is given, which is no Fisher
information and no KL.

Uncertainty: a loss contrast has one paired difference per independent base, and an access mean
one gain per independent row. So the design effect DEFF is 1, set by design and not estimated. It
scales the variance of each mean, and deff is reported with the standard error. Loss intervals are
two-sided 95% paired t intervals with n - 1 degrees of freedom, for one contrast at a time.

Supplied by the caller: frozen view, qualified tangent, center digest, cohorts with base ids and,
for access, the score with the record that verified it. True centers, shifts and scores are
privileged diagnostics. Nothing here trains, writes, or reads a file.
"""
import math
from decimal import Decimal
from functools import lru_cache, partial
from itertools import product
from typing import Callable, NamedTuple

import numpy as np

from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_tangent as tg
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, OBS_DIM, PRIVATE_SCALE_X2
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, embedding_rank

RAW, ODD, TANGENT = KINDS = ("RAW_CENTERED", "ODD", "TANGENT")
COMMON_ZERO, COMMON_MEAN, NATIVE = RECIPES = ("COMMON_ZERO", "COMMON_MEAN", "NATIVE")
TWIN, SHARED, PRIVATE = "UNCHANGED_TWIN", "SHARED_SHIFT", "PRIVATE_SHIFT"
PAIRS = ((RAW, ODD), (TANGENT, ODD), (RAW, TANGENT))
READINGS = {COMMON_ZERO: "PRIMARY_CODE_CHANGE", COMMON_MEAN: "SECONDARY_CODE_CHANGE",
            NATIVE: "FULL_PROCEDURE"}
CONTRASTS = (
    *(((recipe, left), (recipe, right), READINGS[recipe])
      for recipe, (left, right) in product(RECIPES, PAIRS)),
    *(((COMMON_MEAN, kind), (COMMON_ZERO, kind), "RECENTERING") for kind in KINDS),
    *(((NATIVE, kind), (COMMON_ZERO, kind), "FULL_PROCEDURE") for kind in KINDS))
NULLS = tuple((condition, TWIN) for condition in monitor.STRATA)
WITHHELD, NOT_ESTABLISHED = "WITHHELD", "NOT_ESTABLISHED"
FINITE = "FINITE_MEAN_RESPONSE_WITHOUT_FISHER_OR_KL_CLAIM"
ALPHA, CHUNK, RANK_RTOL, SCORE_SE = 0.05, 32, 1e-5, 6.0
DEFF, PAIRED_T = 1.0, "PAIRED_T_95_OVER_INDEPENDENT_BASES"


class Episode(NamedTuple):
    """One-based first and last useful tick, penalty c without a useful hit, and the horizon."""
    first: int = d0.ONSET + 1
    last: int = d0.ONSET + 64
    cap: int = monitor.LOSS_CAP
    ticks: int = d0.TICKS

    @property
    def length(self):
        """Window length h."""
        return self.last - self.first + 1


class Frozen(NamedTuple):
    """Deployed view, its tangent at the fixed center and the view code of that center."""
    view: Callable
    tangent: tg.Tangent
    origin: np.ndarray


class Cohort(NamedTuple):
    """Independent base ids, (condition, change) places and draw(place, bases) -> raw paths."""
    bases: np.ndarray
    places: tuple
    draw: Callable


class Transform(NamedTuple):
    """Latent center and scale of one strategy."""
    center: np.ndarray
    scale: np.ndarray


class Score(NamedTuple):
    """Null location score of raw rows, its second moment and the record that verified it."""
    call: Callable
    energy: float
    verified_by: str


class Result(NamedTuple):
    """Fits, cuts, {role: {(place, strategy): summaries}} and the table rows of one run."""
    transforms: dict
    withheld: tuple
    cuts: dict
    values: dict
    rows: list


def freeze(view, tangent, center_sha256, unit=None):
    """Frozen, if the center has its digest and the tangent is the slope of the view there.

    unit (64,) is the PRETRAIN SD of each input column, 1 if not given.
    """
    center, unit = tangent.center, np.ones(OBS_DIM) if unit is None else unit
    if array_sha256(center) != center_sha256:
        raise ValueError("the tangent has another center than the validated one")

    def call(rows):
        """Codes of raw rows in the padded batches of B01."""
        return ic.encode({"VIEW": view}, rows[None], {})["VIEW"][0, 0]

    slope = tangent.jacobian * unit[:, None]
    found = tg.central_difference(call, center, unit, tg.RULE["deployed_step"])
    if not np.abs(found - slope).max() <= tg.RULE["deployed_rtol"] * np.abs(slope).max():
        raise ValueError("the tangent is not the derivative of the view at the center")
    return Frozen(view, tangent, call(center[None])[0])


def affine_witness(encoder, center):
    """Frozen of a LinearEncoder of width 8, whose three codes must agree at every row."""
    tangent = tg.make_tangent(center, encoder.gain[:, None] * encoder.weights)
    return freeze(encoder.transform, tangent, array_sha256(tangent.center))


def encode_codes(frozen, paths):
    """{kind: (base, tick, 8) codes} of raw paths (base, tick, 64), before any scale."""
    stored = ic.encode({"VIEW": frozen.view}, paths, {"CENTER": frozen.tangent.center})["VIEW"]
    return {RAW: stored[:, 0] - frozen.origin, ODD: ic.odd(stored, 1),
            TANGENT: tg.tangent_codes(frozen.tangent, paths)}


def fit_transforms(codes, origin):
    """({(recipe, kind): Transform}, withheld strategies) from CLEAN NORM codes.

    A constant ODD column leaves no common unit and raises. A constant column of another code
    withholds its NATIVE strategy alone.
    """
    flat = {kind: codes[kind].reshape(-1, codes[kind].shape[-1]) for kind in KINDS}
    floor = monitor.CONSTANT_RTOL * np.abs(flat[RAW] + origin).max(axis=0)
    mean = {kind: rows.mean(axis=0) for kind, rows in flat.items()}
    scale = {kind: rows.std(axis=0) for kind, rows in flat.items()}
    if not (scale[ODD] > floor).all():
        raise ValueError("ODD has a constant column in NORM, so no common unit exists")
    zero, found = np.zeros(len(floor)), {}
    for kind in KINDS:
        found[COMMON_ZERO, kind] = Transform(zero, scale[ODD])
        found[COMMON_MEAN, kind] = Transform(mean[kind], scale[ODD])
        if (scale[kind] > floor).all():
            found[NATIVE, kind] = Transform(mean[RAW] if kind == RAW else zero, scale[kind])
    return found, tuple((NATIVE, kind) for kind in KINDS if (NATIVE, kind) not in found)


def rank_cut(maxima, alpha):
    """(strict cut, k) of one condition, with an infinite cut if k = 0.

    k is exact in the printed decimal digits of alpha, as in audit_metrics.rank_boundary.
    """
    values = np.asarray(maxima)
    if (values.ndim != 1 or values.size == 0 or values.dtype.kind not in "iuf"
            or not np.isfinite(values).all()):
        raise ValueError("CAL maxima must be a nonempty finite numeric vector")
    if not isinstance(alpha, (float, np.floating)) or not 0 < alpha < 1:
        raise ValueError("alpha must be a float scalar in (0, 1)")
    n = len(values)
    k = int(Decimal(str(alpha)) * (n + 1))
    return (float(np.sort(values)[n - k]) if k else math.inf), k


def calibrate(maxima, alpha, ticks):
    """Composite monitor.Threshold of {condition: (base,) whole-path maxima}."""
    found = {condition: rank_cut(maxima[condition], alpha) for condition in monitor.STRATA}
    cuts, (n,) = {name: cut for name, (cut, _) in found.items()}, {*map(len, maxima.values())}
    largest, level = max(cuts.values()), found[CLEAN][1] / (n + 1)
    binding = tuple(name for name, cut in cuts.items() if cut == largest)
    return monitor.Threshold(largest, alpha, level, binding, cuts, n, ticks)


def check_cohorts(cohorts):
    """Raise unless the four roles have their places and share no base id."""
    places = {role: set(cohort.places) for role, cohort in cohorts.items()}
    changes = {change for _, change in places.get(ALT, ())}
    expected = {NORM: {(CLEAN, TWIN)}, CAL: set(NULLS), HOLD: set(NULLS),
                ALT: set(product(monitor.STRATA, changes | {TWIN}))}
    if places != expected:
        raise ValueError(f"expected the cohort places {expected}, got {places}")
    bases = np.concatenate([cohort.bases for cohort in cohorts.values()])
    if len(np.unique(bases)) < len(bases):
        raise ValueError("a base id occurs twice, within a role or in two roles")


def shift_paths(paths, shift, episode):
    """Paths with a fixed input shift on the useful ticks alone, added after any nuisance."""
    moved = paths.copy()
    moved[:, episode.first - 1:episode.last] += shift
    return moved


def matched_shifts(world, kl):
    """Privileged {change: (64,) shift} of equal input KL per tick in the CLEAN linear source.

    PRIVATE moves the independent private columns alike. X2 lowers its KL and not that of SHARED.
    """
    if world.nonlinear:
        raise ValueError("equal mean-shift KL is defined here for the linear source only")
    shared = d0.target_moments(world, d0.make_target(world, d0.MEAN, kl))[0]
    private = np.zeros(OBS_DIM)
    private[d0.SHARED_DIM:] = d0.PRIVATE_SD * math.sqrt(2.0 * kl / d0.PRIVATE_DIM)
    return {SHARED: shared, PRIVATE: private}


def score_paths(transform, codes, metric):
    """(base, tick) joint Page scores of one strategy."""
    return kernels.score_arm(metric, (codes - transform.center) / transform.scale).path


def draw_rows(cohort, place, bases, episode):
    """Raw paths of some bases, of the calibrated horizon."""
    rows = cohort.draw(place, bases)
    if rows.shape != (len(bases), episode.ticks, OBS_DIM):
        raise ValueError(f"{place} paths have shape {rows.shape}")
    return rows


def stream(frozen, transforms, cohort, keep, *, episode, metric):
    """{(place, strategy): values} that keep(strategy, scores) gives for every path.

    All places share rows and scores before the episode, and a changed path has the rows of its
    twin outside the episode.
    """
    before, parts = episode.first - 1, {}
    for start in range(0, len(cohort.bases), CHUNK):
        bases, twins, early = cohort.bases[start:start + CHUNK], {}, {}
        for place in sorted(cohort.places, key=lambda place: (place[1] != TWIN, place)):
            rows = draw_rows(cohort, place, bases, episode)
            twin = twins.setdefault(place[0], rows)
            first = next(iter(twins.values()))
            if not (np.array_equal(rows[:, :before], first[:, :before])
                    and (place[1] == TWIN or np.array_equal(
                        rows[:, episode.last:], twin[:, episode.last:]))):
                raise ValueError(f"{place} is not paired with its twin outside the episode")
            codes = encode_codes(frozen, rows)
            for strategy, transform in transforms.items():
                scores = score_paths(transform, codes[strategy[1]], metric)
                reference = early.setdefault(strategy, scores[:, :before])
                if not np.array_equal(scores[:, :before], reference, equal_nan=True):
                    raise ValueError(f"{place} {strategy} scores read later rows")
                parts.setdefault((place, strategy), []).append(keep(strategy, scores))
    return {place: np.concatenate(part) for place, part in parts.items()}


def summarize(scores, cut, episode):
    """(base, 3): first hit, then the margin to the cut over the horizon and over the episode."""
    window = scores[:, episode.first - 1:episode.last]
    if math.isinf(cut.boundary):
        hits = np.where(np.isnan(scores).any(axis=1), monitor.INVALID, monitor.NO_ALARM)
    else:
        hits = monitor.first_alarms(scores, cut)
    margins = (part.max(axis=1) - cut.boundary for part in (scores, window))
    return np.stack([hits, *margins], axis=1)


def _mean(values):
    """Mean, or None if it is undefined or infinite."""
    value = float(np.mean(values)) if len(values) else math.nan
    return value if math.isfinite(value) else None


def _useful(values, episode):
    return (values[:, 0] >= episode.first) & (values[:, 0] <= episode.last)


def _paired(left, right, margin):
    """Status, number of bases and mean change of one margin column, left minus right."""
    with np.errstate(invalid="ignore"):
        change = _mean(left[:, margin] - right[:, margin])
    invalid = (np.stack([left[:, 0], right[:, 0]]) == monitor.INVALID).any()
    fields = {"n_base": len(left), "margin_change": change}
    return {**fields, "status": WITHHELD if invalid else COMPLETE}


def _counts(left, right):
    """2 x 2 table of two paired indicators and the net left gain."""
    found = {"both": left & right, "left_only": left & ~right, "right_only": right & ~left,
             "neither": ~left & ~right}
    counts = {name: int(cell.sum()) for name, cell in found.items()}
    return {**counts, "net": counts["left_only"] - counts["right_only"]}


def alarm_contrast(left, right):
    """Paired whole-horizon crossings and margins of two summaries, left minus right."""
    fields = _paired(left, right, 1)
    if fields["status"] == COMPLETE:
        fields.update(_counts(left[:, 0] > 0, right[:, 0] > 0))
        fields.update(risk_difference=fields["net"] / len(left), equivalence=NOT_ESTABLISHED)
    return fields


@lru_cache(maxsize=None)
def t_quantile(df, level=0.95):
    """Two-sided Student t critical value for a whole df of at least 1.

    P(|T| <= sqrt(df) tan(angle)) is a finite sum in sin and cos of the angle, which rises with
    the angle and is solved here by bisection.
    """
    low, high, odd = 0.0, math.pi / 2.0, df % 2
    for _ in range(64):
        angle = (low + high) / 2.0
        term, total = math.cos(angle) ** odd, 0.0
        for power in range(odd, df - 1, 2):
            total += term
            term *= math.cos(angle) ** 2 * (power + 1) / (power + 2)
        mass = math.sin(angle) * total
        mass = 2.0 * (angle + mass) / math.pi if odd else mass
        low, high = (angle, high) if mass < level else (low, angle)
    return math.sqrt(df) * math.tan(low)


def paired_t(name, left, right):
    """Paired mean difference, left minus right, with its SE and two-sided 95% t bounds.

    b03 checks the pairing and gives the SE at a design effect of 1, scaled here by sqrt(DEFF).
    Equal differences have neither an SE nor bounds.
    """
    measured = b03.contrast(name, left, right)
    fields = {end: measured[end] for end in ("delta", "se", "lo95", "hi95", "interval")}
    if fields["se"] is not None:
        fields["se"] *= math.sqrt(DEFF)
        half = t_quantile(len(left) - 1) * fields["se"]
        fields.update(lo95=fields["delta"] - half, hi95=fields["delta"] + half, interval=PAIRED_T)
    return fields


def loss_contrast(left, right, episode):
    """Paired useful counts, episode margins and losses at both penalties, left minus right.

    With delta(c) = delta(h) - (c - h) net / n, sign_change_penalty is the empirical c of sign
    change, and None if net = 0, where the difference is constant in c.
    """
    fields = _paired(left, right, 2)
    if fields["status"] != COMPLETE:
        return fields
    useful = [_useful(values, episode) for values in (left, right)]
    delays = [values[:, 0] - episode.first + 1 for values in (left, right)]
    both, length = useful[0] & useful[1], episode.length
    fields.update(_counts(*useful), timing_change=_mean((delays[0] - delays[1])[both]))
    for name, penalty in (("loss_h", length), ("loss_c", episode.cap)):
        losses = [np.where(*part, float(penalty)) for part in zip(useful, delays)]
        measured = paired_t(f"ML03_{name.upper()}", *losses)
        fields.update({f"{name}_{field}": value for field, value in measured.items()})
    fields.update(deff=DEFF, t_df=len(left) - 1)
    net, change = fields["net"], fields["loss_h_delta"]
    fields["sign_change_penalty"] = length + change * len(left) / net if net else None
    return fields


def arm_fields(values, episode):
    """First-hit counts and mean whole-horizon margin of one strategy."""
    hits = values[:, 0]
    counts = {"n_invalid": hits == monitor.INVALID, "n_alarm": hits > 0,
              "n_prealarm": (hits > 0) & (hits < episode.first),
              "n_useful": _useful(values, episode), "n_late": hits > episode.last}
    return {"n_base": len(hits), "mean_margin": _mean(values[:, 1]),
            **{name: int(found.sum()) for name, found in counts.items()}}


def build_rows(values, cuts, episode, metric):
    """ARM rows and paired rows of both final roles; a contrast of a withheld arm is absent."""
    table = []
    for role, found in values.items():
        compare = partial(loss_contrast, episode=episode) if role == ALT else alarm_contrast
        for place in dict.fromkeys(place for place, _ in found):
            shared = {"role": role, "condition": place[0], "change": place[1], "metric": metric}
            for strategy, cut in cuts.items():
                own = found[place, strategy]
                row = {**shared, "recipe": strategy[0], "kind": strategy[1]}
                table.append({**row, "record": "ARM", "cut": cut.boundary,
                              "binding": cut.binding, **arm_fields(own, episode)})
                if place[1] != TWIN:
                    twin = found[(place[0], TWIN), strategy]
                    table.append({**row, "record": "SHIFT_MINUS_TWIN", **compare(own, twin)})
                elif role == HOLD and place[0] == PRIVATE_SCALE_X2:
                    clean = found[(CLEAN, TWIN), strategy]
                    table.append({**row, "record": "X2_MINUS_CLEAN", **compare(own, clean)})
            table.extend({
                **shared, "record": "CONTRAST", "left": left, "right": right, "reading": reading,
                **compare(found[place, left], found[place, right])}
                for left, right, reading in CONTRASTS if left in cuts and right in cuts)
    return table


def run(frozen, cohorts, *, episode=Episode(), metric=kernels.DIAGONAL, alpha=ALPHA):
    """Result of every strategy: NORM scales, CAL cuts, then HOLD and ALT at the fixed cuts."""
    check_cohorts(cohorts)
    norm, score = cohorts[NORM], partial(stream, frozen, episode=episode, metric=metric)
    rows = draw_rows(norm, (CLEAN, TWIN), norm.bases, episode)
    transforms, withheld = fit_transforms(encode_codes(frozen, rows), frozen.origin)
    maxima = score(transforms, cohorts[CAL], lambda strategy, scores: scores.max(axis=1))
    cuts = {strategy: calibrate({place[0]: maxima[place, strategy] for place in NULLS}, alpha,
                                episode.ticks) for strategy in transforms}

    def keep(strategy, scores):
        """Hits and margins at the cut of one strategy."""
        return summarize(scores, cuts[strategy], episode)

    values = {role: score(transforms, cohorts[role], keep) for role in (HOLD, ALT)}
    return Result(transforms, withheld, cuts, values,
                  build_rows(values, cuts, episode, metric))


def gaussian_score(mean, covariance, shift, verified_by):
    """Score of a Gaussian mean along a finite shift; its energy is twice the KL of that shift."""
    weights = np.linalg.solve(covariance, shift)
    return Score(lambda rows: (rows - mean) @ weights, float(shift @ weights), verified_by)


def linear_access(jacobian, covariance, shift):
    """J = b' C^+ b of the code (x - c) jacobian for Gaussian rows, the ceiling of its probe."""
    response = jacobian.T @ shift
    code = jacobian.T @ covariance @ jacobian
    return float(response @ np.linalg.pinv(code, rcond=RANK_RTOL ** 2, hermitian=True) @ response)


def fit_probe(codes, target, rank=None):
    """(codes -> prediction, rank) of least squares on the leading principal directions."""
    center, level = codes.mean(axis=0), target.mean()
    left, size, axes = np.linalg.svd(codes - center, full_matrices=False)
    kept = int((size > RANK_RTOL * size[0]).sum())
    kept = kept if rank is None else min(kept, rank)
    weights = axes[:kept].T @ (left[:, :kept].T @ (target - level) / size[:kept])
    return lambda rows: level + (rows - center) @ weights, kept


def access_rows(fit, check, score, fit_rows, check_rows):
    """Held-out energy of one score explained by each code, at own and at matched rank."""
    target, held = score.call(fit_rows), score.call(check_rows)
    for values, expected in ((held, 0.0), (held ** 2, score.energy)):
        error = _standard_error(values, ddof=0)
        if not abs(values.mean() - expected) <= SCORE_SE * error:
            raise ValueError(f"the score of {score.verified_by} does not fit the null rows")
    matched = min(fit_probe(fit[kind], target)[1] for kind in KINDS)
    table = []
    for rule, rank in (("OWN_RANK", None), ("MATCHED_RANK", matched)):
        gains = {}
        for kind in KINDS:
            probe, kept = fit_probe(fit[kind], target, rank)
            gains[kind] = held ** 2 - (held - probe(check[kind])) ** 2
            inner = target ** 2 - (target - probe(fit[kind])) ** 2
            table.append({"record": "ACCESS", "kind": kind, "rank_rule": rule, "rank": kept,
                          "in_sample": float(inner.mean()), **_spread(gains[kind]),
                          "energy": score.energy, "verified_by": score.verified_by})
        table.extend({"record": "ACCESS_CONTRAST", "left": left, "right": right,
                      "rank_rule": rule, **_spread(gains[left] - gains[right])}
                     for left, right in PAIRS)
    return table


def _standard_error(values, ddof=1):
    """Standard error of a mean over independent rows, with the variance scaled by DEFF."""
    return float(math.sqrt(DEFF) * values.std(ddof=ddof) / math.sqrt(len(values)))


def _spread(values):
    """Mean explained energy over independent held-out rows, its standard error and deff."""
    return {"explained": float(values.mean()), "se": _standard_error(values), "deff": DEFF}


def diagnose(frozens, scale, fit_rows, check_rows, shifts, scores=None):
    """Geometry, finite response and score access of {center name: Frozen} in one common scale.

    fit_rows and check_rows are independent CLEAN null rows (n, 64) outside every detector role.
    A shift without an entry in scores has a finite response and no access row.
    """
    if len(np.unique(np.concatenate([fit_rows, check_rows]), axis=0)) < (
            len(fit_rows) + len(check_rows)):
        raise ValueError("diagnostic rows must be distinct across FIT and CHECK")
    table = []
    for name, frozen in frozens.items():
        def read(rows, frozen=frozen):
            """{kind: (n, 8) codes} in the common scale about zero."""
            return {kind: found[0] / scale
                    for kind, found in encode_codes(frozen, rows[None]).items()}

        place = {"center": name, "center_sha256": array_sha256(frozen.tangent.center)}
        fit, check = read(fit_rows), read(check_rows)
        found = [{"record": "GEOMETRY", "kind": kind,
                  "mean_norm": float(np.linalg.norm(codes.mean(axis=0))),
                  "mean_variance": float(codes.var(axis=0).mean()),
                  "effective_rank": embedding_rank(codes)[1]} for kind, codes in check.items()]
        for left, right in PAIRS:
            gap = check[left] - check[right]
            found.append({"record": "GAP", "left": left, "right": right,
                          "rms": float(np.sqrt(np.mean(gap ** 2))),
                          "largest": float(np.abs(gap).max())})
        for change, shift in shifts.items():
            moved, rows = read(check_rows + shift), []
            for kind, codes in check.items():
                mean = (moved[kind] - codes).mean(axis=0)
                inverse = np.linalg.pinv(np.cov(codes.T, bias=True), rcond=RANK_RTOL ** 2,
                                         hermitian=True)
                rows.append({"record": "RESPONSE", "kind": kind, "reading": FINITE,
                             "response_norm": float(np.linalg.norm(mean)),
                             "standardized_energy": float(mean @ inverse @ mean)})
            if scores and change in scores:
                rows += access_rows(fit, check, scores[change], fit_rows, check_rows)
            found += [{"change": change, **row} for row in rows]
        table += [{**place, **row} for row in found]
    return table

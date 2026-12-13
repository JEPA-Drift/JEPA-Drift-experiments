import math
from fractions import Fraction

from scipy.optimize import brentq
from scipy.stats import binom, norm

from experiments import jr_gaussian_state as st

PRIMARY = ("JEPA_REPAIRED8_FULL", "PCA_COMMON8_FULL")


def readout_witness(center, weights, path):
    """Apply a frozen transform with scalar dot products."""
    return [[math.fsum((x - m) * w for x, m, w in zip(row, center, axis, strict=True))
             for axis in weights] for row in path]


def _predict(path, t, cost, window):
    d = len(cost)
    if t == 0:
        return [i == 0 for i in range(d)]
    start = max(0, t - window)
    count = t - start
    means = [math.fsum(path[i][j] for i in range(start, t)) / count for j in range(d)]
    information = [max(0., mu**2 - 1 / count) / 2 for mu in means]
    order = sorted(range(d), key=lambda j: (-information[j], j))
    peak, subtotal, size = -math.inf, 0., 0
    for i, index in enumerate(order):
        subtotal += information[index]
        gain = subtotal / cost[i]
        if gain > peak:
            peak, size = gain, i + 1
    chosen = set(order[:size])
    return [j in chosen for j in range(d)]


def scan_witness(paths, cost, *, window, s2, policy, threshold):
    """Recompute the scan by explicit backwards accumulation over starts."""
    if policy not in ("FULL", "INFO") or window < 1 or not math.isfinite(s2) or s2 <= 0:
        raise ValueError("invalid scalar scan parameters")
    results = []
    for path in paths:
        if len(path) == 0:
            raise ValueError("empty path")
        d = len(path[0])
        if d < 1 or any(len(row) != d for row in path):
            raise ValueError("ragged or empty score coordinates")
        if policy == "INFO" and (cost is None or len(cost) != d or any(c <= 0 for c in cost)):
            raise ValueError("INFO requires positive costs")
        mask = [[True] * d for _ in path] if policy == "FULL" else [
            _predict(path, t, cost, window) for t in range(len(path))]
        scores = []
        for t in range(len(path)):
            counts, totals, best = [0] * d, [0.] * d, -math.inf
            for i in range(t, -1, -1):
                for j, keep in enumerate(mask[i]):
                    if keep:
                        counts[j] += 1
                        totals[j] += path[i][j]
                value = math.fsum(s2 * v**2 / (2 * (1 + n * s2)) - math.log1p(n * s2) / 2
                                  for n, v in zip(counts, totals, strict=True))
                best = max(best, value)
            scores.append(best)
        first = -1 if threshold is None else next((i for i, v in enumerate(scores, 1) if v >= threshold), -1)
        results.append({"W": scores, "first": first, "mask": mask})
    return results


def rank_witness(scores, alpha=Fraction(1, 20)):
    """Recompute the predictive rank from a full sort."""
    q = Fraction(str(alpha))
    if not 0 < q < 1 or not all(math.isfinite(x) for x in scores):
        raise ValueError("invalid calibration input")
    n = len(scores)
    r = ((n + 1) * q.numerator) // q.denominator - 1
    if r < 0:
        return None
    i = n - r - 1
    u = float(sorted(scores)[i])
    return r, i, u, math.nextafter(u, math.inf)


def cp_status_witness(k, n, limit=.06, tail=.05):
    """Classify against the limit by direct binomial tails."""
    if n < 1 or not 0 <= k <= n:
        raise ValueError("invalid binomial count")
    if binom.cdf(k, n, limit) <= tail:
        return "NULL_VALIDATED"
    return "NULL_FAILED" if binom.sf(k - 1, n, limit) < tail else "NULL_INCONCLUSIVE"


def _tango_score(b, c, n, delta):
    if b + c == n:
        q = (1 - delta) / 2
    else:
        linear = -b - c + (2 * n - b + c) * delta
        const = c * delta * (1 - delta)
        root = math.sqrt(max(0., linear**2 + 8 * n * const))
        q = 2 * const / (linear + root) if linear > 0 else (root - linear) / (4 * n)
        q = min((1 - delta) / 2, max(0., -delta, q))
    variance = 2 * q + delta * (1 - delta)
    diff = b - c - n * delta
    return diff / math.sqrt(n * variance) if variance > 0 else math.copysign(math.inf, diff)


def tango_equiv_witness(b, c, n, margin=.01, tail=.05):
    """Test both equivalence margins directly via the constrained score."""
    z = norm.isf(tail)
    return _tango_score(b, c, n, -margin) > z and _tango_score(b, c, n, margin) < -z


def plan_witness(first_left, first_right, permissions=frozenset()):
    """Find the smallest admissible allocation with direct binomial inversion."""
    n = len(first_left)
    if n != 2000 or len(first_right) != n:
        raise st.AuthorityRefused("invalid size for paired allocation")
    pairs = [(a != -1, b != -1) for a, b in zip(first_left, first_right, strict=True)]
    left, right = sum(a for a, _ in pairs), sum(b for _, b in pairs)
    if Fraction(max(left, right), n) >= Fraction(3, 50) or Fraction(abs(left - right), n) >= Fraction(1, 100):
        status = "NULL_PLAN_INFEASIBLE"
    else:
        discordant = sum(a != b for a, b in pairs)
        q = 1. if discordant == n else brentq(lambda p: binom.cdf(discordant, n, p) - .05, 0., 1.)
        diff = (left - right) / n
        for size in range(2000, 20001, 250):
            k = int(binom.ppf(.05, size, .06))
            if binom.cdf(k, size, .06) > .05:
                k -= 1
            powers = [binom.cdf(k, size, max(.05, hits / n)) for hits in (left, right)]
            se = math.sqrt(q / size)
            top = (.01 - diff) / se - norm.isf(.05)
            bottom = (-.01 - diff) / se + norm.isf(.05)
            if min(*powers, norm.cdf(top) - norm.cdf(bottom)) >= 1 - .20 / 3:
                return "PLANNED", size
        status = "PLAN_CAPPED_EXPECT_INCONCLUSIVE"
    return status, 20000 if status in permissions else None


def pre_alt_witness(records, permissions=frozenset(), *, forced=False):
    """Audit the fixture gate by recomputing the crossing, tails and discordances."""
    allocation = records["plan"]
    n = allocation["n_hold"]
    if records["phase"] != "HOLD" or type(n) is not int or n < 1 or n != records["n"] or allocation["stop"]:
        raise st.AuthorityRefused("invalid held-out allocation")
    hits, units = {}, {}
    horizon = records.get("horizon", 250)
    for cell, rec in sorted(records["cells"].items()):
        if len(rec["first"]) != n or len(rec["maxima"]) != n:
            units[cell] = "INCOMPLETE"
            continue
        observed = []
        for f, m in zip(rec["first"], rec["maxima"], strict=True):
            if (f != -1 and not 1 <= f <= horizon) or not math.isfinite(m) or not math.isfinite(rec["threshold"]):
                raise st.StageCorrupt("invalid held-out witness")
            hit = f != -1
            if hit != (m >= rec["threshold"]):
                raise st.StageCorrupt("held-out first crossing disagrees with the path maximum")
            observed.append(hit)
        units[cell] = cp_status_witness(sum(observed), n)
        hits[cell] = observed
    statuses = {units.get(c, "INCOMPLETE") for c in PRIMARY}
    if "NULL_FAILED" in statuses:
        return {"status": "BLOCKED_NULL_FAILED", "unit": units}
    if "INCOMPLETE" in statuses:
        return {"status": "INCOMPLETE", "unit": units}
    if PRIMARY not in map(tuple, records["pairs"]):
        raise st.StageCorrupt("missing primary held-out comparison")
    l, r = (hits[c] for c in PRIMARY)
    b = sum(a and not other for a, other in zip(l, r, strict=True))
    c = sum(other and not a for a, other in zip(l, r, strict=True))
    reasons = []
    if "NULL_INCONCLUSIVE" in statuses:
        reasons.append("DESCRIPTIVE_ONLY_UNDER_NULL_INCONCLUSIVE")
    if not tango_equiv_witness(b, c, n):
        reasons.append("COMMON_NOMINAL_ALPHA_ONLY")
    status = "FORCED_DESCRIPTIVE" if forced or not allocation["confirmatory"] else "AT_ATTAINED_COMPARABLE_FPR"
    if reasons:
        status = "+".join(reasons) if set(reasons) <= permissions else "STOP_NO_PERMISSION"
    return {"status": status, "unit": units}

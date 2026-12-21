"""IA-2 F15-R runner: matched GARCH shape-stress cohorts, day-65 scalar scans, composite CAL cutoffs and paired readings.

Modes: inventory (metadata-only check of an existing D1_SCHEMA aggregate CSV), dev (FIT/DEV/NORM checks and seal),
pilot and evaluate (sealed design, fresh keys), native-descriptive (one authorized pre-2020 D1 HOLD epoch,
NATIVE_ALARM_BURDEN only).
"""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from experiments import audit_shape_transport as ia1
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_extension_f12 import SCAN_S2
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _public_d1_inputs
from experiments.pca_info_online import masked_scan, tango_interval
from jepadrift.pipelines import save_fair_csv

MODES = ("inventory", "dev", "pilot", "evaluate", "native-descriptive")
ALPHA, HOLD_TAIL, RISK_FLAG, EQUIVALENCE, Z95 = .05, .05, .07, .01, 1.959963984540054
SCAN_START, CAP = ia1.FIRST_SCORED, ONSET - 1
USEFUL_LAST = ONSET - 1 + CAP
ARMS, ORACLE = ia1.DEPLOYABLE_ARMS, ia1.ORACLE
ALL_ARMS = ARMS + (ORACLE,)
REFERENCE, PRIMARY_ARM, PRIMARY = "ANGULAR_FIT", "ANGULAR_EWMA", (.4, "WEAK", "SCALE_AXIS_X2")
NULL_STRATA = ia1.NUISANCES
ALT_CELLS = tuple((rho0, j, nuisance) for rho0 in ia1.RHO0S for j in ia1.J_TARGETS
                  for nuisance in ("CLEAN", "SCALE_AXIS_X2")) + tuple((.4, "STRONG", o) for o in ia1.OFFSETS)
RHO0_KEYS = {0.: 0, .4: 400}
COUNTS = {"pilot": (256, 512, 128), "evaluate": (1024, 2048, 256)}
BATCH, DEV_N, EMBARGO = 256, 32, 65
TABLES = ("RISK", "OUTCOMES", "PAIRED", "COST", "NEXT")
LAST_PUBLIC_DATE = np.datetime64("2019-12-31")
DATE_CONTRACT = ("2008-01-01", "2013-01-01", "2016-01-01", "2018-01-01", "2020-01-01")
D1_ROLES = ("FIT", "CAL", "HOLD", "ALT")
D1_SCHEMA = ("role", "first_day", "last_day", "embargo_sessions", "sessions", "complete_observations",
             "disjoint_epoch_375", "candidate_epoch_375")
SIM_ACCESS = "# Source access\n\nSimulation only: IA-1 kernel draws. No private source, no raw rows, no network.\n"
D1_ACCESS = ("# Source access\n\nPublic D1 panel through _public_d1_inputs, pre-2020 only, under an explicit "
             "authorization manifest. Aggregates only; no raw rows exported.\n")
NO_ACCESS = "# Source access\n\nNo source data accessed.\n"
META_ACCESS = ("# Source access\n\nMetadata only: an existing D1_SCHEMA aggregate inventory CSV was validated. The "
               "panel was not opened; no calendar, returns or raw rows were accessed.\n")
CALENDAR_ACCESS = ("# Source access\n\nCalendar only: the pre-2020 D1 dates.npy was checked against the declared "
                   "date ceiling; returns were not accessed.\n")
COMPARABLE, NOMINAL = "AT_ATTAINED_COMPARABLE_RISK", "COMMON_NOMINAL_ONLY"
TIE_RULE = "FIRST_IN_DECLARED_STRATUM_ORDER"


class SealError(ValueError):
    """A missing, failed or stale seal or pilot design, or reused design keys."""


def design():
    """Frozen IA-2 design: methods, endpoints, calibration, cells and primary contrast; counts and keys excluded."""
    return dict(stage="IA2_F15R", kernel=ia1.contract(), arms=list(ARMS), privileged_arm=ORACLE,
                reference_arm=REFERENCE,
                primary=dict(arm=PRIMARY_ARM, minus=REFERENCE, rho0=PRIMARY[0], j=PRIMARY[1], nuisance=PRIMARY[2],
                             outcome="BASE_CAPPED_LOSS_DIRECTIONS_AVERAGED_FIRST", interval="NORMAL_95"),
                scan=dict(kernel="pca_info_online.masked_scan", s2=float(SCAN_S2), k=1, two_sided=True,
                          first_input_day=SCAN_START, clock_length=LENGTH, onset_reset=False, hit="STRICT_GT"),
                endpoint=dict(useful=[ONSET, USEFUL_LAST], loss="FIRST_HIT_DAY_MINUS_125", cap=CAP,
                              risk_days=[SCAN_START, LENGTH]),
                calibration=dict(alpha=ALPHA, rule="MAX_OVER_STRATA_OF_STRICT_CUTOFF_OF_PATH_MAXIMA",
                                 strata=list(NULL_STRATA)),
                alt_cells=[list(cell) for cell in ALT_CELLS], directions=list(ia1.SIDES),
                hold=dict(interval="TANGO_PAIRED_90", flag=RISK_FLAG, equivalence=EQUIVALENCE),
                key="SEEDSEQUENCE([SEED,NAMESPACE,RHO0_KEY,FIT_ID]).GENERATE_STATE(4,UINT32)_LITTLE_ENDIAN_WORDS",
                rho0_keys={str(k): v for k, v in RHO0_KEYS.items()})


def design_hash():
    """SHA-256 of the canonical frozen design."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode()).hexdigest()


def world_key(seed, namespace, rho0, fit_id):
    """Stable integer entropy of one (seed, namespace, rho0, FIT ID) world; roles and bases are IA-1 spawn keys."""
    if (any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < 0 for v in (seed, namespace, fit_id))
            or float(rho0) not in RHO0_KEYS):
        raise ValueError("need non-negative integer seed, namespace and FIT ID and a declared rho0")
    words = np.random.SeedSequence([int(seed), int(namespace), RHO0_KEYS[float(rho0)], int(fit_id)]).generate_state(
        4, np.uint32)
    return sum(int(w) << (32 * i) for i, w in enumerate(words))


def fit_world(key, rho0):
    """Frozen FitReference from the single clean null FIT path of one world."""
    return ia1.fit_reference(ia1.simulate(ia1.innovations("FIT", (0,), ia1.FIT_LENGTH, namespace=key), rho0))


def scan(stream):
    """Two-sided scalar masked scan started on input day 65, on the 375-day clock, NaN on support days."""
    stream = np.asarray(stream, dtype=float)
    y = stream[:, SCAN_START - 1:, None]
    w = np.full(stream.shape, np.nan)
    w[:, SCAN_START - 1:] = masked_scan(y, np.ones(y.shape, dtype=bool), SCAN_S2)[0]
    return w


def row_maxima(w):
    """Per-path scan maxima over days 65..375."""
    return np.asarray(w)[:, SCAN_START - 1:].max(axis=1)


def first_hit(w, threshold):
    """First clock day with W strictly above threshold, searched from day 65, else -1."""
    hit = np.asarray(w)[:, SCAN_START - 1:] > threshold
    return np.where(hit.any(axis=1), hit.argmax(axis=1) + SCAN_START, -1)


def endpoint(day):
    """(category, capped loss): PRE_ONSET 65..125, USEFUL 126..250 with loss day - 125, LATE, NONE; else loss 125."""
    day = np.asarray(day)
    if not np.issubdtype(day.dtype, np.integer) or ((day != -1) & ((day < SCAN_START) | (day > LENGTH))).any():
        raise ValueError(f"first-hit days must be -1 or integers in {SCAN_START}..{LENGTH}")
    category = np.where(day == -1, "NONE", np.where(day < ONSET, "PRE_ONSET",
                                                    np.where(day <= USEFUL_LAST, "USEFUL", "LATE")))
    return category, np.where(category == "USEFUL", day - CAP, CAP)


def composite_cutoff(maxima):
    """(threshold, rank k, per-stratum cutoffs): the maximum over strata of strict_cutoff(path maxima, ALPHA)."""
    fitted = {stratum: strict_cutoff(values, ALPHA) for stratum, values in maxima.items()}
    per = {stratum: cut for stratum, (cut, _) in fitted.items()}
    return max(per.values()), next(iter(fitted.values()))[1], per


def binding_stratum(per):
    """(binding stratum, tied strata) of a composite cutoff; ties go to the first stratum in the order of per."""
    top = max(per.values())
    tied = [stratum for stratum, cut in per.items() if cut == top]
    return tied[0], tied


def epochs(complete, start, stop):
    """(candidate starts, greedy disjoint starts) of fully complete 375-session windows inside [start, stop)."""
    bad = np.concatenate(([0], np.cumsum(~np.asarray(complete, dtype=bool))))
    starts = np.arange(start, max(start, stop - LENGTH + 1))
    candidates = starts[bad[starts + LENGTH] - bad[starts] == 0]
    disjoint, free = [], start
    for s in candidates:
        if s >= free:
            disjoint.append(int(s))
            free = s + LENGTH
    return candidates, disjoint


def _scans(paths, nuisance, reference):
    delivered = ia1.deliver(paths, nuisance, reference)
    streams = ia1.deployable_streams(delivered, reference)
    streams[ORACLE] = ia1.oracle_state_stream(delivered, paths, reference)
    return {arm: scan(stream) for arm, stream in streams.items()}


def cohort(key, role, n, rho0, reference, reduce, rho1s=(None,), strata=NULL_STRATA):
    """Reduced scans keyed (rho1 index, stratum, arm) over bounded batches of matched bases; rho1 None is the null."""
    out = {}
    for start in range(0, n, BATCH):
        normals = ia1.innovations(role, range(start, min(start + BATCH, n)), namespace=key)
        for i, rho1 in enumerate(rho1s):
            paths = ia1.simulate(normals, rho0, rho1)
            for stratum in strata:
                for arm, w in _scans(paths, stratum, reference).items():
                    out.setdefault((i, stratum, arm), []).append(reduce(arm, w))
    return {k: np.concatenate(v) for k, v in out.items()}


def mean_interval(d):
    """Mean paired difference with a 95% normal interval over bases."""
    d = np.asarray(d, dtype=float)
    se = d.std(ddof=1) / math.sqrt(len(d)) if len(d) > 1 else math.nan
    return dict(estimate=float(d.mean()), lower=float(d.mean() - Z95 * se), upper=float(d.mean() + Z95 * se))


def hold_rows(rho0, hold, n, thresholds):
    """Per-stratum HOLD risk over days 65..375 and first-hit incidence within 126..250, flagged above RISK_FLAG."""
    rows = []
    for arm in ALL_ARMS:
        for stratum in NULL_STRATA:
            first = hold[(0, stratum, arm)]
            category, _ = endpoint(first)
            risk = float((first > 0).mean())
            rows.append(dict(rho0=rho0, role="HOLD", stratum=stratum, arm=arm, privileged=arm == ORACLE, n=n,
                             threshold=thresholds[arm], risk_days_65_375=risk,
                             first_hit_incidence_126_250=float((category == "USEFUL").mean()),
                             first_hit_pre_onset=float((category == "PRE_ONSET").mean()),
                             risk_over_0_07=risk > RISK_FLAG))
    return rows


def hold_pairs(rho0, hold, n):
    """Paired Tango 90% intervals of deployable HOLD risk minus the reference arm, per stratum."""
    rows = []
    for arm in ARMS:
        if arm == REFERENCE:
            continue
        for stratum in NULL_STRATA:
            a, r = hold[(0, stratum, arm)] > 0, hold[(0, stratum, REFERENCE)] > 0
            b, c = int((a & ~r).sum()), int((~a & r).sum())
            lo, hi = tango_interval(b, c, n, HOLD_TAIL)
            rows.append(dict(outcome="HOLD_RISK", rho0=rho0, j="NULL", stratum=stratum, arm=arm, minus=REFERENCE,
                             n=n, estimate=(b - c) / n, lower=lo, upper=hi, level=.90,
                             within_0_01=bool(-EQUIVALENCE <= lo and hi <= EQUIVALENCE), primary=False))
    return rows


def alt_rows(rho0, j, stratum, alt, n):
    """ALT rows per arm with first-hit category counts and mean useful delay given USEFUL; paired base loss and recall."""
    outcomes, loss, recall = [], {}, {}
    for arm in ALL_ARMS:
        categories, losses = zip(*(endpoint(alt[(i, stratum, arm)]) for i in range(len(ia1.SIDES))))
        useful, cat = np.stack([c == "USEFUL" for c in categories]), np.concatenate(categories)
        loss[arm], recall[arm] = np.stack(losses).mean(axis=0), useful.mean(axis=0)
        delays = np.concatenate(losses)[cat == "USEFUL"]
        counts = {f"count_{c.lower()}": int((cat == c).sum()) for c in ("USEFUL", "PRE_ONSET", "LATE", "NONE")}
        outcomes.append(dict(rho0=rho0, j=j, stratum=stratum, arm=arm, privileged=arm == ORACLE, n_base=n,
                             n_directions=len(ia1.SIDES), recall=float(useful.mean()),
                             recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                             pre_onset=float((cat == "PRE_ONSET").mean()), late=float((cat == "LATE").mean()),
                             none=float((cat == "NONE").mean()), capped_mean_loss=float(loss[arm].mean()),
                             n_first_hits=int(cat.size), **counts,
                             mean_useful_delay_given_useful=float(delays.mean()) if delays.size else math.nan))
    paired = []
    for arm in ARMS:
        if arm == REFERENCE:
            continue
        for outcome, values in (("CAPPED_LOSS", loss), ("RECALL", recall)):
            paired.append(dict(outcome=outcome, rho0=rho0, j=j, stratum=stratum, arm=arm, minus=REFERENCE, n=n,
                               **mean_interval(values[arm] - values[REFERENCE]), level=.95, within_0_01=False,
                               primary=bool((rho0, j, stratum) == PRIMARY and arm == PRIMARY_ARM
                                            and outcome == "CAPPED_LOSS")))
    return outcomes, paired


def _record(records, rho0, role, j, firsts):
    if records is not None:
        records += [pd.DataFrame(dict(rho0=rho0, role=role, j=j, direction=i, stratum=s, arm=a,
                                      base=np.arange(len(f)), first_hit=f)) for (i, s, a), f in firsts.items()]


def run_cohorts(seed, namespace, fit_id, n_cal, n_hold, n_alt, records=None):
    """RISK, OUTCOMES, PAIRED and COST rows from CAL, HOLD and ALT cohorts per rho0 world; cutoffs frozen at CAL."""
    grid, risk, outcomes, paired, cost = ia1.target_grid(), [], [], [], []
    for rho0 in ia1.RHO0S:
        key, clock = world_key(seed, namespace, rho0, fit_id), time.perf_counter()
        reference = fit_world(key, rho0)
        cal = cohort(key, "CAL", n_cal, rho0, reference, lambda arm, w: row_maxima(w))
        thresholds = {}
        for arm in ALL_ARMS:
            thresholds[arm], k, per = composite_cutoff({s: cal[(0, s, arm)] for s in NULL_STRATA})
            binding, tied = binding_stratum(per)
            risk.append(dict(rho0=rho0, role="CAL", stratum="COMPOSITE", arm=arm, privileged=arm == ORACLE, n=n_cal,
                             threshold=thresholds[arm], rank_k=k, **{f"cutoff_{s.lower()}": v for s, v in per.items()},
                             binding_stratum=binding, binding_ties=";".join(tied), binding_tie_rule=TIE_RULE))
        cost.append(dict(rho0=rho0, role="CAL", bases=n_cal, seconds=time.perf_counter() - clock))
        frozen = dict(thresholds)

        def hits(arm, w):
            return first_hit(w, frozen[arm])

        clock = time.perf_counter()
        hold = cohort(key, "HOLD", n_hold, rho0, reference, hits)
        risk += hold_rows(rho0, hold, n_hold, frozen)
        paired += hold_pairs(rho0, hold, n_hold)
        _record(records, rho0, "HOLD", "NULL", hold)
        cost.append(dict(rho0=rho0, role="HOLD", bases=n_hold, seconds=time.perf_counter() - clock))
        for j in ia1.J_TARGETS:
            clock = time.perf_counter()
            strata = tuple(s for r, name, s in ALT_CELLS if r == rho0 and name == j)
            rho1s = tuple(grid[(rho0, j, side)] for side in ia1.SIDES)
            alt = cohort(key, "ALT", n_alt, rho0, reference, hits, rho1s, strata)
            for stratum in strata:
                rows, pairs = alt_rows(rho0, j, stratum, alt, n_alt)
                outcomes += rows
                paired += pairs
            _record(records, rho0, "ALT", j, alt)
            cost.append(dict(rho0=rho0, role=f"ALT_{j}", bases=n_alt, seconds=time.perf_counter() - clock))
    return risk, outcomes, paired, cost


def summarize(mode, risk, paired):
    """(alpha label, NEXT rows, report); the comparable-risk label needs every paired HOLD interval within 0.01."""
    holds = [r for r in paired if r["outcome"] == "HOLD_RISK"]
    alpha = COMPARABLE if holds and all(r["within_0_01"] for r in holds) else NOMINAL
    primary = next(r for r in paired if r["primary"])
    flags = ";".join(f"{r['arm']}@{r['rho0']}/{r['stratum']}" for r in risk if r.get("risk_over_0_07")) or "NONE"
    contrast = f"{primary['estimate']:.6g} [{primary['lower']:.6g}, {primary['upper']:.6g}]"
    step = ("EVALUATE_GATED_ON_PASSING_SEAL_PILOT_DESIGN_FRESH_KEYS_AND_INTEGRATOR_APPROVAL" if mode == "pilot"
            else "READ_DESCRIPTIVELY_NO_TUNING")
    rows = [dict(item="ALPHA_STATUS", value=alpha), dict(item="PRIMARY_CAPPED_LOSS_DIFFERENCE_95", value=contrast),
            dict(item="HOLD_RISK_OVER_0_07", value=flags), dict(item="NEXT", value=step)]
    report = [f"# IA-2 F15-R {mode}", "", f"- Alpha status: {alpha}.",
              f"- {COMPARABLE} only when every paired Tango 90% HOLD risk interval lies within +/-0.01; "
              f"otherwise {NOMINAL}.",
              f"- Primary {PRIMARY_ARM} minus {REFERENCE} capped loss at rho0=0.4, WEAK, SCALE_AXIS_X2: {contrast} "
              "days, 95% normal interval over bases, directions averaged first.",
              f"- HOLD risk over 0.07: {flags}.",
              "- RISK is any strict first hit over days 65..375; first-hit incidence within 126..250 is separate.",
              f"- {ORACLE} is privileged and never competes."]
    if mode == "pilot":
        report.append("- Reevaluation is gated: an evaluate run needs a passing seal of this design, this pilot "
                      "DESIGN.json, a new namespace and FIT ID, and integrator approval; this pilot does not "
                      "recommend it by itself.")
    return alpha, rows, "\n".join(report) + "\n"


def controls():
    """Deterministic controls: zero stream never above 0, constant stream above 0 on day 65, endpoint mapping."""
    zero, positive = np.full((1, LENGTH), np.nan), np.full((1, LENGTH), np.nan)
    zero[:, SCAN_START - 1:], positive[:, SCAN_START - 1:] = 0., 3.
    try:
        endpoint(np.array([SCAN_START - 1]))
        guarded = False
    except ValueError:
        guarded = True
    category, loss = endpoint(np.array([65, 125, 126, 250, 251, -1]))
    return {"NULL_CONTROL": bool(first_hit(scan(zero), 0.)[0] == -1),
            "POSITIVE_CONTROL": bool(first_hit(scan(positive), 0.)[0] == SCAN_START),
            "ENDPOINT_CONTROL": bool(guarded and category.tolist() == ["PRE_ONSET", "PRE_ONSET", "USEFUL", "USEFUL",
                                                                       "LATE", "NONE"]
                                     and loss.tolist() == [125, 125, 1, 125, 125, 125])}


def dev_checks(seed, namespace, fit_id, n):
    """Causal-prefix, finiteness, non-degeneracy and deterministic control checks on FIT/DEV/NORM only."""
    rows = [dict(rho0="NA", arm="SCAN", check=name, passed=ok) for name, ok in controls().items()]
    prefix = slice(0, ONSET - 1)
    for rho0 in ia1.RHO0S:
        key = world_key(seed, namespace, rho0, fit_id)
        reference = fit_world(key, rho0)
        dev, norm = (ia1.deliver(ia1.simulate(ia1.innovations(role, range(n), namespace=key), rho0), "CLEAN",
                                 reference) for role in ("DEV", "NORM"))
        probe = dev.copy()
        probe[:, ONSET - 1:] = 1 + 2 * dev[::-1, ONSET - 1:]
        streams, changed, alone, normal = (ia1.deployable_streams(x, reference) for x in (dev, probe, dev[:1], norm))
        for arm in ARMS:
            w, wn = scan(streams[arm]), scan(normal[arm])
            causal = (np.allclose(streams[arm][:, prefix], changed[arm][:, prefix], equal_nan=True)
                      and np.allclose(w[:, prefix], scan(changed[arm])[:, prefix], equal_nan=True)
                      and np.allclose(streams[arm][:1], alone[arm], equal_nan=True))
            scored = np.concatenate([streams[arm][:, SCAN_START - 1:], normal[arm][:, SCAN_START - 1:]])
            finite = bool(np.isfinite(scored).all() and np.isfinite(w[:, SCAN_START - 1:]).all()
                          and np.isfinite(wn[:, SCAN_START - 1:]).all())
            spread = finite and scored.std() > 0 and np.ptp(row_maxima(np.concatenate([w, wn]))) > 0
            rows += [dict(rho0=rho0, arm=arm, check="CAUSAL_PREFIX", passed=bool(causal)),
                     dict(rho0=rho0, arm=arm, check="FINITE_SCORE", passed=finite),
                     dict(rho0=rho0, arm=arm, check="NONDEGENERATE_SCORE", passed=bool(spread))]
    return pd.DataFrame(rows)


def require_seal(path, namespace, fit_id, used=()):
    """Passing seal of the current frozen design whose DEV keys, and any used keys, differ from these keys."""
    if path is None or not Path(path).is_file():
        raise SealError("MISSING_SEAL")
    seal = json.loads(Path(path).read_text())
    if seal.get("status") != "PASS":
        raise SealError("FAILED_SEAL")
    if seal.get("design_hash") != design_hash():
        raise SealError("STALE_SEAL")
    if any(namespace == ns or fit_id == fid for ns, fid in [(seal["namespace"], seal["fit_id"]), *used]):
        raise SealError("REUSED_NAMESPACE_OR_FIT_ID")
    return seal


def _iso_day(value):
    """A datetime64[D] for a strict YYYY-MM-DD string, else None; NaT and other spellings are rejected."""
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        day = np.datetime64(value, "D")
    except (TypeError, ValueError):
        return None
    return None if np.isnat(day) or str(day) != value else day


def load_authorization(path, scope):
    """(manifest, None) for a well-formed D1 authorization of scope under the date contract, else a BLOCKED code."""
    if path is None or not Path(path).is_file():
        return None, "BLOCKED_NO_AUTHORIZATION"
    try:
        manifest = json.loads(Path(path).read_text())
    except ValueError:
        return None, "BLOCKED_MALFORMED_AUTHORIZATION"
    scopes = manifest.get("scopes", []) if isinstance(manifest, dict) else None
    if not isinstance(scopes, list) or not all(isinstance(s, str) for s in scopes):
        return None, "BLOCKED_MALFORMED_AUTHORIZATION"
    if manifest.get("source") != "D1" or scope not in scopes:
        return None, "BLOCKED_SCOPE_NOT_AUTHORIZED"
    if "last_date" not in manifest:
        return None, "BLOCKED_NO_DATE_CONTRACT"
    last = _iso_day(manifest["last_date"])
    if last is None:
        return None, "BLOCKED_MALFORMED_DATE_CEILING"
    if last > LAST_PUBLIC_DATE:
        return None, "BLOCKED_POST_2019_DATE"
    if not isinstance(manifest.get("date_bounds"), list) or tuple(manifest["date_bounds"]) != DATE_CONTRACT:
        return None, "BLOCKED_DATE_CONTRACT_MISMATCH"
    return manifest, None


def validate_inventory(path, ceiling):
    """Validated D1_SCHEMA rows of an existing inventory CSV without opening the panel, else a BLOCKED ValueError."""
    ceiling = _iso_day(ceiling)
    if ceiling is None or ceiling > LAST_PUBLIC_DATE:
        raise ValueError("BLOCKED_MALFORMED_DATE_CEILING")
    if path is None or not Path(path).is_file():
        raise ValueError("BLOCKED_NO_INVENTORY_CSV")
    try:
        table = pd.read_csv(path, float_precision="round_trip", dtype=str, keep_default_na=False)
    except ValueError:
        raise ValueError("BLOCKED_INVENTORY_SCHEMA") from None
    if list(table.columns) != list(D1_SCHEMA):
        raise ValueError("BLOCKED_INVENTORY_SCHEMA")
    if table["role"].tolist() != list(D1_ROLES):
        raise ValueError("BLOCKED_INVENTORY_ROLES")
    if not all(v.isascii() and v.isdigit() for name in D1_SCHEMA[3:] for v in table[name]):
        raise ValueError("BLOCKED_INVENTORY_COUNTS_NOT_INTEGER")
    first, last = ([_iso_day(v) for v in table[name]] for name in ("first_day", "last_day"))
    if any(day is None for day in first + last):
        raise ValueError("BLOCKED_INVENTORY_DATE_NAT_OR_MALFORMED")
    if max(last) > ceiling:
        raise ValueError("BLOCKED_INVENTORY_ABOVE_DATE_CEILING")
    contract, rows = [np.datetime64(day, "D") for day in DATE_CONTRACT], []
    for i, role in enumerate(D1_ROLES):
        row = {name: int(table[name].iloc[i]) for name in D1_SCHEMA[3:]}
        if not contract[i] <= first[i] <= last[i] < contract[i + 1]:
            raise ValueError("BLOCKED_INVENTORY_DATE_OUTSIDE_CONTRACT")
        span = int((last[i] - first[i]) // np.timedelta64(1, "D")) + 1
        if (row["embargo_sessions"] != (0 if role == "FIT" else EMBARGO) or not 1 <= row["sessions"] <= span
                or row["complete_observations"] > row["sessions"]):
            raise ValueError("BLOCKED_INVENTORY_SESSION_COUNTS")
        # D1_SCHEMA stores sessions and complete_observations after the role embargo; do not subtract it again.
        usable, complete = row["sessions"], row["complete_observations"]
        disjoint, candidates = row["disjoint_epoch_375"], row["candidate_epoch_375"]
        if (disjoint > candidates or (disjoint > 0) != (candidates > 0) or candidates > max(0, usable - LENGTH + 1)
                or disjoint > max(0, usable) // LENGTH or disjoint * LENGTH > complete
                or (candidates > 0 and candidates + LENGTH - 1 > complete)):
            raise ValueError("BLOCKED_INVENTORY_EPOCH_COUNTS")
        rows.append(dict(role=role, first_day=str(first[i]), last_day=str(last[i]), **row))
    return pd.DataFrame(rows, columns=list(D1_SCHEMA))


def calendar_guard(panel_dir, ceiling):
    """None if the bounded pre-2020 calendar is NaT-free, increasing and within the ceiling, else a BLOCKED code."""
    ceiling, path = _iso_day(ceiling), Path(panel_dir) / "dates.npy"
    if ceiling is None:
        return "BLOCKED_MALFORMED_DATE_CEILING"
    if not path.is_file():
        return "BLOCKED_NO_CALENDAR"
    try:
        dates = np.load(path, allow_pickle=False)
    except (OSError, ValueError):
        return "BLOCKED_MALFORMED_CALENDAR"
    if dates.ndim != 1 or not np.issubdtype(dates.dtype, np.datetime64):
        return "BLOCKED_MALFORMED_CALENDAR"
    dates = dates.astype("datetime64[D]")
    if np.isnat(dates).any():
        return "BLOCKED_CALENDAR_NAT"
    bounded = dates[:np.searchsorted(dates, np.datetime64(DATE_CONTRACT[-1], "D"))]
    if not len(bounded) or (np.diff(bounded) <= np.timedelta64(0, "D")).any():
        return "BLOCKED_MALFORMED_CALENDAR"
    return "BLOCKED_CALENDAR_ABOVE_DATE_CEILING" if bounded[-1] > ceiling else None


def calibration_support(directory, rho0):
    """Deployable composite CAL cutoffs from an evaluate run of the current design at a declared rho0, or None."""
    if directory is None or isinstance(rho0, bool) or not isinstance(rho0, (int, float)) or rho0 not in RHO0_KEYS:
        return None
    directory = Path(directory)
    if not (directory / "DESIGN.json").is_file() or not (directory / "RISK.csv").is_file():
        return None
    try:
        meta = json.loads((directory / "DESIGN.json").read_text())
        risk = pd.read_csv(directory / "RISK.csv", float_precision="round_trip")
        cal = risk[(risk["role"] == "CAL") & (risk["stratum"] == "COMPOSITE") & np.isclose(risk["rho0"], rho0)]
        found = dict(zip(cal["arm"], cal["threshold"].astype(float)))
    except (KeyError, TypeError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("mode") != "evaluate" or meta.get("design_hash") != design_hash():
        return None
    return {arm: found[arm] for arm in ARMS} if set(ARMS) <= set(found) else None


def native_burden(panel_dir, pair, thresholds):
    """NATIVE_ALARM_BURDEN aggregates on the single disjoint D1 HOLD epoch, or a BLOCKED code.

    No raw row and no individual first-hit day is exported; callers run calendar_guard before this reads returns.
    """
    values, bounds, fit = _public_d1_inputs(panel_dir)
    complete = np.isfinite(values[:, pair]).all(axis=1)
    _, disjoint = epochs(complete, int(bounds[2]) + EMBARGO, int(bounds[3]))
    if not disjoint:
        return None, "BLOCKED_NO_COMPLETE_HOLD_EPOCH"
    rows, start = np.asarray(fit[:, pair], dtype=float), disjoint[0]
    reference = ia1.fit_reference(ia1.ShapePaths(rows[None], np.ones((1,) + rows.shape), np.zeros(len(rows))))
    streams = ia1.deployable_streams(np.asarray(values[start:start + LENGTH][:, pair], dtype=float)[None], reference)
    out = []
    for arm in ARMS:
        w = scan(streams[arm])
        first = first_hit(w, thresholds[arm])
        out.append(dict(status="NATIVE_ALARM_BURDEN", role="HOLD", epoch_index=0, arm=arm,
                        threshold=thresholds[arm], category=endpoint(first)[0][0],
                        alarm_days=int((w[0, SCAN_START - 1:] > thresholds[arm]).sum()),
                        scored_days=LENGTH - ia1.INIT_DAYS))
    return pd.DataFrame(out), None


def write_bundle(out, meta, tables, status, access, report):
    """Aggregate export: TABLES and extra tables via save_fair_csv, DESIGN.json, SOURCE_ACCESS, STATUS and REPORT."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    for name in dict.fromkeys(TABLES + tuple(tables)):
        save_fair_csv(pd.DataFrame(tables.get(name, [])), out / f"{name}.csv")
    (out / "DESIGN.json").write_text(json.dumps(meta, indent=2, sort_keys=True, default=str) + "\n")
    (out / "SOURCE_ACCESS.md").write_text(access)
    (out / "STATUS.md").write_text(f"# Status\n\n{status}\n")
    (out / "REPORT.md").write_text(report)


def _inventory(args):
    manifest, refused = load_authorization(args.authorization, "INVENTORY")
    if refused:
        raise ValueError(refused)
    if args.source_dir is not None:
        raise ValueError("BLOCKED_INVENTORY_IS_METADATA_ONLY")
    table = validate_inventory(args.inventory_csv, manifest["last_date"])
    meta = dict(mode="inventory", source=manifest["source"], last_date=manifest["last_date"], schema=list(D1_SCHEMA),
                inventory_sha256=hashlib.sha256(Path(args.inventory_csv).read_bytes()).hexdigest())
    report = ["# IA-2 D1 inventory", "",
              "- Metadata only: an existing D1_SCHEMA aggregate CSV was validated; the panel was not opened."]
    report += [f"- {r.role}: {r.disjoint_epoch_375} disjoint 375-session epochs; {r.candidate_epoch_375} dependent "
               "overlapping candidate starts, not independent replicates." for r in table.itertuples()]
    write_bundle(args.output, meta, dict(INVENTORY=table, NEXT=[dict(item="STATUS", value="D1_INVENTORY_VALIDATED")]),
                 "D1_INVENTORY_VALIDATED", META_ACCESS, "\n".join(report) + "\n")
    return 0


def _native(args):
    meta = dict(mode="native-descriptive", design=design(), design_hash=design_hash())
    blocked = None if args.source_dir is not None and Path(args.source_dir).is_dir() else "BLOCKED_NO_SOURCE"
    manifest, refused = load_authorization(args.authorization, "NATIVE_DESCRIPTIVE")
    blocked = blocked or refused
    pair = manifest.get("pair") if manifest else None
    if not blocked and not (isinstance(pair, list) and len(pair) == 2
                            and all(type(i) is int and 0 <= i < 4 for i in pair) and len(set(pair)) == 2):
        blocked = "BLOCKED_NO_DECLARED_PAIR"
    thresholds = None if blocked else calibration_support(args.calibration, manifest.get("calibration_rho0"))
    if not blocked and thresholds is None:
        blocked = "BLOCKED_NO_INDEPENDENT_CALIBRATION"
    if not blocked and not all(math.isfinite(v) for v in thresholds.values()):
        blocked = "BLOCKED_NONFINITE_CUTOFF"
    calendar = not blocked
    if not blocked:
        blocked = calendar_guard(Path(args.source_dir), manifest["last_date"])
    accessed, table = not blocked, None
    if not blocked:
        table, blocked = native_burden(Path(args.source_dir), pair, thresholds)
    status = blocked or "NATIVE_ALARM_BURDEN"
    report = (f"# IA-2 native-descriptive\n\n- {blocked}: no native score was computed.\n" if blocked else
              "# IA-2 native-descriptive\n\n- NATIVE_ALARM_BURDEN only on one disjoint 375-day HOLD epoch; "
              "no risk, power or transfer claim.\n")
    write_bundle(args.output, meta, dict(OUTCOMES=table if table is not None else [],
                                         NEXT=[dict(item="STATUS", value=status)]),
                 status, D1_ACCESS if accessed else CALENDAR_ACCESS if calendar else NO_ACCESS, report)
    return 0


def _dev(args, meta):
    clock = time.perf_counter()
    checks = dev_checks(args.seed, args.namespace, args.fit_id, args.n_dev)
    passed = bool(checks["passed"].all())
    status = "DEV_PASS" if passed else "DEV_FAIL"
    meta["counts"] = dict(dev=args.n_dev, norm=args.n_dev)
    write_bundle(args.output, meta, dict(OUTCOMES=checks, COST=[dict(role="DEV", seconds=time.perf_counter() - clock)],
                                         NEXT=[dict(item="NEXT", value="PILOT" if passed else "FIX_BEFORE_SEAL")]),
                 status, SIM_ACCESS,
                 f"# IA-2 F15-R dev\n\n- {status}: {int(checks['passed'].sum())}/{len(checks)} checks, FIT/DEV/NORM.\n")
    if passed:
        seal = dict(status="PASS", design_hash=design_hash(), seed=args.seed, namespace=args.namespace,
                    fit_id=args.fit_id)
        (Path(args.output) / "SEAL.json").write_text(json.dumps(seal, indent=2, sort_keys=True) + "\n")
    return 0 if passed else 1


def _cohorts(args, meta):
    counts = [d if g is None else g for g, d in zip((args.n_cal, args.n_hold, args.n_alt), COUNTS[args.mode])]
    if min(counts) < 1:
        raise SystemExit("cohort counts must be positive")
    meta["counts"] = dict(zip(("cal", "hold", "alt"), counts))
    records = [] if args.local_first_hits else None
    risk, outcomes, paired, cost = run_cohorts(args.seed, args.namespace, args.fit_id, *counts, records=records)
    alpha, rows, report = summarize(args.mode, risk, paired)
    write_bundle(args.output, meta, dict(RISK=risk, OUTCOMES=outcomes, PAIRED=paired, COST=cost, NEXT=rows),
                 f"{args.mode.upper()}_COMPLETE {alpha}", SIM_ACCESS, report)
    if records:
        (Path(args.output) / "local").mkdir()
        save_fair_csv(pd.concat(records, ignore_index=True), Path(args.output) / "local" / "FIRST_HITS.csv")
    return 0


def _parser():
    parser = argparse.ArgumentParser(description="IA-2 F15-R shape-stress runner.")
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--describe", action="store_true")
    parser.add_argument("--output", type=Path)
    for name in ("--seed", "--namespace", "--fit-id", "--n-cal", "--n-hold", "--n-alt"):
        parser.add_argument(name, type=int)
    parser.add_argument("--n-dev", type=int, default=DEV_N)
    for name in ("--seal", "--pilot-design", "--source-dir", "--authorization", "--calibration", "--inventory-csv"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--local-first-hits", action="store_true")
    return parser


def main(argv=None):
    """Command-line entry point; 0 on a completed or BLOCKED run, 1 on a failed DEV gate."""
    args = _parser().parse_args(argv)
    if args.describe:
        print(json.dumps(dict(design=design(), design_hash=design_hash()), indent=2, sort_keys=True))
        return 0
    if args.mode is None or args.output is None:
        raise SystemExit("--mode and --output are required unless --describe")
    if Path(args.output).exists():
        raise SystemExit(f"{args.output} exists; choose a new output")
    if args.mode == "inventory":
        return _inventory(args)
    if args.mode == "native-descriptive":
        return _native(args)
    if None in (args.seed, args.namespace, args.fit_id):
        raise SystemExit("--seed, --namespace and --fit-id are explicit")
    meta = dict(mode=args.mode, design=design(), design_hash=design_hash(), seed=args.seed,
                namespace=args.namespace, fit_id=args.fit_id)
    if args.mode == "dev":
        return _dev(args, meta)
    used = []
    if args.mode == "evaluate":
        if args.pilot_design is None or not Path(args.pilot_design).is_file():
            raise SealError("MISSING_PILOT_DESIGN")
        pilot = json.loads(Path(args.pilot_design).read_text())
        if pilot.get("mode") != "pilot" or pilot.get("design_hash") != design_hash():
            raise SealError("STALE_PILOT_DESIGN")
        used.append((pilot["namespace"], pilot["fit_id"]))
    require_seal(args.seal, args.namespace, args.fit_id, used)
    return _cohorts(args, meta)


if __name__ == "__main__":
    raise SystemExit(main())

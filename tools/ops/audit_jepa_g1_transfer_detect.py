#!/usr/bin/env python3
"""W_A independent checker, mission 04 (G1 T1/T2). Stdlib only; never imports experiments.*, jepadrift.* or numpy.
Usage: python -B -I audit_g1_wa.py <design_dir>  -> writes <design_dir>/audit_result.json only (also when findings).
Author: Claude Code (claude-opus-5-5) for W_A, 2026-12-14; never executed by its author. Executor recorded at run time."""
import csv, hashlib, json, math, os, random, struct, sys
from fractions import Fraction
from pathlib import Path

REVIEWER = {"role": "W_A", "author": "Claude Code claude-opus-5-5 for W_A", "author_executed": False, "version": "wa-g1-checker/2"}
LIMITS = ["raw paths, FIT/TEST rows, monitors and scan scores not regenerated (population/checkpoints not opened)",
          "no RNG regeneration: seed plan checked as addresses; masks checked by law and bytes",
          "only sys.argv[1] read: pack local references, receipts, cgroup, C permission, sources not opened",
          "Tango interval and novel-mask OLS error read from artefacts, not recomputed",
          "same-seed reproduction is a technical check; results stay EXPLORATORY_NOT_CONFIRMATORY"]
H, D, N = 250, 8, 239
ROOTS = {"T1-R": 2026121407, "T2-R": 2026121408, "T1-N": 2026121409, "T2-N": 2026121410}
SIZE = {"T2-R": (1000, 1000, 256), "T2-N": (4000, 8000, 512)}
FAM = {"F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL"}
PCA, FITS = "PCA8_RESIDUAL_TRAIN", [(q, s, v) for q in (0, 1) for s in (101, 102, 103) for v in ("XG1_C004", "XG1_C040")]
READERS = {"KNOWN": {"LEARNED", "SHARED_OLS", "MASK_LOOKUP", "MASK_PERM", "PLUGIN", "ORACLE_EVAL_ONLY"},
           "NOVEL": {"LEARNED", "SHARED_OLS", "MASK_INTERP", "MASK_PERM_INTERP", "PLUGIN", "ORACLE_EVAL_ONLY"}}
CHECKS, RAW = [], {}

def chk(ph, name, ok, detail=None, cls="INTERNAL_INCONSISTENCY", sev="CRITICAL"):
    CHECKS.append({"phase": ph, "check": name, "status": "PASS" if ok else "FAIL", "detail": detail,
                   **({} if ok else {"deviation_class": cls, "severity": sev})})
def skip(ph, name, why): CHECKS.append({"phase": ph, "check": name, "status": "NOT_EVALUATED", "detail": why})
def js(p): return json.loads(Path(p).read_bytes())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
def table(p):
    with open(p, newline="") as f: return list(csv.DictReader(l for l in f if not l.startswith("#")))
def mean(v): v = list(v); return math.fsum(v) / len(v)
def flat(x): return [z for y in x for z in flat(y)] if isinstance(x, list) else [x]
def f64sha(v): return hashlib.sha256(struct.pack(f"<{len(v)}d", *v)).hexdigest()
def maxerr(a, b): return max((abs(x - y) for x, y in zip(a, b)), default=0.0)
def scan_a(z, s2):  # kernel A: backward running sums
    out = []
    for e in range(len(z)):
        acc, best = [0.0] * D, -math.inf
        for s in range(e, -1, -1):
            acc, n = [x + y for x, y in zip(acc, z[s])], e - s + 1
            best = max(best, -D / 2 * math.log1p(n * s2) + s2 * math.fsum(x * x for x in acc) / (2 * (1 + n * s2)))
        out.append(best)
    return out
def scan_b(z, s2):  # kernel B: prefix differences
    P = [[0.0] * D]
    for row in z: P.append([x + y for x, y in zip(P[-1], row)])
    return [max(-D / 2 * math.log1p((e - s) * s2) + s2 * math.fsum((x - y) ** 2 for x, y in zip(P[e], P[s]))
                / (2 * (1 + (e - s) * s2)) for s in range(e)) for e in range(1, len(z) + 1)]
def rank_thr(v):
    n = len(v); r = math.floor(Fraction("0.05") * (n + 1)) - 1; b = sorted(v)[n - r - 1]; t = math.nextafter(b, math.inf)
    return r, b, t, sum(x >= t for x in v)
def first_hit(sc, t): return next((i + 1 for i, x in enumerate(sc) if x >= t), -1)
def bcdf(k, n, p):
    if k < 0: return 0.0
    c = math.lgamma(n + 1)
    return 1.0 if k >= n else math.fsum(math.exp(c - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p)
                                                 + (n - i) * math.log1p(-p)) for i in range(k + 1))
def bisect(f):  # root of increasing f on (0,1)
    lo, hi = 0.0, 1.0
    for _ in range(90): m = (lo + hi) / 2; lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    return (lo + hi) / 2
def cp(k, n, t=0.025):  # exact Clopper-Pearson by binomial tail inversion
    return (0.0 if k == 0 else bisect(lambda q: (1 - bcdf(k - 1, n, q)) - t), 1.0 if k == n else bisect(lambda q: t - bcdf(k, n, q)))
def bank_law(m):  # 8 hidden sets = 8 circular blocks of 95 starting floor(kN/8) on one permutation
    s = [k * N // 8 for k in range(8)] + [N]; seg = [m[k] - m[(k + 1) % 8] for k in range(8)]
    return all(len(x) == 95 for x in m) and all(len(seg[k]) == s[k + 1] - s[k] for k in range(8)) and len(set().union(*seg)) == N

def self_tests():
    g, s2, P = random.Random(2026121499), 2 * math.log(H / 0.05) / (H * D), "SELF_TEST"
    chk(P, "s2_formula", abs(s2 - 0.008517193191416238) <= 1e-18, s2)
    for h in (1, 13, 250):
        z = [[g.gauss(0, 1) for _ in range(D)] for _ in range(h)]; e = maxerr(scan_a(z, s2), scan_b(z, s2))
        chk(P, f"two_kernels_all_starts_H{h}", e <= 1e-9, e)
    chk(P, "rank_threshold_n1000", rank_thr([float(i) for i in range(1000)]) == (49, 950.0, math.nextafter(950.0, math.inf), 49))
    chk(P, "rank_threshold_n4000", rank_thr([float(i) for i in range(4000)])[:2] == (199, 3800.0))
    sc = [0.0] * (H - 1) + [1.0]
    chk(P, "hit_at_day_H_and_strict_nextafter_no_hit", first_hit(sc, 1.0) == H and first_hit(sc, math.nextafter(1.0, 2)) == -1)
    chk(P, "cp_closed_forms", maxerr([cp(0, 1000)[1], cp(1, 1000)[0]], [1 - .025 ** .001, 1 - .975 ** .001]) <= 1e-12)

def integrity(d):
    P = "INTEGRITY"
    if not (d / "protocol.json").is_file(): return "NOT_EVALUATED_ABSENT"
    b = js(d / "protocol.json"); c = b["config"]
    if len(d.name) == 64: chk(P, "design_id_is_sha256_of_protocol", hashlib.sha256(canon(b)).hexdigest() == d.name, cls="PROVENANCE")
    else: skip(P, "design_id", "directory name is not a design hash")
    if (d / "seed_registry.json").is_file(): chk(P, "seed_registry_equals_protocol", js(d / "seed_registry.json") == b["seeds"], cls="PROVENANCE")
    for k, v in {"alpha": .05, "horizon": H, "dimension": D, "block": 32, "raw_kl": .25, "reproduction_atol": 2e-6, "additional_cap_cpu_s": 2400,
                 "aggregate_cap_cpu_s": 7200, "phase_cpu_s": {"T1": 150, "T2": 2000, "support": 250}, "status": "EXPLORATORY_NOT_CONFIRMATORY"}.items():
        chk(P, f"config_{k}", c.get(k) == v, c.get(k), "SPEC_DEVIATION")
    for k, r in ROOTS.items():
        sz = (c[k].get("fit"), c[k].get("test"), c[k].get("banks")) == (4000, 4000, 4) if k[1] == "1" else (c[k].get("cal"), c[k].get("hold"), c[k].get("alt")) == SIZE[k]
        chk(P, f"{k}_root_and_sizes", c[k]["root"] == r and sz, c[k], "SPEC_DEVIATION")
    chk(P, "nominal_balance_5893.089267", abs(7200 - c.get("parent_min_consumed_cpu_s", 0) - 5893.089267) < 1e-6, cls="RESOURCE", sev="IMPORTANT")
    spec = [(k, (ROOTS[k], q, r, i)) for k in ("T1-R", "T1-N") for q in (0, 1) for r in range(1, 6) for i in range(4 if r == 3 else 1)]
    for k in ("T2-R", "T2-N"):
        nc, nh, na = SIZE[k]
        spec += [(k, (ROOTS[k], q, r, f, j)) for q in (0, 1) for r, n, fs in ((1, nc, [0]), (2, nh, [0]), (3, na, [1, 2, 3, 4])) for f in fs for j in range(-(-n // 32))]
        spec += [(k, (ROOTS[k], q, 4, f, 0)) for q in (0, 1) for f in range(1, 5)]
    chk(P, "seed_plan_equals_spec_rebuild", sorted((s["phase"], tuple(s["words"])) for s in b["seeds"]) == sorted(spec), len(b["seeds"]), "SPEC_DEVIATION")
    eff = [tuple(s["words"] + [0] * (4 - len(s["words"]))) for s in b["seeds"]]  # SeedSequence pads short entropy with zeros
    chk(P, "no_seedsequence_equivalent_collision", len(set(eff)) == len(eff) and all(0 <= w < 2**32 for e in eff for w in e))
    chk(P, "new_roots_disjoint_from_local", not {ROOTS["T1-N"], ROOTS["T2-N"]} & {2026121407, 2026121408})
    skip(P, "source_parent_pack_hashes", f"{len(b.get('sources', {}))}/{len(b.get('parents', {}))}/{len(b.get('pack', {}))} hashes listed, files outside argv[1] not opened")

def t1(d, k):
    p = d / k
    if not (p / "status.json").is_file(): return "PARTIAL_NOT_FINAL" if p.exists() else "NOT_EVALUATED_ABSENT"
    st = js(p / "status.json"); chk(k, "status_complete", st.get("state") == "COMPLETE", st.get("state"), "REPRODUCTION_DIFFERENCE")
    chk(k, "fits_frozen_before_test_open", js(p / "test_open.json")["fit_sha"] == sha(p / "fit_bindings.json"), cls="PROVENANCE")
    hid = {}
    for c in js(p / "cohorts.json"):
        m, q = c["masks"], c["panel"]; hid[q] = [frozenset(i for i, v in enumerate(r) if v) for r in m]
        chk(k, f"p{q}_mask_bytes_sha", hashlib.sha256(bytes(v for r in m for v in r)).hexdigest() == c["mask_sha"], cls="PROVENANCE")
        chk(k, f"p{q}_40_unique_masks", len(m) == 40 and len(set(hid[q])) == 40, cls="SPEC_DEVIATION")
        chk(k, f"p{q}_novel_banks_circular_law_95", all(bank_law(hid[q][8 * j:8 * j + 8]) for j in range(1, 5)), cls="SPEC_DEVIATION")
        chk(k, f"p{q}_original_bank_same_law", bank_law(hid[q][:8]), cls="SPEC_DEVIATION", sev="IMPORTANT")
        chk(k, f"p{q}_fit_test_cohorts_distinct", c["fit_sha"] != c["test_sha"] and c["fit_group_sha"] != c["test_group_sha"], cls="SPEC_DEVIATION")
    fb = js(p / "fit_bindings.json")
    chk(k, "twelve_fits", sorted((f["panel"], f["seed"], f["variant"]) for f in fb) == sorted(FITS), cls="SPEC_DEVIATION")
    chk(k, "paired_init_and_distinct_checkpoints", len({f["checkpoint_sha"] for f in fb}) == 12 and
        all(len({f["init_sha"] for f in fb if (f["panel"], f["seed"]) == (q, s)}) == 1 for q, s, _ in FITS), cls="PROVENANCE")
    ok, ei, ep = True, 0.0, 0.0
    for f in fb:
        S, M = f["slopes"], hid[f["panel"]]; ok &= all(f64sha(flat(S[r])) == f["reader_sha"][r] for r in S)
        w = [[math.exp(-4 * len(n ^ o) / N) for o in M[:8]] for n in M[8:]]; w = [[x / math.fsum(r) for x in r] for r in w]
        for a, b in (("interp", "lookup"), ("perm_interp", "perm")):
            rec = [[[math.fsum(w[m][j] * S[b][j][i][c] for j in range(8)) for c in range(8)] for i in range(8)] for m in range(32)]
            ei = max(ei, maxerr(flat(rec), flat(S[a])))
        ep = max(ep, maxerr(flat(S["plugin"][:8]), flat(S["lookup"])))
    chk(k, "reader_sha_matches_persisted_slopes", ok, cls="PROVENANCE"); chk(k, "hamming_interpolation_rebuilt", ei <= 1e-10, ei)
    chk(k, "plugin_equals_ols_on_known_masks", ep <= 1e-7, ep, "SPEC_DEVIATION")
    chk(k, "novel_mask_ols_error_reported_lt_1e-7", all(float(r["novel_ols_max_error"]) < 1e-7 for r in table(p / "fit_checks.csv")), sev="IMPORTANT")
    bm, g, base, es = table(p / "by_mask.csv"), {}, {}, 0.0
    for r in bm:
        rk, b = float(r["risk"]), float(r["baseline"]); es = max(es, abs(1 - rk / b - float(r["score"])))
        g.setdefault((r["panel"], r["seed"], r["variant"], r["domain"], r["reader"]), []).append((rk, b))
        base.setdefault((r["panel"], r["seed"], r["variant"], r["bank"], r["mask"]), set()).add(b)
    chk(k, "by_mask_2880_and_score_identity", len(bm) == 2880 and es <= 1e-12, (len(bm), es), "SPEC_DEVIATION")
    chk(k, "baseline_shared_across_readers", all(len(v) == 1 for v in base.values()))
    chk(k, "readers_and_equal_mask_weights", all(len(v) == (8 if x[3] == "KNOWN" else 32) for x, v in g.items()) and
        all({x[4] for x in g if x[3] == dm} == READERS[dm] for dm in READERS), cls="SPEC_DEVIATION")
    fit = {x: 1 - mean(a for a, _ in v) / mean(b for _, b in v) for x, v in g.items()}
    bf = {(r["panel"], r["seed"], r["variant"], r["domain"], r["reader"]): float(r["score"]) for r in table(p / "by_fit.csv")}
    chk(k, "by_fit_144_rebuilt", len(bf) == 144 and bf.keys() == fit.keys() and maxerr([fit[x] for x in bf], bf.values()) <= 1e-12)
    pan, sm = {}, {}
    for (q, s, v, dm, rd), sc in fit.items(): pan.setdefault((q, v, dm, rd), []).append(sc)
    for (q, v, dm, rd), sc in pan.items(): sm.setdefault((v, dm, rd), []).append(mean(sc))
    bp, su = table(p / "by_panel.csv"), table(p / "summary.csv")
    chk(k, "by_panel_over_3_seeds_rebuilt", len(bp) == 48 and all(len(x) == 3 for x in pan.values()) and max(maxerr([mean(x), min(x), max(x)],
        [float(r["mean"]), float(r["min"]), float(r["max"])]) for r in bp for x in [pan[(r["panel"], r["variant"], r["domain"], r["reader"])]]) <= 1e-12)
    chk(k, "summary_mean_of_2_panels_rebuilt", len(su) == 24 and max(abs(mean(sm[(r["variant"], r["domain"], r["reader"])]) - float(r["mean"])) for r in su) <= 1e-12)
    if k == "T1-R":
        lr = table(p / "local_reproduction.csv")
        chk(k, "local_reproduction_2e-6", len(lr) == 2 and all(float(r["max_error"]) <= 2e-6 and r["state"] == "REPRODUCED" for r in lr),
            [r.get("max_error") for r in lr], "REPRODUCTION_DIFFERENCE")
    chk(k, "csv_status_exploratory", all(r.get("scientific_status") == "EXPLORATORY_NOT_CONFIRMATORY" for r in bm), cls="CLAIM", sev="IMPORTANT")

def t1_cross(d):
    if not all((d / k / "cohorts.json").is_file() for k in ("T1-R", "T1-N")): return "NOT_EVALUATED_ABSENT"
    R, M = ({c["panel"]: c for c in js(d / k / "cohorts.json")} for k in ("T1-R", "T1-N")); keys = ("fit_sha", "test_sha", "fit_group_sha", "test_group_sha")
    for q in (0, 1):
        chk("T1-CROSS", f"p{q}_original_bank_unchanged", R[q]["masks"][:8] == M[q]["masks"][:8], cls="SPEC_DEVIATION")
        chk("T1-CROSS", f"p{q}_novel_masks_not_in_T1R", not {tuple(m) for m in M[q]["masks"][8:]} & {tuple(m) for c in R.values() for m in c["masks"]}, cls="SPEC_DEVIATION")
        chk("T1-CROSS", f"p{q}_cohorts_disjoint", not {R[q][x] for x in keys} & {M[q][x] for x in keys}, cls="SPEC_DEVIATION")

def t2(d, k):
    p, (nc, nh, na) = d / k, SIZE[k]
    if (p / "decision.json").is_file() and js(p / "decision.json").get("status") != "ADMITTED": return "NOT_STARTED_RESOURCE"
    if not (p / "calibration.csv").is_file(): return "PARTIAL_NOT_FINAL" if p.exists() else "NOT_EVALUATED_ABSENT"
    cal, bad, cr = {}, [], table(p / "calibration.csv")
    for r in table(p / "cal_maxima.csv"): cal.setdefault((r["panel"], r["variant"], r["seed"]), []).append((int(r["path"]), float(r["maximum"])))
    for r in cr:
        v = [x for _, x in sorted(cal[(r["panel"], r["variant"], r["seed"])])]
        if (len(v), *rank_thr(v)) != (nc, int(r["r"]), float(r["boundary"]), float(r["threshold"]), int(r["exceedances"])) or f64sha(v) != r["maxima_sha"]: bad.append(r["variant"] + r["seed"])
    chk(k, "14_thresholds_rebuilt_from_cal_maxima", len(cr) == 14 and not bad, bad)
    seal = js(p / "cal_seal.json"); chk(k, "cal_seal_binding", seal["calibration_sha"] == sha(p / "calibration.csv") and seal["maxima_sha"] == sha(p / "cal_maxima.csv"), cls="PROVENANCE")
    if (d / "T2_monitor/fit_seal.json").is_file(): chk(k, "same_sealed_monitors", seal["monitor_sha"] == sha(d / "T2_monitor/fit_seal.json"), cls="PROVENANCE")
    if k == "T2-R":
        rc = table(p / "cal_replay_check.csv"); e = max(abs(float(r["threshold"]) - float(r["reference"])) for r in rc)
        chk(k, "cal_replay_vs_local_v2_2e-6", len(rc) == 14 and e <= 2e-6, e, "REPRODUCTION_DIFFERENCE")
    if not (p / "status.json").is_file(): return "PARTIAL_CAL_ONLY"
    for s in ("hold", "alt"): chk(k, f"{s}_opened_on_frozen_cal", js(p / f"{s}_open.json")["calibration_sha"] == seal["calibration_sha"], cls="SPEC_DEVIATION")
    hp, raw, cells, bad = table(p / "hold_paths.csv"), {}, {}, []
    for r in hp: raw.setdefault((r["panel"], r["path"]), set()).add(r["raw_sha"]); cells.setdefault((r["panel"], r["variant"], r["seed"]), {})[int(r["path"])] = int(r["first_hit"])
    RAW[k] = {x for v in raw.values() for x in v}
    chk(k, "hold_rows_common_paths_hit_domain", len(hp) == 14 * nh and all(len(v) == 1 for v in raw.values()) and all(h == -1 or 1 <= h <= H for c in cells.values() for h in c.values()), len(hp), "SPEC_DEVIATION")
    for r in table(p / "hold_summary.csv"):
        c = cells[(r["panel"], r["variant"], r["seed"])]; n_hit = sum(h > 0 for h in c.values()); lo, hi = cp(n_hit, len(c))
        dg = "VALIDATED" if lo >= .04 and hi <= .06 else "FAILED" if hi < .04 or lo > .06 else "INCONCLUSIVE"
        edge = min(abs(x - y) for x in (lo, hi) for y in (.04, .06)) < 1e-9
        if (n_hit, len(c)) != (int(float(r["hits"])), int(float(r["n"]))) or maxerr([lo, hi], [float(r["lo95"]), float(r["hi95"])]) > 1e-8 or (dg != r["null_diagnostic"] and not edge): bad.append(r["variant"] + r["seed"] + r["panel"])
    chk(k, "hold_fpr_cp95_null_diagnostic_rebuilt", not bad, bad)
    pca, fc, bad = {q: c for (q, v, s), c in cells.items() if v == PCA}, table(p / "fpr_comparisons.csv"), []
    for r in fc:
        g, c = cells[(r["panel"], r["variant"], r["seed"])], pca[r["panel"]]
        if (sum(g[i] > 0 > c[i] for i in g), sum(c[i] > 0 > g[i] for i in g)) != (int(r["b10"]), int(r["b01"])): bad.append(r["variant"] + r["seed"])
    chk(k, "paired_null_discordances_b10_b01", len(fc) == 12 and not bad, bad)
    ap, al, bad = table(p / "alt_paths.csv"), {}, []
    chk(k, "alt_rows_families_IZ_le_IX", len(ap) == 14 * na * 4 and {r["family"] for r in ap} == FAM and all(0 <= float(r["I_Z"]) <= .25 * (1 + 1e-8) and float(r["I_X"]) == .25 for r in ap), len(ap), "SPEC_DEVIATION")
    for r in ap: al.setdefault((r["panel"], r["variant"], r["seed"], r["family"]), []).append(int(r["first_hit"]))
    for r in table(p / "alt_summary.csv"):
        v = al[(r["panel"], r["variant"], r["seed"], r["family"])]
        if len(v) != na or maxerr([mean(h if h > 0 else H for h in v), mean(h > 0 for h in v)], [float(r["rmst"]), float(r["power"])]) > 1e-12: bad.append(r["variant"] + r["family"])
    chk(k, "rmst_H_and_detection_rebuilt", len(al) == 56 and not bad, bad)
    ps = [r for r in table(p / "paired_summary.csv") if r["variant"] == "XG1_C040" and r["family"] in ("F1_TAIL_RESIDUAL", "EQUAL_FAMILY")]
    chk(k, "primary_contrasts_present_6_fits", len(ps) == 12, len(ps), "MISSING_EVIDENCE", "IMPORTANT")
    st = js(p / "status.json")
    if k == "T2-R":
        mm = table(p / "local_first_hit_mismatches.csv"); n_mm = 0 if mm and mm[0].get("result") == "EXACT_FIRST_HITS" else len(mm)
        chk(k, "first_hits_reproduce_local_v2", n_mm == 0 and st.get("state") == "COMPLETE_REPRODUCED", n_mm, "REPRODUCTION_DIFFERENCE")
    else:
        six = [r for r in fc if r["variant"] == "XG1_C040"]
        chk(k, "comparability_requires_six_equivalences", st.get("null_comparability") != "ALL_SIX_EQUIVALENT" or (len(six) == 6 and all(r["state"] == "EQUIVALENT" for r in six)), cls="CLAIM")
        skip(k, "tango_tost_interval", "Tango interval not recomputed (see limits)")
    heads = {h.lower() for f in p.glob("*.csv") for h in (table(f)[:1] or [{}])[0]}
    chk(k, "no_significance_columns", not any(("p_val" in h or "pvalue" in h or "signif" in h) for h in heads), cls="CLAIM", sev="IMPORTANT")

def main():
    if len(sys.argv) != 2: print("usage: audit <design_dir>", file=sys.stderr); return 2
    d = Path(sys.argv[1]).resolve(); out = {"scientific_status": "EXPLORATORY_NOT_CONFIRMATORY", "review_status": "W_A_CHECKER_EVIDENCE_LEVEL_NOT_FULL_INDEPENDENT_REVIEW",
        "reviewer": REVIEWER, "limits": LIMITS, "design": str(d), "phases": {}, "executor": {"uid": os.getuid(), "pid": os.getpid(), "python": sys.version,
        "fd9": os.path.realpath("/proc/self/fd/9") if os.path.exists("/proc/self/fd/9") else None,
        "cgroup": Path("/proc/self/cgroup").read_text().strip() if Path("/proc/self/cgroup").exists() else None,
        "env": {x: os.environ.get(x) for x in ("JX_SUITE_JOB", "JX_SUITE_NUMERIC", "JX_UNIT_WALL", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "USER")}}}
    for ph, fn in (("SELF_TEST", self_tests), ("INTEGRITY", lambda: integrity(d)), ("T1-R", lambda: t1(d, "T1-R")), ("T1-N", lambda: t1(d, "T1-N")),
                   ("T1-CROSS", lambda: t1_cross(d)), ("T2-R", lambda: t2(d, "T2-R")), ("T2-N", lambda: t2(d, "T2-N"))):
        try: state = fn() or "EVALUATED"
        except Exception as e: state = "CHECKER_ERROR"; chk(ph, "checker_exception", False, f"{type(e).__name__}: {e}", "NOT_EVALUATED_ERROR", "IMPORTANT")
        nf = sum(c["status"] == "FAIL" for c in CHECKS if c["phase"] == ph)
        out["phases"][ph] = {"state": state, "fails": nf, "result": "FINDINGS" if nf else "NO_FAIL_ON_EVALUATED_CHECKS" if state == "EVALUATED" else state, "reviewer": "W_A", "limits": LIMITS}
    if len(RAW) == 2: chk("T2-CROSS", "R_N_raw_paths_disjoint", not RAW["T2-R"] & RAW["T2-N"], cls="SPEC_DEVIATION")
    fails = [c for c in CHECKS if c["status"] == "FAIL"]
    out.update(checks=CHECKS, findings=fails, overall={"status": "FINDINGS_PRESENT" if fails else "NO_FAIL_ON_EVALUATED_CHECKS", "reviewer": "W_A", "limits": LIMITS,
               "not_evaluated_phases": [k for k, v in out["phases"].items() if v["state"] != "EVALUATED"], "note": "never a scientific PASS; technical audit only"})
    tmp = d / ".audit_result.json.tmp"; tmp.write_bytes(json.dumps(out, indent=1, sort_keys=True, default=str).encode()); os.replace(tmp, d / "audit_result.json")
    return 0

if __name__ == "__main__":
    sys.exit(main())

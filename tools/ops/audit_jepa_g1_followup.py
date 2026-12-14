#!/usr/bin/env python3
"""Auditor checker G1 follow-up (review/05): python -I audit_jepa_g1_followup.py <design_dir>. Authored statically, NEVER run by the auditor; PASS = scoped
check, not certification. Part 1: contract math on synthetic inputs (no producer output). Part 2: identities from raw CSV columns; absent -> SKIP."""
import csv, importlib.util, json, sys
from collections import defaultdict; from pathlib import Path; import numpy as np
DES, OUT, ARMS = Path(sys.argv[1]), [], ("XG1_C004", "XG1_C040")
def chk(n, ok, info=""): OUT.append(("SKIP" if ok is None else "PASS" if ok else "FAIL", n, info))
def load(n): return list(csv.DictReader((DES / n).open(newline=""))) if (DES / n).is_file() else None
def F(r, k): return float(r[k])
def close(x, y, t=1e-9): return bool(np.allclose(np.asarray(x, float), np.asarray(y, float), atol=t, rtol=0))
def by(rs, *ks): g = defaultdict(list); [g[tuple(r[k] for k in ks)].append(r) for r in rs]; return g
def vec(r, k): return json.loads(r[k]) if k in r else [F(r, j) for j in sorted((j for j in r if j.startswith(k + "_")), key=lambda j: int(j.rsplit("_", 1)[1]))]
def synthetic():
    g = np.random.default_rng(20261214); p, d, nv, lf = 12, 3, 4, 1e-3; A0 = g.standard_normal((p, p)); S = A0 @ A0.T + .1 * np.eye(p)
    s, b, a = g.uniform(.5, 2, p), g.standard_normal(p), g.uniform(.5, 2, d); W, Wt = g.standard_normal((2, d, p)); c, mu = g.standard_normal((2, nv, d))
    M = np.array([np.arange(p) % nv == v for v in range(nv)]) | (g.random((nv, p)) < .15); H = np.eye(d) + .3 * g.standard_normal((d, d))
    P = lambda k: (np.eye(p) - np.outer(b, b * k) / (b @ (b * k) + lf)) @ np.diag(1 / s)  # P_v written from review/05 only
    chk("neutral_masked_inputs_never_enter_factor", all(close(P(~m)[:, m], np.diag(1 / s)[:, m], 1e-14) for m in M))
    chk("neutral_pure_factor_attenuation_lf_over_den", all(close(P(~m) @ (s * b), b * lf / (b @ (b * ~m) + lf), 1e-12) for m in M))
    U, T = np.stack([W @ np.diag(~m) @ P(~m) for m in M]), np.stack([Wt @ np.diag(m) @ P(~m) for m in M]); t = lambda X: X.transpose(0, 2, 1)
    Czz, Cyy, Cyz = U @ S @ t(U), T @ S @ t(T), T @ S @ t(U); nt = lambda X: float(np.trace(X / np.outer(a, a)) / d)
    Hv, Hs = [Cyz[v] @ np.linalg.inv(Czz[v]) for v in range(nv)], Cyz.sum(0) @ np.linalg.inv(Czz.sum(0))
    direct = np.array([nt(H @ Czz[v] @ H.T - H @ Cyz[v].T - Cyz[v] @ H.T + Cyy[v] + np.outer(c[v], c[v])) for v in range(nv)])
    irr = np.array([nt(Cyy[v] - Cyz[v] @ np.linalg.solve(Czz[v], Cyz[v].T)) for v in range(nv)])
    res = np.array([nt((Hs - Hv[v]) @ Czz[v] @ (Hs - Hv[v]).T) for v in range(nv)])
    gap = np.mean([nt((H - Hs) @ Czz[v] @ (H - Hs).T + np.outer(c[v], c[v])) for v in range(nv)])  # closed form, not a residual
    chk("risk_direct_expansion_eq_irr_restr_gap", close(direct.mean(), irr.mean() + res.mean() + gap, 1e-10), f"gap={gap:.4e}")
    chk("risk_shared_pythagoras_per_mask", close([nt((Hs @ U[v] - T[v]) @ S @ (Hs @ U[v] - T[v]).T) for v in range(nv)], irr + res, 1e-10))
    mp = Path(__file__).resolve().parents[2] / "experiments/jepa_g1_followup_metrics.py"
    if not mp.is_file(): return chk("cross_producer_metrics", None, "module not found")
    sp = importlib.util.spec_from_file_location("g1m_under_audit", mp); mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod)
    chk("cross_producer_transforms", all(close(mod.transforms((s, b), m)[0], np.diag(~m) @ P(~m), 1e-13) and close(mod.transforms((s, b), m)[1], np.diag(m) @ P(~m), 1e-13) for m in M))
    pr = mod.population_risks(U, T, S, H, c, mu, a); ident = [nt(Cyy[v] + np.outer(mu[v], mu[v])) for v in range(nv)]
    chk("cross_producer_population_risks", close([[r[k] for k in ("irreducible", "shared_restriction", "actual", "identity")] for r in pr], np.c_[irr, res, direct, ident], 1e-10)
        and close(np.mean([r["optimization_gap"] for r in pr]), gap, 1e-10))
def seeds():
    sr, roles = json.loads((DES / "seed_registry.json").read_text()), ("PROBE_FIT", "TEST_R", "TEST_R_SLOTS", "TEST_R_SHUFFLE", "TEST_C", "TEST_C_SLOTS")
    chk("seed_registry_12_distinct_addresses_words", len(sr) == 12 and sorted((e["address"][2], e["address"][3]) for e in sr) == sorted((r, q) for r in roles for q in (0, 1))
        and len({tuple(e["uint32_words"]) for e in sr}) == 12 and all(e["address"][:2] == ["JEPA_G1_FOLLOWUP_V1", 2026121402] and e["uint32_words"][:1] == [2026121402] and len(e["uint32_words"]) == 9 for e in sr))
def phase_a():
    hf, pa, wd, order = load("historical_failures.csv"), load("principal_angles.csv"), load("whitening_diagnostic.csv"), ("RAW_SCALE_GUARD",
        "CORRELATION_RANK", "CORRELATION_CONDITION", "CORRELATION_PARTICIPATION", "CORRELATION_RANKME")
    if hf is None: return chk("A_tables", None, "absent: phase A not run")
    chk("A_63_motifs_first_failure", len(hf) == 63 and all(r["first_failure"] == next((o for o in order if o in r["reasons"].split("|")), "NONE") for r in hf), f"n={len(hf)}")
    chk("A_angles_cos2_from_degrees", len(pa) == 12 and all(len(x := vec(r, "angles_degrees")) == 8 and close(np.mean(np.cos(np.deg2rad(x)) ** 2), F(r, "mean_cos2")) for r in pa))
    ok, gs = True, by(load("information_leverage.csv"), "checkpoint_sha")
    for rs in gs.values():
        L = {int(r["pc"]): F(r, "leverage") for r in rs}; x, r0 = np.array([L[k] for k in range(1, 240)]), rs[0]
        ok &= len(rs) == 239 and close(x.sum(), 8, 1e-8) and x.min() > -1e-12 and x.max() < 1 + 1e-9 and close(
            [F(r0, k) for k in ("pc1", "pc2_pc21", "pc22_pc239", "f0_expectation")], [x[0], x[1:21].sum(), x[21:].sum(), x[1:21].sum() / 20])
    chk("A_leverage_sum8_bands_f0_sum20_over20", ok and len(gs) == 12)
    f7, ok, gs = ("irreducible", "shared_restriction", "optimization_gap", "actual", "shared_optimal", "identity", "target_energy"), True, by(load("population_risk_decomposition.csv"), "checkpoint_sha")
    for rs in gs.values():
        m = {int(float(r["mask"])): r for r in rs}; per, g0 = np.array([[F(m[k], f) for f in f7] for k in range(1, 9)]), m[0]; i, sr, og, ac, so, idr, te = per.mean(0)
        ok &= len(rs) == 9 and close(per.mean(0), [F(g0, f) for f in f7]) and per[:, :2].min() > -1e-12 and og > -1e-10 and close(ac, i + sr + og) and close(so, i + sr)
        ok &= (per[:, 5] - per[:, 6]).min() > 0 and abs(F(g0, "risk_model") - F(g0, "published_risk_model")) <= 2e-6 and close(  # id witness bias energy > 0
            [F(g0, k) for k in ("learned_population_score", "shared_oracle_score", "mask_oracle_score", "score")], [1 - ac / idr, 1 - so / idr, 1 - i / idr, 1 - F(g0, "risk_model") / F(g0, "risk_id")])
    chk("A_risk_mean_of_8_gap_ge0_id_bias_included", ok and len(gs) == 12); gs = by(wd, "checkpoint_sha")
    chk("A_whitening_one_operator_nine_views", len(wd) == 108 and len(gs) == 12 and all(len(rs) == 9 and len({r["whitener_sha"] for r in rs}) == 1 for rs in gs.values()))
    chk("A_whitening_retention_invariant", all(F(r, "max_kl_retention_error") <= 1e-10 for r in wd), f"after_refusals={sum(r.get('after_view_status') != 'PASS' for r in wd)}")
def phase_b():
    pf, tm, cc = (load(n) for n in ("probe_fit_inventory.csv", "readout_test_metrics.csv", "readout_crossed_comparisons.csv"))
    if pf is None: return chk("B_tables", None, "absent: phase B not run")
    cells, probes = sorted((e, t, k) for e in ARMS for t in ARMS for k in ("SHARED_OLS", "MASK_OLS")), {d: {r["probe_sha"] for r in pf if r["data_id"] == d} for d in "01"}
    chk("B_48_fits_4_couples_2_readers_bank_rank8", len(pf) == 48 and all(sorted((r["encoder"], r["target"], r["reader"]) for r in rs) == cells for rs in by(pf, "pair").values())
        and all(int(float(r["mask_bank_rank"])) == 8 and (r["encoder"] == r["target"]) == (r["encoder_sha"] == r["target_sha"]) for r in pf))
    chk("B_one_probe_per_panel", all(len(v) == 1 for v in probes.values()) and probes["0"] != probes["1"], f"rank_sensitive={sum(r['rank_sensitive'] == 'True' for r in pf)}")
    if tm is None: return chk("B_test_tables", None, "TEST_R not opened")
    tests = {d: {r["test_sha"] for r in tm if r["data_id"] == d} for d in "01"}
    chk("B_60_cells_learned_only_diagonal", len(tm) == 60 and all(len(rs) == 10 for rs in by(tm, "pair").values())
        and sum(r["reader"] == "LEARNED" for r in tm) == 12 == sum(r["reader"] == "LEARNED" and r["encoder"] == r["target"] for r in tm))
    chk("B_witnesses_identical_per_target", all(len({r[k] for r in rs}) == 1 for rs in by(tm, "pair", "target").values() for k in ("risk_id", "risk_constant", "target_sha", "slots_sha")))
    chk("B_isolation_TEST_R_vs_PROBE_FIT", all(len(v) == 1 for v in tests.values()) and not (set().union(*tests.values()) & set().union(*probes.values())))
    chk("B_score_recomputed_anchor_identity", all(close(F(r, "score"), 1 - F(r, "risk_model") / F(r, "risk_id"), 1e-12) and np.isfinite([F(r, k) for k in r if k.startswith(("risk_", "raw_"))]).all() for r in tm)
        and all(len({r["anchor_sha"] for r in rs}) == 1 for rs in by(pf + tm, "pair").values()))
    ix, ok = {tuple(r[k] for k in ("data_id", "network_seed", "encoder", "target", "reader")): r for r in tm}, len(cc) == 144
    for r in cc:
        a, b = (ix[(r["data_id"], r["network_seed"], r[e], r["target"], r[k])] for e, k in (("encoder", "reader"), ("reference_encoder", "reference_reader")))
        ok &= ((r["kind"] == "READER_AT_FIXED_ENCODER_TARGET" and r["reference_encoder"] == r["encoder"] and r["reference_reader"] != r["reader"]) or (r["kind"] == "ENCODER_AT_FIXED_TARGET_READER"
               and r["reference_reader"] == r["reader"] and r["reference_encoder"] != r["encoder"])) and close(F(r, "delta_score"), F(a, "score") - F(b, "score"), 1e-12)
    chk("B_144_contrasts_fixed_target_or_couple", ok, "ordered pairs: antisymmetric duplicates, not independent observations")
def phase_c():
    mi, co = load("middle_coefficient_inventory.csv"), load("coefficient_comparison.csv")
    if mi is None: return chk("C_tables", None, "absent: phase C not run (permission C suspended)")
    chk("C_inventory_pair_order_coef_status", [(r["data_id"], r["network_seed"]) for r in mi] == [(d, s) for s in ("101", "102", "103") for d in "01"] and all(close(F(r, "coefficient"), .12, 1e-15)
        and r["status"] in ("FIT_COMPLETE", "FIT_INCOMPLETE", "NOT_RUN_BUDGET") and (r["status"] != "FIT_COMPLETE" or int(float(r["epoch"])) == 200) for r in mi), str({r["status"] for r in mi}))
    if co is None: return chk("C_test", None, "TEST_C not opened")
    gs, fam, par, tm = by(co, "data_id", "network_seed"), [k for k in ("F0", "F1", "F2", "HEAD") if k in co[0]], {r["checkpoint_sha"] for r in load("frozen_inputs.csv") or []}, load("readout_test_metrics.csv") or []
    old = {r["test_sha"] for r in tm} | {r["probe_sha"] for r in load("probe_fit_inventory.csv") or []}
    chk("C_18_endpoints_common_test_anchor_epoch200", len(co) == 18 and len(gs) == 6 and all(sorted(r["variant"] for r in rs) == sorted((*ARMS, "XG1_C012")) and len({r["test_sha"] for r in rs}) == 1
        and len({r["anchor_sha"] for r in rs}) == 1 and {int(float(r["epoch"])) for r in rs} == {200} for rs in gs.values()))
    chk("C_isolation_parent_endpoints_anchor_identity", not ({r["test_sha"] for r in co} & old) and all(r["checkpoint_sha"] in par for r in co if r["variant"] in ARMS)
        and all(len({r["anchor_sha"] for r in rs}) == 1 for rs in by(co + tm, "data_id", "network_seed").values()))
    chk("C_equal_family_quarter", None if len(fam) != 4 else all(close(np.mean([F(r, k) for k in fam]), F(r, "equal_family"), 1e-12) for r in co), f"families={fam}")
for nm, fn in (("synthetic", synthetic), ("seeds", seeds), ("A", phase_a), ("B", phase_b), ("C", phase_c)):
    try: fn()
    except Exception as e: chk(f"{nm}_exception", False, f"{type(e).__name__}: {e}")
print("\n".join(f"{s:4} {n} {i}" for s, n, i in OUT)); nf = sum(o[0] == "FAIL" for o in OUT)
print(f"AUDITOR_CHECKER {'FAIL' if nf else 'NO_FAIL'} fails={nf} skips={sum(o[0] == 'SKIP' for o in OUT)} (scoped, not certification)"); sys.exit(1 if nf else 0)

import hashlib
import itertools
import json
import math
import statistics
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy.stats import beta, binom

from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_state as state
from experiments import pca_drift_benchmark as pdb

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs/jepa_gaussian.yaml").read_text())
S2, H = 0.0034068772765664954, 250


def llr(n, s):
    return 0.0 if n == 0 else -0.5 * math.log1p(n * S2) + S2 * s * s / (2.0 * (1.0 + n * S2))


def direct_w(Y, M):
    K = Y.shape[1]
    return np.array([max(sum(llr(int(M[a:t, k].sum()), math.fsum(Y[a:t, k][M[a:t, k]])) for k in range(K))
                         for a in range(t)) for t in range(1, len(Y) + 1)])


def info_witness(Y, cost):
    T, K = Y.shape
    M = np.zeros((T, K), dtype=bool)
    M[0, 0] = True
    for t in range(2, T + 1):
        m = min(128, t - 1)
        q = [0.5 * max(0.0, (math.fsum(Y[t - 1 - m:t - 1, k]) / m) ** 2 - 1.0 / m) for k in range(K)]
        subs = (S for d in range(1, K + 1) for S in itertools.combinations(range(K), d))
        M[t - 1, list(min(subs, key=lambda S: (-math.fsum(q[k] for k in S) / cost[len(S) - 1], len(S), S)))] = True
    return M


def test_info_mask_exhaustive_ties_past_only_and_direct_likelihood():
    assert ev.S2 == S2 == CFG["detector"]["s2"] and (ev.WINDOW, ev.GAMMA) == (128, 504)
    cost = [pdb.mixture_cost(d, 504) for d in range(1, 5)]
    assert all(0 < a < b for a, b in zip(cost, cost[1:]))
    Y = np.array([[0, 2, 2, .5], [0, 2, 2, .5], [0, -1, -1, 4], [0, 2, 2, 0], [0, 2, 2, 0], [0, 0, 0, 0]], float)
    M = info_witness(Y, cost)
    assert M[0].tolist() == [True, False, False, False] and not M[1:, 0].any() and M[[1, 2, 4, 5], 1].all()
    np.testing.assert_array_equal(ev.policy_masks(Y[None], "INFO")[0], M)
    W, first = ev.scan_scores(Y[None], "INFO")
    np.testing.assert_allclose(W[0], direct_w(Y, M), rtol=1e-12, atol=1e-15)
    assert (first == -1).all()
    P = Y.copy()
    P[-1] = 50.0
    np.testing.assert_array_equal(info_witness(P, cost), M)
    np.testing.assert_array_equal(ev.policy_masks(P[None], "INFO")[0], M)
    np.testing.assert_array_equal(ev.scan_scores(P[None], "INFO")[0][0, :-1], W[0, :-1])


def test_full_scan_last_day_hit_and_censor():
    T, h = 5, 0.01
    Y = np.zeros((2, T, 2))
    Y[0, -1] = 3.0
    Wd = np.array([direct_w(y, np.ones((T, 2), bool)) for y in Y])
    assert (Wd[0, :-1] < h).all() and Wd[0, -1] >= h and (Wd[1] < h).all()
    W, first = ev.scan_scores(Y, "FULL", threshold=h)
    np.testing.assert_allclose(W, Wd, rtol=1e-12, atol=1e-15)
    assert first.tolist() == [T, -1]


@pytest.mark.parametrize("m,order,k", [
    (np.r_[np.full(189, 1.0), 1.5, np.full(9, 9.0)][::-1], 1.5, 9),
    (np.r_[np.zeros(170), np.full(25, 2.5), 3.0, 4.0, 5.0, 6.0], 2.5, 4),
    (np.r_[np.arange(17.0), 17.0, 17.0], 17.0, 0)])
def test_calibration_rank_ties_n199_n19(m, order, k):
    m = np.ascontiguousarray(m)
    n = m.size
    r = (n + 1) // 20 - 1
    i = n - r - 1
    h = float(np.nextafter(order, np.inf))
    assert (n, r, i) in ((199, 9, 189), (19, 0, 18)) and state.calibration_rank(n, 0.05) == r
    assert float(np.sort(m)[i]) == order and int((m >= h).sum()) == k <= r
    assert state.calibration_rank(18, 0.05) is None
    c = ev.calibrate(m)
    assert (c["n"], c["r"], c["order_index"], c["order_stat"], c["h"], c["k"], c["rule"]) == (n, r, i, order, h, k, "GE")


def test_alt_vectors_last_day_hit_equals_censor_contribution():
    assert CFG["modes"]["pilot"]["horizon"] == H
    L, R = np.array([H, -1, 1, 17, H, -1]), np.array([-1, -1, 2, 17, H - 1, H])
    cL, cR = ([H if a == -1 else int(a) for a in v] for v in (L, R))
    out = ev.alt_summary(L, H)
    c = out["curve"]
    assert (out["hits"], out["censored"], out["rmst"]) == (4, 2, sum(cL) / 6)
    assert len(c) == H and (c[0], c[16], c[H - 2], c[H - 1]) == (1 / 6, 2 / 6, 2 / 6, 4 / 6)
    d = [a - b for a, b in zip(cL, cR)]
    sd = statistics.stdev(d)
    pa = ev.paired_alt(L, R, H)
    assert d == [0, 0, -1, 0, 1, 0] and (pa["b10"], pa["b01"], pa["mean_diff"]) == (1, 1, 0.0)
    assert pa["sd_diff"] == pytest.approx(sd, rel=1e-14)
    assert pa["ci_hi"] == pytest.approx(statistics.NormalDist().inv_cdf(0.975) * sd / math.sqrt(6), rel=1e-12)
    pn = ev.paired_null(L, R, H)
    assert (pn["left_k"], pn["right_k"], pn["b10"], pn["b01"]) == (4, 4, 1, 1)


def test_hold_cp_gate_and_power_at_nominal_alpha():
    n, lim = 399, 0.06
    hi = lambda k: 1.0 if k == n else float(beta.ppf(0.95, k + 1, n - k))
    lo = lambda k: 0.0 if k == 0 else float(beta.ppf(0.05, k, n - k + 1))
    k_ok = max(k for k in range(41) if hi(k) <= lim)
    k_fail = min(k for k in range(80) if lo(k) > lim)
    for k, want in ((k_ok, "NULL_VALIDATED"), (k_ok + 1, "NULL_INCONCLUSIVE"), (k_fail, "NULL_FAILED")):
        f = np.full(n, -1, dtype=np.int64)
        f[:k] = H
        out = ev.null_check(f, H)
        assert (out["n"], out["k"], out["status"]) == (n, k, want)
        assert out["cp_lo"] == pytest.approx(lo(k), rel=1e-9, abs=1e-12)
        assert out["cp_hi"] == pytest.approx(hi(k), rel=1e-9)
    assert binom.cdf(k_ok, n, 0.05) < 0.5


def test_cells_and_pilot_envelope_arithmetic():
    assert CFG["cells"] == list(ev.CELLS) and len(set(CFG["cells"])) == 7
    assert sorted({ev.REPR_DIMS[r] for r, _ in ev.CELLS.values()}) == [8, 20]
    p, fam = CFG["modes"]["pilot"], len(CFG["families"])
    paths = sum(v * (fam if r in ("DEV_ALT", "ALT") else 1) for r, v in p["paths"].items())
    Hp, R, B, D = p["horizon"], p["days"]["READOUT_FIT"], p["batch_days"], p["days"]["REP_TRAIN"]
    g = -(-D // B); q, rem = divmod(D, g)
    assert [q + 1] * rem + [q] * (g - rem) == [63] * 8 + [62] * 8
    calls = 2 * (paths * -(-Hp // B) + -(-R // B))
    assert (paths, paths * Hp, paths * Hp + R, 2 * (paths * Hp + R), calls) == (1078, 269500, 270500, 541000, 8656)
    ram = max(1_882_570_752, 1_716_785_152) + 4 * 938_296
    proj = {"cpu_seconds": Fraction("17470.268515"), "wall_seconds": Fraction("17544.755743"),
            "ram_bytes": Fraction(ram), "disk_bytes": Fraction("8705079.168")}
    caps = {k: math.ceil(Fraction(3, 2) * v) for k, v in proj.items()}
    assert ram == 1_886_323_936
    assert caps == {"cpu_seconds": 26206, "wall_seconds": 26318, "ram_bytes": 2_829_485_904, "disk_bytes": 13_057_619}
    b = CFG["pilot_budget"]
    assert {k: b[k] for k in caps} == caps and (b["cpu_jobs"], b["gpus"], p["max_epochs"]) == (1, 0, 200)
    from experiments import jepa_gaussian_profile as prof
    v = prof.pilot_volumes(p)
    assert (v["paths"], v["day_views"], v["context_calls"], v["fits"], v["train_batches"]) == (
        1078, 541000, 8656, 2, [63] * 8 + [62] * 8)


@pytest.mark.skipif(not (ROOT / "logs/jepa_gaussian/resource_profile.json").is_file(), reason="local profile archive")
def test_archive_lineage_by_bytes():
    sha = lambda rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
    assert sha(state.PLAN[0]) == state.PLAN[1] == "61b34d9c44fd28e3a5928b2458689ef4b3b19c6fca3702b37a8726bc4e3bc9d2"
    go = (ROOT / state.TECHNICAL_GO).read_text()
    assert all(x in go for x in (state.PLAN[1], state.BASE,
                                 "74fe8adceca6574b599297fc1f65e0fee544f3a84644b091317f6e1b4517ee78"))
    assert sha("configs/jepa_gaussian.yaml") == "98eb4d8e15a043187a0fcaa6ae6ecc599524349f7f31f2b9419d1836b6ba452a"
    raw, b = (ROOT / "logs/jepa_gaussian/resource_profile.json").read_bytes(), CFG["pilot_budget"]
    assert hashlib.sha256(raw).hexdigest() == b["profile_sha256"]
    doc = json.loads(raw)
    tot, mem = doc["projection"]["total"], doc["observed"]["memory"]
    keys = ("cpu_seconds", "wall_seconds", "ram_bytes", "disk_bytes")
    assert doc["proposed_budget"] == {k: v for k, v in b.items() if k != "profile_sha256"}
    assert {k: math.ceil(Fraction(3, 2) * Fraction(tot[k])) for k in keys} == {k: b[k] for k in keys}
    peak = max(mem["cgroup_peak_bytes"] or 0, mem["self_maxrss_bytes"], mem["children_maxrss_bytes"])
    assert tot["phase_json_bytes"] == 938_296 and tot["ram_bytes"] == peak + 4 * 938_296 == 1_886_323_936

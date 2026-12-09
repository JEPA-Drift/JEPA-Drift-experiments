import ast
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from experiments import jepa_gaussian_eval as ev
from experiments import pca_drift_benchmark as pdb
from experiments import pca_info_online as pio
from jepadrift.stats import covariance

ROOT = Path(__file__).resolve().parents[1]
WORDS = (0x4A455041, 2026120902, 0, 7)
SEVEN = {"JEPA_ODD8_FULL", "JEPA_ODD8_INFO", "PCA_COMMON8_FULL", "PCA_COMMON8_INFO", "RANDOM_RES8_FULL",
         "PCA_HIST20_INFO", "PCA_HIST20_FULL"}


def _panel(T=240, N=32, seed=0):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    Q, _ = np.linalg.qr(rng.standard_normal((N, N)))
    X = (rng.standard_normal((T, N)) * np.sqrt(40.0 * 0.85 ** np.arange(N))) @ Q.T
    s = np.sqrt((X ** 2).mean(axis=0))
    b = np.linalg.eigh((X / s).T @ (X / s) / T)[1][:, -1]
    return X, s, b


def _scores(B, H, K, seed=1):
    Y = np.random.default_rng(np.random.SeedSequence(seed)).standard_normal((B, H, K)) + 0.15
    if K >= 2:
        Y[:, :, 1] = Y[:, :, 0]
    if K >= 3:
        Y[:, :, 2] = -Y[:, :, 0]
    return Y


def _ref_masks(Y):
    B, H, K = Y.shape
    cost = [pdb.mixture_cost(d, 504) for d in range(1, K + 1)]
    L, M = Y.tolist(), np.zeros(Y.shape, dtype=bool)
    for p in range(B):
        M[p, 0, 0] = True
        for t in range(2, H + 1):
            m = min(128, t - 1)
            q = []
            for k in range(K):
                mean = sum(L[p][j][k] for j in range(t - 1 - m, t - 1)) / m
                q.append(0.5 * max(0.0, mean * mean - 1.0 / m))
            order = sorted(range(K), key=lambda k: (-q[k], k))
            best, acc, d = -math.inf, 0.0, 0
            for i, k in enumerate(order):
                acc += q[k]
                if acc / cost[i] > best:
                    best, d = acc / cost[i], i + 1
            for k in order[:d]:
                M[p, t - 1, k] = True
    return M


def _ref_W(Y, M, ts):
    B, _, K = Y.shape
    s2, out = ev.S2, np.empty((B, len(ts)))
    for p in range(B):
        for i, t in enumerate(ts):
            n, d, best = [0] * K, [0.0] * K, -math.inf
            for j in range(t - 1, -1, -1):
                for k in range(K):
                    if M[p, j, k]:
                        n[k] += 1
                        d[k] += float(Y[p, j, k])
                best = max(best, sum(-0.5 * math.log1p(n[k] * s2) + s2 * d[k] * d[k] / (2.0 * (1.0 + n[k] * s2))
                                     for k in range(K)))
            out[p, i] = best
    return out


def test_cells_and_pairs():
    assert set(ev.CELLS) == SEVEN and len(ev.PAIRS) == 6
    assert ev.PAIRS["JEPA_PCA_FULL"] == ("JEPA_ODD8_FULL", "PCA_COMMON8_FULL")
    assert {c for pair in ev.PAIRS.values() for c in pair} == SEVEN
    assert all(ev.CELLS[c] == (c.rsplit("_", 1)[0], c.rsplit("_", 1)[1]) for c in SEVEN)


def test_pca_common_matches_independent_fit():
    X, s, b = _panel()
    rec = ev.fit_comparators(X, s, b, words=WORDS)
    u = X / s
    R = u - np.outer(u @ b / (b @ b + 1e-3), b)
    E = np.linalg.eigh(np.cov(R, rowvar=False))[1][:, ::-1][:, :8]
    A = rec["pca_axes"]
    np.testing.assert_allclose(A @ A.T, E @ E.T, atol=1e-9)
    got = ev.linear_readouts(X, rec)["PCA_COMMON8"]
    np.testing.assert_allclose(got, (R - R.mean(axis=0)) @ A, atol=1e-10)
    assert (np.diff(got.var(axis=0)) < 0).all()
    np.testing.assert_allclose(ev.linear_readouts(X.reshape(4, 60, 32), rec)["PCA_COMMON8"].reshape(240, 8), got,
                               atol=1e-12)


def test_random_res8_orthonormal_b_perp_and_seeded():
    X, s, b = _panel()
    rec = ev.fit_comparators(X, s, b, words=WORDS)
    A = rec["random_axes"]
    assert A.shape == (32, 8)
    np.testing.assert_allclose(A.T @ A, np.eye(8), atol=1e-12)
    np.testing.assert_allclose(b @ A, 0.0, atol=1e-12)
    np.testing.assert_array_equal(A, ev.fit_comparators(X[::-1].copy(), s, b, words=WORDS)["random_axes"])
    assert not np.allclose(A, ev.fit_comparators(X, s, b, words=WORDS[:-1] + (8,))["random_axes"])
    np.testing.assert_allclose(ev.linear_readouts(X, rec)["RANDOM_RES8"], (X / s) @ A, atol=1e-10)


def test_hist20_matches_ledoit_wolf_projection():
    X, s, b = _panel()
    rec = ev.fit_comparators(X, s, b, words=WORDS)
    lam, V = covariance.eigh_desc(covariance.ledoit_wolf(X)[0])
    exp = (X - X.mean(axis=0)) @ V[:, 1:21] / np.sqrt(lam[1:21])
    got = ev.linear_readouts(X, rec)["PCA_HIST20"]
    np.testing.assert_allclose(rec["hist_scale"], np.sqrt(lam[1:21]), rtol=1e-10)
    np.testing.assert_allclose(got, exp * np.sign((got * exp).sum(axis=0)), atol=1e-8)


def test_comparators_train_only_frozen_and_refusals():
    X, s, b = _panel()
    with pytest.raises(TypeError):
        ev.fit_comparators(X, s, b, words=WORDS, X_valid=X)
    rec = ev.fit_comparators(X[:160], s, b, words=WORDS)
    snap = {k: np.array(v) for k, v in rec.items() if isinstance(v, np.ndarray)}
    with pytest.raises(ValueError):
        rec["pca_axes"][0, 0] = 1.0
    before = ev.linear_readouts(X[:40], rec)
    ev.linear_readouts(1e3 * X[160:], rec)
    for k, v in snap.items():
        np.testing.assert_array_equal(rec[k], v)
    for r, v in ev.linear_readouts(X[:40], rec).items():
        np.testing.assert_array_equal(v, before[r])
    bad = X.copy()
    bad[3, 3] = np.inf
    for args in ((bad, s, b), (X[:, :20], s[:20], b[:20]), (X, -s, b), (X[:0], s, b)):
        with pytest.raises(ValueError):
            ev.fit_comparators(*args, words=WORDS)
    with pytest.raises(ValueError):
        ev.fit_comparators(X, s, b, words=(-1,))


def test_readouts_standardize_every_arm_without_rotation():
    X, s, b = _panel()
    rec = ev.fit_comparators(X[:160], s, b, words=WORDS)
    lin = ev.linear_readouts(X[160:], rec)
    o = np.random.default_rng(np.random.SeedSequence(5)).standard_normal((80, 8)) * np.arange(1.0, 9.0)
    rows = {"JEPA_ODD8": o, **lin}
    fits = ev.fit_readouts(rows)
    for r, v in rows.items():
        z = ev.apply_readout(v, fits[r])
        np.testing.assert_array_equal(z, (v - v.mean(axis=0)) / v.std(axis=0, ddof=1))
        np.testing.assert_allclose(z.std(axis=0, ddof=1), 1.0, rtol=1e-12)
    perm = np.arange(8)[::-1]
    np.testing.assert_allclose(ev.apply_readout(o[:, perm], ev.fit_readout(o[:, perm])),
                               ev.apply_readout(o, fits["JEPA_ODD8"])[:, perm], rtol=1e-14)


@pytest.mark.parametrize("edit", ["constant", "tiny", "relative", "collinear", "short", "nan"])
def test_fit_readout_degenerate(edit):
    Z = np.random.default_rng(np.random.SeedSequence(3)).standard_normal((300, 8))
    if edit == "constant":
        Z[:, 2] = 4.0
    elif edit == "tiny":
        Z[:, 2] *= 1e-9
    elif edit == "relative":
        Z[:, 2] *= 1e-5
    elif edit == "collinear":
        Z[:, 2] = Z[:, 0] - 2.0 * Z[:, 1]
    elif edit == "short":
        Z = Z[:5]
    else:
        Z[5, 2] = np.nan
    with pytest.raises(ev.ModelDegenerate):
        ev.fit_readout(Z)


def test_readout_refuses_empty_missing_and_wrong_dim():
    Z = np.random.default_rng(np.random.SeedSequence(4)).standard_normal((50, 8))
    for rows in (Z[:0], Z[:1], Z[0]):
        with pytest.raises(ValueError):
            ev.fit_readout(rows)
    rows = {"JEPA_ODD8": Z, "PCA_COMMON8": Z, "RANDOM_RES8": Z}
    with pytest.raises(ev.IncompleteCell):
        ev.fit_readouts(rows)
    with pytest.raises(ValueError):
        ev.fit_readouts({**rows, "JEPA_ODD8": Z[:, :7], "PCA_HIST20": np.hstack([Z, Z[:, :4] ** 3, Z ** 2])})
    with pytest.raises(ValueError):
        ev.apply_readout(Z[:, :7], ev.fit_readout(Z))


def test_diagnostics_separate_from_gate():
    Z = np.random.default_rng(np.random.SeedSequence(6)).standard_normal((400, 8))
    good = ev.diagnostics(Z)
    assert good["numeric_rank"] == 8 and good["rankme"] > 7 and good["offdiag_energy"] < 0.05
    Z[:, 7] = Z[:, 0]
    bad = ev.diagnostics(Z)
    assert bad["numeric_rank"] == 7 and len(bad["std"]) == 8
    json.dumps(bad, allow_nan=False)
    with pytest.raises(ev.ModelDegenerate):
        ev.fit_readout(Z)


@pytest.mark.parametrize("K", [2, 3, 7, 8, 16, 20])
def test_info_scan_matches_scalar_recurrence(K):
    Y = _scores(2, 250, K, seed=K)
    M = ev.policy_masks(Y, "INFO")
    np.testing.assert_array_equal(M, _ref_masks(Y))
    W, first = ev.scan_scores(Y, "INFO")
    ts = (1, 128, 129, 250)
    np.testing.assert_allclose(W[:, [t - 1 for t in ts]], _ref_W(Y, M, ts), rtol=1e-10, atol=1e-10)
    assert (first == -1).all()


@pytest.mark.parametrize("H", [1, 128, 129, 250])
@pytest.mark.parametrize("policy", ["FULL", "INFO"])
def test_scan_horizons_full_recurrence(H, policy):
    Y = _scores(2, H, 3, seed=H)
    W, _ = ev.scan_scores(Y, policy)
    np.testing.assert_allclose(W, _ref_W(Y, ev.policy_masks(Y, policy), range(1, H + 1)), rtol=1e-10, atol=1e-10)
    h = float(np.median(W))
    _, first = ev.scan_scores(Y, policy, threshold=h)
    hit = W >= h
    np.testing.assert_array_equal(first, np.where(hit.any(axis=1), hit.argmax(axis=1) + 1, -1))


def test_k1_full_and_info_static():
    Y = _scores(3, 40, 1)
    assert ev.policy_masks(Y, "INFO").all() and ev.policy_masks(Y, "FULL").all()
    np.testing.assert_array_equal(ev.scan_scores(Y, "INFO")[0], ev.scan_scores(Y, "FULL")[0])


def test_future_poison_leaves_prefix():
    Y = _scores(3, 250, 8)
    P = Y.copy()
    P[:, 130:] = 50.0
    for policy in ("FULL", "INFO"):
        np.testing.assert_array_equal(ev.policy_masks(P, policy)[:, :131], ev.policy_masks(Y, policy)[:, :131])
        np.testing.assert_array_equal(ev.scan_scores(P, policy)[0][:, :130], ev.scan_scores(Y, policy)[0][:, :130])


def test_k20_bit_parity_with_historical_kernels():
    Y = _scores(4, 250, 20, seed=20)
    h = float(np.quantile(ev.scan_scores(Y, "INFO")[0], 0.9))
    legacy_bundle = {"label": "fixture", "application": "RESIDUAL", "status": "RUNNABLE", "s2": ev.S2}
    policies = {"INFO": {"kind": "ONLINE", "window": 128, "cost": pio.cost_vectors(504, 20)["MIX"], "order": "INFO"},
                "FULL": {"kind": "STATIC", "mask": np.ones(20, dtype=bool)}}
    for name, policy in policies.items():
        old = pio.nonoracle_scan(Y, {**legacy_bundle, "policy": policy}, h)
        W, first = ev.scan_scores(Y, name, threshold=h)
        np.testing.assert_array_equal(W, old["W"])
        np.testing.assert_array_equal(first, old["first"])
        M = ev.policy_masks(Y, name)
        bits = (M.astype(np.uint32) << np.arange(20, dtype=np.uint32)).sum(axis=2, dtype=np.uint32)
        np.testing.assert_array_equal(bits, old["mask_bits"])


def test_scan_refusals_and_ge_nextafter():
    Y = _scores(2, 60, 4)
    for bad in (Y[0], np.where(Y > 2, np.nan, Y), Y[:0], Y.astype(complex), Y.astype(str)):
        with pytest.raises(ValueError):
            ev.scan_scores(bad, "FULL")
    for kw in ({"threshold": math.nan}, {"threshold": math.inf}, {"threshold": True}):
        with pytest.raises(ValueError):
            ev.scan_scores(Y, "FULL", **kw)
    with pytest.raises(ValueError):
        ev.scan_scores(Y, "PREFIX")
    W, _ = ev.scan_scores(Y, "FULL")
    x = float(W[0].max())
    assert ev.scan_scores(Y, "FULL", threshold=x)[1][0] == int(np.argmax(W[0] >= x)) + 1
    assert ev.scan_scores(Y, "FULL", threshold=float(np.nextafter(x, np.inf)))[1][0] == -1


def test_calibrate_rank_ties_and_refusals():
    cal = ev.calibrate(np.random.default_rng(np.random.SeedSequence(0)).permutation(np.arange(199.0)))
    assert (cal["n"], cal["r"], cal["order_index"], cal["k"]) == (199, 9, 189, 9)
    assert cal["order_stat"] == 189.0 and cal["h"] == float(np.nextafter(189.0, np.inf))
    m = np.concatenate([np.zeros(180), np.full(15, 7.0), np.arange(8.0, 12.0)])
    tie = ev.calibrate(m)
    assert tie["order_stat"] == 7.0 and tie["h"] == float(np.nextafter(7.0, np.inf)) and tie["k"] == 4
    assert int((m >= tie["h"]).sum()) == 4
    nineteen = ev.calibrate(np.arange(19.0))
    assert nineteen["r"] == 0 and nineteen["h"] == float(np.nextafter(18.0, np.inf))
    with pytest.raises(pdb.InsufficientCalibration):
        ev.calibrate(np.arange(18.0))
    for bad in (np.array([]), np.array([1.0, np.nan] * 10)):
        with pytest.raises(ValueError):
            ev.calibrate(bad)


def test_hold_scan_never_changes_threshold():
    W, _ = ev.scan_scores(_scores(199, 32, 8, seed=11), "INFO")
    cal = ev.calibrate(W.max(axis=1))
    frozen = json.dumps(cal, sort_keys=True)
    hold = _scores(40, 32, 8, seed=12)
    Wh, first = ev.scan_scores(hold, "INFO", threshold=cal["h"])
    assert json.dumps(cal, sort_keys=True) == frozen
    hit = Wh >= cal["h"]
    np.testing.assert_array_equal(first, np.where(hit.any(axis=1), hit.argmax(axis=1) + 1, -1))
    import inspect
    assert list(inspect.signature(ev.scan_scores).parameters) == ["Y", "policy", "threshold"]


@pytest.mark.parametrize("k,status", [(0, "NULL_VALIDATED"), (20, "NULL_INCONCLUSIVE"), (60, "NULL_FAILED")])
def test_null_check_gates(k, status):
    first = np.full(399, -1, dtype=np.int64)
    first[:k] = 7
    out = ev.null_check(first, 32)
    lo, hi = pio.cp_bounds(k, 399, 0.05)
    assert (out["k"], out["n"], out["cp_lo"], out["cp_hi"], out["status"]) == (k, 399, lo, hi, status)
    assert (hi <= 0.06) == (status == "NULL_VALIDATED") and (lo > 0.06) == (status == "NULL_FAILED")


def test_paired_null_discordances():
    out = ev.paired_null(np.array([3, -1, -1, 7, 1]), np.array([-1, 2, -1, 7, -1]), 10)
    assert (out["b10"], out["b01"], out["left_k"], out["right_k"]) == (2, 1, 3, 2)
    assert (out["tango_lo"], out["tango_hi"]) == pio.tango_interval(2, 1, 5, 0.025)


def test_alt_censoring_alarm_at_horizon_and_paired_ci():
    out = ev.alt_summary(np.array([1, -1, 10, 5]), 10)
    assert (out["hits"], out["censored"], out["rmst"]) == (3, 1, 6.5)
    assert len(out["curve"]) == 10 and out["curve"][0] == 0.25 and out["curve"][8] == 0.5 and out["curve"][9] == 0.75
    pa = ev.paired_alt(np.array([1, -1, 10, 5]), np.array([2, 3, -1, 5]), 10)
    sd = statistics.stdev([-1.0, 7.0, 0.0, 0.0])
    half = statistics.NormalDist().inv_cdf(0.975) * sd / 2.0
    assert pa["mean_diff"] == 1.5 and pa["ci_defined"]
    assert pa["ci_lo"] == pytest.approx(1.5 - half, rel=1e-12) and pa["ci_hi"] == pytest.approx(1.5 + half, rel=1e-12)
    one = ev.paired_alt(np.array([4]), np.array([-1]), 10)
    assert one["mean_diff"] == -6.0 and not one["ci_defined"] and one["ci_lo"] is None and one["sd_diff"] is None


def test_incomplete_misaligned_and_pair_reports():
    with pytest.raises(ev.IncompleteCell):
        ev.paired_null(np.array([1, -1]), np.array([1]), 5)
    with pytest.raises(ev.IncompleteCell):
        ev.null_check(np.array([], dtype=np.int64), 5)
    for bad in (np.array([0, 1]), np.array([1, 6]), np.array([1.0, -1.0])):
        with pytest.raises(ValueError):
            ev.alt_summary(bad, 5)
    firsts = {c: np.array([1, -1, 3]) for c in SEVEN}
    for kind in ("NULL", "ALT"):
        rep = ev.pair_reports(firsts, 5, kind)
        assert set(rep) == set(ev.PAIRS)
        json.dumps(rep, allow_nan=False)
    with pytest.raises(ev.IncompleteCell):
        ev.pair_reports({c: v for c, v in firsts.items() if c != "RANDOM_RES8_FULL"}, 5, "NULL")
    with pytest.raises(ev.IncompleteCell):
        ev.pair_reports({**firsts, "PCA_HIST20_FULL": np.array([1, -1])}, 5, "ALT")
    json.dumps([ev.null_check(np.array([1, -1] * 10), 5), ev.calibrate(np.arange(19.0))], allow_nan=False)


def test_eval_import_loads_no_torch():
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import experiments.jepa_gaussian_eval; "
            "print(sorted(m for m in sys.modules if m.split('.')[0] == 'torch'))")
    out = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT)], capture_output=True, text=True, check=True,
                         timeout=120)
    assert out.stdout.strip() == "[]"
    tree = ast.parse((ROOT / "experiments" / "jepa_gaussian_eval.py").read_text())
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert names == {"math", "numpy", "scipy.stats", "experiments"}

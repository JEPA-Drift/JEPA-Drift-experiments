import ast
import inspect
import json
import sys

import numpy as np
import pytest
import torch

from experiments import jepa_gaussian_data as data
from experiments.jepa_gaussian_data import population
from jepadrift.jepa import ca_tjepa
from jepadrift.jepa import gaussian_adapter as ga

MODEL = {"d_model": 64, "heads": 4, "layers": 3, "ffn": 256, "d": 8, "pred_hidden": 128}
WORDS = (7, 11, 13)
LF = 1e-3


@pytest.fixture(autouse=True, scope="module")
def _cpu():
    ca_tjepa.configure()


def rng(seed):
    return np.random.default_rng(np.random.SeedSequence(seed))


def panel(n, t, seed):
    V, lam = population(n)
    return (rng(seed).standard_normal((t, lam.size)) * np.sqrt(lam)) @ V.T


def frozen(words=WORDS):
    return ga.build_network(MODEL, words).eval().requires_grad_(False)


def batch(n=32, t=6, seed=3):
    s, b = ga.fit_preprocessor(panel(n, 64, seed))
    return ga.as_tensors(ga.standardize(panel(n, t, seed + 1), s, b), b), ga.draw_masks(n, t, rng(seed))


def _equal(a, c):
    sa, sc = a.state_dict(), c.state_dict()
    return list(sa) == list(sc) and all(torch.equal(sa[k], sc[k]) for k in sa)


def test_id4_fixed_indexed_columns():
    a, t = ga.id4(32), 2 * np.pi * np.arange(32) / 32
    assert a.dtype == np.float64 and a.shape == (32, ca_tjepa.N_CHARS)
    np.testing.assert_array_equal(a, np.column_stack([np.sin(t), np.cos(t), np.sin(2 * t), np.cos(2 * t)]))
    with pytest.raises(ValueError):
        a[0, 0] = 1.0
    with pytest.raises(ValueError):
        a.setflags(write=True)
    for bad in (0, -1, True, 3.0, "32", 33):
        with pytest.raises(ValueError):
            ga.id4(bad)


@pytest.mark.parametrize("n,t", [(32, 64), (239, 6)])
def test_fit_preprocessor_provenance(n, t):
    X = panel(n, t, 1)
    s, b = ga.fit_preprocessor(X)
    ref = ca_tjepa.fit_frozen(X, np.broadcast_to(ga.id4(n), (t, n, 4)), t)[0]
    assert s.dtype == b.dtype == np.float64 and s.shape == b.shape == (n,)
    np.testing.assert_array_equal(s, ref["s"])
    np.testing.assert_array_equal(b, ref["b"])
    np.testing.assert_array_equal(s, np.sqrt((X ** 2).sum(0) / t))
    u = X / s
    moment = np.einsum("ti,tj->ij", u, u) / t
    leading = np.linalg.eigvalsh(moment)[-1]
    bound = np.finfo(moment.dtype).eps * n * leading
    residual = np.linalg.norm(moment @ b - leading * b)
    assert residual <= bound, (residual, bound)


def test_fit_preprocessor_rejects_bad_train():
    X = panel(32, 8, 2)
    nan = X.copy()
    nan[3, 5] = np.nan
    for bad in (X.astype(np.float32), X[0], X[:1], X[:, :31], nan, X.tolist()):
        with pytest.raises(ValueError):
            ga.fit_preprocessor(bad)


def test_build_network_reuses_historical_recipe_and_words():
    net = ga.build_network(MODEL, [14, 5, 0])
    assert _equal(net, ca_tjepa.build(MODEL, 5))
    assert _equal(ga.build_network(MODEL, WORDS), ga.build_network(MODEL, np.array(WORDS, dtype=np.uint32)))
    assert not _equal(net, ga.build_network(MODEL, WORDS))
    assert _equal(net.target, net.context) and not any(p.requires_grad for p in net.target.parameters())
    with pytest.raises(ValueError):
        ga.build_network({k: v for k, v in MODEL.items() if k != "d"}, WORDS)
    for bad in ([], [-1], [2 ** 32], [1.5], [True], [True, 1], [[1, 2]], "ab"):
        with pytest.raises(ValueError):
            ga.build_network(MODEL, bad)


def test_draw_masks_parity_bounds_and_uniformity():
    ref_rng = rng(9)
    rho = ref_rng.uniform(0.3, 0.5)
    ref = np.stack([ca_tjepa.draw_mask(np.ones(32, bool), None, rho, ref_rng, "random", (0.3, 0.5))[0]
                    for _ in range(5)])
    m = ga.draw_masks(32, 5, rng(9))
    assert m.dtype == torch.bool and m.shape == (5, 32)
    np.testing.assert_array_equal(m.numpy(), ref)
    mask_rng, seen = rng(10), {}
    for n, lo, hi in ((32, 10, 16), (239, 72, 119)):
        assert ca_tjepa.mask_bounds(n, ga.RATIO) == (lo, hi)
        lots = [ga.draw_masks(n, 3, mask_rng).sum(1).unique().tolist() for _ in range(400)]
        assert all(len(c) == 1 and lo <= c[0] <= hi for c in lots)
        seen[n] = {c[0] for c in lots}
    assert seen[32] == set(range(10, 17))
    freq = ga.draw_masks(32, 4000, rng(11)).double().mean(0)
    assert torch.allclose(freq, freq.mean().expand(32), atol=0.04)
    assert ga.draw_masks(32, 1, rng(12)).shape == (1, 32)


@pytest.mark.parametrize("n,days,ratio", [(31, 2, (0.3, 0.5)), (32, 0, (0.3, 0.5)), (32, True, (0.3, 0.5)),
                                          (32, 2, (0.5, 0.3)), (32, 2, (0.0, 0.5)), (32, 2, (0.3, 1.0)),
                                          (32, 2, (0.3,)), (32, 2, (0.31, 0.31))])
def test_draw_masks_rejects_bad_arguments(n, days, ratio):
    with pytest.raises(ValueError):
        ga.draw_masks(n, days, rng(0), ratio)
    for bad_rng in (np.random.RandomState(0), 0):
        with pytest.raises(ValueError):
            ga.draw_masks(32, 2, bad_rng)


def test_extract_parities_batches_and_one_day():
    net, X = frozen(), panel(32, 20, 5)
    s, b = ga.fit_preprocessor(panel(32, 64, 4))
    o, e, f = ga.extract(net, X, s, b)
    assert o.dtype == e.dtype == f.dtype == np.float64 and o.shape == e.shape == (20, 8) and f.shape == (20,)
    u = X / s
    np.testing.assert_array_equal(f, (u * b).sum(-1) / ((b * b).sum() + LF))
    with torch.no_grad():
        zo, ze, _ = ca_tjepa.heads(net, *ga.as_tensors(u, b), LF)
    np.testing.assert_array_equal(o, zo.double().numpy())
    np.testing.assert_array_equal(e, ze.double().numpy())
    neg_o, neg_e, neg_f = ga.extract(net, -X, s, b)
    for actual, expected in zip((neg_o, neg_e, neg_f), (-o, e, -f)):
        np.testing.assert_allclose(actual, expected, atol=1e-6, rtol=0)
    for size in (1, 3, 7):
        for a, c in zip(ga.extract(net, X, s, b, batch_size=size), (o, e, f)):
            np.testing.assert_allclose(a, c, atol=1e-6, rtol=1e-5)
    zodd, zeven = ca_tjepa.extract_day(net, X[0], ga.id4(32), s, b, LF)
    o1, e1, f1 = ga.extract(net, X[:1], s, b)
    np.testing.assert_allclose(f1, zodd[:1], atol=1e-12, rtol=0)
    np.testing.assert_allclose(o1[0], zodd[1:], atol=1e-6, rtol=1e-5)
    np.testing.assert_allclose(e1[0], zeven, atol=1e-6, rtol=1e-5)


def test_extract_n239_few_rows():
    s, b = ga.fit_preprocessor(panel(239, 8, 6))
    net, X = frozen(), panel(239, 3, 7)
    o, e, f = ga.extract(net, X, s, b, batch_size=2)
    assert o.shape == e.shape == (3, 8) and f.shape == (3,)
    for a, c in zip(ga.extract(net, X, s, b), (o, e, f)):
        np.testing.assert_allclose(a, c, atol=1e-6, rtol=1e-5)


def test_checkpoint_round_trip(tmp_path):
    net = ga.build_network(MODEL, WORDS)
    loaded, record = ca_tjepa.load_checkpoint(ca_tjepa.save_checkpoint(tmp_path, {"config": {"model": MODEL}}, net))
    assert record["config"]["model"] == MODEL and _equal(net, loaded)
    s, b = ga.fit_preprocessor(panel(32, 64, 8))
    X = panel(32, 4, 9)
    for a, c in zip(ga.extract(net.eval().requires_grad_(False), X, s, b), ga.extract(loaded, X, s, b)):
        np.testing.assert_array_equal(a, c)


def test_masked_returns_never_reach_context_and_target_shares_visible_factor():
    (u, C, b, present), mask = batch()
    net, visible = ga.build_network(MODEL, WORDS), present & ~mask
    noisy = u.clone()
    noisy[mask] += 5.0 * torch.randn(int(mask.sum()), generator=torch.Generator().manual_seed(0))
    with torch.no_grad():
        clean, dirty = [ca_tjepa.context_pass(net, v, C, b, visible, LF) for v in (u, noisy)]
        assert all(torch.equal(a, c) for a, c in zip(clean, dirty))
        u64, b64 = u.double(), b.double()
        fv = (b64 * u64 * visible).sum(-1) / ((b64 * b64 * visible).sum(-1) + LF)
        torch.testing.assert_close(clean[0].double(), fv, atol=1e-6, rtol=1e-5)
        y = net.target(torch.cat([(u - b * clean[0][:, None])[..., None], C], -1), present)
        err = ca_tjepa.jepa_errors(net, u, C, b, present, mask, LF)
        torch.testing.assert_close(err, ((clean[3] - y) ** 2).mean(-1)[mask])
        assert not torch.equal(err, ca_tjepa.jepa_errors(net, noisy, C, b, present, mask, LF))


def test_ema_target_is_stop_gradient_and_moves_by_momentum():
    (u, C, b, present), mask = batch(seed=13)
    net = ga.build_network(MODEL, WORDS)
    ca_tjepa.jepa_errors(net, u, C, b, present, mask, LF).mean().backward()
    assert all(p.grad is None for p in net.target.parameters())
    assert any(p.grad is not None and p.grad.abs().sum() > 0 for p in net.context.parameters())
    before = [p.clone() for p in net.target.parameters()]
    with torch.no_grad():
        for p in net.context.parameters():
            p.add_(0.01)
    m = ca_tjepa.momentum(3, 10, 0.996, 0.9995)
    ca_tjepa.ema_step(net, m)
    for p0, pt, pc in zip(before, net.target.parameters(), net.context.parameters()):
        torch.testing.assert_close(pt, m * p0 + (1 - m) * pc)


def test_global_rng_untouched():
    Xt, X = panel(32, 16, 14), panel(32, 2, 15)
    t0, n0 = torch.get_rng_state(), np.random.get_state()
    s, b = ga.fit_preprocessor(Xt)
    ga.draw_masks(32, 3, rng(1))
    ga.extract(frozen(), X, s, b)
    n1 = np.random.get_state()
    assert torch.equal(t0, torch.get_rng_state()) and np.array_equal(n0[1], n1[1]) and n0[2:] == n1[2:]


def test_extract_rejects_bad_inputs():
    s, b = ga.fit_preprocessor(panel(32, 16, 16))
    X, net = panel(32, 3, 17), frozen()
    inf = X.copy()
    inf[1, 2] = np.inf
    bad = [dict(net=ga.build_network(MODEL, WORDS)), dict(net=ga.build_network(MODEL, WORDS).eval()),
           dict(net=torch.nn.Linear(2, 2).eval().requires_grad_(False)), dict(X=X.astype(np.float32)),
           dict(X=inf), dict(X=X[0]), dict(X=X[:0]), dict(X=X[:, :31]), dict(s=s[:31]), dict(s=-s),
           dict(b=b.astype(np.float32)), dict(b=np.zeros_like(b)), dict(batch_size=0), dict(batch_size=True),
           dict(lambda_f=-1.0),
           dict(lambda_f=float("nan"))]
    for over in bad:
        kw = {"net": net, "X": X, "s": s, "b": b, **over}
        with pytest.raises(ValueError):
            ga.extract(kw.pop("net"), kw.pop("X"), kw.pop("s"), kw.pop("b"), **kw)


def test_adapter_boundary_and_reuse():
    tree = ast.parse(inspect.getsource(ga))
    imports = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imports |= {f"{n.module}.{a.name}" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    assert all(name in {"numpy", "torch", "jepadrift.jepa.ca_tjepa"} or name.split(".", 1)[0] in sys.stdlib_module_names
               for name in imports)
    defs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    assert not defs & {"fit_frozen", "draw_mask", "mask_bounds", "features", "heads", "context_pass", "jepa_errors",
                       "pool", "Encoder", "CATJEPANet", "build", "ema_step", "var_cov", "train",
                       "save_checkpoint", "load_checkpoint", "extract_day"}
    attrs = {(n.value.id, n.attr) for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    assert {"fit_frozen", "draw_mask", "mask_bounds", "heads", "CATJEPANet", "MODEL_KEYS"} <= {a for m, a in attrs if m == "ca_tjepa"}
    assert not attrs & {("torch", "manual_seed"), ("torch", "seed"), ("ca_tjepa", "train"), ("ca_tjepa", "build")}
    calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert not calls & {"open", "exec", "eval", "__import__"} and "random.seed(" not in ast.unparse(tree)


CFG = {"model": MODEL, "neutralization": {"factors": 1, "weights": "identity", "lambda_f": LF},
       "mask": {"kind": "random", "ratio": [0.3, 0.5], "min_present": 4},
       "loss": {"lambda_var": 1.0, "lambda_cov": 0.04, "lambda_market": 0.0, "var_eps": 1e-4},
       "ema": {"m0": 0.996, "m1": 0.9995},
       "train": {"lr": 1e-3, "weight_decay": 0.01, "batch_days": 12, "max_epochs": 2, "patience": 1}}
TRAIN, VALID = np.arange(0, 48, 2), np.arange(1, 25, 2)


def arm_seeds(arm):
    return {k: data.seed_words(5, "qualification", arm, k) for k in ga.SEED_LABELS}


def _with(section, **kw):
    return {**CFG, section: {**CFG[section], **kw}}


@pytest.fixture(scope="module")
def fitted(_cpu):
    frame, X = data.population(32), np.empty((60, 32))
    rest = np.setdiff1d(np.arange(60), np.r_[TRAIN, VALID])
    for idx, role in ((TRAIN, "REP_TRAIN"), (VALID, "REP_VALID"), (rest, "CAL")):
        X[idx] = data.draw_path(frame, idx.size, seed=5, mode="qualification", role=role)[0]
    return (X, rest, *ga.train_gaussian(X, TRAIN, VALID, config=CFG, seeds=arm_seeds("main")))


def test_train_gaussian_optimizes_selects_best_and_reports_controls(fitted):
    X, _, net, rec = fitted
    seeds, hist, fit = arm_seeds("main"), rec["training_metrics"]["history"], rec["training_metrics"]["fit"]
    val = [h["val_jepa"] for h in hist]
    assert rec["variant"] == "JEPA_GAUSSIAN_ID4" and rec["seeds"] == seeds and rec["config"] == CFG
    assert rec["provenance"]["source"] == "synthetic:gaussian-pca-info"
    assert len(hist) == fit["epochs_run"] <= 2 and fit["batch_sizes"] == [12, 12] and fit["steps"] == 2 * len(hist)
    assert all(np.isfinite(list(h.values())).all() for h in hist)
    assert rec["best_epoch"] == 1 + int(np.argmin(val)) and rec["training_metrics"]["best_val_jepa"] == min(val)
    assert not any(m.training for m in net.modules()) and not any(p.requires_grad for p in net.parameters())
    init = ga.build_network(MODEL, seeds["init"])
    assert not _equal(net.context, init.context) and not _equal(net.target, init.target)
    s, b = (np.array(rec["frozen"][k]) for k in "sb")
    for got, ref in zip((s, b), ga.fit_preprocessor(X[TRAIN])):
        np.testing.assert_array_equal(got, ref)
    ev = rng(seeds["eval_masks"])
    vmask, rmask = ga.draw_masks(32, VALID.size, ev), ga.draw_masks(32, TRAIN.size, ev)
    (ut, C, bt, pt), (uv, Cv, _, pv) = (ga.as_tensors(ga.standardize(X[i], s, b), b) for i in (TRAIN, VALID))
    lat = rec["controls"]["latent"]
    assert lat["model"] == min(val)
    np.testing.assert_allclose(ca_tjepa.evaluate(net, uv, Cv, bt, pv, np.arange(VALID.size), vmask, LF),
                               lat["model"], rtol=1e-6)
    yr = ca_tjepa.masked_targets(net, ut, C, bt, pt, np.arange(TRAIN.size), rmask, LF).double().numpy()
    yv = ca_tjepa.masked_targets(net, uv, Cv, bt, pv, np.arange(VALID.size), vmask, LF).double().numpy()
    ir, iv = rmask.nonzero()[:, 1].numpy(), vmask.nonzero()[:, 1].numpy()
    pred = np.stack([yr[ir == i].mean(0) for i in iv])
    np.testing.assert_allclose([lat["constant"], lat["identity"]],
                               [((yv - yr.mean(0)) ** 2).mean(), ((yv - pred) ** 2).mean()], rtol=1e-6)
    assert (lat["val_tokens"], lat["ref_tokens"]) == (iv.size, ir.size) and lat["constant"] > 0
    assert lat["gain"] == ga.gain_over_constant(lat["model"], lat["constant"]) == 1 - lat["model"] / lat["constant"]
    assert ga.gain_over_constant(1.0, 0.0) is None
    assert ga.gain_over_constant(0.0, 0.0) is None
    cov = rec["controls"]["identity_coverage"]
    assert cov["valid_assets"] == np.unique(iv).size and cov["min_train_tokens"] >= 1
    u, ridge = ga.standardize(X[TRAIN], s, b), rec["controls"]["observation_ridge"]
    mu, S = u.mean(0), np.cov(u, rowvar=False)
    lam = 1e-3 * np.trace(S) / 32
    err = np.concatenate([(x[m] - S[np.ix_(m, ~m)] @ np.linalg.solve(S[np.ix_(~m, ~m)] + lam * np.eye((~m).sum()),
                                                                      x[~m])) ** 2
                          for x, m in zip(ga.standardize(X[VALID], s, b) - mu, vmask.numpy())])
    np.testing.assert_allclose([ridge["lambda"], ridge["mse"]], [lam, err.mean()], rtol=1e-10)
    assert np.isfinite(ridge["r2"]) and ridge["r2"] == 1 - ridge["mse"] / ridge["center_mse"]


def test_train_gaussian_ignores_unselected_rows_and_global_rng(fitted):
    X, rest, net, rec = fitted
    poisoned = X.copy()
    poisoned[rest] = np.nan
    t0, n0 = torch.get_rng_state(), np.random.get_state()
    net_p, rec_p = ga.train_gaussian(poisoned, TRAIN, VALID, config=CFG, seeds=arm_seeds("main"))
    n1 = np.random.get_state()
    assert torch.equal(t0, torch.get_rng_state()) and np.array_equal(n0[1], n1[1]) and n0[2:] == n1[2:]
    assert _equal(net, net_p) and json.dumps(rec, sort_keys=True) == json.dumps(rec_p, sort_keys=True)


def test_train_gaussian_no_coupling_arm_is_separately_seeded(fitted):
    _, _, net, rec = fitted
    frame, seeds = data.population(32), arm_seeds("no_coupling")
    Z = np.vstack([data.no_coupling_rows(frame, n, seed=5, mode="qualification", role=role)
                   for n, role in ((24, "REP_TRAIN"), (12, "REP_VALID"))])
    net0, rec0 = ga.train_gaussian(Z, np.arange(24), np.arange(24, 36), config=CFG, seeds=seeds)
    assert rec0["seeds"] == seeds and not {tuple(w) for w in seeds.values()} & {tuple(w) for w in rec["seeds"].values()}
    assert not _equal(net0, net) and not _equal(net0.context, ga.build_network(MODEL, seeds["init"]).context)
    gains = rec["controls"]["latent"]["gain"], rec0["controls"]["latent"]["gain"]
    assert np.isfinite(gains).all() and ca_tjepa.coupling_readable(*gains) in (True, False)


def test_train_gaussian_refuses_before_fitting(fitted):
    X, good = fitted[0], arm_seeds("main")
    nan = X.copy()
    nan[TRAIN[3], 0] = np.nan
    cases = [dict(seeds={**good, "eval_masks": good["init"]}), dict(seeds={k: good[k] for k in ga.SEED_LABELS[1:]}),
             dict(valid=np.r_[VALID, TRAIN[-1]]), dict(valid=VALID[::-1]), dict(train=np.r_[TRAIN[:1], TRAIN]),
             dict(valid=VALID[:1]), dict(valid=np.r_[VALID, 60]), dict(valid=np.r_[-1, VALID]),
             dict(train=TRAIN.astype(float)), dict(train=TRAIN.tolist()), dict(valid=np.array([0, 2 ** 64 - 1], dtype=np.uint64)),
             dict(train=TRAIN[:3], config=_with("train", batch_days=2)), dict(X=nan), dict(X=X.astype(np.float32)),
             dict(config=_with("mask", kind="group")), dict(config=_with("mask", ratio=[0.2, 0.5])),
             dict(config=_with("train", lr=float("nan"))), dict(config=_with("loss", lambda_market=1.0)),
             dict(config=_with("train", patience=0)), dict(config=_with("train", batch_days=65)),
             dict(config=_with("train", max_epochs=201)), dict(config={**CFG, "split": {"valid_end": "2015-12-31"}})]
    for over in cases:
        kw = {"X": X, "train": TRAIN, "valid": VALID, "config": CFG, "seeds": good, **over}
        with pytest.raises(ValueError):
            ga.train_gaussian(kw["X"], kw["train"], kw["valid"], config=kw["config"], seeds=kw["seeds"])


def test_train_gaussian_record_checkpoint_round_trip(fitted, tmp_path):
    X, _, net, rec = fitted
    json.dumps(rec, allow_nan=False)
    loaded, back = ca_tjepa.load_checkpoint(ca_tjepa.save_checkpoint(tmp_path, rec, net))
    assert _equal(net, loaded) and back["frozen"] == rec["frozen"] and back["config"] == rec["config"]
    s, b = (np.array(back["frozen"][k]) for k in "sb")
    for a, c in zip(ga.extract(net, X[VALID], s, b), ga.extract(loaded, X[VALID], s, b)):
        np.testing.assert_array_equal(a, c)

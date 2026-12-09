import hashlib

import numpy as np
import torch

from jepadrift.jepa import ca_tjepa

N_SUPPORTED = (32, 239)
MIN_TRAIN_DAYS = 2
LAMBDA_F = 1e-3
RATIO = (0.3, 0.5)


def _int(v, name, lo):
    if isinstance(v, bool) or not isinstance(v, (int, np.integer)) or v < lo:
        raise ValueError(f"{name} must be an integer >= {lo}, got {v!r}")
    return int(v)


def _returns(X, n=None):
    if not isinstance(X, np.ndarray) or X.dtype != np.float64 or X.ndim != 2 or len(X) == 0:
        raise ValueError("returns must be a non-empty 2-D float64 array (days, assets)")
    if X.shape[1] not in N_SUPPORTED or n not in (None, X.shape[1]):
        raise ValueError(f"returns have {X.shape[1]} assets, expected {n or N_SUPPORTED}")
    if not np.isfinite(X).all():
        raise ValueError("returns must be finite: every asset is present on every day")
    return X


def id4(n):
    """Read-only (n, 4) IDs [sin t, cos t, sin 2t, cos 2t], t = 2 pi i / n, canonical asset index i = 0..n-1."""
    n = _int(n, "n", 1)
    if n not in N_SUPPORTED:
        raise ValueError(f"n must be one of {N_SUPPORTED}, got {n}")
    t = 2 * np.pi * np.arange(n) / n
    ids = np.stack([np.sin(t), np.cos(t), np.sin(2 * t), np.cos(2 * t)], axis=1)
    return np.frombuffer(ids.tobytes(), dtype=np.float64).reshape(ids.shape)


def fit_preprocessor(X_train):
    """Frozen float64 (s, b) of complete train rows via ca_tjepa.fit_frozen with the fixed ID4 as characteristics."""
    X = _returns(X_train)
    T, N = X.shape
    if T < MIN_TRAIN_DAYS:
        raise ValueError(f"fit_preprocessor needs at least {MIN_TRAIN_DAYS} train days, got {T}")
    characteristics = np.broadcast_to(id4(N), (T, N, ca_tjepa.N_CHARS))
    try:
        with np.errstate(over="raise", invalid="raise"):
            frozen = ca_tjepa.fit_frozen(X, characteristics, T)[0]
    except (FloatingPointError, np.linalg.LinAlgError) as exc:
        raise ValueError("the train-only preprocessor must have finite scales and loading") from exc
    return frozen["s"], frozen["b"]


def _words(words):
    values = tuple(words) if isinstance(words, (list, tuple, np.ndarray)) and np.ndim(words) > 0 else ()
    if not values or any(isinstance(v, bool) or not isinstance(v, (int, np.integer)) or not 0 <= v < 2 ** 32
                         for v in values):
        raise ValueError("words must be a non-empty sequence of uint32 integers")
    return [int(v) for v in values]


def build_network(model_cfg, words):
    """Initialize the historical backbone and EMA target with a local generator."""
    if not isinstance(model_cfg, dict) or set(model_cfg) != set(ca_tjepa.MODEL_KEYS):
        raise ValueError("model_cfg must contain the historical model keys")
    width, heads, layers, ffn, d, hidden = (_int(model_cfg[k], k, 1) for k in ca_tjepa.MODEL_KEYS)
    if (width, heads, layers, ffn, hidden) != (64, 4, 3, 256, 128) or d not in (2, 4, 8, 16):
        raise ValueError("model_cfg must use the historical backbone and a supported bottleneck")
    g = torch.Generator()
    g.manual_seed(int(np.random.SeedSequence(_words(words)).generate_state(1, dtype=np.uint64)[0]))
    with torch.random.fork_rng(devices=[]):
        net = ca_tjepa.CATJEPANet(**{k: model_cfg[k] for k in ca_tjepa.MODEL_KEYS})
    with torch.no_grad():
        for name, p in net.named_parameters():
            if name.startswith("target."):
                continue
            if p.dim() >= 2:
                torch.nn.init.trunc_normal_(p, std=0.02, a=-0.04, b=0.04, generator=g)
            elif name.endswith("bias"):
                p.zero_()
            else:
                p.fill_(1.0)
        net.target.load_state_dict(net.context.state_dict())
    return net


def draw_masks(n, days, rng, ratio=RATIO):
    """Draw uniform subsets with one masking ratio per mini-batch."""
    n, days = _int(n, "n", 1), _int(days, "days", 1)
    if n not in N_SUPPORTED:
        raise ValueError(f"n must be one of {N_SUPPORTED}, got {n}")
    if not isinstance(rng, np.random.Generator):
        raise ValueError("rng must be a local numpy Generator")
    if (not isinstance(ratio, (tuple, list)) or len(ratio) != 2
            or any(isinstance(r, bool) or not isinstance(r, (int, float)) for r in ratio)
            or not 0 < ratio[0] <= ratio[1] < 1):
        raise ValueError(f"ratio must satisfy 0 < r0 <= r1 < 1, got {ratio!r}")
    lo, hi = ca_tjepa.mask_bounds(n, ratio)
    if not 1 <= lo <= hi < n:
        raise ValueError(f"ratio {ratio!r} gives empty mask bounds [{lo}, {hi}] for n={n}")
    rho, present = rng.uniform(ratio[0], ratio[1]), np.ones(n, dtype=bool)
    return torch.from_numpy(np.stack([ca_tjepa.draw_mask(present, None, rho, rng, "random", ratio)[0]
                                      for _ in range(days)]))


def standardize(X, s, b):
    """Float64 u = X / s of finite complete raw returns, validated against the frozen (s, b)."""
    for name, v in (("s", s), ("b", b)):
        if not isinstance(v, np.ndarray) or v.dtype != np.float64 or v.ndim != 1 or not np.isfinite(v).all():
            raise ValueError(f"{name} must be a finite 1-D float64 array")
    if s.shape != b.shape or not (s > 0).all() or not np.isclose(np.linalg.norm(b), 1.0, rtol=1e-10, atol=0):
        raise ValueError("s and b must share one length, s must be positive and b must have unit norm")
    X = _returns(X, s.size)
    try:
        with np.errstate(over="raise", invalid="raise"):
            return X / s
    except FloatingPointError as exc:
        raise ValueError("standardized returns must be finite") from exc


def as_tensors(u, b):
    """Float32 torch (u, ID4 characteristics (B, N, 4), b, all-present keep) of standardized returns u (B, N)."""
    B, N = u.shape
    C = torch.from_numpy(id4(N).astype(np.float32)).expand(B, N, ca_tjepa.N_CHARS)
    try:
        with np.errstate(over="raise", invalid="raise"):
            return (torch.from_numpy(u.astype(np.float32)), C, torch.from_numpy(b.astype(np.float32)),
                    torch.ones(B, N, dtype=torch.bool))
    except FloatingPointError as exc:
        raise ValueError("standardized returns must be representable in float32") from exc


def _check_frozen(net):
    if not isinstance(net, ca_tjepa.CATJEPANet) or any(m.training for m in net.modules()):
        raise ValueError("extraction needs a ca_tjepa network in eval mode")
    if any(p.requires_grad for p in net.parameters()) or any(
            t.device.type != "cpu" for t in [*net.parameters(), *net.buffers()]):
        raise ValueError("extraction needs a frozen CPU network")


@torch.no_grad()
def extract(net, X, s, b, *, batch_size=64, lambda_f=LAMBDA_F):
    """(o, e, f): float64 odd/even context heads (B, d) of x and -x by batches, float64 full-day f_hat (B,)."""
    _check_frozen(net)
    batch_size = _int(batch_size, "batch_size", 1)
    if (isinstance(lambda_f, bool) or not isinstance(lambda_f, (int, float))
            or not (np.isfinite(lambda_f) and lambda_f >= 0)):
        raise ValueError(f"lambda_f must be finite and >= 0, got {lambda_f!r}")
    u = standardize(X, s, b)
    f = (u * b).sum(-1) / ((b * b).sum() + lambda_f)
    ut, C, bt, keep = as_tensors(u, b)
    parts = [ca_tjepa.heads(net, ut[i:i + batch_size], C[i:i + batch_size], bt, keep[i:i + batch_size], lambda_f)[:2]
             for i in range(0, len(u), batch_size)]
    odd, even = (torch.cat(view).double().numpy() for view in zip(*parts))
    if not (np.isfinite(odd).all() and np.isfinite(even).all() and np.isfinite(f).all()):
        raise ValueError("the frozen feature extraction must yield finite values")
    return odd, even, f


CONFIG_KEYS = {"model": tuple(ca_tjepa.MODEL_KEYS), "neutralization": ("factors", "weights", "lambda_f"),
               "mask": ("kind", "ratio", "min_present"),
               "loss": ("lambda_var", "lambda_cov", "lambda_market", "var_eps"), "ema": ("m0", "m1"),
               "train": ("lr", "weight_decay", "batch_days", "max_epochs", "patience")}
SEED_LABELS = ("init", "batches", "train_masks", "eval_masks")
VARIANT = "JEPA_GAUSSIAN_ID4"
RIDGE = 1e-3


def _real(v, name, lo=0.0, hi=np.inf, strict=False):
    if (isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating)) or not np.isfinite(v)
            or v < lo or (strict and v == lo) or v > hi):
        raise ValueError(f"{name} must be finite in {'(' if strict else '['}{lo}, {hi}], got {v!r}")
    return float(v)


def _config(config):
    if not isinstance(config, dict) or set(config) != set(CONFIG_KEYS) or any(
            not isinstance(config[k], dict) or set(config[k]) != set(v) for k, v in CONFIG_KEYS.items()):
        raise ValueError(f"config must hold exactly the historical keys {CONFIG_KEYS}")
    nz, mk, ls, ema, tr = (config[k] for k in ("neutralization", "mask", "loss", "ema", "train"))
    if _int(nz["factors"], "factors", 1) != 1 or nz["weights"] != "identity" or mk["kind"] != "random":
        raise ValueError("only one identity-weighted factor and random masks are supported")
    ratio = mk["ratio"]
    if not isinstance(ratio, (list, tuple)) or len(ratio) != 2 or tuple(_real(r, "ratio") for r in ratio) != RATIO:
        raise ValueError(f"mask.ratio must be {list(RATIO)}, got {ratio!r}")
    m0, m1 = _real(ema["m0"], "m0", hi=1.0), _real(ema["m1"], "m1", hi=1.0)
    if m0 > m1:
        raise ValueError("ema.m0 must not exceed ema.m1")
    batch_days = _int(tr["batch_days"], "batch_days", 2)
    max_epochs = _int(tr["max_epochs"], "max_epochs", 1)
    if batch_days > 64 or max_epochs > 200:
        raise ValueError("training is capped at 64 days per batch and 200 epochs")
    return {"model": {k: _int(config["model"][k], k, 1) for k in ca_tjepa.MODEL_KEYS},
            "neutralization": {"factors": 1, "weights": "identity", "lambda_f": _real(nz["lambda_f"], "lambda_f")},
            "mask": {"kind": "random", "ratio": list(RATIO), "min_present": _int(mk["min_present"], "min_present", 1)},
            "loss": {"lambda_var": _real(ls["lambda_var"], "lambda_var"),
                     "lambda_cov": _real(ls["lambda_cov"], "lambda_cov"),
                     "lambda_market": _real(ls["lambda_market"], "lambda_market", hi=0.0),
                     "var_eps": _real(ls["var_eps"], "var_eps", strict=True)},
            "ema": {"m0": m0, "m1": m1},
            "train": {"lr": _real(tr["lr"], "lr", strict=True),
                      "weight_decay": _real(tr["weight_decay"], "weight_decay"),
                      "batch_days": batch_days, "max_epochs": max_epochs,
                      "patience": _int(tr["patience"], "patience", 1)}}


def _seeds(seeds):
    if not isinstance(seeds, dict) or set(seeds) != set(SEED_LABELS):
        raise ValueError(f"seeds must map exactly {SEED_LABELS} to word sequences")
    out = {k: _words(seeds[k]) for k in SEED_LABELS}
    if len({tuple(w) for w in out.values()}) != len(SEED_LABELS):
        raise ValueError("the four seed word sequences must be distinct")
    return out


def _rows(idx, days, name):
    if not isinstance(idx, np.ndarray) or idx.dtype.kind not in "iu" or idx.ndim != 1:
        raise ValueError(f"{name} must be a 1-D integer numpy array")
    if idx.size < MIN_TRAIN_DAYS or idx[0] < 0 or idx[-1] >= days or not (idx[1:] > idx[:-1]).all():
        raise ValueError(f"{name} must hold at least {MIN_TRAIN_DAYS} sorted unique rows in [0, {days})")
    return idx.astype(np.int64, copy=False)


def _sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def gain_over_constant(loss, constant):
    """Report relative MSE reduction when the baseline MSE is positive."""
    loss, constant = _real(loss, "loss"), _real(constant, "constant loss")
    return _real(1.0 - loss / constant, "gain", lo=-np.inf) if constant > 0 else None


def _ridge(u_train, u_valid, mask):
    mu = u_train.mean(0)
    c = u_train - mu
    S = c.T @ c / (len(c) - 1)
    lam = _real(RIDGE * np.trace(S) / S.shape[0], "ridge penalty", strict=True)
    err, base = [], []
    for x, m in zip(u_valid - mu, mask.numpy()):
        v = ~m
        pred = S[np.ix_(m, v)] @ np.linalg.solve(S[np.ix_(v, v)] + lam * np.eye(int(v.sum())), x[v])
        err.append((x[m] - pred) ** 2)
        base.append(x[m] ** 2)
    mse, center = float(np.concatenate(err).mean()), float(np.concatenate(base).mean())
    return {"unit": "standardized_observation", "lambda": float(lam), "mse": mse, "center_mse": center,
            "r2": gain_over_constant(mse, center)}


def train_gaussian(X, train_idx, valid_idx, *, config, seeds):
    """Fit on indexed train rows, select on validation pretext loss and freeze the model."""
    cfg, words = _config(config), _seeds(seeds)
    if not isinstance(X, np.ndarray) or X.dtype != np.float64 or X.ndim != 2 or X.shape[1] not in N_SUPPORTED:
        raise ValueError(f"X must be a 2-D float64 array with one of {N_SUPPORTED} columns")
    tr_idx, va_idx = _rows(train_idx, len(X), "train_idx"), _rows(valid_idx, len(X), "valid_idx")
    if np.intersect1d(tr_idx, va_idx).size:
        raise ValueError("train_idx and valid_idx must not overlap")
    T, Tv, N = tr_idx.size, va_idx.size, X.shape[1]
    tr, ls, ema, ratio = cfg["train"], cfg["loss"], cfg["ema"], tuple(cfg["mask"]["ratio"])
    n_batches = -(-T // tr["batch_days"])
    if T // n_batches < 2:
        raise ValueError(f"{T} train rows in {n_batches} batches would leave a batch with fewer than 2 days")
    if cfg["mask"]["min_present"] > N:
        raise ValueError("mask.min_present exceeds the number of assets")
    Xt, Xv = X[tr_idx], X[va_idx]
    s, b = fit_preprocessor(Xt)
    lam = cfg["neutralization"]["lambda_f"]
    u_tr, u_va = standardize(Xt, s, b), standardize(Xv, s, b)
    (ut, Ct, bt, pt), (uv, Cv, _, pv) = as_tensors(u_tr, b), as_tensors(u_va, b)
    rng_b, rng_m, rng_e = (np.random.default_rng(np.random.SeedSequence(words[k])) for k in SEED_LABELS[1:])
    val_mask, ref_mask = draw_masks(N, Tv, rng_e, ratio), draw_masks(N, T, rng_e, ratio)
    ids_ref, ids_val = (m.nonzero()[:, 1].numpy() for m in (ref_mask, val_mask))
    counts, used = np.bincount(ids_ref, minlength=N), np.unique(ids_val)
    if (counts[used] == 0).any():
        raise ValueError("identity control: a validation asset has no masked REP_TRAIN target")
    coverage = {"train_assets": int((counts > 0).sum()), "valid_assets": int(used.size),
                "min_train_tokens": int(counts[used].min())}
    net = build_network(cfg["model"], words["init"])
    opt = torch.optim.AdamW([p for p in net.parameters() if p.requires_grad], lr=tr["lr"],
                            weight_decay=tr["weight_decay"])
    K, step, history, best, best_loss, best_epoch, stale = tr["max_epochs"] * n_batches, 0, [], None, np.inf, 0, 0
    t_days, v_days = np.arange(T), np.arange(Tv)
    with torch.random.fork_rng(devices=[]):
        for epoch in range(1, tr["max_epochs"] + 1):
            net.train()
            sums = dict.fromkeys(("jepa", "var", "cov", "total"), 0.0)
            for days in np.array_split(rng_b.permutation(T), n_batches):
                t, mask = torch.from_numpy(days), draw_masks(N, days.size, rng_m, ratio)
                l_jepa = ca_tjepa.jepa_errors(net, ut[t], Ct[t], bt, pt[t], mask, lam).mean()
                z_odd, z_even, _ = ca_tjepa.heads(net, ut[t], Ct[t], bt, pt[t], lam)
                (v_o, c_o), (v_e, c_e) = (ca_tjepa.var_cov(z, ls["var_eps"]) for z in (z_odd, z_even))
                terms = (l_jepa, (v_o + v_e) / 2, (c_o + c_e) / 2)
                loss = terms[0] + ls["lambda_var"] * terms[1] + ls["lambda_cov"] * terms[2]
                opt.zero_grad()
                loss.backward()
                opt.step()
                ca_tjepa.ema_step(net, ca_tjepa.momentum(step, K, ema["m0"], ema["m1"]))
                step += 1
                for key, v in zip(sums, (*terms, loss)):
                    sums[key] += float(v.detach()) / n_batches
            net.eval()
            val_loss = ca_tjepa.evaluate(net, uv, Cv, bt, pv, v_days, val_mask, lam)
            history.append({"epoch": epoch, **sums, "val_jepa": val_loss})
            if not np.isfinite(list(history[-1].values())).all():
                raise ValueError(f"non-finite training or validation loss at epoch {epoch}")
            if val_loss < best_loss:
                best, best_loss, best_epoch, stale = ({k: v.clone() for k, v in net.state_dict().items()},
                                                      val_loss, epoch, 0)
            else:
                stale += 1
                if stale >= tr["patience"]:
                    break
    net.load_state_dict(best)
    net.eval().requires_grad_(False)
    y_ref = ca_tjepa.masked_targets(net, ut, Ct, bt, pt, t_days, ref_mask, lam).double()
    y_val = ca_tjepa.masked_targets(net, uv, Cv, bt, pv, v_days, val_mask, lam).double()
    l_const = ca_tjepa.constant_baseline(y_ref, y_val)
    totals = np.zeros((N, y_ref.shape[1]))
    np.add.at(totals, ids_ref, y_ref.numpy())
    l_id = float(((y_val.numpy() - totals[ids_val] / counts[ids_val, None]) ** 2).mean())
    rows = {"train": (tr_idx, Xt), "valid": (va_idx, Xv)}
    record = {
        "config": cfg, "frozen": {"s": s.tolist(), "b": b.tolist()},
        "seeds": {k: list(w) for k, w in words.items()}, "variant": VARIANT,
        "provenance": {"source": "synthetic:gaussian-pca-info", "backbone": "jepadrift.jepa.ca_tjepa",
                       "characteristics": "ID4", "preprocessor": "train",
                       "selection": "valid_pretext",
                       "rows": {k: {"count": int(i.size), "index_sha256": _sha(i), "x_sha256": _sha(x)}
                                for k, (i, x) in rows.items()}},
        "best_epoch": best_epoch,
        "training_metrics": {
            "history": history, "best_val_jepa": best_loss, "stopped_early": len(history) < tr["max_epochs"],
            "fit": {"assets": N, "train_rows": T, "valid_rows": Tv, "batch_days": tr["batch_days"],
                    "batch_sizes": [int(d.size) for d in np.array_split(t_days, n_batches)], "steps": step,
                    "epochs_run": len(history), "mask_bounds": [int(v) for v in ca_tjepa.mask_bounds(N, ratio)]}},
        "controls": {
            "latent": {"model": best_loss, "constant": l_const, "identity": l_id,
                       "gain": gain_over_constant(best_loss, l_const),
                       "identity_gain": gain_over_constant(l_id, l_const), "constant_zero": l_const == 0.0,
                       "val_tokens": int(ids_val.size), "ref_tokens": int(ids_ref.size)},
            "identity_coverage": coverage,
            "observation_ridge": _ridge(u_tr, u_va, val_mask)}}
    return net, record

import argparse
from pathlib import Path
import runpy

import numpy as np
import pandas as pd

from experiments.pca_info_online import cost_vectors, masked_scan, online_masks
from experiments.pca_drift_benchmark import min_calibration_n, rank_threshold
from jepadrift.pipelines import save_fair_csv


ONSET = 126
HORIZONS = (60, 125, 250)
LENGTH = ONSET - 1 + max(HORIZONS)
ALPHA = 0.05
SUPPORTS = ("HEAD", "TAIL", "DIFFUSE")
STRENGTHS = (0.002, 0.008, 0.02, 0.05, 0.125)
SOURCES = ("F1_FGJR_T", "F2_SBOOT", "PUBLIC_D1_CONTIGUOUS")
ROLES = ("CAL", "HOLD", "ALT")
PCA_ARMS = ("INFO", "PREFIX", "FULL", "FIXED")


def paired_paths(base, basis, variance, onset=ONSET):
    """Yield scenario, support, Gaussian proxy J, signs and raw (sign, base, time, channel) arrays."""
    base = np.asarray(base, dtype=float)
    if (base.ndim != 3 or not 1 <= onset <= base.shape[1] or not np.isfinite(base).all()
            or basis.shape != (base.shape[-1], base.shape[-1]) or variance.shape != (base.shape[-1],)
            or not np.isfinite(basis).all() or not np.isfinite(variance).all() or (variance <= 0).any()
            or not np.allclose(basis.T @ basis, np.eye(base.shape[-1]))):
        raise ValueError("invalid matched base paths, onset or FIT PCA geometry")
    p = base.shape[-1]
    if p < 4:
        raise ValueError("matched HEAD and TAIL require at least four input channels")
    supports = {"HEAD": np.arange(1, 5) if p >= 8 else np.array([0, 1]),
                "TAIL": np.arange(p - min(4, p // 2), p), "DIFFUSE": np.arange(p)}
    tail = slice(onset - 1, None)
    for support in SUPPORTS:
        coords = supports[support]
        direction = np.sqrt(variance[coords] / len(coords)) @ basis[:, coords].T
        for strength in STRENGTHS:
            pair = np.repeat(base[None], 2, axis=0)
            delta = np.sqrt(2 * strength) * direction
            pair[0, :, tail] += delta
            pair[1, :, tail] -= delta
            yield "MEAN", support, strength, (1, -1), pair
    for scenario, support in (("NUISANCE_VOL", "DIFFUSE"), ("TARGET_VOL", "TAIL")):
        changed = base.copy()
        vectors = basis[:, supports[support]]
        changed[:, tail] += (np.sqrt(1.5) - 1) * ((base[:, tail] @ vectors) @ vectors.T)
        yield scenario, support, np.nan, (0,), changed[None]


def pca_scores(raw, basis, variance, *, arms=PCA_ARMS):
    """Reuse the F score kernels and prior convention on a FIT-centred input batch."""
    y = (raw @ basis) / np.sqrt(variance)
    b, t, p = y.shape
    s2 = 2 * np.log(LENGTH / ALPHA) / (LENGTH * p)
    if not arms or len(set(arms)) != len(arms) or not set(arms) <= set(PCA_ARMS):
        raise ValueError(f"arms must be distinct members of {PCA_ARMS}")
    cost = cost_vectors(504, p)["MIX"] if "INFO" in arms or "PREFIX" in arms else None
    out = {}
    for arm in arms:
        if arm in ("INFO", "PREFIX"):
            mask = online_masks(y, 128, cost, arm)
        else:
            mask = np.ones((b, t, p), dtype=bool)
            if arm == "FIXED":
                mask[..., 1:] = False
        out[arm] = masked_scan(y, mask, s2)[0]
    return out


def _first(scores, threshold, strict=False):
    hit = scores > threshold if strict else scores >= threshold
    return np.where(hit.any(axis=-1), hit.argmax(axis=-1) + 1, -1)


def _checked_score(score, paths, expected=None):
    out = score(paths.copy())
    if (not out or (expected is not None and set(out) != set(expected))
            or any(v.shape != paths.shape[:2] or np.isnan(v).any() or np.isposinf(v).any()
                   or not np.isfinite(v).any(axis=1).all() for v in out.values())):
        raise ValueError("scorer must return consistent arm keys and (base, time) scores")
    return out


def _checked_adapter(score, paths):
    """Probe the CAL scorer for future-sample and cross-trajectory dependence."""
    out = _checked_score(score, paths)
    probe = paths.copy()
    probe[:, ONSET - 1:] = 1 + 2 * paths[::-1, ONSET - 1:]
    changed = _checked_score(score, probe, out)
    alone = _checked_score(score, paths[:1], out)
    if any(not np.allclose(out[k][:, :ONSET - 1], changed[k][:, :ONSET - 1])
           or not np.allclose(out[k][:1], alone[k]) for k in out):
        raise ValueError("scorer is not causal per base: scores depend on future or other paths")
    return out


def evaluate(source, draw, score, basis, variance, n_cal, n_hold, n_alt, *,
             strict=False, scenarios=paired_paths):
    """Calibrate and score shared paths; a scorer receives only its centred input arrays."""
    cal = _checked_adapter(score, draw("CAL", n_cal))
    maxima = {arm: w.max(axis=1) for arm, w in cal.items()}
    if strict:
        threshold = {arm: rank_threshold(m, ALPHA, "GT")[0] if len(m) >= min_calibration_n(ALPHA) else np.inf
                     for arm, m in maxima.items()}
    else:
        threshold = {arm: float(np.quantile(m, 1 - ALPHA, method="higher")) for arm, m in maxima.items()}
    hold = _checked_score(score, draw("HOLD", n_hold), threshold)
    risk = {}
    rows = []
    for arm, w in hold.items():
        first = _first(w, threshold[arm], strict)
        hits = int((first > 0).sum())
        risk[arm] = dict(source=source, arm=arm, threshold=threshold[arm],
                         n_cal=n_cal, n_hold=n_hold, hold_hits=hits, hold_risk=hits / n_hold)
        if strict:
            risk[arm].update(cal_hits=int((maxima[arm] > threshold[arm]).sum()),
                             cal_ties=int((maxima[arm] == threshold[arm]).sum()),
                             hold_ties=int((w.max(axis=1) == threshold[arm]).sum()),
                             hold_pre_onset_hits=int(((first > 0) & (first < ONSET)).sum()),
                             mean_hold_first_day=first[first > 0].mean() if hits else np.nan,
                             cal_max_median=float(np.median(maxima[arm])),
                             hold_max_median=float(np.median(w.max(axis=1))))
        rows.append(dict(**risk[arm], scenario="NULL", support="NA", outcome="RISK"))
    if n_alt == 0:
        return pd.DataFrame(rows)
    alt = draw("ALT", n_alt)
    for scenario, support, strength, signs, paths in scenarios(alt, basis, variance):
        scores = [_checked_score(score, path, threshold) for path in paths]
        first = {arm: np.stack([_first(w[arm], h, strict) for w in scores]) for arm, h in threshold.items()}
        for horizon in HORIZONS:
            for arm, a in first.items():
                early = (a > 0) & (a < ONSET)
                found = (a >= ONSET) & (a < ONSET + horizon)
                losses = np.where(found, a - ONSET, horizon).mean(axis=0)
                reference = first.get("FULL")
                if reference is None:
                    loss_diff = np.nan
                else:
                    full_found = (reference >= ONSET) & (reference < ONSET + horizon)
                    loss_diff = float((losses - np.where(full_found, reference - ONSET, horizon).mean(axis=0)).mean())
                rows.append(dict(**risk[arm], scenario=scenario, support=support, outcome="SENSITIVITY",
                                 J_gaussian_proxy=strength, horizon_days=horizon, n_base=n_alt,
                                 n_signs=len(signs), early_rate=early.mean(), post_onset_alarm_rate=found.mean(),
                                 mean_lag_days=(a[found] - ONSET).mean() if found.any() else np.nan,
                                 capped_mean_loss_days=losses.mean(), paired_loss_diff_vs_full=loss_diff))
    return pd.DataFrame(rows)


def _rng(source, role, replicate=0):
    return np.random.default_rng(np.random.SeedSequence(
        [20261219, SOURCES.index(source), ROLES.index(role), replicate]))


def _local_f(source, legacy, fitted):
    def draw(role, n):
        return np.stack([legacy["simulate"](source, fitted, 1, LENGTH, _rng(source, role, r))[0]
                         for r in range(n)])
    return draw


def _public_d1_inputs(panel_dir):
    dates = np.load(panel_dir / "dates.npy", mmap_mode="r")
    cut = np.searchsorted(dates, np.datetime64("2020-01-01"))
    dates = dates[:cut]
    values = np.load(panel_dir / "ret_wide.npy", mmap_mode="r")[:cut]
    if values.shape != (len(dates), 4) or (np.diff(dates) <= np.timedelta64(0, "D")).any():
        raise ValueError("invalid public ETF panel calendar or dimensions")
    bounds = np.searchsorted(dates, np.array(["2008-01-01", "2013-01-01", "2016-01-01",
                                             "2018-01-01", "2020-01-01"], dtype="datetime64[D]"))
    fit = values[bounds[0]:bounds[1]]
    fit = fit[np.isfinite(fit).all(axis=1)]
    if len(fit) < 5:
        raise ValueError("public FIT panel has insufficient complete rows")
    return values, bounds, fit


def _public_d1(panel_dir):
    values, bounds, fit = _public_d1_inputs(panel_dir)
    mu = fit.mean(axis=0)
    variance, basis = np.linalg.eigh(np.cov(fit, rowvar=False))

    def draw(role, n):
        k = ROLES.index(role)
        start, stop = bounds[k + 1:k + 3]
        start += 65
        candidates = np.arange(start, stop - LENGTH + 1)
        offsets = np.arange(LENGTH)
        candidates = candidates[np.isfinite(values[candidates[:, None] + offsets]).all(axis=(1, 2))]
        idx = _rng("PUBLIC_D1_CONTIGUOUS", role).choice(candidates, size=n, replace=False)
        return values[idx[:, None] + offsets] - mu

    return draw, basis[:, ::-1], variance[::-1]


def main():
    parser = argparse.ArgumentParser(description="Matched exploratory PCA/JEPA input and alarm contracts.")
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--legacy-f", type=Path, help="Local F fsim.py from the previous IA aggregate export.")
    source.add_argument("--public-d1", type=Path, help="Repository public D1 panel directory.")
    parser.add_argument("--n-alt", type=int, default=8)
    args = parser.parse_args()
    if not 1 <= args.n_alt <= 32:
        parser.error("--n-alt must be in [1, 32]")
    if args.legacy_f:
        legacy = runpy.run_path(str(args.legacy_f))
        fit, _, _ = legacy["load_pre2020"]()
        fitted = legacy["fit_model"](fit)
        sources = [(s, _local_f(s, legacy, fitted), fitted["U"], fitted["lam"]) for s in SOURCES[:2]]
    else:
        sources = [("PUBLIC_D1_CONTIGUOUS", *_public_d1(args.public_d1))]
    results = []
    for name, draw, basis, variance in sources:
        def score(raw):
            if args.legacy_f:
                w, _ = legacy["monitor"](legacy["whiten"](raw, fitted))
                return dict(zip(legacy["POLICIES"], w.astype(np.float32)))
            return pca_scores(raw, basis, variance)

        results.append(evaluate(name, draw, score, basis, variance, 48, 48, args.n_alt))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.concat(results, ignore_index=True), args.out)


if __name__ == "__main__":
    main()

import argparse
import math
import time
from pathlib import Path

import numpy as np
import torch

from . import benchmark as bm, financial_core as fc, financial_run as fr
from .causal_features import EWMAScale, past_weights
from .evaluate import FullScan
from .train import FitSpec, fit, linear_reader, make_model, neutralize, sliced_cf, weights_for


def checks(cuda):
    rng = np.random.default_rng(np.random.SeedSequence(481))
    x = rng.normal(size=(64, 20))
    scale, b = bm.preprocessor(x)
    u, loading = torch.from_numpy(x / scale), torch.from_numpy(b)
    masks = torch.zeros((2, 20), dtype=torch.bool)
    masks[0, :8] = True
    masks[1, 8:16] = True
    residual = neutralize(u[None], loading, masks[:, None])
    analytic = make_model(FitSpec("G", 0, "L_ANALYTIC", 20, 1000)).double()
    slope, offset, _ = linear_reader(analytic, *weights_for(u), loading, masks)
    for i, mask in enumerate(masks):
        z = analytic.context(residual[i], mask).detach().numpy()
        y = analytic.targets(residual[i], mask).detach().numpy()
        expected = np.linalg.lstsq(np.c_[z, np.ones(len(z))], y, rcond=None)[0]
        np.testing.assert_allclose(slope[i].T, expected[:-1], atol=3e-7)
        np.testing.assert_allclose(offset[i], expected[-1], atol=3e-7)
        np.testing.assert_allclose(residual[i], x @ bm.residual_map(scale, b, mask).T, rtol=2e-13, atol=2e-13)
    recipes = ("L_ADD", "L_GATE", "RMLP_ADD", "RMLP_GATE", "T_MEAN", "T_QUERY")
    for recipe in recipes:
        model = make_model(FitSpec("G", 0, recipe, 20, 1000)).double()
        mask = masks[0].expand_as(u)
        changed = u + 20 * mask
        old_residual = neutralize(u, loading, mask)
        new_residual = neutralize(changed, loading, mask)
        context = model.context(old_residual, mask)
        torch.testing.assert_close(context, model.context(new_residual, mask), rtol=0, atol=0)
        torch.testing.assert_close(model.encode_full(u), -model.encode_full(-u), atol=1e-12, rtol=1e-12)
        pred, want = model.predict(context, mask), model.targets(old_residual, mask)
        squared = (pred - want).square()
        loss = squared[mask].mean() if pred.ndim == 3 else squared.mean()
        loss.backward()
        for param in model.parameters():
            if param.requires_grad:
                assert param.grad is not None and torch.isfinite(param.grad).all(), (recipe, param.shape)
            else:
                assert param.grad is None, (recipe, param.shape)
        if recipe.endswith("_GATE"):
            torch.optim.SGD(model.parameters(), lr=.1).step()
            eye = torch.eye(8, dtype=torch.float64)
            shift = model.predict(eye, masks[0]) - model.predict(eye, masks[1])
            assert (shift[1:] - shift[:1]).abs().max() > 1e-8, shift
    y = rng.normal(size=(4, 17, 8))
    suffix = y.copy()
    suffix[:, 8:] *= 10
    for policy in ("FULL", "INFO", "PREFIX", "FIXED"):
        np.testing.assert_array_equal(fr.scores(y, policy)[:, :8], fr.scores(suffix, policy)[:, :8])
    if cuda:
        gpu = FullScan(17, 8, "cuda")(torch.as_tensor(y, device="cuda"))
        np.testing.assert_allclose(gpu, bm.scan(y), rtol=3e-13, atol=3e-13)
    for generator in fr.GENERATORS:
        source = fr.Source(generator, 20, 0)
        nested = fr.Source(generator, 97, 0, "nested")
        base = source.draw("DEV_ALT_TAIL_002", 4, 32)
        np.testing.assert_array_equal(base, nested.draw("DEV_ALT_TAIL_002", 4, 32)[..., :20])
        assert not np.array_equal(base, source.draw("FINAL_ALT_TAIL_002", 4, 32)), generator
        delta = source.delta(.008, "TAIL")
        np.testing.assert_array_equal(np.r_[delta, np.zeros(77)], nested.delta(.008, "TAIL"))
        v, lam = source.anchors()
        np.testing.assert_allclose(.5 * np.sum((v.T @ delta)**2 / lam), .008, rtol=1e-12)
        pos, neg = (fc.inject(base, 12, delta=sign * delta) for sign in (-1, 1))
        np.testing.assert_allclose(pos + neg, 2 * base, atol=1e-15, rtol=1e-15)
        np.testing.assert_array_equal(pos[:, :11], base[:, :11])
    metrics = fc.event_metrics(np.array([125, 126, 250, 251, -1]), 126, 125)
    np.testing.assert_array_equal(metrics["loss"], [125, 0, 124, 125, 125])
    scaler = EWMAScale.fit(x, 32)
    paths = x.reshape(2, 32, 20)
    suffix = paths.copy()
    suffix[:, 10:] += 16
    np.testing.assert_array_equal(scaler(paths)[:, :10], scaler(suffix)[:, :10])
    np.testing.assert_array_equal(past_weights(paths, scaler.baseline)[:, :11], past_weights(suffix, scaler.baseline)[:, :11])
    z = torch.as_tensor(rng.normal(size=(64, 8)), dtype=torch.float32).requires_grad_()
    directions = torch.as_tensor(rng.normal(size=(8, 64)))
    cf = sliced_cf(z, directions)
    cf.backward()
    assert torch.isfinite(cf) and torch.isfinite(z.grad).all(), cf
    assert sliced_cf(torch.zeros_like(z), directions) > cf, cf
    print("OK: OLS, leakage, oddness, gated slope, gradients, causal scales/scan, independent roles, nested shifts and sliced CF")


def profile(cuda):
    """Measure useful fit and detector throughput over a small common grid."""
    results = []
    devices = ["cpu", "cuda"] if cuda else ["cpu"]
    for recipe in ("L_ADD", "RMLP_GATE", "T_QUERY"):
        for device in devices:
            for batch in (64, 128, 256):
                steps = (3 if device == "cpu" else 8) if recipe.startswith("T_") else 24
                spec = FitSpec("G", 0, recipe, 239, 1000, steps=steps, batch=batch)
                results.append(fit(spec, None, device, "BF16" if device == "cuda" else "FP32", profile=True))
    rng = np.random.default_rng(np.random.SeedSequence(719))
    y = rng.normal(size=(32, 375, 8))
    for device in devices:
        x = torch.as_tensor(y, device=device)
        scan = FullScan(375, 8, device)
        scan(x)
        start = time.perf_counter()
        for _ in range(5):
            scan(x)
        seconds = time.perf_counter() - start
        results.append(dict(recipe="FULL_SCAN", device=device, wall_s=seconds, paths_per_s=160 / seconds))
    return results


def main():
    p = argparse.ArgumentParser(description="Targeted numerical smokes and short L4 throughput profile")
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--profile", action="store_true")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    torch.set_num_threads(1)
    cuda = not args.cpu and torch.cuda.is_available()
    checks(cuda)
    rows = profile(cuda) if args.profile else []
    if args.output and rows:
        import pandas as pd

        from jepadrift.pipelines import save_fair_csv

        save_fair_csv(pd.DataFrame(rows), args.output)
    for row in rows:
        print(row["recipe"], row["device"], row.get("batch"),
              round(row.get("updates_per_s", row.get("paths_per_s", math.nan)), 2), row.get("peak_mem"))


if __name__ == "__main__":
    main()

import itertools
import json

import numpy as np
import torch

from experiments import jepa_gaussian_data as history
from experiments import pca_info_online as pio
from jepadrift.jepa import ca_tjepa, gaussian_adapter as legacy, jr_gaussian as model


VIEWS = ("FULL_ODD", *(f"CONTEXT_{i + 1}" for i in range(8)))


def total_map(weight, prep):
    """Map raw columns to the full-view latent."""
    weight, s, b = (np.asarray(a, dtype=np.float64) for a in (weight, *prep))
    if (s.ndim != 1 or b.shape != s.shape or weight.ndim != 2 or weight.shape[1] != s.size
            or not np.isfinite(weight).all() or not np.isfinite(b).all()
            or not np.isfinite(s).all() or np.any(s <= 0)):
        raise ValueError("invalid frozen representation")
    projection = np.eye(s.size) - np.outer(b, b) / (b @ b + legacy.LAMBDA_F)
    return (weight @ projection) / s


def checked_map(network, rows, prep, settings):
    """Check the analytical map against both odd extractions."""
    weight = network.online.weight.detach().double().numpy()
    linear = total_map(weight, prep)
    expected = rows @ linear.T
    for batch in (1, 64):
        odd = model.extract(network, rows, prep, mode="full", batch_days=batch)["odd"]
        flipped = model.extract(network, -rows, prep, mode="full", batch_days=batch)["odd"]
        for actual, wanted in ((odd, expected), (flipped, -expected)):
            np.testing.assert_allclose(actual, wanted, atol=settings["extract_atol"], rtol=settings["extract_rtol"])
    return linear


def residual_rows(rows, prep):
    """Apply the historical full-view input transform in float64."""
    u = torch.from_numpy(legacy.standardize(rows, *prep))
    b = torch.tensor(prep[1], dtype=torch.float64)
    keep = torch.ones_like(u, dtype=torch.bool)
    ids = torch.empty((*u.shape, 0), dtype=torch.float64)
    return ca_tjepa.features(u, ids, b, keep, legacy.LAMBDA_F)[0][..., 0].numpy()


def reference_maps(train, check, prep, generator, settings):
    """Fit the PCA and random references in TRAIN residual coordinates."""
    residual = residual_rows(train, prep)
    mean = residual.mean(0)
    _, _, axes = np.linalg.svd(residual - mean, full_matrices=False)
    q, r = np.linalg.qr(generator.standard_normal((train.shape[1], model.D)))
    maps = {}
    for label, weight, center in (
        ("PCA8_RESIDUAL_TRAIN", axes[:model.D], mean),
        ("RANDOM8", (q * np.sign(np.diag(r))).T, np.zeros_like(mean)),
    ):
        linear = total_map(weight, prep)
        expected = (residual_rows(check, prep) - center) @ weight.T
        np.testing.assert_allclose(check @ linear.T - center @ weight.T, expected,
                                   atol=settings["extract_atol"], rtol=settings["extract_rtol"])
        maps[label] = linear
    return maps


def geometry_details(rows, floor):
    """Record both spectra and all evaluable failures under the historical thresholds."""
    original = model.geometry(rows, floor)
    sd = original.get("sd")
    raw_pass = None if sd is None else bool((sd > floor).all())
    shape = original
    if raw_pass is False and (sd > 0).all():
        shape = model.geometry(rows, np.zeros_like(floor))
    reasons = []
    d = rows.shape[1]
    if raw_pass is False:
        reasons.append("RAW_SCALE_GUARD")
    if len(rows) <= d:
        reasons.append("TOO_FEW_ROWS" if sd is None else "ROWS_LE_DIMENSION")
    r = shape.get("R", {})
    c = original.get("C", {})
    if r:
        for failed, reason in (
            (shape["rank_R"] != d, "CORRELATION_RANK"),
            (r["cond"] is None or r["cond"] > 1e4, "CORRELATION_CONDITION"),
            (r["pr"] < .5 * d, "CORRELATION_PARTICIPATION"),
            (r["rankme"] < .75 * d, "CORRELATION_RANKME"),
        ):
            if failed:
                reasons.append(reason)
    elif sd is not None:
        reasons.append("CORRELATION_UNDEFINED_ZERO_SD")
    return {
        "view_status": original["status"],
        "reasons": "|".join(reasons),
        "raw_guard_pass": raw_pass,
        "raw_floor": np.asarray(floor).tolist(),
        "sd": None if sd is None else sd.tolist(),
        "min_sd_over_floor": None if sd is None else float(np.min(sd / floor)),
        **{f"rank_{key}": result.get(f"rank_{key}") for key, result in (("C", original), ("R", shape))},
        **{f"{key}_{field}": (record[field].tolist() if field == "eig" else record[field])
           if field in record else None
           for key, record in (("C", c), ("R", r)) for field in ("eig", "pr", "rankme", "cond")},
        "participation_over_d": r["pr"] / d if r else None,
        "rankme_over_d": r["rankme"] / d if r else None,
    }


@torch.no_grad()
def nine_views(network, batch, masks):
    """Measure the full odd representation and the eight fixed contexts."""
    odd, even, _ = model._full(network, batch)
    odd, even = odd.numpy(), even.numpy()
    full_floor = model._raw_floor(np.maximum(np.abs(even + odd), np.abs(even - odd)))
    values = [geometry_details(odd, full_floor)]
    for mask in masks:
        keep = ~model._masks(mask, batch[0].shape)
        features, _ = ca_tjepa.features(batch[0], batch[1], batch[2], keep, legacy.LAMBDA_F)
        latent = model._encode(network, features, keep).double().numpy()
        values.append(geometry_details(latent, model._raw_floor(latent)))
    return [dict(view=view, **value) for view, value in zip(VIEWS, values, strict=True)]


def directions(frame, generator, settings):
    """Construct the common 304 mean shifts in the pinned family order."""
    V, lam = frame
    for family in history.FAMILIES:
        support = pio.DRIFT_FAMILIES[family][1]
        if support is None:
            samples = generator.standard_normal((settings["isotropic_directions"], len(history.ELIGIBLE)))
        else:
            samples = list(itertools.product((-1., 1.), repeat=len(support)))
        result = pio.population_drift(V, lam, history.APPLICATION, list(history.ELIGIBLE),
                                      family, settings["raw_kl"], samples)
        if result["status"] != "SUPPORTED":
            raise ValueError(f"unavailable pinned family {family}")
        yield family, result["delta"]


def retained_kl(linear, frame, delta, tolerances=(1e-12, 1e-10, 1e-14), sensitivity=1e-8):
    """Project whitened mean shifts onto the row space of the frozen map."""
    V, lam = (np.asarray(a, dtype=np.float64) for a in frame)
    linear, delta = (np.asarray(a, dtype=np.float64) for a in (linear, delta))
    if (lam.ndim != 1 or V.shape != (lam.size, lam.size)
            or linear.ndim != 2 or delta.ndim != 2 or not linear.shape[0] or not delta.shape[0]
            or linear.shape[1] != lam.size or delta.shape[1] != lam.size
            or np.any(lam <= 0) or not all(np.isfinite(a).all() for a in (linear, delta, V, lam))):
        raise ValueError("invalid linear Gaussian experiment")
    root = np.sqrt(lam)
    whitened = (delta @ V) / root
    _, singular, right = np.linalg.svd((linear @ V) * root, full_matrices=False)
    raw = 0.5 * np.sum(whitened**2, axis=1)
    if np.any(raw <= 0):
        raise ValueError("retention needs nonzero shifts")
    ranks = [int(np.count_nonzero(singular > tol * singular[0])) for tol in tolerances]
    estimates = [0.5 * np.sum((whitened @ right[:rank].T)**2, axis=1) for rank in ranks]
    ratios = [value / raw for value in estimates]
    sensitive = np.max(np.abs(np.stack(ratios) - ratios[0]), axis=0) > sensitivity
    return raw, estimates, ratios, ranks, singular, sensitive | (len(set(ranks)) > 1)


def information_rows(linear, frame, families, settings):
    """Return direction-level KL and singular-value sensitivity diagnostics."""
    tolerances = settings["svd_relative_tolerances"]
    bounds = settings["retention_atol"]
    for name, deltas in families:
        raw, estimates, ratios, ranks, singular, sensitive = retained_kl(linear, frame, deltas, tolerances, bounds)
        raw_ok = np.isclose(raw, settings["raw_kl"], atol=settings["raw_kl_atol"], rtol=0.)
        dpi_ok = np.all([(-bounds <= ratio) & (ratio <= 1. + bounds) for ratio in ratios], axis=0)
        for i, value in enumerate(raw):
            status = ("RAW_KL_BREACH" if not raw_ok[i] else "DPI_BOUND_BREACH" if not dpi_ok[i] else
                      "NUMERICALLY_SENSITIVE" if sensitive[i] else "STABLE")
            yield {
                "family": name, "direction_id": i, "I_X": float(value), "I_Z": float(estimates[0][i]),
                "retention": float(ratios[0][i]), "rank": ranks[0], "rank_at_1e_10": ranks[1],
                "rank_at_1e_14": ranks[2], "retention_at_1e_10": float(ratios[1][i]),
                "retention_at_1e_14": float(ratios[2][i]),
                "svd": json.dumps(singular.tolist(), separators=(",", ":")),
                "numeric_status": status,
                "evaluator": "EVALUATOR_KNOWS_POPULATION",
            }

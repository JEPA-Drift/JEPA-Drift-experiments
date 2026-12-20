import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

from experiments.pca_ia_continuous import ScoredStream, exposure_maxima, summarize
from experiments.pca_ia_eegmmidb import (
    BLOCK_S, COMPARE_ALPHAS, SPECTRAL_HOP_S,
    _ratio, assess, calibrate, load_run, quiet_blocks, read_manifest, rest_intervals,
)
from experiments.pca_ia_eegmmidb_e2 import montage_indices
from experiments.pca_ia_eegmmidb_e3 import features
from experiments.pca_ia_real_next import fit_pca
from jepadrift.pipelines import save_fair_csv

L4_PIN = "4e9d3a4dd3ae475c6f485cf85fb4dba590e9ca4e"
HOP = SPECTRAL_HOP_S
WINDOW, DIMENSION, BATCH, STEPS = 4, 4, 256, 300
SEED, TEMPERATURE, LR = 20261220, .1, .001
ARMS = ("LAG_PCA", "LAG_PCA_SPHERE", "CONTRAST_LINEAR")


def lag_windows(values, window=WINDOW):
    """Return trailing crops whose row i ends at feature row i + window - 1."""
    if len(values) < window:
        return np.empty((0, window, values.shape[1]))
    return np.lib.stride_tricks.sliding_window_view(values, window, axis=0).transpose(0, 2, 1).copy()


def triplet_indices(lengths, window=WINDOW):
    """Index the published R4 adjacent and distant crops within each FIT run."""
    offset, found = 0, []
    for length in lengths:
        windows = max(length - window + 1, 0)
        found.append(offset + np.arange(max(windows - 4 * window, 0), dtype=np.int64))
        offset += windows
    anchors = np.concatenate(found) if found else np.empty(0, dtype=np.int64)
    if not len(anchors):
        raise ValueError("no run has a complete FIT crop triplet")
    return anchors, anchors[:, None] + np.array([window, 4 * window])


def same_crop_distance(times, embeddings, window=WINDOW):
    """Measure adjacent crop change on the shared, causal R4 clock."""
    burn = 2 * window - 1
    if embeddings.ndim != 2 or len(embeddings) != max(0, len(times) - window + 1):
        raise ValueError("embeddings must align with complete causal crops")
    if not np.isfinite(embeddings).all():
        raise ValueError("crop embeddings must be finite")
    delta = embeddings[window:] - embeddings[:-window]
    score = np.pad((delta * delta).sum(axis=1), (min(len(times), burn), 0), constant_values=-np.inf)
    offset = np.arange(len(times))
    return ScoredStream(times, score, offset >= burn, np.zeros(len(times), dtype=int), offset)


def fit_contrast(values, steps=STEPS):
    """Fit the L4 linear two-way cosine objective on one unlabeled training bank."""
    if not values or type(steps) is not int or steps < 1:
        raise ValueError("the contrast needs FIT runs and a positive step count")
    fit = np.concatenate(values)
    center, scale = fit.mean(axis=0), fit.std(axis=0)
    scale[scale == 0] = 1
    crops = [lag_windows((x - center) / scale).reshape(-1, WINDOW * len(center)) for x in values]
    flat = np.concatenate(crops)
    lag_center, lag_scale, basis = fit_pca(flat)
    anchors, targets = triplet_indices([len(x) for x in values])
    windows = torch.as_tensor(flat, dtype=torch.float32)
    generator = torch.Generator()
    generator.manual_seed(int(np.random.SeedSequence([SEED, 8, 1]).generate_state(1)[0]))
    net = nn.Linear(flat.shape[1], DIMENSION, device="meta").to_empty(device="cpu")
    with torch.no_grad():
        bound = flat.shape[1] ** -.5
        net.weight.uniform_(-bound, bound, generator=generator)
        net.bias.uniform_(-bound, bound, generator=generator)
    optimizer = torch.optim.Adam(net.parameters(), lr=LR)
    rng = np.random.default_rng(np.random.SeedSequence([SEED, 8, 0]))
    batches = np.concatenate([rng.permutation(len(anchors)) for _ in range(
        (steps * BATCH + len(anchors) - 1) // len(anchors))])[:steps * BATCH].reshape(steps, BATCH)
    labels = torch.zeros(BATCH, dtype=torch.long)
    losses = []
    for batch in batches:
        anchor = nn.functional.normalize(net(windows[anchors[batch]]), dim=-1)
        others = nn.functional.normalize(net(windows[targets[batch]]), dim=-1)
        loss = nn.functional.cross_entropy(torch.einsum("nd,nkd->nk", anchor, others) / TEMPERATURE, labels)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
    net.requires_grad_(False)
    return (center, scale, lag_center, lag_scale, basis[:, :DIMENSION], net), dict(
        fit_runs=len(values), fit_triplets=len(anchors), fit_crops=len(flat), initial_loss=losses[0],
        last_loss=float(np.mean(losses[-20:])), steps=steps)


def score_arms(times, values, model):
    """Ablate crop geometry and spherical normalization on identical support."""
    center, scale, lag_center, lag_scale, basis, net = model
    flat = lag_windows((values - center) / scale).reshape(-1, WINDOW * len(center))
    pca = ((flat - lag_center) / lag_scale) @ basis
    with torch.no_grad():
        unnormalized = (torch.from_numpy(pca), net(torch.as_tensor(flat, dtype=torch.float32)))
        streams = (pca, *(nn.functional.normalize(z, dim=-1).double().numpy() for z in unnormalized))
    return {arm: same_crop_distance(times, z) for arm, z in zip(ARMS, streams)}


def evaluate(cache, out):
    """Fit the label-free contrast and report matched historical EEG cue outcomes."""
    entries, channels = read_manifest(cache)
    montage = montage_indices(channels)
    model, diagnostics = fit_contrast([features(load_run(e, channels)[0].values, montage)[1]
                                       for e in entries if e.role == "FIT"])
    cal, hold_eval = {arm: [] for arm in ARMS}, []
    full = round(BLOCK_S / HOP)
    for e in (e for e in entries if e.role in ("CAL", "HOLD", "EVAL")):
        record, ann = load_run(e, channels)
        streams = score_arms(*features(record.values, montage), model)
        if e.role == "CAL":
            blocks = quiet_blocks(e.rows, HOP, rest_intervals(ann))
            for arm, stream in streams.items():
                maxima, count = exposure_maxima(stream.times, stream.score, blocks)
                cal[arm].extend((e.subject, m) for m in maxima[count == full])
        else:
            hold_eval.append((e, streams, ann))
    cutoffs = {(arm, alpha): calibrate(cal[arm], alpha) for arm in ARMS for alpha in COMPARE_ALPHAS}
    risk, outcomes = {}, {}
    for e, streams, ann in hold_eval:
        for arm, stream in streams.items():
            for i, alpha in enumerate(COMPARE_ALPHAS):
                group = (e.role, arm, alpha)
                rng = np.random.default_rng(np.random.SeedSequence([SEED, 8, e.subject, e.run, i]))
                counts, events = assess(stream, cutoffs[arm, alpha]["cutoff"], ann, e.rows, HOP,
                                        rng=rng, comparison=True)
                for scope in ("ALL", f"S{e.subject:03d}"):
                    risk.setdefault((*group, scope), []).append(counts)
                    for horizon, row in events.items():
                        outcomes.setdefault((*group, scope, horizon), []).append(row)

    def metadata(role, arm, alpha, scope):
        return dict(role=role, arm=arm, scope=scope, **cutoffs[arm, alpha])

    quiet = []
    for key, rows in risk.items():
        counts = {name: sum(row[name] for row in rows) for name in rows[0]}
        quiet.append(dict(**metadata(*key), **counts,
                          block_risk=_ratio(counts["quiet_blocks_above"], counts["quiet_blocks"]),
                          emission_fraction=_ratio(counts["quiet_blocks_with_alarms"], counts["quiet_blocks"]),
                          quiet_occupancy=_ratio(counts["quiet_rows_above"], counts["quiet_rows"])))
    events = [dict(**metadata(*key[:-1]), **summarize(rows)) for key, rows in outcomes.items()]
    design = dict(**diagnostics, l4_pin=L4_PIN, seed=SEED, hop_s=HOP, crop_bins=WINDOW, dimension=DIMENSION,
                  batch=BATCH, learning_rate=LR, temperature=TEMPERATURE, first_score_offset=2 * WINDOW - 1)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("contract", [design]), ("quiet_risk", quiet), ("events", events)):
        save_fair_csv(pd.DataFrame(rows), out / f"eegmmidb_p0_{name}.csv")


def main():
    parser = argparse.ArgumentParser(description="Matched L4 temporal contrast on historical EEG.")
    parser.add_argument("cache", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    evaluate(args.cache, args.out)


if __name__ == "__main__":
    main()

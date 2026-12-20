"""FIT-only adjacent-versus-distant crop contrast with matched linear and MLP encoders."""
import time

import numpy as np
import torch
from torch import nn

from experiments.pca_ia_hapt_bridge import BATCH, HIDDEN, LR, _linear, lag_windows
from experiments.robust_ema_jepa import LAST, _count, _values, fit_ranks


WINDOW = 10
ADJACENT, DISTANT = 1, 4
TEMPERATURE = .1
ARMS = ("CONTRAST_LINEAR", "CONTRAST_MLP")


def triplet_indices(lengths, window=WINDOW):
    """Global lag-window indices of every anchor crop and its unpadded same-segment adjacent and distant crops."""
    window = _count(window, "window", 1)
    reach = DISTANT * window
    offset, found = 0, [np.empty(0, dtype=np.int64)]
    for n in lengths:
        windows = max(n - window + 1, 0)
        found.append(offset + np.arange(max(windows - reach, 0), dtype=np.int64))
        offset += windows
    anchors = np.concatenate(found)
    return anchors, anchors[:, None] + np.array([ADJACENT, DISTANT], dtype=np.int64) * window


def _sphere(net, x):
    """L2-normalized crop embeddings, the one definition shared by training, diagnostics and encode."""
    return nn.functional.normalize(net(x), dim=-1)


class ContrastModel:
    """FIT-trained crop encoders whose unit-norm outputs are aligned to the latest observation of each crop."""

    def __init__(self, window, channels, dimension, encoders, anchors, targets, schedule, diagnostics):
        self.window, self.channels, self.dimension, self.encoders = window, channels, dimension, encoders
        self.anchors, self.targets, self.schedule, self.diagnostics = anchors, targets, schedule, diagnostics

    def encode(self, segment):
        """Return {arm: (len(segment), dimension)} unit embeddings whose first window - 1 rows are NaN."""
        values = _values(segment, self.channels)
        windows = torch.as_tensor(lag_windows(values, self.window), dtype=torch.float32)
        out = {}
        for arm, net in self.encoders.items():
            out[arm] = np.full((len(values), self.dimension), np.nan)
            if len(windows):
                with torch.no_grad():
                    out[arm][self.window - 1:] = _sphere(net, windows).double().numpy()
        return out


def fit_contrast(segments, dimension=4, *, window=WINDOW, steps=300, seed=0, arms=ARMS, shuffle_adjacent=False,
                 pool_lags=False):
    """Train linear and MLP encoders on the same FIT crop triplets with a two-way cosine loss."""
    dimension, window = _count(dimension, "dimension", 2), _count(window, "window", 1)
    steps, seed = _count(steps, "steps", 0), _count(seed, "seed", 0)
    values = [_values(s) for s in segments]
    if not values or len({v.shape[1] for v in values}) != 1:
        raise ValueError("fit_contrast needs FIT segments with one common feature count")
    channels = values[0].shape[1]
    anchors, targets = triplet_indices([len(v) for v in values], window)
    if not len(anchors):
        raise ValueError("no FIT segment holds an anchor crop with its adjacent and distant crops")
    if not arms or len(set(arms)) != len(arms) or not set(arms) <= set(ARMS):
        raise ValueError("arms must be a nonempty selection of unique contrast encoders")
    if shuffle_adjacent:
        shuffle_rng = np.random.default_rng(np.random.SeedSequence([seed, dimension, window, 2]))
        targets[:, 0] = shuffle_rng.permutation(targets[:, 0])
    windows = torch.as_tensor(np.concatenate([lag_windows(v, window) for v in values]), dtype=torch.float32)
    order_rng = np.random.default_rng(np.random.SeedSequence([seed, dimension, window, 0]))
    draws = steps * BATCH
    passes = (draws + len(anchors) - 1) // len(anchors)
    order = np.concatenate([np.empty(0, dtype=np.int64),
                            *(order_rng.permutation(len(anchors)) for _ in range(passes))])
    schedule = order[:draws].reshape(steps, BATCH)
    batches, anchor_index, target_index = map(torch.as_tensor, (schedule, anchors, targets))
    labels = torch.zeros(BATCH, dtype=torch.long)
    encoders, diagnostics = {}, []
    for arm in arms:
        k = ARMS.index(arm)
        state = np.random.SeedSequence([seed, dimension, window, 1, k]).generate_state(1)[0]
        generator = torch.Generator().manual_seed(int(state))
        flat = channels if pool_lags else window * channels
        layers = ([_linear(flat, dimension, generator)] if arm == "CONTRAST_LINEAR" else
                  [_linear(flat, HIDDEN, generator), nn.GELU(), _linear(HIDDEN, dimension, generator)])
        pool = (nn.AvgPool2d((window, 1)),) if pool_lags else ()
        net = encoders[arm] = nn.Sequential(*pool, nn.Flatten(), *layers)
        optimizer = torch.optim.Adam(net.parameters(), lr=LR)
        losses = []
        clock = time.perf_counter()
        for batch in batches:
            anchor = _sphere(net, windows[anchor_index[batch]])
            crops = _sphere(net, windows[target_index[batch].flatten()]).view(len(batch), 2, dimension)
            loss = nn.functional.cross_entropy(torch.einsum("bd,bkd->bk", anchor, crops) / TEMPERATURE, labels)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            losses.append(loss.item())
        elapsed = time.perf_counter() - clock
        net.requires_grad_(False)
        with torch.no_grad():
            z = _sphere(net, windows).double().numpy()
        effective, numerical = fit_ranks(z)
        cosine = (z[anchors, None] * z[targets]).sum(axis=-1)
        diagnostics.append(dict(
            arm=arm, dimension=dimension, window=window, adjacent_start=ADJACENT * window,
            distant_start=DISTANT * window, temperature=TEMPERATURE, seed=seed, steps=steps, batch=BATCH, lr=LR,
            hidden=HIDDEN if arm == "CONTRAST_MLP" else 0, parameters=sum(p.numel() for p in net.parameters()),
            fit_segments=len(values), fit_windows=len(windows), fit_pairs=len(anchors), training_seconds=elapsed,
            last_loss=float(np.mean(losses[-LAST:])) if losses else np.nan,
            fit_adjacent_cosine=float(cosine[:, 0].mean()), fit_distant_cosine=float(cosine[:, 1].mean()),
            fit_ranking_accuracy=float((cosine[:, 0] > cosine[:, 1]).mean()),
            effective_rank=effective, numerical_rank=numerical))
    for array in (anchors, targets, schedule):
        array.setflags(write=False)
    return ContrastModel(window, channels, dimension, encoders, anchors, targets, schedule, diagnostics)

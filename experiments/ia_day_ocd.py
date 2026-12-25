"""ocd score components of Chen, Wang and Samworth: Algorithm 1 with the dense and sparse sums of Section 4.1.

Source: High-dimensional, multiscale online changepoint detection, JRSS B 84(1), 234-266 (2022),
doi:10.1111/rssb.12447, arXiv:2003.03668.
Model: rows are N(0, I) before the change, so the caller centers and whitens them; beta is a lower bound on the
Euclidean norm of the mean change in those units and is fixed by design.
Mapping: signed_grid is B then B0, tails is t_b, sums is A_b with axes (path, b, anchor, coordinate), and step is
one pass of the loop. The off-diagonal sums use the whole anchor tail, not the shorter tail of Algorithm 2 (ocd').
Difference: the paper stops when a component reaches its own threshold (>=), chosen for a target patience. Here the
raw components are returned without threshold or stopping; the strict joint finite-epoch cutoff is the runner's.
"""
import math
from types import MappingProxyType

import numpy as np

from experiments.pca_info_direction import _finite

COMPONENTS = ("DIAGONAL", "OFF_DENSE", "OFF_SPARSE")
ACCESS = MappingProxyType(dict(
    rows="CURRENT AND EARLIER ROWS, CENTERED AND WHITENED BY THE CALLER",
    beta="LOWER BOUND ON THE MEAN-CHANGE NORM, COMMON TO A FAMILY AND FIXED BEFORE ALT; NEVER A CELL AMPLITUDE"))


def signed_grid(width, beta):
    """Signed scales b in +/- pairs of decreasing magnitude: B, then the pair B0 in the last two places."""
    levels = np.arange(width.bit_length() + 1)
    magnitudes = beta / np.sqrt(2.0 ** levels * math.log2(2 * width))
    return np.stack([magnitudes, -magnitudes], axis=1).ravel()


class OcdStream:
    """Tail lengths and tail sums of independent paths, updated one row per path at a time."""

    def __init__(self, paths, width, beta):
        beta = float(_finite(beta, "beta", (0,)))
        if paths < 1 or width < 2 or beta <= 0.0:
            raise ValueError(f"need paths >= 1, width >= 2 and beta > 0, got {paths}, {width}, {beta}")
        self.grid, self.hard_threshold = signed_grid(width, beta), math.sqrt(2.0 * math.log(width))
        self.tails = np.zeros((paths, self.grid.size, width))
        self.sums = np.zeros((paths, self.grid.size, width, width))

    def step(self, row):
        """(paths, 3) COMPONENTS after one (paths, width) row; a tail whose log-likelihood is <= 0 restarts empty."""
        row = _finite(row, "row", (2,))
        paths, _, width = self.tails.shape
        if row.shape != (paths, width):
            raise ValueError(f"row must have shape ({paths}, {width}), got {row.shape}")
        b, own = self.grid[:, None], np.arange(width)
        with np.errstate(over="raise", invalid="raise"):
            self.tails += 1.0
            self.sums += row[:, None, None, :]
            diagonal = b * self.sums[:, :, own, own] - 0.5 * b * b * self.tails
            reset = diagonal <= 0.0
            self.tails[reset], self.sums[reset], diagonal[reset] = 0.0, 0.0, 0.0
            tails, sums = self.tails[:, :-2, :, None], self.sums[:, :-2]
            energy = sums * sums / np.maximum(tails, 1.0)
            energy[:, :, own, own] = 0.0
            kept = np.abs(sums) >= self.hard_threshold * np.sqrt(tails)
            scores = diagonal, energy.sum(axis=-1), (energy * kept).sum(axis=-1)
        return np.stack([score.max(axis=(1, 2)) for score in scores], axis=-1)


def ocd_path(rows, beta):
    """(paths, days, 3) COMPONENTS of (paths, days, width) rows; day t reads rows 1..t and state starts empty."""
    rows = _finite(rows, "rows", (3,))
    paths, days, width = rows.shape
    stream = OcdStream(paths, width, beta)
    return np.stack([stream.step(rows[:, day]) for day in range(days)], axis=1)

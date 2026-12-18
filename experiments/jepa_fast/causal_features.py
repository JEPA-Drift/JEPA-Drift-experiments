from dataclasses import dataclass

import numpy as np

DECAY = .94


def past_weights(paths, baseline):
    """Use each path's squared returns strictly before t to compute its weight at t."""
    if paths.ndim != 3 or baseline.shape != paths.shape[-1:] or not np.all(np.isfinite(baseline) & (baseline > 0)):
        raise ValueError("EWMA needs daily paths and positive TRAIN variances")
    state = np.broadcast_to(baseline, (len(paths), paths.shape[-1])).copy()
    weights = np.empty_like(paths, dtype=float)
    for t in range(paths.shape[1]):
        weights[:, t] = np.sqrt(baseline / np.maximum(state, baseline * 1e-8))
        state = DECAY * state + (1 - DECAY) * paths[:, t]**2
    return weights


@dataclass(frozen=True)
class EWMAScale:
    baseline: np.ndarray
    limits: np.ndarray

    @classmethod
    def fit(cls, train, path_length):
        """Fix initial scales and coordinate-wise clipping from normal TRAIN paths."""
        if train.ndim != 2 or path_length < 2 or len(train) % path_length:
            raise ValueError("TRAIN must contain complete equal-length paths")
        path_view = train.reshape(-1, path_length, train.shape[1])
        baseline = (train**2).mean(0)
        history_weights = past_weights(path_view, baseline).reshape(train.shape)
        limits = np.quantile(history_weights, (.01, .99), axis=0)
        return cls(baseline, limits)

    def __call__(self, paths):
        """Normalize each path with its own past and fixed TRAIN bounds."""
        return paths * np.clip(past_weights(paths, self.baseline), *self.limits)

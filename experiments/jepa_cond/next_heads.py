from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from .night_forecasts import GROUPED, SCALE_FLOOR, _groups, _inputs, _smooth, _symmetric
from .temporal import CONTEXT, STATE, _readout_state


DECAY, LOG_LIMIT = .90, 2.


def log_group_factors(innovation, static):
    """Return floored log group factors using innovations strictly before the scored day."""
    e, c, chol = _inputs(innovation, static)
    energy, _, _ = _groups(e, c, chol, GROUPED)
    return np.log(np.maximum(_smooth(energy, DECAY), SCALE_FLOOR))


@dataclass(frozen=True, eq=False)
class HistoryFeatures:
    static: np.ndarray
    mean: np.ndarray
    scale: np.ndarray

    @classmethod
    def fit(cls, innovation_train, static):
        """Fit log-factor means and scales on scored TRAIN days."""
        scored = log_group_factors(innovation_train, static)[:, CONTEXT:]
        if not scored.size or not np.isfinite(scored).all():
            raise ValueError('need finite group factors on TRAIN days after warmup')
        static = np.array(static, dtype=np.float64)
        static.setflags(write=False)
        std = scored.std(axis=(0, 1))
        return cls(static, scored.mean(axis=(0, 1)), np.where(std > 1e-8, std, 1.))

    def transform(self, innovation):
        """Pad the two TRAIN-standardized causal features to the common state width."""
        values = (log_group_factors(innovation, self.static) - self.mean) / self.scale
        return np.concatenate((values, np.zeros((*values.shape[:-1], STATE - values.shape[-1]))), axis=-1)


class SpectralCovariance(nn.Module):
    def __init__(self, static, *, seed):
        super().__init__()
        c = np.asarray(static, dtype=np.float64)
        if c.ndim != 2 or c.shape[0] != c.shape[1] or len(c) < 2 or not _symmetric(c):
            raise ValueError('spectral head needs a finite symmetric TRAIN covariance with at least two axes')
        values, axes = np.linalg.eigh((c + c.T) / 2)
        if values[0] <= 0:
            raise ValueError('spectral head needs a positive TRAIN covariance spectrum')
        self.register_buffer('scales', torch.tensor(values[::-1].copy()).sqrt())
        self.register_buffer('axes', torch.tensor(axes[:, ::-1].copy()))
        self.register_buffer('group', (torch.arange(len(c)) >= len(c) // 2).long())
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(seed)
            self.head = nn.Linear(STATE, 2)
            nn.init.zeros_(self.head.weight)
            nn.init.zeros_(self.head.bias)

    def forward(self, state):
        """Scale the two TRAIN eigengroups through bounded log multipliers."""
        logs = LOG_LIMIT * torch.tanh(self.head(_readout_state(state, self.head)).double())
        loading = self.axes * (self.scales * (logs[:, self.group] / 2).exp()).unsqueeze(-2)
        return loading @ loading.mT

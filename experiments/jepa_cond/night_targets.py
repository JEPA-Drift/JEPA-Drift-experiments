import numpy as np
import torch
from torch import nn

from .night_train import MomentPretext
from .temporal import CONTEXT, STATE, TARGET, history, training_future


FLOOR = 1e-4
CHUNK = 4096


def _tensor(values, device):
    return torch.as_tensor(np.asarray(values, dtype=np.float64), dtype=torch.float64, device=device)


def eligible_windows(n_paths, days):
    """Return every (path, day) whose context and five-day future stay inside one TRAIN path."""
    if n_paths < 1 or days < CONTEXT + TARGET:
        raise ValueError('MOMENT windows need paths covering the context and the target')
    times = np.arange(CONTEXT, days - TARGET + 1, dtype=np.int64)
    return np.repeat(np.arange(n_paths, dtype=np.int64), len(times)), np.tile(times, n_paths)


class MomentTarget:
    """Frozen TRAIN residual, STATIC whitening and standardization of the future log-moment target."""

    def __init__(self, common, raw_train, device='cpu'):
        raw = np.asarray(raw_train, dtype=np.float64)
        p = len(common.covariance)
        if raw.ndim != 3 or raw.shape[-1] != p or not np.isfinite(raw).all():
            raise ValueError('MOMENT statistics need finite raw TRAIN paths')
        device = torch.device(device)
        self.coefficient = _tensor(common.coefficient, device)
        self.intercept = _tensor(common.intercept, device)
        chol = torch.linalg.cholesky(_tensor(common.covariance, device))
        self.whitener = torch.linalg.solve_triangular(chol, torch.eye(p, dtype=torch.float64, device=device),
                                                      upper=False)
        paths = _tensor(raw / common.scale, device)
        ids, times = eligible_windows(len(raw), raw.shape[1])
        parts = []
        for start in range(0, len(ids), CHUNK):
            i = torch.as_tensor(ids[start:start + CHUNK], device=device)
            t = torch.as_tensor(times[start:start + CHUNK], device=device)
            parts.append(self.raw(history(paths, i, t), training_future(paths, i, t, role='TRAIN')))
        values = torch.cat(parts)
        self.windows = len(values)
        self.mean = values.mean(dim=0)
        self.scale = values.std(dim=0, unbiased=False)
        if not torch.isfinite(self.mean).all() or not torch.all(self.scale > 0):
            raise ValueError('MOMENT targets need a finite positive TRAIN scale per coordinate')

    def raw(self, context, future):
        """Return log(1e-4 + mean whitened squared innovation over future days t..t+4) per coordinate."""
        if (context.ndim != 3 or context.shape[1] != CONTEXT
                or future.shape != (len(context), TARGET, context.shape[-1])):
            raise ValueError('MOMENT targets need a full context and a five-day future per window')
        x = future.to(self.whitener)
        lags = torch.cat((context[:, -1:].to(self.whitener), x[:, :-1]), dim=1)
        innovation = x - self.intercept - lags @ self.coefficient
        white = innovation @ self.whitener.mT
        return torch.log(FLOOR + white.square().mean(dim=1))

    def __call__(self, context, future):
        """Return the TRAIN-standardized future log-moment target."""
        return (self.raw(context, future) - self.mean) / self.scale


def moment_builder(data, raw_train):
    """Return a night_train MOMENT builder whose target statistics are fitted once on raw_train."""
    raw = np.asarray(raw_train, dtype=np.float64)
    if (raw.ndim != 3 or len(raw) > len(data.raw) or raw.shape[1] > data.raw.shape[1]
            or not np.array_equal(raw, data.raw[:len(raw), :raw.shape[1]])):
        raise ValueError('MOMENT statistics must use the supplied leading TRAIN prefix')
    target = MomentTarget(data.common, raw, data.device)

    def build(model, rng):
        weight = model.encoder.state.weight
        predictor = nn.Linear(STATE, target.mean.numel(), dtype=weight.dtype, device='cpu')

        def loss(context, future):
            prediction = predictor(model.encoder(context))
            return (prediction - target(context, future).to(prediction.dtype)).square().mean()

        return MomentPretext(predictor, loss, CONTEXT)

    build.target = target
    return build

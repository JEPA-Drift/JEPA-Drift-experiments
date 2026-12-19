from copy import deepcopy

import torch
from torch import nn
from torch.nn import functional as F

from experiments.jepa_fast.train import vicreg


CONTEXT, TARGET, WIDTH, STATE = 32, 5, 32, 16
DILATIONS = (1, 2, 4, 8)


def _indices(paths, path_ids, time_indices, tail):
    ids = torch.as_tensor(path_ids, device=paths.device)
    times = torch.as_tensor(time_indices, device=paths.device)
    if (paths.ndim != 3 or ids.shape != times.shape or ids.ndim != 1 or len(ids) == 0
            or ids.dtype not in (torch.int32, torch.int64) or times.dtype not in (torch.int32, torch.int64)
            or torch.any((ids < 0) | (ids >= len(paths)) | (times < CONTEXT) | (times + tail > paths.shape[1]))):
        raise ValueError('window has invalid integer indices or crosses a trajectory boundary')
    return ids, times


def history(paths, path_ids, time_indices):
    """Gather the preceding 32 observations separately for every trajectory."""
    ids, times = _indices(paths, path_ids, time_indices, 1)
    offsets = torch.arange(-CONTEXT, 0, device=paths.device)
    return paths[ids[:, None], times[:, None] + offsets]


def training_future(paths, path_ids, time_indices, *, role):
    """Gather the next five observations for normal TRAIN or validation only."""
    if role not in ('TRAIN', 'VALID'):
        raise ValueError('future targets are restricted to training and its validation paths')
    ids, times = _indices(paths, path_ids, time_indices, TARGET)
    return paths[ids[:, None], times[:, None] + torch.arange(TARGET, device=paths.device)]


def _readout_state(state, head):
    if (not isinstance(state, torch.Tensor) or state.ndim != 2 or state.shape[1] != STATE
            or not len(state) or not state.is_floating_point()):
        raise ValueError('readout requires a nonempty floating (batch, 16) state')
    state = state.to(device=head.weight.device, dtype=head.weight.dtype)
    if not torch.isfinite(state).all():
        raise ValueError('readout state must be finite in the head dtype')
    return state


class _Encoder(nn.Module):
    def __init__(self, p):
        super().__init__()
        self.input = nn.Conv1d(2 * p, WIDTH, kernel_size=1)
        self.layers = nn.ModuleList(nn.Conv1d(WIDTH, WIDTH, kernel_size=3, dilation=dilation) for dilation in DILATIONS)
        self.state = nn.Linear(2 * WIDTH, STATE)
        self.clipped = None

    def forward(self, sequence):
        if sequence.ndim != 3 or sequence.shape[1] < 1 or not torch.isfinite(sequence).all():
            raise ValueError('encoder requires finite, nonempty trajectory windows')
        self.clipped = (sequence.abs() > 10).sum()
        x = sequence.clamp(-10, 10).to(self.input.weight.dtype)
        channels = torch.cat((x, x.square() - 1), dim=-1)
        hidden = self.input(channels.transpose(1, 2))
        for layer, dilation in zip(self.layers, DILATIONS, strict=True):
            hidden = hidden + F.gelu(layer(F.pad(hidden, (2 * dilation, 0))))
        return self.state(torch.cat((hidden.mean(dim=-1), hidden[..., -1]), dim=-1))


class TemporalCovariance(nn.Module):
    def __init__(self, variance, factor_axes, *, seed):
        super().__init__()
        v = torch.as_tensor(variance, dtype=torch.float64)
        q = torch.as_tensor(factor_axes, dtype=torch.float64)
        if (v.ndim != 1 or q.shape != (len(v), 5) or not torch.isfinite(v).all() or torch.any(v <= 0)
                or not torch.allclose(q.mT @ q, torch.eye(5, dtype=q.dtype, device=q.device), atol=1e-10, rtol=1e-10)):
            raise ValueError('head requires positive TRAIN variances and five orthonormal TRAIN axes')
        self.register_buffer('factor_axes', q)
        self.register_buffer('floor', v * 1e-8)
        with torch.random.fork_rng(devices=[]):
            torch.random.default_generator.manual_seed(seed)
            self.encoder = _Encoder(len(v))
            self.head = nn.Linear(STATE, len(v) + 5)
            nn.init.zeros_(self.head.weight)
            nn.init.zeros_(self.head.bias)
            self.predictor = nn.Sequential(nn.Linear(STATE, 64), nn.GELU(), nn.Linear(64, STATE))
        self.teacher = deepcopy(self.encoder).requires_grad_(False)
        self.floored = None

    def forward(self, context, baseline):
        """Apply bounded marginal and rank-five corrections to a past-only SPD forecast."""
        if context.shape[1] != CONTEXT or baseline.shape != (len(context), len(self.floor), len(self.floor)):
            raise ValueError('inference requires a complete history and matching baseline covariance')
        return self._readout(self.encoder(context), baseline)

    def readout(self, state, baseline):
        """Apply the historical corrections to an external state and its matching baseline."""
        state = _readout_state(state, self.head)
        if not isinstance(baseline, torch.Tensor) or baseline.shape != (len(state), len(self.floor), len(self.floor)):
            raise ValueError('readout requires a matching (batch, p, p) baseline tensor')
        return self._readout(state, baseline)

    def bounded_correction(self, state):
        """Return the bounded marginal and rank-five corrections for an encoded state."""
        return .5 * torch.tanh(self.head(state).double())

    def _readout(self, state, baseline, correction=None):
        if correction is None:
            correction = self.bounded_correction(state)
        marginal, factor = correction.split((len(self.floor), 5), dim=-1)
        covariance = baseline.to(dtype=torch.float64, device=state.device)
        if not torch.isfinite(covariance).all() or not torch.allclose(covariance, covariance.mT, atol=1e-12, rtol=1e-10):
            raise ValueError('baseline must be a finite symmetric covariance')
        floor = (self.floor - covariance.diagonal(dim1=-1, dim2=-2)).clamp_min(0)
        self.floored = (floor > 0).sum()
        baseline = covariance + torch.diag_embed(floor)
        chol, status = torch.linalg.cholesky_ex(baseline)
        if torch.any(status):
            raise ValueError('baseline covariance failed the positive definite check')
        whitened_axes = chol @ self.factor_axes
        corrected = baseline + (whitened_axes * factor.expm1().unsqueeze(1)) @ whitened_axes.mT
        scale = (marginal / 2).exp()
        return corrected * scale.unsqueeze(-1) * scale.unsqueeze(-2)

    @torch.no_grad()
    def even_teacher(self, future):
        """Encode a stopped-gradient even target on the next five TRAIN observations."""
        if future.shape[1] != TARGET:
            raise ValueError('the teacher expects a complete five-day target')
        positive, negative = self.teacher(torch.cat((future, -future), dim=0)).chunk(2)
        return (positive + negative) / 2

    def pretrain_loss(self, context, future, anchor):
        """Compare a past-only prediction with a fixed-scale even EMA target."""
        if (context.shape[1] != CONTEXT or len(context) != len(future) or anchor.shape != (STATE,)
                or not torch.isfinite(anchor).all() or torch.any(anchor <= 0)):
            raise ValueError('invalid pretraining context, target or TRAIN anchor')
        state = self.encoder(context)
        positive, negative = self.encoder(torch.cat((future, -future), dim=0)).chunk(2)
        even = (positive + negative) / 2
        target = self.even_teacher(future) / anchor
        prediction = self.predictor(state / anchor)
        return (prediction - target).square().mean() + (vicreg(state / anchor) + vicreg(even / anchor)) / 2

    @torch.no_grad()
    def ema_update(self, beta):
        """Move target encoder parameters towards their online counterparts."""
        if not 0 <= beta <= 1:
            raise ValueError('EMA decay must be in [0,1]')
        torch._foreach_lerp_(list(self.teacher.parameters()), list(self.encoder.parameters()), 1 - beta)


def qml_loss(covariance, innovation):
    """Evaluate Gaussian covariance quasi-likelihood through triangular solves."""
    if covariance.shape != (*innovation.shape, innovation.shape[-1]) or not torch.isfinite(innovation).all():
        raise ValueError('invalid QML covariance or centered innovation shape')
    chol, status = torch.linalg.cholesky_ex(covariance.double())
    if torch.any(status):
        raise ValueError('QML covariance must be finite and positive definite')
    score = torch.linalg.solve_triangular(chol, innovation.double().unsqueeze(-1), upper=False)
    return (chol.diagonal(dim1=-1, dim2=-2).log().sum(dim=-1) + score.square().sum(dim=(-1, -2)) / 2).mean()

"""Matched masked-night encoders over a declared number of independent numeric columns."""
import copy

import numpy as np
import torch
from torch import nn

from experiments.masked_night_data import OBS_DIM, _integer
from experiments.masked_night_jepa import (
    FeatureEncoder, MaskedJEPA, _blocks, _linear, _Predictor)
from experiments.masked_night_reconstruction import MaskedReconstruction
from experiments.masked_night_tokens import ColumnMask, ColumnTokenizer, _column_index


def _count(n_columns):
    return _integer("n_columns", n_columns, 2, OBS_DIM + 1)


def _checked_index(name, columns, n_columns):
    index = _column_index(name, columns)
    if index.max() >= n_columns:
        raise ValueError(f"{name} must lie in [0, {n_columns}), got {index.tolist()}")
    return index


def sample_input_mask(n_columns, n_target, rng):
    """One group-free ColumnMask with n_target targets from an injected NumPy Generator."""
    if not isinstance(rng, np.random.Generator):
        raise ValueError(f"rng must be a numpy Generator, got {type(rng).__name__}")
    n_columns = _count(n_columns)
    n_target = _integer("n_target", n_target, 1, n_columns)
    order = rng.permutation(n_columns).astype(np.int64)
    context, target = np.sort(order[n_target:]), np.sort(order[:n_target])
    context.setflags(write=False)
    target.setflags(write=False)
    return ColumnMask(context, target, None)


class InputTokenizer(ColumnTokenizer):
    """ColumnTokenizer with one identity vector for each of n_columns ordered inputs."""

    def __init__(self, n_columns, width, generator):
        nn.Module.__init__(self)
        self.n_columns = _count(n_columns)
        self.width = _integer("width", width, 1, 2 ** 31)
        if not isinstance(generator, torch.Generator) or generator.device.type != "cpu":
            raise ValueError(f"generator must be a CPU torch.Generator, got {generator!r}")
        weight = torch.empty(self.width, 2, device="cpu")
        bias = torch.empty(self.width, device="cpu")
        identity = torch.empty(self.n_columns, self.width, device="cpu")
        bound = 2 ** -0.5
        weight.uniform_(-bound, bound, generator=generator)
        bias.uniform_(-bound, bound, generator=generator)
        identity.normal_(generator=generator)
        self.observation = nn.ParameterDict(
            [("weight", nn.Parameter(weight)), ("bias", nn.Parameter(bias))])
        self.identity = nn.Embedding.from_pretrained(identity, freeze=False)

    def _index(self, columns):
        index = _checked_index("columns", columns, self.n_columns)
        return torch.as_tensor(index, device=self.identity.weight.device)

    def forward(self, values, missing, columns):
        """Tokens (..., k, width) computed after gathering the selected columns only."""
        if values.shape[-1:] != (self.n_columns,) or values.shape != missing.shape:
            raise ValueError(f"values and missing must both have shape (..., {self.n_columns})")
        if missing.dtype != torch.bool:
            raise ValueError(f"missing must be boolean, got {missing.dtype}")
        index = self._index(columns)
        values, missing = values.index_select(-1, index), missing.index_select(-1, index)
        values = values.masked_fill(missing, 0.0)
        features = torch.stack([values, missing.to(values.dtype)], dim=-1)
        observed = nn.functional.linear(
            features, self.observation["weight"], self.observation["bias"])
        return observed + self.identity(index)


class InputEncoder(FeatureEncoder):
    """FeatureEncoder over n_columns inputs, also the frozen-random extraction path."""

    def __init__(self, generator, *, n_columns, width, latent, depth, heads, use_reg=True):
        nn.Module.__init__(self)
        latent = _integer("latent", latent, 1, 2 ** 31)
        self.tokenizer = InputTokenizer(n_columns, width, generator)
        width = self.tokenizer.width
        reg = torch.empty(1, 1, width, device="cpu").normal_(generator=generator)
        self.reg = nn.Parameter(reg) if use_reg else None
        self.blocks = _blocks(width, depth, heads, generator)
        self.projection = _linear(width, latent, generator)

    def forward(self, values, missing, columns):
        """Latents (batch, k, latent) from the selected columns only, in columns order."""
        if values.ndim != 2:
            raise ValueError(f"values must have shape (batch, {self.tokenizer.n_columns}), "
                             f"got {tuple(values.shape)}")
        return super().forward(values, missing, columns)

    def encode(self, values, missing):
        """Fixed mean (batch, latent) over the latents of all n_columns inputs."""
        return self(values, missing, np.arange(self.tokenizer.n_columns)).mean(dim=1)


class InputJEPA(MaskedJEPA):
    """MaskedJEPA over n_columns inputs."""

    def __init__(self, generator, *, n_columns, width, latent, depth, heads,
                 predictor_width, use_reg=True):
        nn.Module.__init__(self)
        self.online = InputEncoder(
            generator, n_columns=n_columns, width=width, latent=latent, depth=depth,
            heads=heads, use_reg=use_reg)
        self.predictor = _Predictor(width, latent, predictor_width, heads, generator)
        self.teacher = copy.deepcopy(self.online).requires_grad_(False)

    def forward(self, values, missing, mask):
        """Predicted and detached teacher latents, each (batch, n_target, latent)."""
        n_columns = self.online.tokenizer.n_columns
        context = _checked_index("context", mask.context, n_columns)
        target = _checked_index("target", mask.target, n_columns)
        if np.intersect1d(context, target).size:
            raise ValueError("context and target columns must be disjoint")
        latents = self.online(values, missing, context)
        prediction = self.predictor(latents, self.online.tokenizer.column_identity(target))
        with torch.no_grad():
            full_row = self.teacher(values, missing, np.arange(n_columns))
            selected = full_row[:, torch.as_tensor(target, device=full_row.device)]
        return prediction, selected


class InputReconstruction(MaskedReconstruction):
    """MaskedReconstruction over n_columns inputs."""

    def __init__(self, generator, *, n_columns, width, latent, depth, heads,
                 predictor_width, use_reg=True):
        nn.Module.__init__(self)
        self.online = InputEncoder(
            generator, n_columns=n_columns, width=width, latent=latent, depth=depth,
            heads=heads, use_reg=use_reg)
        self.predictor = _Predictor(width, latent, predictor_width, heads, generator)
        self.value_head = _linear(latent, 1, generator)

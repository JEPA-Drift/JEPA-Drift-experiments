"""M0 shared tokenization and column masks for the masked-night experiments.

Shapes, with D = OBS_DIM, t target columns, k selected columns and any leading shape (...):
fit_normalizer(x, role) -> Normalizer: x (n, D), NaN is missing, role must be PRETRAIN.
Normalizer.normalize(x) -> (values, missing): (..., D) to float32 and bool, both (..., D).
sample_mask(config, rng) -> ColumnMask: context (D - t,) and target (t,), sorted int64.
ColumnTokenizer(width, generator)(values, missing, columns) -> (..., k, width), in columns order.
ColumnTokenizer.column_identity(columns) -> (k, width), value-free target queries.
generator is an injected CPU torch.Generator and the only source of initial parameters.

Normalization: moments come from observed PRETRAIN entries and are NumPy constants, not
parameters. The role is the caller's declaration; an array carries no provenance to check.
A column whose spread is at most CONSTANT_RTOL times its peak magnitude is constant and gets
CONSTANT_SCALE. Missing entries normalize to 0, told apart from an observed mean by missing.

Masks: n_grouped_target columns come from the declared groups and n_private_target from the
private columns, which belong to no group and are drawn singly in both modes. The context is
every other column. WHOLE_GROUPS takes n_grouped_target / group size complete groups;
RANDOM_COLUMNS draws the same number of grouped columns singly. Swapping only the mode thus
keeps target, private and context counts, and each column's target probability, equal.
Private columns are targets only when n_private_target > 0.

Invalid configurations raise ValueError and are never repaired: infeasible counts, an empty
target or context, empty groups, and metadata that is out of range or does not declare
every column exactly once. WHOLE_GROUPS also needs equal group sizes that divide the count.

Reconstruction and JEPA take metadata only from ColumnMask and column_identity. Context
tokens come from tokenizer(values, missing, mask.context), which gathers before computing.
"""
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from experiments.masked_night_data import (
    GROUPS, OBS_DIM, PRETRAIN, PRIVATE_COLUMNS, _integer)

RANDOM_COLUMNS, WHOLE_GROUPS = "RANDOM_COLUMNS", "WHOLE_GROUPS"
MASK_MODES = (RANDOM_COLUMNS, WHOLE_GROUPS)
CONSTANT_SCALE, CONSTANT_RTOL = 1.0, 1e-12


def _observations(x):
    x = np.asarray(x, dtype=np.float64)
    if x.shape[-1:] != (OBS_DIM,):
        raise ValueError(f"x must have {OBS_DIM} columns, got shape {x.shape}")
    if np.isinf(x).any():
        raise ValueError("x has infinite entries; only NaN denotes missing input")
    return x


def _column_index(name, columns):
    index = np.asarray(columns)
    if index.ndim != 1 or index.size == 0 or index.dtype.kind not in "iu":
        raise ValueError(f"{name} must be a nonempty vector of integer columns")
    if index.min() < 0 or index.max() >= OBS_DIM:
        raise ValueError(f"{name} must lie in [0, {OBS_DIM}), got {index.tolist()}")
    if np.unique(index).size != index.size:
        raise ValueError(f"{name} must not repeat columns, got {index.tolist()}")
    return index.astype(np.int64)


@dataclass(frozen=True, eq=False)
class Normalizer:
    """Frozen per-column mean and scale, each a read-only float64 (64,) vector."""
    mean: np.ndarray
    scale: np.ndarray

    def __post_init__(self):
        for name in ("mean", "scale"):
            moment = np.array(getattr(self, name), dtype=np.float64)
            if moment.shape != (OBS_DIM,) or not np.isfinite(moment).all():
                raise ValueError(f"{name} must be a finite ({OBS_DIM},) vector")
            moment.setflags(write=False)
            object.__setattr__(self, name, moment)
        if (self.scale <= 0).any():
            raise ValueError("scale must be positive")

    def normalize(self, x):
        """Float32 values with 0 at missing entries, and the boolean missing indicator."""
        x = _observations(x)
        missing = np.isnan(x)
        with np.errstate(over="ignore"):
            centered = np.where(missing, self.mean, x) - self.mean
            values = (centered / self.scale).astype(np.float32)
        if not np.isfinite(values).all():
            raise ValueError("normalized values overflow float32")
        return values, missing


def fit_normalizer(x, role):
    """Normalizer from the observed entries of PRETRAIN rows, (n, 64)."""
    if role != PRETRAIN:
        raise ValueError(f"the normalizer is fitted on {PRETRAIN} only, got role {role!r}")
    x = _observations(x)
    if x.ndim != 2:
        raise ValueError(f"x must be a matrix of rows, got shape {x.shape}")
    unobserved = np.flatnonzero(np.isnan(x).all(axis=0))
    if unobserved.size:
        raise ValueError(f"no observed {PRETRAIN} values in columns {unobserved.tolist()}")
    with np.errstate(over="ignore", invalid="ignore"):
        mean, spread = np.nanmean(x, axis=0), np.nanstd(x, axis=0)
    constant = spread <= CONSTANT_RTOL * np.nanmax(np.abs(x), axis=0)
    return Normalizer(mean, np.where(constant, CONSTANT_SCALE, spread))


@dataclass(frozen=True)
class MaskConfig:
    """Mask mode, target counts and column metadata; fixes every mask cardinality."""
    mode: str
    n_grouped_target: int
    n_private_target: int
    groups: tuple = GROUPS
    private_columns: tuple = PRIVATE_COLUMNS

    def __post_init__(self):
        if self.mode not in MASK_MODES:
            raise ValueError(f"unknown mask mode {self.mode!r}, expected one of {MASK_MODES}")
        groups = tuple(tuple(_column_index(f"group {i}", group).tolist())
                       for i, group in enumerate(self.groups))
        private = tuple(_column_index("private_columns", self.private_columns).tolist())
        grouped = [column for group in groups for column in group]
        if not groups or sorted([*grouped, *private]) != list(range(OBS_DIM)):
            raise ValueError(f"metadata must declare groups and cover {OBS_DIM} columns once")
        n_grouped = _integer("n_grouped_target", self.n_grouped_target, 0, len(grouped) + 1)
        n_private = _integer("n_private_target", self.n_private_target, 0, len(private) + 1)
        if not 0 < n_grouped + n_private < OBS_DIM:
            raise ValueError("target and context must both be nonempty")
        # ponytail: equal group sizes only, so a whole-group count fixes the cardinality.
        if self.mode == WHOLE_GROUPS:
            if len({len(group) for group in groups}) != 1:
                raise ValueError("WHOLE_GROUPS needs groups of equal size")
            if n_grouped % len(groups[0]):
                raise ValueError(f"n_grouped_target must be a multiple of {len(groups[0])}")
        object.__setattr__(self, "n_grouped_target", n_grouped)
        object.__setattr__(self, "n_private_target", n_private)
        object.__setattr__(self, "groups", groups)
        object.__setattr__(self, "private_columns", private)

    @property
    def n_target(self):
        """Number of target columns."""
        return self.n_grouped_target + self.n_private_target

    @property
    def n_context(self):
        """Number of context columns."""
        return OBS_DIM - self.n_target


@dataclass(frozen=True, eq=False)
class ColumnMask:
    """Sorted, disjoint, read-only context and target columns with their configuration."""
    context: np.ndarray
    target: np.ndarray
    config: MaskConfig


def sample_mask(config, rng):
    """One ColumnMask from an injected NumPy Generator; input values are never seen."""
    if not isinstance(rng, np.random.Generator):
        raise ValueError(f"rng must be a numpy Generator, got {type(rng).__name__}")
    if config.mode == WHOLE_GROUPS:
        groups = rng.permutation(np.array(config.groups))
        grouped = groups[:config.n_grouped_target // groups.shape[1]].ravel()
    else:
        grouped = rng.permutation(np.concatenate(config.groups))[:config.n_grouped_target]
    private = rng.permutation(np.array(config.private_columns))[:config.n_private_target]
    target = np.sort(np.concatenate([grouped, private])).astype(np.int64)
    context = np.setdiff1d(np.arange(OBS_DIM, dtype=np.int64), target)
    context.setflags(write=False)
    target.setflags(write=False)
    return ColumnMask(context, target, config)


class ColumnTokenizer(nn.Module):
    """Shared value and missingness projection plus a learned identity vector per column."""

    def __init__(self, width, generator):
        super().__init__()
        self.width = _integer("width", width, 1, 2 ** 31)
        if not isinstance(generator, torch.Generator) or generator.device.type != "cpu":
            raise ValueError(f"generator must be a CPU torch.Generator, got {generator!r}")
        weight = torch.empty(self.width, 2, device="cpu")
        bias = torch.empty(self.width, device="cpu")
        identity = torch.empty(OBS_DIM, self.width, device="cpu")
        bound = 2 ** -0.5
        weight.uniform_(-bound, bound, generator=generator)
        bias.uniform_(-bound, bound, generator=generator)
        identity.normal_(generator=generator)
        self.observation = nn.ParameterDict(
            [("weight", nn.Parameter(weight)), ("bias", nn.Parameter(bias))])
        self.identity = nn.Embedding.from_pretrained(identity, freeze=False)

    def _index(self, columns):
        index = _column_index("columns", columns)
        return torch.as_tensor(index, device=self.identity.weight.device)

    def column_identity(self, columns):
        """Identity vectors (k, width) of the selected columns, without any input value."""
        return self.identity(self._index(columns))

    def forward(self, values, missing, columns):
        """Tokens (..., k, width) computed after gathering the selected columns only."""
        if values.shape[-1:] != (OBS_DIM,) or values.shape != missing.shape:
            raise ValueError(f"values and missing must both have shape (..., {OBS_DIM})")
        if missing.dtype != torch.bool:
            raise ValueError(f"missing must be boolean, got {missing.dtype}")
        # ponytail: one mask per call; gather (batch, k) indices if rows need their own masks.
        index = self._index(columns)
        values, missing = values.index_select(-1, index), missing.index_select(-1, index)
        values = values.masked_fill(missing, 0.0)
        features = torch.stack([values, missing.to(values.dtype)], dim=-1)
        observed = nn.functional.linear(
            features, self.observation["weight"], self.observation["bias"])
        return observed + self.identity(index)

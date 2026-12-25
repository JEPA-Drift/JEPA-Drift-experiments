"""J0 EMA masked-feature JEPA for the masked-night experiments, in T-JEPA target order.

Shapes, with b rows, D = OBS_DIM, k selected columns and latent width d:
MaskedJEPA(generator, identity_bias=0.0, *, width=64, latent=8, depth=2, heads=4,
           predictor_width=32, use_reg=True)
MaskedJEPA.forward(values, missing, mask) -> (prediction, target), both (b, n_target, d).
MaskedJEPA.encode(values, missing) -> (b, d), the mean of the online full-row latents.
MaskedJEPA.ema_step(momentum) -> None, the only teacher update; call it after optimizer.step().
FeatureEncoder(generator, *, width=64, latent=8, depth=2, heads=4, use_reg=True)
FeatureEncoder.forward(values, missing, columns) -> (b, k, d), in columns order.
FeatureEncoder.encode(values, missing) -> (b, d), the extraction shared with reconstruction.
values (b, D) and boolean missing (b, D) come from Normalizer.normalize; mask is a ColumnMask.

Target order (Thimonier et al., ICLR 2025, section 3 and Appendix H): the online tokenizer
gathers the context columns before embedding, so hidden values and missingness never enter.
The teacher encodes all D feature tokens and only then selects the targets. Predictor queries
are projected online column identities. REG joins the attention sequence of both encoders and
is dropped before projection, so predictor inputs, targets, pooling and encode exclude it.

Adaptations: a small numeric tokenizer shared by all columns, one mask pair per batch, a
one-block predictor, and a per-token projection to d = 8 latents trained through the predictor.

Initialization: generator is an injected CPU torch.Generator and the only random source.
Weight matrices are uniform within 1 / sqrt(fan_in) as in M0, biases are 0 and LayerNorm
weights are 1. REG is drawn even when unused, so REG on and off share all other parameters.
The online encoder is drawn first, so FeatureEncoder replays it from an equal generator state.

The teacher is a frozen deep copy, so optimizers must filter parameters by requires_grad.

identity_bias is added to the diagonal of the predictor attention logits. It is fixed, untrained
and absent from the state. It is not keyword-only, so the E0 ARCHITECTURE and recipe digests,
which are read from the keyword defaults, do not change.
"""
import copy

import numpy as np
import torch
from torch import nn

from experiments.masked_night_data import OBS_DIM, _integer
from experiments.masked_night_tokens import ColumnTokenizer, _column_index

ALL_COLUMNS = tuple(range(OBS_DIM))
FEEDFORWARD_RATIO, PREDICTOR_DEPTH = 4, 1


def _materialize(module, generator):
    module.to_empty(device="cpu")
    with torch.no_grad():
        for name, parameter in module.named_parameters():
            if parameter.ndim > 1:
                bound = parameter.shape[1] ** -0.5
                parameter.uniform_(-bound, bound, generator=generator)
            else:
                parameter.fill_(float(name.endswith("weight")))
    return module


def _linear(n_in, n_out, generator):
    return _materialize(nn.Linear(n_in, n_out, device="meta"), generator)


def _blocks(width, depth, heads, generator):
    depth = _integer("depth", depth, 1, 2 ** 31)
    heads = _integer("heads", heads, 1, 2 ** 31)
    if width % heads:
        raise ValueError(f"heads must divide the width, got {heads} and {width}")
    layer = nn.TransformerEncoderLayer(
        width, heads, FEEDFORWARD_RATIO * width, dropout=0.0, activation="gelu",
        batch_first=True, norm_first=True, device="meta")
    norm = nn.LayerNorm(width, device="meta")
    blocks = nn.TransformerEncoder(layer, depth, norm=norm, enable_nested_tensor=False)
    return _materialize(blocks, generator)


class FeatureEncoder(nn.Module):
    """Pre-norm transformer over column tokens with one latent vector per selected column."""

    def __init__(self, generator, *, width=64, latent=8, depth=2, heads=4, use_reg=True):
        super().__init__()
        latent = _integer("latent", latent, 1, 2 ** 31)
        self.tokenizer = ColumnTokenizer(width, generator)
        width = self.tokenizer.width
        reg = torch.empty(1, 1, width, device="cpu").normal_(generator=generator)
        self.reg = nn.Parameter(reg) if use_reg else None
        self.blocks = _blocks(width, depth, heads, generator)
        self.projection = _linear(width, latent, generator)

    def forward(self, values, missing, columns):
        """Latents (batch, k, latent) from the selected columns only, with REG discarded."""
        if values.ndim != 2:
            raise ValueError(f"values must have shape (batch, {OBS_DIM}), got {values.shape}")
        tokens = self.tokenizer(values, missing, columns)
        n_columns = tokens.shape[1]
        if self.reg is not None:
            tokens = torch.cat([self.reg.expand(len(tokens), -1, -1), tokens], dim=1)
        return self.projection(self.blocks(tokens)[:, -n_columns:])

    def encode(self, values, missing):
        """Fixed mean (batch, latent) over the latents of all columns."""
        return self(values, missing, ALL_COLUMNS).mean(dim=1)


class _Predictor(nn.Module):
    def __init__(self, width, latent, hidden, heads, generator, identity_bias=0.0):
        super().__init__()
        hidden = _integer("predictor_width", hidden, 1, 2 ** 31)
        self.context = _linear(latent, hidden, generator)
        self.query = _linear(width, hidden, generator)
        self.blocks = _blocks(hidden, PREDICTOR_DEPTH, heads, generator)
        self.output = _linear(hidden, latent, generator)
        self.identity_bias = float(identity_bias)

    def _biased(self, tokens):
        """Every block with identity_bias added to the diagonal attention logits."""
        # ponytail: explicit blocks, since the encoder fast path need not add a float mask.
        bias = self.identity_bias * tokens.new_ones(tokens.shape[1]).diag()
        for layer in self.blocks.layers:
            x = layer.norm1(tokens)
            tokens = tokens + layer.self_attn(x, x, x, attn_mask=bias, need_weights=False)[0]
            x = layer.linear1(layer.norm2(tokens))
            tokens = tokens + layer.linear2(layer.activation(x))
        return self.blocks.norm(tokens)

    def forward(self, latents, identities):
        queries = self.query(identities).expand(len(latents), -1, -1)
        tokens = torch.cat([self.context(latents), queries], dim=1)
        hidden = self._biased(tokens) if self.identity_bias else self.blocks(tokens)
        return self.output(hidden[:, -len(identities):])


class MaskedJEPA(nn.Module):
    """Online context encoder and predictor regressing latents of an EMA full-row teacher."""

    def __init__(self, generator, identity_bias=0.0, *, width=64, latent=8, depth=2,
                 heads=4, predictor_width=32, use_reg=True):
        super().__init__()
        self.online = FeatureEncoder(
            generator, width=width, latent=latent, depth=depth, heads=heads, use_reg=use_reg)
        self.predictor = _Predictor(
            width, latent, predictor_width, heads, generator, identity_bias)
        self.teacher = copy.deepcopy(self.online).requires_grad_(False)

    def forward(self, values, missing, mask):
        """Predicted and detached teacher latents, each (batch, n_target, latent)."""
        context = _column_index("context", mask.context)
        target = _column_index("target", mask.target)
        if np.intersect1d(context, target).size:
            raise ValueError("context and target columns must be disjoint")
        latents = self.online(values, missing, context)
        prediction = self.predictor(latents, self.online.tokenizer.column_identity(target))
        with torch.no_grad():
            full_row = self.teacher(values, missing, ALL_COLUMNS)
            selected = full_row[:, torch.as_tensor(target, device=full_row.device)]
        return prediction, selected

    def encode(self, values, missing):
        """Online downstream representation (batch, latent), the mean over all columns."""
        return self.online.encode(values, missing)

    @torch.no_grad()
    def ema_step(self, momentum):
        """Teacher = momentum * teacher + (1 - momentum) * online; call after optimizer.step()."""
        if not 0.0 <= momentum <= 1.0:
            raise ValueError(f"momentum must lie in [0, 1], got {momentum!r}")
        for teacher, online in zip(self.teacher.parameters(), self.online.parameters()):
            teacher.mul_(momentum).add_(online, alpha=1.0 - momentum)

import copy
import math

import torch
import torch.nn.functional as F
from torch import nn

RECIPES = ("T_MEAN", "T_QUERY", "T_QUERY_FP32")
HEADS = 4
QUERIES = 4


def heads(x):
    return x.unflatten(-1, (HEADS, -1)).transpose(1, 2)


def merge(x):
    return x.transpose(1, 2).flatten(2)


def key_mask(visible):
    if visible is None:
        return None
    padded = F.pad(visible, (0, -visible.shape[-1] % 8))
    return padded[:, None, None, :visible.shape[-1]]


class Block(nn.Module):
    def __init__(self, h):
        super().__init__()
        self.q_norm = nn.LayerNorm(h)
        self.ff_norm = nn.LayerNorm(h)
        self.qkv = nn.Linear(h, 3 * h)
        self.out = nn.Linear(h, h)
        self.ff = nn.Sequential(nn.Linear(h, 4 * h), nn.GELU(), nn.Linear(4 * h, h))

    def forward(self, tokens, mask):
        q, k, v = map(heads, self.qkv(self.q_norm(tokens)).chunk(3, -1))
        tokens = tokens + self.out(merge(F.scaled_dot_product_attention(q, k, v, attn_mask=mask)))
        return tokens + self.ff(self.ff_norm(tokens))


class TokenEncoder(nn.Module):
    def __init__(self, h, depth):
        super().__init__()
        self.embedding = nn.Sequential(nn.Linear(5, h), nn.GELU(), nn.Linear(h, h))
        self.blocks = nn.ModuleList(Block(h) for _ in range(depth))

    def forward(self, x, ids, mask=None):
        tokens = self.embedding(torch.cat((x[..., None], ids.expand(len(x), -1, -1)), dim=-1))
        for block in self.blocks:
            tokens = block(tokens, mask)
        return tokens


class Attention(nn.Module):
    def __init__(self, recipe, p, d, h=32, depth=1):
        super().__init__()
        if recipe not in RECIPES or not 1 <= d < p or h < HEADS or h % HEADS or depth < 1:
            raise ValueError(f"invalid attention configuration: {(recipe, p, d, h, depth)}")
        angle = 2 * math.pi * torch.arange(p) / p
        self.register_buffer("ids", torch.stack((angle.sin(), angle.cos(), (2 * angle).sin(), (2 * angle).cos()), dim=-1))
        self.online = TokenEncoder(h, depth)
        self.target = copy.deepcopy(self.online).requires_grad_(False)
        self.predictor = nn.Sequential(nn.Linear(d + 4, 2 * h), nn.GELU(), nn.Linear(2 * h, h))
        self.query_mode = recipe.startswith("T_QUERY")
        if self.query_mode:
            self.query = nn.Parameter(.02 * torch.randn(1, QUERIES, h))
            self.pool_kv = nn.Linear(h, 2 * h)
        self.readout = nn.Linear(h * (QUERIES if self.query_mode else 1), d)

    def _pool(self, tokens, visible=None, mask=None):
        if self.query_mode:
            k, v = map(heads, self.pool_kv(tokens).chunk(2, -1))
            q = heads(self.query.expand(len(tokens), -1, -1)).to(k.dtype)
            return merge(F.scaled_dot_product_attention(q, k, v, attn_mask=mask)).flatten(1)
        if visible is None:
            return tokens.mean(1)
        return tokens.masked_fill(~visible[..., None], 0).sum(1) / visible.sum(1, keepdim=True)

    def encode_full(self, residual):
        """Apply the full-day online encoder and take its odd part."""
        with torch.autocast(residual.device.type, enabled=False):
            x = residual.to(self.readout.weight.dtype)
            plus, minus = self._pool(self.online(torch.cat((x, -x)), self.ids)).chunk(2)
            return F.linear((plus - minus) * .5, self.readout.weight)

    def context(self, residual, mask):
        """Pool visible tokens after replacing hidden values before embedding."""
        visible = (~mask).expand_as(residual)
        keys = key_mask(visible)
        return self.readout(self._pool(self.online(residual.masked_fill(mask, 0), self.ids, keys), visible, keys))

    def targets(self, residual, mask):
        """Produce full-day EMA tokens with the caller's visible-only neutralization."""
        return self.target(residual, self.ids)

    def online_targets(self, residual, mask):
        """Produce full-day online tokens for the auxiliary regularizer."""
        return self.online(residual, self.ids)

    def predict(self, latent, mask):
        """Predict target tokens from the d-vector and each asset's fixed ID."""
        z = latent[:, None, :].expand(-1, len(self.ids), -1)
        ids = self.ids.expand(len(latent), -1, -1).to(latent.dtype)
        return self.predictor(torch.cat((z, ids), dim=-1))

    @torch.no_grad()
    def ema_update(self, beta):
        """Update the teacher token backbone after the optimizer step."""
        torch._foreach_lerp_(list(self.target.parameters()), list(self.online.parameters()), 1 - beta)

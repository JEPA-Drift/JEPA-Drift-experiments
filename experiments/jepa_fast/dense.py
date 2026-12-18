import copy

import torch
from torch import nn

RECIPES = ("L_ADD", "L_GATE", "L_ANALYTIC", "RMLP_ADD", "RMLP_GATE")


class OddRMLP(nn.Module):
    def __init__(self, p, d, h):
        super().__init__()
        self.skip = nn.Linear(p, d, bias=False)
        self.inner = nn.Linear(p, h, bias=False)
        self.outer = nn.Linear(h, d, bias=False)
        with torch.no_grad():
            self.outer.weight.mul_(0.1)

    def forward(self, x):
        return self.skip(x) + self.outer(torch.tanh(self.inner(x)))


class Predictor(nn.Module):
    def __init__(self, p, d, gate):
        super().__init__()
        self.residual = nn.Linear(d, d, bias=False)
        self.offset = nn.Linear(p, d, bias=False)
        nn.init.zeros_(self.residual.weight)
        nn.init.zeros_(self.offset.weight)
        self.gate = gate
        if gate:
            rank = min(8, d)
            self.embed = nn.Linear(p, rank, bias=False)
            self.down = nn.Linear(d, rank, bias=False)
            self.up = nn.Linear(rank, d, bias=False)
            nn.init.zeros_(self.up.weight)

    def forward(self, z, mask):
        mask = mask.to(z.dtype)
        base = z + self.residual(z) + self.offset(mask)
        if self.gate:
            return base + self.up(torch.tanh(self.embed(mask)) * self.down(z))
        return base


class Dense(nn.Module):
    def __init__(self, recipe, p, d, h=64):
        super().__init__()
        if recipe not in RECIPES or not 1 <= d < p or h < 1:
            raise ValueError(f"invalid dense configuration: {(recipe, p, d, h)}")
        self.online = nn.Linear(p, d, bias=False) if recipe.startswith("L_") else OddRMLP(p, d, h)
        self.target = copy.deepcopy(self.online).requires_grad_(False)
        self.predictor = None if recipe == "L_ANALYTIC" else Predictor(p, d, recipe.endswith("_GATE"))

    def encode_full(self, residual):
        """Encode a fully preprocessed daily residual with an odd map."""
        return self.online(residual)

    def context(self, residual, mask):
        """Encode only visible values from the visible-neutralized residual."""
        return self.online(residual.masked_fill(mask, 0))

    def targets(self, residual, mask):
        """Encode hidden values with the frozen EMA teacher."""
        return self.target(residual.masked_fill(~mask, 0))

    def online_targets(self, residual, mask):
        """Encode hidden values with the online encoder for regularization."""
        return self.online(residual.masked_fill(~mask, 0))

    def predict(self, latent, mask):
        """Predict the teacher target from the latent and mask only."""
        return self.predictor(latent, mask)

    @torch.no_grad()
    def ema_update(self, beta):
        """Move the frozen teacher towards the online parameters."""
        for target, online in zip(self.target.parameters(), self.online.parameters(), strict=True):
            target.lerp_(online, 1 - beta)

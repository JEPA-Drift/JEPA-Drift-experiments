import torch

from experiments.jepa_cond.next_innovation import PAST, fit_projection, innovation_response
from experiments.jepa_cond.temporal import STATE


class CausalEncoder(torch.nn.Module):
    def forward(self, windows):
        return windows[:, -1] * (1 + windows[:, :-1].mean(dim=1).square())


def test_current_innovation_response_and_train_projection():
    rng = torch.Generator().manual_seed(7)
    x = torch.randn((4, PAST + 20, STATE), generator=rng, dtype=torch.float64)
    mean = torch.randn(STATE, generator=rng, dtype=x.dtype)
    encoder = CausalEncoder()
    train = innovation_response(encoder, x[:2], x[:2] - mean, mean, chunk=7)
    held = innovation_response(encoder, x[2:], x[2:] - mean, mean, chunk=7)
    projection, _ = fit_projection(train, 8)
    white = projection(train).flatten(0, 1)
    torch.testing.assert_close(white.mean(0), torch.zeros(8, dtype=x.dtype))
    torch.testing.assert_close(white.mT.cov(), torch.eye(8, dtype=x.dtype))
    projected = projection(held)
    assert projected.mean(0).abs().max() > 0

    day = PAST + 3
    flipped = x[2:].clone()
    flipped[:, day] = 2 * mean - flipped[:, day]
    flipped[:, day + 1:] += 10.
    changed = innovation_response(encoder, flipped, flipped - mean, mean, chunk=7)
    torch.testing.assert_close(changed[:, :day - PAST], held[:, :day - PAST])
    torch.testing.assert_close(changed[:, day - PAST], -held[:, day - PAST])

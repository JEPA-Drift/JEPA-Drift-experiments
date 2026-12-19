from types import SimpleNamespace

import torch

from experiments.jepa_cond.next_a import _fit
from experiments.jepa_cond.next_a3 import _encoder_provider
from experiments.jepa_cond.next_codebook import CodebookGate
from experiments.jepa_cond.temporal import CONTEXT, STATE


def test_frozen_causal_state_gate_uses_train_transform_and_fixed_emissions():
    rng = torch.Generator().manual_seed(7)
    days = CONTEXT + 8
    observations = torch.randn((4, days, STATE), generator=rng, dtype=torch.float64)
    provider = _encoder_provider(HistoryMean())
    train = provider(SimpleNamespace(x=observations[:2]))
    held = provider(SimpleNamespace(x=observations[2:]))
    bank = torch.stack((torch.eye(3, dtype=torch.float64), torch.diag(torch.tensor([2., 4., 1.]))))
    gate = CodebookGate(train, bank)
    scored = train[:, CONTEXT:].flatten(0, 1)
    torch.testing.assert_close(gate.mean, scored.mean(dim=0))
    torch.testing.assert_close(gate.scale, scored.std(dim=0, correction=0))
    torch.testing.assert_close(gate.probability(scored), torch.full((len(scored),), .5, dtype=scored.dtype))

    target = torch.randn((2, days, 3), generator=rng, dtype=torch.float64)
    paths = torch.tensor([[0, 1], [1, 0]])
    times = torch.tensor([[CONTEXT, CONTEXT + 3], [CONTEXT + 2, days - 1]])
    marks, step, qml = _fit(gate, gate, train, target, held, target, (paths, times))
    assert [row['updates'] for row in marks] == [0, 1, 2]
    assert qml == marks[step]['valid_qml'] == min(row['valid_qml'] for row in marks)
    torch.testing.assert_close(gate.bank, bank)
    with torch.no_grad():
        gate.weight[0] = 1.
    timestamp = CONTEXT + 3
    shifted = observations[2:].clone()
    shifted[:, timestamp:] += 50.
    changed = provider(SimpleNamespace(x=shifted))
    torch.testing.assert_close(gate(held[:, timestamp]), gate(changed[:, timestamp]))
    assert not torch.equal(held[:, timestamp + 1], changed[:, timestamp + 1])
    weight = torch.sigmoid((held[:, timestamp, 0] - gate.mean[0]) / gate.scale[0] + gate.bias)
    torch.testing.assert_close(gate.probability(held[:, timestamp]), weight)
    covariance = gate(held[:, timestamp])
    torch.testing.assert_close(covariance, (1 - weight[:, None, None]) * bank[0] + weight[:, None, None] * bank[1])
    assert torch.linalg.cholesky_ex(covariance)[1].eq(0).all()


class HistoryMean(torch.nn.Module):
    def forward(self, window):
        return window.mean(dim=1)

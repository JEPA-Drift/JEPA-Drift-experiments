import torch

from experiments.jepa_cond.next_dev_projection import dev_readout


def test_dev_projection_retains_the_supervised_feature_subspace():
    responses = torch.eye(5, dtype=torch.float64).repeat(4, 1)
    labels = responses[:, [1, 3]]
    readout = dev_readout(responses, labels, rank=2)
    expected = torch.diag(responses.new_tensor([0., 1., 0., 1., 0.]))
    torch.testing.assert_close(readout @ readout.mT, expected)
    torch.testing.assert_close(readout.mT @ readout, torch.eye(2, dtype=responses.dtype))

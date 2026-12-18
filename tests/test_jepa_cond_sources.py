from importlib.util import find_spec

import numpy as np
import pytest


def test_fresh_financial_banks_are_deterministic_and_split_by_role():
    assert find_spec('experiments.jepa_cond.sources'), 'The bounded synthetic source is missing'
    from experiments.jepa_cond.sources import SyntheticSource

    source = SyntheticSource('F2_SBOOT_SYNTH', 0)
    train = source.donor('TRAIN')
    dev = source.donor('P1_CAL')
    assert not np.array_equal(train, dev)
    assert not dev.flags.writeable
    assert source.donor('P1_HOLD') is dev
    assert source.donor('P1_ALT') is dev
    assert not np.array_equal(SyntheticSource('F2_SBOOT_SYNTH', 1).donor('P1_CAL'), dev)
    np.testing.assert_array_equal(source.draw('P1_CAL', 4, 9), source.draw('P1_CAL', 4, 9))
    assert not np.array_equal(source.draw('P1_CAL', 4, 9), source.draw('P1_HOLD', 4, 9))
    with pytest.raises(ValueError):
        source.draw('FINAL', 1, 1)


def test_oracle_witness_preserves_the_draw_and_raw_signed_intervention():
    assert find_spec('experiments.jepa_cond.sources'), 'The bounded synthetic source is missing'
    from experiments.jepa_cond.sources import SyntheticSource, signed_alternatives

    for generator in ('F1_SYNTH_PARAM', 'F2_SBOOT_SYNTH'):
        source = SyntheticSource(generator, 0)
        null = source.draw('P1_ALT', 2, 4, cell=3)
        witnessed, mean, covariance = source.oracle_batch('P1_ALT', 2, 4, cell=3)
        np.testing.assert_array_equal(null, witnessed)
        assert mean.shape == (2, 4, 20)
        assert covariance.shape == (2, 4, 20, 20)
        assert np.all(np.linalg.eigvalsh(covariance) > 0)
        delta = np.linspace(-1., 1., 20)
        alternative = signed_alternatives(witnessed, 3, delta)
        np.testing.assert_array_equal(alternative[:, 0, :2], null[:, :2])
        np.testing.assert_array_equal(alternative[:, 1, :2], null[:, :2])
        np.testing.assert_allclose(alternative[:, 0, 2:] - null[:, 2:], np.broadcast_to(-delta, (2, 2, 20)))
        np.testing.assert_allclose(alternative[:, 1, 2:] - null[:, 2:], np.broadcast_to(delta, (2, 2, 20)))
        np.testing.assert_array_equal(source.draw('P1_ALT', 2, 4, cell=3), null)

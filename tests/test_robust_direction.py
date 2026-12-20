import numpy as np

from experiments.jepa_cond.robust_direction import K, SOFT, _bet, _mask, _past
from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT


def test_past_mask_preserves_fixed_experts_and_causal_prefix():
    rng = np.random.default_rng(np.random.SeedSequence(2026122091))
    raw = rng.standard_normal((3, 70, 20))
    altered = raw.copy()
    altered[0, 51:] *= -5
    altered[1] *= 7

    def evaluate(x):
        selection = _mask(abs(_past(x).mean(axis=-2)))
        masked = np.where(selection, x[:, CONTEXT:], 0.)
        wealth, _ = _bet(x[:, CONTEXT:], selection)
        np.testing.assert_array_equal(selection.sum(axis=-1), K)
        np.testing.assert_allclose(wealth, epoch_log_wealth(signed_log_factors(masked, soft=SOFT)), atol=1e-14)
        return wealth

    initial, changed = evaluate(raw), evaluate(altered)
    np.testing.assert_array_equal(initial[0, :51 - CONTEXT], changed[0, :51 - CONTEXT])
    np.testing.assert_array_equal(initial[2], changed[2])

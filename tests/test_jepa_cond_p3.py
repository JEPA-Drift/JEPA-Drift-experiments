from importlib.util import find_spec

import numpy as np
import torch


def _module():
    assert find_spec('experiments.jepa_cond.p3'), 'The gated P3 development runner is missing'
    from experiments.jepa_cond import p3

    return p3


def test_p3_selects_risk_eligible_conditional_reference_for_all_selected_cells():
    p3 = _module()
    generator = 'F1_SYNTH_PARAM'
    informative = [{'generator': generator, 'support': 'TAIL', 'intensity': .02}]
    records = []
    for panel in (0, 1):
        for arm, eligible, loss in (('STATIC', True, 62.), ('EWMA', panel == 0, 42.), ('FACTOR_GARCH', True, 56.)):
            records.append(dict(generator=generator, support='TAIL', intensity=.02, panel=panel, arm=arm,
                                eligible=eligible, capped_loss=loss))
    assert p3.select_references(records, informative) == {generator: 'FACTOR_GARCH'}
    assert p3.select_references(records, []) == {}


def test_covariance_monitoring_has_baseline_startup_and_no_evaluation_future():
    p3 = _module()
    generator = torch.Generator().manual_seed(7)
    x = torch.randn((2, 38, 6), generator=generator, dtype=torch.float64)
    baseline = torch.eye(6, dtype=x.dtype).expand(2, 38, 6, 6).clone()
    model = p3.TemporalCovariance(torch.ones(6), torch.eye(6)[:, :5], seed=101)
    with torch.no_grad():
        model.head.weight.fill_(1.)
    changed = x.clone()
    changed[:, 34:] += 1
    original = p3.predict_windows(model, x, baseline, batch=3)
    shifted = p3.predict_windows(model, changed, baseline, batch=5)
    torch.testing.assert_close(original[:, :32], baseline[:, :32])
    torch.testing.assert_close(original[:, :35], shifted[:, :35])
    assert original.shape == baseline.shape
    assert np.isfinite(original.numpy()).all()

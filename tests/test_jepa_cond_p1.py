from importlib.util import find_spec

import pytest


def test_p1_gate_uses_both_panels_and_skips_a_risk_ineligible_candidate():
    assert find_spec('experiments.jepa_cond.p1'), 'The bounded P1 runner is missing'
    from experiments.jepa_cond.p1 import informative_cells

    rows = []
    for j in (.008, .02, .05):
        for panel in (0, 1):
            axes = dict(generator='F1_SYNTH_PARAM', panel=panel, support='TAIL', intensity=j)
            rows.extend([dict(axes, arm='STATIC', role='BASELINE', eligible=j != .008 or panel == 0, fpr=.05,
                              recall=.5, capped_loss=60.),
                         dict(axes, arm='KNOWN_DIRECTION_TAIL', role='DIAGNOSTIC', eligible=True, fpr=.05,
                              recall=.57, capped_loss=59.)])
    assert informative_cells(rows) == [dict(generator='F1_SYNTH_PARAM', support='TAIL', intensity=.02,
                                             baseline='STATIC', diagnostic='KNOWN_DIRECTION_TAIL',
                                             recall_headroom=pytest.approx(.07), capped_loss_headroom=1.)]

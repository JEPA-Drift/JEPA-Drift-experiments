from importlib.util import find_spec

import numpy as np
import pytest


def test_calibration_keeps_tied_scores_below_the_strict_boundary():
    assert find_spec('experiments.jepa_cond.audit_metrics'), 'The DEV audit metrics module is missing'
    from experiments.jepa_cond.audit_metrics import first_hits, rank_boundary

    maxima = np.r_[np.zeros(17), 3., 3.]
    boundary, size = rank_boundary(maxima, .05)
    assert (boundary, size) == (3., .05)
    assert first_hits(np.array([[3., 3., np.nextafter(3., np.inf)], [0., 3., 0.]]), boundary).tolist() == [3, -1]
    for bad in (maxima[:-1], np.r_[maxima, np.inf], np.ones(25, dtype=bool)):
        with pytest.raises(ValueError):
            rank_boundary(bad, .05)


def test_signed_paths_use_one_base_and_window_edges_remain_disjoint():
    assert find_spec('experiments.jepa_cond.audit_metrics'), 'The DEV audit metrics module is missing'
    from experiments.jepa_cond.audit_metrics import event_outcomes, paired_contrast

    events = event_outcomes(np.array([[125, 126], [250, 251], [-1, 375]]))
    np.testing.assert_array_equal(events['hit'], [[False, True], [True, False], [False, False]])
    np.testing.assert_array_equal(events['prealarm'], [[True, False], [False, False], [False, False]])
    np.testing.assert_array_equal(events['late'], [[False, False], [False, True], [False, True]])
    np.testing.assert_array_equal(events['loss'].mean(axis=1), [62.5, 124.5, 125.])
    result = paired_contrast(events['loss'].mean(axis=1), [125., 125., 125.])
    assert result['n_pairs'] == 3
    assert result['delta'] == -21.
    with pytest.raises(ValueError):
        event_outcomes(np.array([2**64 - 1], dtype=np.uint64))


def test_null_risk_eligibility_and_binary_contrasts_are_comparison_specific():
    assert find_spec('experiments.jepa_cond.audit_metrics'), 'The DEV audit metrics module is missing'
    from experiments.jepa_cond.audit_metrics import paired_contrast, risk_eligible

    assert risk_eligible(.07, .05)
    assert not risk_eligible(.069, .031)
    assert not risk_eligible(.05, .071)
    result = paired_contrast([0, 1, 1, 0], [1, 0, 0, 0], binary=True)
    assert (result['delta'], result['discordant_up'], result['discordant_down']) == (.25, 2, 1)
    with pytest.raises(ValueError, match='binary'):
        paired_contrast([0, 1, 1, 0], [0, .5, 0, 0], binary=True)

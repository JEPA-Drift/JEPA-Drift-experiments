import inspect
import math

import numpy as np
import pytest

from experiments.pca_drift_benchmark import rank_threshold
from experiments.pca_ia_continuous import (
    ALPHAS, DOWNCROSS_REARMED, REPEATED_CROSSING, AlarmPolicy, ScoredStream, evaluate_recording,
    exposure_maxima, match_onsets, policy_alarms, quiet_risk, score_stream, strict_cutoff, summarize,
)
from experiments.pca_ia_real_next import score_epochs


def test_clock_reset_reuses_historical_epoch_statistics():
    y = np.random.default_rng(np.random.SeedSequence(21)).normal(size=(1, 50, 6))
    historical, _ = score_epochs(y, (2, 4))
    for statistic in ("TWO_WINDOW_MEAN", "TWO_WINDOW_ENERGY", "MIXTURE"):
        for arm, indices in (("FIXED", np.arange(2)), ("FULL", np.arange(6))):
            scored = score_stream([(np.arange(50) * 0.2, y[0])], indices, statistic, 10, 0.2, reset_rows=50)
            np.testing.assert_allclose(scored.score, historical[statistic, arm, len(indices)][0],
                                       rtol=1e-9, atol=1e-12)
            assert scored.supported.sum() == 50 - 19


@pytest.mark.parametrize("statistic, reset, memory", [
    ("TWO_WINDOW_MEAN", None, None), ("TWO_WINDOW_ENERGY", 50, None), ("MIXTURE", 50, None),
    ("MIXTURE", None, 50), ("MIXTURE", 50, 20),
])
def test_scores_are_prefix_causal_and_label_free(statistic, reset, memory):
    t = np.arange(137) * 0.2
    y = np.random.default_rng(np.random.SeedSequence(5)).normal(size=(137, 4))
    full = score_stream([(t, y)], [0, 2, 3], statistic, 10, 0.2, reset, memory)
    prefix = score_stream([(t[:91], y[:91])], [0, 2, 3], statistic, 10, 0.2, reset, memory)
    np.testing.assert_array_equal(full.score[:91], prefix.score)
    np.testing.assert_array_equal(full.times, t)
    np.testing.assert_array_equal(np.isneginf(full.score), ~full.supported)
    parameters = set(inspect.signature(score_stream).parameters)
    assert not {"labels", "intervals", "onsets", "quiet", "role"} & parameters


def test_support_resets_only_at_breaks_and_gaps_with_bounded_memory():
    rng = np.random.default_rng(np.random.SeedSequence(3))
    a, b = np.r_[np.arange(25), np.arange(40, 52)] * 0.2, np.arange(52, 62) * 0.2
    segments = [(a, rng.normal(size=(37, 3))), (b, rng.normal(size=(10, 3)))]
    cont = score_stream(segments, [0, 1, 2], "TWO_WINDOW_MEAN", 2, 0.2)
    clock = score_stream(segments, [0, 1, 2], "TWO_WINDOW_MEAN", 2, 0.2, reset_rows=10)
    np.testing.assert_array_equal(cont.run, np.repeat([0, 1, 2], [25, 12, 10]))
    np.testing.assert_array_equal(cont.times, np.r_[a, b])
    assert (cont.supported.sum(), clock.supported.sum()) == (22 + 9 + 7, 16 + 7 + 7)
    np.testing.assert_allclose(cont.score[clock.supported], clock.score[clock.supported], atol=1e-12)
    t, y = np.arange(137) * 0.2, rng.normal(size=(137, 4))
    changed = y.copy()
    changed[:10] += 100
    old, new = (score_stream([(t, v)], [0, 1], "MIXTURE", 10, 0.2, memory_rows=50).score for v in (y, changed))
    np.testing.assert_array_equal(old[59:], new[59:])
    assert not np.allclose(old[19:59], new[19:59])
    with pytest.raises(ValueError, match="bounded"):
        score_stream([(t, y)], [0], "MIXTURE", 10, 0.2)


def test_policies_cutoffs_and_quiet_maxima():
    t = np.arange(12.0)
    s = np.array([-np.inf, 5, 5, -np.inf, 5, 1, 5, 5, 1, 1, 5, 5])
    stream = ScoredStream(t, s, np.isfinite(s), np.zeros(12, dtype=int), np.arange(12))
    np.testing.assert_array_equal(policy_alarms(stream, 3, REPEATED_CROSSING), [1, 4, 6, 10])
    np.testing.assert_array_equal(policy_alarms(stream, 3, DOWNCROSS_REARMED), [1, 6, 10])
    np.testing.assert_array_equal(policy_alarms(stream, 3, AlarmPolicy("COOLDOWN_5S", True, 5.0)),
                                  [1, 6, 11])
    gap = ScoredStream(t, s, np.isfinite(s), np.r_[np.zeros(4), np.ones(8)], np.arange(12))
    np.testing.assert_array_equal(policy_alarms(gap, 3, DOWNCROSS_REARMED), [1, 4, 6, 10])
    assert not len(policy_alarms(stream, 5, REPEATED_CROSSING))
    assert not len(policy_alarms(stream, math.inf, DOWNCROSS_REARMED))
    with pytest.raises(ValueError, match="cooldown"):
        AlarmPolicy("REPEATED_COOLDOWN", False, 1.0)
    m = np.arange(19.0)
    assert [strict_cutoff(m, alpha) for alpha in ALPHAS] == [(math.inf, 20), (18.0, 19), (17.0, 18)]
    assert strict_cutoff([], 0.05) == (math.inf, 1)
    rng = np.random.default_rng(np.random.SeedSequence(2))
    for n in (99, 100, 250):
        sample = rng.normal(size=n)
        for alpha in ALPHAS:
            cutoff, rank = strict_cutoff(sample, alpha)
            assert cutoff == rank_threshold(sample, alpha, "GT")[0] and (sample > cutoff).sum() == n - rank
    score = np.r_[-np.inf, -np.inf, np.arange(1.0, 9.0)]
    maxima, support = exposure_maxima(t[:10], score, [(0, 3), (4, 6), (8, 20)])
    np.testing.assert_array_equal(maxima, [2, 5, 8])
    np.testing.assert_array_equal(support, [2, 3, 2])
    assert quiet_risk(maxima, 5.0) == (1, 3)


def test_event_matching_coverage_and_count_arithmetic():
    times = np.r_[np.arange(20), np.arange(25, 35)].astype(float)
    offset = np.r_[np.arange(20), np.arange(10)]
    stream = ScoredStream(times, np.zeros(30), offset >= 3, np.repeat([0, 1], [20, 10]), offset)
    onsets, alarms = [1, 5, 6, 18, 23, 30], [3, 6, 7, 8, 12, 16, 19, 32]
    np.testing.assert_array_equal(match_onsets(onsets, alarms, 2), [0, 1, 2, 6, -1, 7])
    np.testing.assert_array_equal(match_onsets([5, 6], [6], 2), [0, -1])
    row = evaluate_recording(stream, alarms, onsets, 2, 1.0, 40.0, quiet=[(10, 14)])
    assert row == dict(horizon_s=2, annotated=6, covered=3, matched=5, matched_covered=3,
                       capped_delay_sum=10.0, capped_delay_sum_covered=4.0, alarms=8, unmatched=3,
                       duplicates=1, early=1, other=1, quiet_alarms=1, quiet_supported_s=5.0,
                       supported_s=24.0, elapsed_s=40.0)
    assert row["matched"] + row["duplicates"] + row["early"] + row["other"] == row["alarms"]
    pooled = summarize([row, row])
    assert (pooled["annotated"], pooled["covered"], pooled["recordings"]) == (12, 6, 2)
    assert (pooled["capped_mean_delay_s"], pooled["capped_mean_delay_covered_s"]) == (5 / 3, 4 / 3)
    assert pooled["recall_all_annotated"] == 3 / 6 and pooled["precision"] == 5 / 8
    assert pooled["unmatched_per_supported_hour"] == pytest.approx(450)
    conflict = evaluate_recording(stream, [3], [1, 3], 2, 1.0, 40.0)
    assert (conflict["matched"], conflict["matched_covered"], conflict["capped_delay_sum"]) == (1, 1, 2)
    empty = score_stream([], [0], "TWO_WINDOW_MEAN", 2, 1.0)
    assert not len(policy_alarms(empty, 1, REPEATED_CROSSING))
    assert evaluate_recording(empty, [], [1], 2, 1.0, 4.0)["capped_delay_sum"] == 2

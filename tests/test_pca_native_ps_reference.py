import numpy as np
import pytest


def _ps_fixture():
    days = np.arange(np.datetime64("2015-01-01"), np.datetime64("2020-01-01"))
    days = days[(days.astype(int) + 3) % 7 < 5]
    month_index = (days.astype("datetime64[M]") - np.datetime64("2015-01")).astype(int)
    price = np.interp(month_index, [0, 12, 24, 36, 59], [100.0, 160.0, 80.0, 160.0, 100.0])
    spec = {"calendar": days, "as_of": "2019-12-31", "catalogue": "PS_SPY_MONTHLY"}
    return price, days, spec


def test_p_t01_archived_variants_are_not_dateable():
    from experiments import pca_native_ps_reference as reference

    price, days, spec = _ps_fixture()
    for catalogue in ("strict_ps", "lt_spy", "symmetric", "PC1"):
        with pytest.raises(ValueError, match="catalogue"):
            reference.date_phases(price, days, dict(spec, catalogue=catalogue))


def test_p_t02_monthly_onsets_bounds_and_cutoff():
    from experiments import pca_native_ps_reference as reference

    price, days, spec = _ps_fixture()
    events = reference.date_phases(price, days, spec)
    assert [(str(row["month"]), str(row["onset"]), row["direction"]) for row in events] == [
        ("2016-01", "2016-02-01", "bear"),
        ("2017-01", "2017-02-01", "bull"),
        ("2018-01", "2018-02-01", "bear"),
    ]
    assert (str(events[0]["month_first"]), str(events[0]["month_last"])) == ("2016-01-01", "2016-01-29")
    assert all(str(row["as_of"]) == "2019-12-31" for row in events)
    assert len(reference.date_phases(np.ones_like(price), days, spec)) == 0
    assert len(reference.date_phases(np.arange(1, len(days) + 1), days, spec)) == 0
    assert len(reference.date_phases(price[:0], days[:0], spec)) == 0
    with pytest.raises(ValueError):
        reference.date_phases(np.r_[price, 1.0], np.r_[days, np.datetime64("2020-01-01")], spec)
    with pytest.raises(ValueError):
        reference.date_phases(np.where(price == 160.0, np.nan, price), days, spec)
    with pytest.raises(ValueError):
        reference.date_phases(np.delete(price, 42), np.delete(days, 42), spec)
    with pytest.raises(ValueError):
        reference.date_phases(price, days, dict(spec, as_of="NaT"))
    with pytest.raises(ValueError):
        reference.date_phases(price, days, dict(spec, calendar=np.r_[days, np.datetime64("NaT", "D")]))
    missing_month = days.astype("datetime64[M]") != np.datetime64("2017-10")
    with pytest.raises(ValueError):
        reference.date_phases(price[missing_month], days[missing_month], dict(spec, calendar=days[missing_month]))


def test_p_t02_terminal_rule_and_april_2019_confirmation():
    from experiments import pca_native_ps_reference as reference

    price, days, spec = _ps_fixture()
    months = days.astype("datetime64[M]")
    later_spike = np.where(months == np.datetime64("2019-08"), 180.0, price)
    assert str(reference.date_phases(later_spike, days, spec)[-1]["month"]) == "2018-01"
    april_spike = np.where(months == np.datetime64("2019-04"), 180.0, 100.0)
    may_spike = np.where(months == np.datetime64("2019-05"), 180.0, 100.0)
    assert [str(row["month"]) for row in reference.date_phases(april_spike, days, spec)] == ["2019-04"]
    assert reference.date_phases(may_spike, days, spec) == []


def test_p_t02_phase_and_cycle_thresholds_are_strict():
    from experiments import pca_native_ps_reference as reference

    points = [(0, -1), (3, 1)]
    levels = np.array([100.0, 105.0, 110.0, 120.0])
    assert reference._first_short_phase(points, levels, False) == 0
    levels[3] = np.nextafter(120.0, np.inf)
    assert reference._first_short_phase(points, levels, False) is None
    levels[3] = 80.0
    down = [(0, 1), (3, -1)]
    assert reference._first_short_phase(down, levels, False) == 0
    levels[3] = np.nextafter(80.0, 0.0)
    assert reference._first_short_phase(down, levels, False) is None
    closes = np.full(17, 100.0)
    assert reference._censor_cycles([(0, 1), (7, -1), (15, 1)], closes) == [(0, 1)]
    points = [(0, 1), (7, -1), (16, 1)]
    assert reference._censor_cycles(points, closes) == points


def test_p_t03_price_scale_and_equal_weight_log_level():
    from experiments import pca_native_ps_reference as reference

    price, days, spec = _ps_fixture()
    def event_key(event):
        return event["month"], event["onset"], event["direction"]

    expected = [event_key(event) for event in reference.date_phases(price, days, spec)]
    actual = [event_key(event) for event in reference.date_phases(price * 8, days, spec)]
    assert actual == expected
    assert [event_key(event) for event in reference.date_phases(
        np.log(price), days, dict(spec, catalogue="PS_EW")
    )] == expected
    log_returns = np.array([[700.0, -700.0], [-700.0, 700.0]])
    np.testing.assert_allclose(reference.equal_weight_log_levels(log_returns),
                               np.array([1.0, 2.0]) * (700.0 - np.log(2.0)))
    with pytest.raises(ValueError):
        reference.equal_weight_log_levels(np.array([[np.nan]]))


def _raw_mosum(z, bandwidths, floor):
    out = np.full((len(bandwidths), len(z), 2), np.nan)
    for row, width in enumerate(bandwidths):
        for onset in range(width, len(z) - width + 1):
            left = z[onset - width:onset]
            right = z[onset:onset + width]
            variance = (left.var(axis=0, ddof=1) + right.var(axis=0, ddof=1)) / 2
            contrast = np.sqrt(width / 2) * (right.mean(axis=0) - left.mean(axis=0))
            squared = contrast**2 / np.maximum(floor, variance)
            out[row, onset] = (squared.sum(), squared.max())
    return out


def test_p_t04_vectorized_mosum_matches_brute_windows_and_is_invariant():
    from experiments import pca_native_ps_reference as reference

    generator = np.random.default_rng(np.random.SeedSequence(4))
    z = generator.standard_normal((19, 20))
    widths = (2, 4, 9)
    expected = _raw_mosum(z, widths, 0.1)
    directions = np.where(np.arange(20) % 3 == 0, -1, 1)
    for frame in (z, (z[:, ::-1] + 8000.0) * directions):
        actual = reference.mosum_statistics(frame, widths, 0.1)
        np.testing.assert_allclose(actual, expected, rtol=1e-10, atol=1e-10, equal_nan=True)
    with pytest.raises(ValueError):
        reference.mosum_statistics(np.full_like(z, np.nan), widths, 0.1)


@pytest.mark.parametrize("axes,amplitude", [(slice(None), 2.0), (15, 2.0), (19, -2.0)])
def test_p_t04_isolated_step_recovered_at_exact_index(axes, amplitude):
    from experiments import pca_native_ps_reference as reference

    z = np.zeros((161, 20))
    z[80:, axes] = amplitude
    widths = (21, 42, 63)
    statistics = reference.mosum_statistics(z, widths, 0.1)
    events = reference.select_mosum_events(statistics, widths, (100.0, 100.0), 20)
    assert max(events, key=lambda event: event["severity"])["index"] == 80


def test_p_t08_strict_crossing_ties_and_inclusive_suppression():
    from experiments import pca_native_ps_reference as reference

    statistics = np.full((2, 80, 2), np.nan)
    statistics[0, 8] = (4.0, 2.0)
    statistics[1, 8] = (4.0, 2.0)
    statistics[0, 28] = (4.0, 2.0)
    statistics[0, 29] = (2.1, 0.1)
    statistics[0, 55] = (2.0, 1.0)
    events = reference.select_mosum_events(statistics, (3, 5), (2.0, 1.0), 20)
    assert [(row["index"], row["bandwidth"], row["statistic"]) for row in events] == [(8, 3, "D"), (29, 3, "D")]


def test_p_t08_p_t12_calibrate_using_full_surrogate_maxima():
    from experiments import pca_native_ps_reference as reference

    config = {"mosum_bandwidths": [2, 3], "variance_floor": 0.1, "surrogates": 399,
              "block": 5, "strict_sorted_index": 389, "exclusion_radius": 20}
    generator = np.random.default_rng(np.random.SeedSequence(12))
    z = generator.standard_normal((9, 20))
    dates = np.datetime64("2017-01-01") + np.arange(len(z))
    seed = np.random.SeedSequence(2026)
    oracle = np.random.Generator(np.random.PCG64(np.random.SeedSequence(2026)))
    block_signs = 2 * oracle.integers(0, 2, size=(399, 2), dtype=np.int8) - 1
    signs = np.repeat(block_signs, 5, axis=1)[:, :len(z)]
    centered = z - z.mean(axis=0)
    maxima = np.array([np.nanmax(_raw_mosum(centered * sign[:, None], (2, 3), 0.1), axis=(0, 1))
                       for sign in signs])
    result = reference.date_mean_mosum(z, dates, config, seed)
    np.testing.assert_allclose(result["maxima"], maxima, rtol=1e-10, atol=1e-10)
    np.testing.assert_allclose(result["bounds"], np.sort(maxima, axis=0)[389], rtol=1e-10, atol=1e-10)
    assert result["rank"] == 389
    with pytest.raises(ValueError, match="MODEL_DEGENERATE"):
        reference.date_mean_mosum(np.ones_like(z), dates, config, seed)

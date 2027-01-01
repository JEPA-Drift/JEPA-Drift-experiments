"""Synthetic checks for the R5 IA student summaries."""

import json
import math

import numpy as np
import pytest

from experiments import r5_ia_student_summary as summary

CELLS = ("a_only", "b_only", "both", "neither")
GATES = (*summary.RISK_GATES, "loss_gate")


def make_part(start, stop):
    bases = np.arange(start, stop)
    first = (bases[:, None] + np.arange(len(summary.ARMS))) % 251
    return {"bases": bases, "first": first, "onset": 33 + bases % 155}


def alarms(count, n=10000):
    first = np.zeros(n, dtype=int)
    first[:count] = 10
    return first


def make_loss(first_a, first_b):
    onset = np.full(20, 100)
    none = np.zeros(20, dtype=int)
    return summary.paired_loss(first_a, first_b, onset, twin_a=none, twin_b=none)


def test_merge_ignores_part_order():
    parts = [make_part(5, 9), make_part(0, 2), make_part(2, 5)]
    merged = summary.merge_ranges(parts, 9)
    expected = make_part(0, 9)
    assert merged.keys() == expected.keys()
    for name, array in expected.items():
        np.testing.assert_array_equal(merged[name], array)
        assert merged[name].dtype == array.dtype


@pytest.mark.parametrize(
    "ranges",
    [
        [],
        [(0, 3), (2, 5)],
        [(0, 5), (0, 5)],
        [(0, 2), (3, 5)],
        [(1, 5)],
        [(0, 4)],
        [(0, 6)],
    ],
)
def test_merge_rejects_bad_coverage(ranges):
    with pytest.raises(ValueError):
        summary.merge_ranges([make_part(*bounds) for bounds in ranges], 5)


@pytest.mark.parametrize(
    "name, column",
    [
        ("extra", np.zeros(3)),
        ("first", np.zeros((3, 5), dtype=int)),
        ("first", np.zeros((3, 6), dtype=np.int32)),
        ("first", np.full((3, 6), 251)),
        ("first", np.full((3, 6), -1)),
        ("onset", np.full(3, 32)),
        ("onset", np.full(2, 40)),
        ("onset", [40, 40, 40]),
        ("bases", np.array([2, 4, 3])),
        ("bases", np.array([2.0, 3.0, 4.0])),
    ],
)
def test_merge_rejects_bad_columns(name, column):
    bad = {**make_part(2, 5), name: column}
    with pytest.raises(ValueError):
        summary.merge_ranges([make_part(0, 2), bad], 5)


def test_merge_rejects_nonfinite_missing_and_nonmapping():
    nonfinite = {**make_part(0, 3), "score": np.array([0.0, np.nan, 1.0])}
    missing = make_part(1, 3)
    del missing["onset"]
    for parts in ([nonfinite], [make_part(0, 1), missing], [1], make_part(0, 3)):
        with pytest.raises(ValueError):
            summary.merge_ranges(parts, 3)
    for n in (0, True, 3.0):
        with pytest.raises(ValueError):
            summary.merge_ranges([make_part(0, 3)], n)


@pytest.mark.parametrize("first", [[], [[1]], [1.0], [True], [251], [-1]])
def test_risk_rejects_invalid_codes(first):
    with pytest.raises(ValueError):
        summary.absolute_risk(np.array(first))


def test_absolute_risk_counts_boundary_days_and_censoring():
    result = summary.absolute_risk(np.array([0, 1, 250, 250, 0]))
    daily = result["daily_first_alarms"]
    assert (result["n"], result["alarms"], result["censored"]) == (5, 3, 2)
    assert result["risk"] == 0.6
    assert len(daily) == 250 and sum(daily) == 3
    assert (daily[0], daily[249]) == (1, 2)
    json.dumps(result, allow_nan=False)


def test_absolute_risk_rare_and_extreme_bounds():
    none = summary.absolute_risk(alarms(0, 1000))
    rare = summary.absolute_risk(alarms(1, 1000))
    every = summary.absolute_risk(alarms(1000, 1000))
    assert none["upper95"] == pytest.approx(1 - 0.05 ** (1 / 1000), abs=1e-8)
    assert none["upper95"] < rare["upper95"] < 0.01
    assert every["upper95"] == pytest.approx(1.0)


def test_paired_risk_equal_outcomes():
    result = summary.paired_risk(alarms(1, 1000), alarms(1, 1000))
    interval = list(summary.tango_interval(0, 0, 1000, 0.05))
    assert [result[cell] for cell in CELLS] == [0, 0, 1, 999]
    assert result["difference"] == 0
    assert result["tango90"] == pytest.approx(interval)
    assert result["risk_gate"] is True
    json.dumps(result, allow_nan=False)


def test_paired_risk_perfectly_discordant_outcomes():
    result = summary.paired_risk(alarms(1000, 1000), alarms(0, 1000))
    assert [result[cell] for cell in CELLS] == [1000, 0, 0, 0]
    assert result["difference"] == 1
    assert [result[gate] for gate in summary.RISK_GATES] == [False, False, True]
    assert result["risk_gate"] is False


@pytest.mark.parametrize(
    "interval, expected",
    [((-0.009, 0.009), True), ((-0.01, 0.0), False), ((0.0, 0.01), False)],
)
def test_risk_gate_thresholds(monkeypatch, interval, expected):
    monkeypatch.setattr(summary, "cp_bounds", lambda k, n, tail: (0.0, 0.06))
    monkeypatch.setattr(summary, "tango_interval", lambda b, c, n, tail: interval)
    result = summary.paired_risk(alarms(0, 10), alarms(0, 10))
    assert result["equivalence_gate"] is expected
    assert result["upper_a_gate"] is True and result["upper_b_gate"] is True


def test_both_readings_of_the_same_paths():
    a = np.array([0, 1, 250, 120, 0, 99])
    b = np.array([5, 0, 250, 0, 0, 130])
    forward, reverse = summary.paired_risk(a, b), summary.paired_risk(b, a)
    for arm, first in (("a", a), ("b", b)):
        absolute = summary.absolute_risk(first)
        assert forward[f"upper95_{arm}"] == absolute["upper95"]
        assert forward[f"{arm}_only"] + forward["both"] == absolute["alarms"]
    assert (forward["a_only"], forward["b_only"]) == (2, 1)
    assert (reverse["a_only"], reverse["b_only"]) == (1, 2)
    assert reverse["difference"] == -forward["difference"]
    loss = summary.paired_loss(a, b, np.full(6, 100), twin_a=a, twin_b=b)
    assert loss["changed"] == loss["twin"]
    assert loss["useful_tables"]["changed"] == loss["useful_tables"]["twin"]


def test_paired_t_reference_and_constant_values():
    half = 3.182446305284263 * math.sqrt(5 / 3) / 2
    result = summary.paired_t([1, 2, 3, 4])
    assert result["mean"] == 2.5
    assert result["sd"] == pytest.approx(math.sqrt(5 / 3))
    assert result["ci95"] == pytest.approx([2.5 - half, 2.5 + half])
    constant = summary.paired_t(np.full(3, 0.1))
    assert constant == {"n": 3, "mean": 0.1, "sd": 0.0, "ci95": [0.1, 0.1]}


@pytest.mark.parametrize("values", [[1], [0.0, np.nan], [True, False], [[1, 2]]])
def test_paired_t_rejects_invalid_values(values):
    with pytest.raises(ValueError):
        summary.paired_t(np.array(values))


def test_paired_loss_arithmetic_and_tables():
    first_a = np.array([100, 163, 164, 99, 0, 110])
    first_b = np.array([0, 100, 164, 100, 250, 1])
    result = summary.paired_loss(
        first_a,
        first_b,
        np.full(6, 100),
        twin_a=np.zeros(6, dtype=int),
        twin_b=np.array([0, 0, 0, 0, 0, 120]),
    )
    assert result["changed"] == {
        "a": {"none": 1, "early": 1, "useful": 3, "late": 1},
        "b": {"none": 1, "early": 1, "useful": 2, "late": 2},
    }
    assert result["twin"] == {
        "a": {"none": 6, "early": 0, "useful": 0, "late": 0},
        "b": {"none": 5, "early": 0, "useful": 1, "late": 0},
    }
    tables = result["useful_tables"]
    assert [tables["changed"][cell] for cell in CELLS] == [2, 1, 1, 2]
    assert [tables["twin"][cell] for cell in CELLS] == [0, 1, 0, 5]
    assert result["integer_sums"] == {"useful": 1, "L64": 10, "L125": -51}
    assert result["delta_useful"] == summary.paired_t([1, 0, 0, -1, 0, 1])
    assert result["delta_L64"] == summary.paired_t([-63, 63, 0, 63, 0, -53])
    assert result["delta_L125"] == summary.paired_t([-124, 63, 0, 124, 0, -114])
    json.dumps(result, allow_nan=False)


def test_paired_loss_useful_window_boundaries():
    first_a, first_b = np.array([250, 96]), np.array([186, 97])
    onset = np.array([187, 33])
    result = summary.paired_loss(
        first_a, first_b, onset, twin_a=first_b, twin_b=first_a
    )
    assert result["changed"]["a"] == {"none": 0, "early": 0, "useful": 2, "late": 0}
    assert result["changed"]["b"] == {"none": 0, "early": 1, "useful": 0, "late": 1}
    assert result["delta_L64"]["ci95"] == [0, 0]
    assert result["delta_L125"]["ci95"] == [-61, -61]


@pytest.mark.parametrize(
    "first, onset",
    [
        ([0, 1], [32, 100]),
        ([0, 1], [100, 188]),
        ([0, 251], [100, 100]),
        ([0], [100, 100]),
        ([0], [100]),
    ],
)
def test_paired_loss_rejects_invalid_input(first, onset):
    first = np.array(first)
    with pytest.raises(ValueError):
        summary.paired_loss(first, first, np.array(onset), twin_a=first, twin_b=first)


@pytest.mark.parametrize(
    "count_a, count_b, failed",
    [
        (500, 500, []),
        (300, 100, ["equivalence_gate"]),
        (580, 550, ["upper_a_gate"]),
        (550, 580, ["upper_b_gate"]),
    ],
)
def test_primary_gate_isolates_each_risk_failure(count_a, count_b, failed):
    risks = summary.paired_risk(alarms(count_a), alarms(count_b))
    loss = make_loss(100 + np.arange(20) % 3, np.zeros(20, dtype=int))
    result = summary.primary_gate(risks, loss)
    assert [gate for gate in GATES if not result[gate]] == failed
    assert result["risk_gate"] is (not failed)
    assert result["primary_gate"] is (not failed)


def test_primary_gate_loss_failure_and_invalid_summaries():
    risks = summary.paired_risk(alarms(500), alarms(500))
    equal = np.full(20, 100)
    loss = make_loss(equal, equal)
    result = summary.primary_gate(risks, loss)
    assert [gate for gate in GATES if not result[gate]] == ["loss_gate"]
    assert result["risk_gate"] is True
    assert result["primary_gate"] is False
    for bad_risks, bad_loss in (({}, loss), (risks, {}), ({**risks, GATES[0]: 1}, loss)):
        with pytest.raises(ValueError):
            summary.primary_gate(bad_risks, bad_loss)

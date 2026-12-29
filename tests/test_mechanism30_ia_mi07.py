"""MI07 order-statistic rule, ties, role separation and common evaluation bases."""
import json
import math

import numpy as np
import pytest
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as reference
from experiments import mechanism30_ia_mi07 as study


def exceedance(values, alpha):
    """Share of exchangeable values strictly above the cutoff set by all the others."""
    values = np.asarray(values, dtype=float)
    others = [np.delete(values, index) for index in range(len(values))]
    return np.mean([value > reference.strict_cutoff(rest, alpha)[0] for value, rest in zip(values, others)])


@pytest.mark.parametrize("n, k, rank", [(512, 25, 488), (2048, 102, 1947), (8192, 409, 7784), (16384, 819, 15566)])
def test_rank_and_beta_quantiles(n, k, rank):
    row = next(row for row in study.theory_table() if row["n"] == n)
    assert (row["k"], row["rank"]) == (k, rank)
    assert reference.strict_cutoff(np.arange(1.0, n + 1.0), study.ALPHA) == (float(rank), k)
    levels = beta.cdf([row["risk_q025"], row["risk_q500"], row["risk_q975"]], k, n + 1 - k)
    assert levels == pytest.approx([0.025, 0.5, 0.975])
    assert row["marginal_bound"] == k / (n + 1) <= study.ALPHA


def test_documented_central_ranges():
    rows = {row["n"]: row for row in study.theory_table()[:4]}
    assert [rows[2048][key] for key in ("risk_q025", "risk_q975")] == pytest.approx([0.0408, 0.0596], abs=1e-4)
    assert [rows[16384][key] for key in ("risk_q025", "risk_q975")] == pytest.approx([0.0467, 0.0534], abs=1e-4)


def test_maximum_of_three_against_the_standard_rule():
    standard, strict = study.theory_table()[-2:]
    assert reference.strict_cutoff(np.arange(3.0), study.ALPHA) == (math.inf, 0)
    assert (standard["k"], standard["cutoff"], standard["risk_q975"]) == (0, "PLUS_INFINITY", 0.0)
    assert (strict["law"], strict["marginal_bound"]) == ("Beta(1,3)", 0.25)
    assert strict["risk_q500"] == pytest.approx(1.0 - 0.5 ** (1.0 / 3.0))
    assert exceedance([3, 1, 2, 0], 0.25) == 0.25
    assert exceedance([3, 3, 2, 0], 0.25) == 0.0


def test_ties_are_conservative():
    assert exceedance(np.arange(20), study.ALPHA) == pytest.approx(0.05)
    assert exceedance(np.minimum(np.arange(20), 18), study.ALPHA) == 0.0
    _, table = study.calibrate([np.arange(19.0), np.minimum(np.arange(19.0), 17.0)])
    assert [row["tied_at_cutoff"] for row in table] == [1, 2]


def test_roles_are_disjoint_streams_in_a_new_namespace():
    assert study.SEED_ROOT != reference.SEED_ROOT
    assert len(set(study.STREAMS.values())) == len(study.STREAMS)
    draws = [study.draw(role, 0, 3) for role in study.STREAMS]
    draws += [reference.draw(role, 0, 3)[..., :study.WIDTH] for role in reference.ROLE_CODES]
    firsts = np.concatenate([block[:, 0, 0] for block in draws])
    assert len(np.unique(firsts)) == len(firsts)
    np.testing.assert_array_equal(study.draw("HOLD", 2, 3)[0], study.draw("HOLD", 0, 3)[2])


def test_hold_contrast_is_nested_on_common_paths():
    risks, (contrast,) = study.hold_tables(np.arange(100.0), [90.0, 94.0], 19)
    assert [row["alarmed"] for row in risks] == [9, 5]
    assert [contrast[key] for key in ("both", "a_only", "b_only", "neither", "n")] == [5, 4, 0, 91, 100]
    assert contrast["discordance"] == "SPARSE"


def test_signs_are_averaged_before_inference():
    first = [[81.0, 90.0, np.inf], [81.0, np.inf, 100.0]]
    second = [[81.0, 92.0, np.inf], [81.0, np.inf, 100.0]]
    outcomes, sensitivity = study.loss_tables(np.array([first, second]))
    loss = next(row for row in sensitivity if row["endpoint"] == "L64")
    assert loss["bases"] == 3
    assert loss["mean_difference"] == pytest.approx(-1.0 / 3.0)
    assert [loss[key] for key in ("a_lower", "a_higher", "equal", "invalid")] == [1, 0, 2, 0]
    parts = ("prealarm", "useful", "late", "miss", "invalid")
    assert all(sum(row[key] for key in parts) == row["bases"] for row in outcomes)


def test_both_cutoffs_reuse_one_evaluation_set(tmp_path, monkeypatch):
    events, tables, original = [], {}, study.draw

    def draw(role, first, stop):
        events.append((role, first, stop))
        return original(role, first, stop)

    def save(output, name, table):
        events.append(name)
        tables[name] = table

    monkeypatch.setattr(study, "draw", draw)
    monkeypatch.setattr(study, "save", save)
    study.run(tmp_path, dict(CAL_A=19, CAL_B=19, HOLD=6, ALT=3))
    assert events == [
        "ROLE_LINEAGE", "THEORY", ("CAL_A", 0, 19), ("CAL_B", 0, 19), "CALIBRATION", ("HOLD", 0, 6),
        "HOLD_RISK", "HOLD_CONTRAST", ("ALT", 0, 3), "ALT_PARTITION", "ALT_SENSITIVITY"]
    assert [row["n"] for row in tables["HOLD_RISK"]] == [6, 6]
    assert [row["bases"] for row in tables["ALT_SENSITIVITY"]] == [3, 3]
    assert "DEFERRED" in json.loads((tmp_path / "DESIGN.json").read_text())["notes"]["deferred"]

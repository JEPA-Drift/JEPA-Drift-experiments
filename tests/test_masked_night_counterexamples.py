"""Focused S0 checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_counterexamples as s0
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_monitor import INVALID, MEAN_BANK, NO_ALARM, fit_reference

PRIVATE, SHARED, NULL_TWIN, ALPHA = s0.PRIVATE_TARGET, s0.SHARED_NUISANCE, "NULL_TWIN", 0.05


def _world(nonlinear=False):
    return d0.make_world(e0.SEED, e0.SMOKE.world_id, nonlinear)


def _identity(rows):
    return rows


def _monitor(encode, norm, cohorts):
    return s0._measure(encode, {}, norm, cohorts, (ALPHA,)).monitor(MEAN_BANK, ALPHA)


@pytest.fixture(scope="module")
def drawn():
    norm, cohorts = s0.draw_null_cohorts(_world(), r0.SMOKE)
    null, twins = s0.draw_twins(_world(), r0.SMOKE.n_alt)
    return norm, r0._draw(_world(), r0.SMOKE), {**cohorts, NULL_TWIN: null, **twins}


def test_null_cohorts_reproduce_the_r0_draw(drawn):
    norm, (r0_norm, roles), cohorts = drawn
    np.testing.assert_array_equal(norm, r0_norm)
    for role, key in ((d0.CAL, r0.CAL_COHORT), (d0.HOLD, r0.HOLD_COHORT)):
        np.testing.assert_array_equal(cohorts[role], roles[key])


def test_mechanisms_share_one_null_draw_and_a_fixed_endpoint(drawn):
    _, (_, roles), cohorts = drawn
    null, private, shared = (cohorts[name] for name in (NULL_TWIN, PRIVATE, SHARED))
    assert s0.ENDPOINT == 48 and null.shape == (2, 375, 64)
    target = d0.make_target(_world(), d0.MEAN, d0.KL_LEVELS[1])
    for base in range(len(null)):
        twin, alt = d0.sample_pair(_world(), target, replicate=base)
        np.testing.assert_array_equal(null[base], twin)
        np.testing.assert_array_equal(shared[base], alt)
    np.testing.assert_array_equal(shared, roles[d0.ALT, d0.MEAN, d0.KL_LEVELS[1]])
    for changed in (private, shared):
        np.testing.assert_array_equal(changed[:, :125], null[:, :125])
    np.testing.assert_array_equal(np.delete(private, 48, axis=2), np.delete(null, 48, axis=2))
    moved = private[:, 125:, 48] - null[:, 125:, 48]
    np.testing.assert_allclose(moved, np.sqrt(2.0 * d0.KL_LEVELS[1]), rtol=1e-12)
    np.testing.assert_array_equal(shared[:, :, 48:], null[:, :, 48:])
    assert (shared[:, 125:, :48] != null[:, 125:, :48]).any(axis=2).all()


def test_observed_kl_is_equal_and_spaces_are_labelled():
    facts, covariance = s0.mechanism_facts(_world()), d0.source_covariance(_world())
    null, twins = s0.draw_twins(_world(), 1)
    for name in s0.MECHANISMS:
        shift = (twins[name] - null)[0, 125:].mean(axis=0)
        direct = shift @ np.linalg.solve(covariance, shift) / 2.0
        assert direct == pytest.approx(d0.KL_LEVELS[1], abs=1e-10)
        assert facts[name]["observed_kl"] == pytest.approx(d0.KL_LEVELS[1], abs=1e-10)
    private, shared = facts[PRIVATE], facts[SHARED]
    assert (private["source_space"], shared["source_space"]) == (
        s0.PRIVATE_COORDINATE, s0.SHARED_FACTORS)
    assert private["source_kl"] == pytest.approx(d0.KL_LEVELS[1])
    assert (private["latent_kl"], private["latent_status"]) == (0.0, s0.DEFINED)
    assert shared["latent_kl"] == shared["source_kl"] > shared["observed_kl"]
    assert shared["latent_status"] == s0.DEFINED
    assert (shared["endpoint_shift"], shared["endpoint_kl"]) == (0.0, 0.0)
    assert private["endpoint_kl"] == pytest.approx(d0.KL_LEVELS[1])


def test_nonlinear_requests_are_refused(tmp_path):
    with pytest.raises(ValueError, match="linear counterexample"):
        s0.draw_twins(_world(nonlinear=True), 1)
    with pytest.raises(ValueError, match="linear counterexample"):
        s0.run_cell(d0.NONLINEAR_SHARED, r0.SMOKE, tmp_path / "e0.csv", tmp_path, device="cpu")


def test_shared_motion_does_not_move_the_endpoint(drawn):
    norm, _, cohorts = drawn
    for encode in (_identity, s0.endpoint_rows):
        reference = fit_reference(encode(norm), d0.NORM)
        null, private, shared = (
            r0._score(encode, reference, cohorts[name], d0.CLEAN, False)[0][MEAN_BANK]
            for name in (NULL_TWIN, PRIVATE, SHARED))
        for scores in (private, shared):
            np.testing.assert_array_equal(scores[:, :125], null[:, :125])
        assert (private[:, 125:] != null[:, 125:]).any(axis=1).all()
        if encode is _identity:
            assert (shared[:, 125:] != null[:, 125:]).any(axis=1).all()
        else:
            np.testing.assert_array_equal(shared, null)
    direct = _monitor(s0.endpoint_rows, norm, cohorts)
    np.testing.assert_array_equal(direct.hits[SHARED], direct.hits[NULL_TWIN])


def test_threshold_uses_clean_cal_only(drawn):
    norm, _, cohorts = drawn
    monitor = _monitor(_identity, norm, cohorts)
    reference = fit_reference(norm, d0.NORM)
    cal = r0._score(_identity, reference, cohorts[d0.CAL], d0.CLEAN, False)[0][MEAN_BANK]
    boundary, level = rank_boundary(cal.max(axis=1), ALPHA)
    threshold = monitor.threshold
    assert (threshold.boundary, threshold.rank_level) == (boundary, level)
    assert threshold.binding == (d0.CLEAN,) and d0.CAL not in monitor.hits
    others = {name: 5.0 * paths for name, paths in cohorts.items() if name != d0.CAL}
    inflated = _monitor(_identity, norm, {d0.CAL: cohorts[d0.CAL], **others})
    assert inflated.threshold.boundary == boundary
    assert s0._hold_fields(inflated)["hold_risk"] == 1.0
    assert not np.array_equal(cohorts[d0.CAL][:4], cohorts[d0.HOLD])


def test_nuisance_flags_are_not_useful_detections():
    hits = np.array([100, 126, 250, 251, NO_ALARM])
    private, shared = (s0._outcome_fields(name, hits) for name in (PRIVATE, SHARED))
    assert (private["n_useful"], private["useful_recall"]) == (2, 0.4)
    assert private["mean_loss"] == pytest.approx((125 + 1 + 125 + 125 + 125) / 5)
    assert (shared["n_task_irrelevant"], shared["task_irrelevant_rate"]) == (2, 0.4)
    assert not {"n_useful", "useful_recall", "mean_loss", "mean_delay"} & set(shared)
    assert not {"n_task_irrelevant", "task_irrelevant_rate"} & set(private)
    assert set(s0._base_values(SHARED, hits)) == {s0.TASK_IRRELEVANT}
    hits[4] = INVALID
    assert np.isnan(s0._outcome_fields(SHARED, hits)["task_irrelevant_rate"])


def test_unresolved_paths_withhold_the_arm_row(drawn):
    norm, _, cohorts = drawn
    facts = s0.mechanism_facts(_world())

    def arm_rows(name, first_failed):
        """ARM rows after one loud path of a cohort turns nonfinite at a zero-based tick."""
        paths = cohorts[name].copy()
        paths[0] *= 20.0
        paths[0, first_failed:] = np.nan
        screened = s0._measure(_identity, {}, norm, {**cohorts, name: paths}, (ALPHA,))
        assert screened.failed[name] == 1
        return list(s0._arm_rows(s0.JEPA, screened, facts, (ALPHA,)))

    for name in (d0.HOLD, PRIVATE, SHARED):
        for row in arm_rows(name, 300):
            assert (row["status"], row["n_invalid"], row["hold_n_invalid"]) == (s0.COMPLETE, 0, 0)
            assert row["n_failed"] == int(row["mechanism"] == name)
            assert np.isfinite([row["hold_risk"], row["prealarm_rate"]]).all()
        for row in arm_rows(name, 64):
            unresolved = name in (d0.HOLD, row["mechanism"])
            assert row["status"] == (s0.y2.WITHHELD if unresolved else s0.COMPLETE)
            assert np.isfinite(row["boundary"]) and row["hold_n_base"] == 4
            assert row["hold_n_invalid"] == int(name == d0.HOLD)
            assert row["n_invalid"] == int(row["mechanism"] == name)
            assert (row["hold_risk"] is None) == (name == d0.HOLD)
            assert np.isnan(row["prealarm_rate"]) == (row["mechanism"] == name)


def test_smoke_table_keeps_mechanisms_apart(tmp_path, monkeypatch):
    monkeypatch.setattr(r0, "_draw", lambda *args: pytest.fail("drew the unused R0 ALT targets"))
    csv, private_dir, output = (tmp_path / name for name in ("e0.csv", "private", "s0.csv"))
    assert e0.main(["--cell", d0.LINEAR_SHARED, "--device", "cpu", "--smoke", "--output",
                    str(csv), "--checkpoint-dir", str(private_dir)]) == 0
    command = ["--cell", d0.LINEAR_SHARED, "--device", "cpu", "--smoke", "--e0-csv", str(csv),
               "--e0-checkpoint-dir", str(private_dir), "--output", str(output)]
    assert s0.main(command) == 0
    table = pd.read_csv(output, float_precision="round_trip")
    assert list(table) == list(s0.COLUMNS) and set(table["status"]) == {s0.COMPLETE}
    arms, contrasts = (table[table["record"] == record] for record in (r0.ARM, r0.CONTRAST))
    assert (len(arms), len(contrasts)) == (8, 6) and set(arms["arm"]) == set(s0.ARMS)
    assert s0.DIRECT_ENDPOINT not in set(contrasts["reference_arm"])
    assert set(arms["stratum"]) == {d0.CLEAN} and arms["hold_risk"].notna().all()
    private, shared = (arms[arms["mechanism"] == name] for name in s0.MECHANISMS)
    assert private[["useful_recall", "mean_loss"]].notna().all().all()
    assert private["task_irrelevant_rate"].isna().all() and (private["latent_kl"] == 0.0).all()
    assert shared["task_irrelevant_rate"].notna().all() and (shared["latent_kl"] > 0.0).all()
    assert set(table["latent_status"]) == {s0.DEFINED}
    assert shared[["n_useful", "useful_recall", "mean_loss"]].isna().all().all()
    assert set(contrasts.loc[contrasts["mechanism"] == SHARED, "metric"]) == {s0.TASK_IRRELEVANT}
    with pytest.raises(FileExistsError):
        s0.main(command)

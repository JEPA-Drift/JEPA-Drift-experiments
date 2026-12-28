"""Focused R29-L04 checks on toy codes; run `python -m pytest` from the root."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_f28_l09 as l09
from experiments import dec28_l4_f28_l10 as l10
from experiments import dec28_l4_r29_l04 as r29
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, HOLD, MEAN, NORM, ONSET, PRIVATE_SCALE_X2, TICKS)
from jepadrift.monitors import epoch_tail_bank as tails

VIEW, IDENTITY = r29.VIEWS[0], {
    "lock_sha256": "0" * 64, "code_commit": r29.SYNTHETIC, "device": "cpu"}


@pytest.fixture(scope="module")
def toy():
    """Toy study and the qualified input center."""
    return l09.toy_study(), r29.read_center(tp.read_ready())


@pytest.fixture(scope="module")
def sealed(toy, tmp_path_factory):
    """Toy job after CAL with the file digest of CAL.json."""
    folder = tmp_path_factory.mktemp("sealed")
    fits, members = r29.fit_members(*toy, r29.SYNTHETIC)
    job = r29.Job(r29.SYNTHETIC, *toy, fits, members, {}, results=folder, private=folder,
                  **IDENTITY)
    job, fit = r29.run_fit(job)
    return job, r29.run_cal(job, fit)


def _cuts(**boundaries):
    """Cuts of one view with only their boundaries."""
    return {VIEW: {name: SimpleNamespace(boundary=value) for name, value in boundaries.items()}}


def test_roles_are_disjoint_and_score_fit_is_balanced(monkeypatch):
    """Only the FIT rows are shared by two plans, and no base enters a tail map twice."""
    r29.check_plans()
    final, profile = r29.PLANS[r29.FINAL], r29.PLANS[r29.PROFILE]
    assert [role for role in final if final[role] == profile[role]] == [NORM, r29.KERNEL_FIT]
    assert [final[role].n_base for role in (CAL, HOLD, ALT)] == [512, 1024, 128]
    halves = r29.role_cells(r29.SCORE_FIT, final[r29.SCORE_FIT])
    clean, scaled = (set(halves[l09.NONE, condition]) for condition in b01.STRATA)
    assert len(clean) == len(scaled) == 128 and not clean & scaled
    assert list(r29.role_cells(ALT, final[ALT])) == [
        (MEAN, CLEAN), (MEAN, PRIVATE_SCALE_X2), (COVARIANCE, CLEAN),
        (COVARIANCE, PRIVATE_SCALE_X2)]
    monkeypatch.setitem(final, HOLD, b01.Key(HOLD, 4961500, 8))
    with pytest.raises(ValueError, match="distinct"):
        r29.check_plans()


def test_the_accepted_budget_and_ranks_are_fixed():
    """C08 keeps 48 reference and 15 warm-up rows, and the strict CAL ranks are 25 and 12."""
    r29.check_budget(VIEW, {"reference_rows": 48, "warm_start_rows": 15})
    with pytest.raises(ValueError, match="reference"):
        r29.check_budget(VIEW, {"reference_rows": 16, "warm_start_rows": 15})
    lock = r29.make_lock(tp.read_ready())
    assert lock["ranks"] == {"0.05": 25, "0.025": 12}
    assert lock["members"][r29.C08]["fit_rows"] == 128


def test_scores_units_and_hits_are_causal(sealed):
    """Rows after tick 125 move no earlier score, tail unit or first hit of any rule."""
    job = sealed[0]
    key = job.keys[HOLD]
    rows = r29.draw(job.study, key, (l09.NONE, CLEAN), l10.key_bases(key)[:2])
    later = rows.copy()
    later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
    fit, scores = job.fits[VIEW], []
    for paths in (rows, later):
        codes = ic.encode({VIEW: job.study.views[VIEW]}, paths, {r29.CENTER: job.center})
        scores.append(r29.member_scores(fit, codes[VIEW]))
    assert not np.array_equal(*scores)
    np.testing.assert_array_equal(scores[0][:, :ONSET], scores[1][:, :ONSET])
    units = [tails.tail_units(part, fit.tail_map)[:, :ONSET] for part in scores]
    np.testing.assert_array_equal(*units)
    page, kernel = np.median(scores[0][:, monitor.FIRST_TICK - 1:ONSET], axis=(0, 1))
    cuts = _cuts(PAGE_ALPHA=page, C08_ALPHA=kernel, JOINT_ALPHA=0.0, PAGE_HALF=page,
                 C08_HALF=kernel)
    hits = [r29.rule_hits(job.fits, cuts, VIEW, part) for part in scores]
    early = [np.where(part <= ONSET, part, monitor.NO_ALARM) for part in hits]
    assert (early[0][:, :2] > 0).any()
    np.testing.assert_array_equal(*early)


def test_ties_do_not_cross_and_members_are_attributed_at_the_trigger():
    """A score equal to its cut is silent, and early ticks are not read."""
    fitted = np.broadcast_to(np.arange(1.0, 5.0)[:, None, None], (4, TICKS, 2))
    tail_map = tails.fit_tail_map(fitted, r29.CLOCK, r29.MEMBERS)
    fits, scores = {VIEW: r29.ViewFit(None, None, None, tail_map)}, np.zeros((5, TICKS, 2))
    scores[0, 129:, 0], scores[0, 199:, 1], scores[1, 149:, 1] = 4.5, 4.5, 4.5
    scores[2, 159:], scores[3, 139:, 0], scores[4, :64] = 4.5, 4.0, 99.0
    cuts = _cuts(PAGE_ALPHA=3.0, C08_ALPHA=3.0, JOINT_ALPHA=tail_map.levels[1],
                 PAGE_HALF=4.0, C08_HALF=4.0)
    hits = r29.rule_hits(fits, cuts, VIEW, scores)
    assert hits.tolist() == [
        [130, 200, 130, 130, 130, 200, 130, 200], [-1, 150, 150, 150, -1, 150, -1, 150],
        [160] * 8, [140] + [-1] * 7, [-1] * 8]
    for rule in (r29.JOINT, r29.UNION):
        assert r29.contributions(hits, rule).tolist() == [1, 2, 3, 0, 0]
        fields = r29.attribution_fields(ALT, hits, rule)
        assert [fields[f"n_useful_{name}"] for name in (
            "page_only", "c08_only", "simultaneous")] == [1, 1, 1]
        assert fields["n_prealarm_page_only"] == fields["n_late_c08_only"] == 0
    joint = tails.joint_path(scores, tail_map)
    first = tails.first_crossings(joint, SimpleNamespace(cutoff=tail_map.levels[1]), r29.CLOCK)
    assert first.tolist() == hits[:, 2].tolist()


def test_losses_count_the_alarm_tick_and_charge_their_own_cap():
    """Tick 126 is useful, tick 125 a prealarm and tick 190 late under both losses."""
    hits = np.array([126, 189, 190, 125, -1])
    values, fields = tp.base_values(hits), tp.arm_fields(hits)
    assert values["USEFUL_LOSS"].tolist() == [1.0, 64.0, 125.0, 125.0, 125.0]
    assert values[tp.EPISODE_LOSS].tolist() == [1.0, 64.0, 64.0, 64.0, 64.0]
    assert [fields[f"n_{part}"] for part in ("prealarm", "useful", "late", "miss")] == [1, 2, 1, 1]


def test_cuts_are_the_larger_condition_rank_and_gate_the_later_stages(sealed, monkeypatch):
    """Every cut is a composite, the smaller level has no smaller cut, and order is enforced."""
    job, cal = sealed
    for cuts in r29.read_cuts(job, cal).values():
        for cut in cuts.values():
            assert cut.boundary == max(cut.stratum_boundaries.values())
        assert cuts["PAGE_HALF"].boundary >= cuts["PAGE_ALPHA"].boundary
        assert cuts["C08_HALF"].boundary >= cuts["C08_ALPHA"].boundary
    monkeypatch.setattr(r29, "draw", lambda *_: pytest.fail("a gated role was drawn"))
    with pytest.raises(ValueError, match="CAL.json sha256"):
        r29.run_hold(job, "0" * 64)
    with pytest.raises(FileNotFoundError):
        r29.run_alt(job, cal, "0" * 64)
    changed = job._replace(members={})
    with pytest.raises(ValueError, match="FIT.json members"):
        r29.run_hold(changed, cal)


def test_the_toy_run_publishes_every_rule_and_refuses_a_second_run(toy, tmp_path):
    """Counts partition the bases, worst rows follow both targets, and RUN.json is last."""
    places = {"results": tmp_path / "results", "private": tmp_path / "private"}
    r29.run_job(r29.SYNTHETIC, *toy, **places, **IDENTITY)
    hold, alt = (pd.read_csv(places["results"] / f"{role}.csv") for role in (HOLD, ALT))
    assert hold["record"].value_counts().to_dict() == {r0.CONTRAST: 30, r0.ARM: 24}
    assert alt["record"].value_counts().to_dict() == {
        r0.CONTRAST: 300, r29.WORST_CONTRAST: 90, r29.WORST: 72, r0.ARM: 48}
    arms = alt[alt["record"] == r0.ARM]
    parts = arms[["n_prealarm", "n_useful", "n_late", "n_miss", "n_invalid"]]
    assert (parts.sum(axis=1) == 6).all()
    banks = arms[arms["rule"].isin([r29.JOINT, r29.UNION])]
    names = [f"n_alarm_{name.lower()}" for name in r29.CONTRIBUTIONS[1:]]
    alarms = banks[["n_prealarm", "n_useful", "n_late"]].sum(axis=1)
    assert (banks[names].sum(axis=1) == alarms).all()
    assert set(arms.loc[arms["rule"] == r29.C08, "c08_fit_rows"]) == {128}
    assert set(arms.loc[arms["rule"] == r29.PAGE, "c08_fit_rows"]) == {0}
    worst = alt[(alt["record"] == r29.WORST) & (alt["metric"] == tp.EPISODE_LOSS)]
    expected = worst[["value_location", "value_shared_covariance"]].max(axis=1)
    np.testing.assert_allclose(worst["worst_value"], expected)
    run = json.loads((places["results"] / "RUN.json").read_text())
    cells = [run["projection"][role]["base_cells"] for role in (r29.SCORE_FIT, CAL, HOLD, ALT)]
    assert cells == [256, 1024, 2048, 512]
    assert not places["private"].stat().st_mode & 0o077
    with pytest.raises(FileExistsError):
        r29.run_job(r29.SYNTHETIC, *toy, **places, **IDENTITY)

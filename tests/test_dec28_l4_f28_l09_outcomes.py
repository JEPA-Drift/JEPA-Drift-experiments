"""Focused contracts of the F28-L09 outcomes: pins, cutoffs, failures, contrasts and the smoke."""
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l09 as l09
from experiments import dec28_l4_f28_l09_outcomes as l09r
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, HOLD, MEAN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_train import COMPLETE

PUBLISHED = Path(__file__).parents[1] / "results" / "dec28_l4_f28_l09"
ARM, START = l09.ARMS[0], l09.START


@pytest.fixture(scope="module")
def toy():
    """Toy study with its frozen arms."""
    study = l09.toy_study()
    return study, l09.fit_arms(study, l09.TOY)[0]


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Arguments of verify after one complete smoke."""
    public, private = (tmp_path_factory.mktemp(name) for name in ("public", "private"))
    private.chmod(0o700)
    assert l09r.main(["smoke", "--output-dir", str(public), "--private-dir", str(private)]) == 0
    found = {stage: e0._sha256((public / f"{stage}.json").read_bytes())
             for stage in (l09.FIT, l09.DEV, *l09r.STAGES)}
    return SimpleNamespace(
        published=public, output_dir=public, private_dir=private, scope=l09.TOY, device="cpu",
        code_commit=None, pins={stage: found[stage] for stage in (l09.FIT, l09.DEV)},
        **{f"{stage.lower()}_sha256": found[stage] for stage in l09r.STAGES})


@pytest.fixture(scope="module")
def approved(smoke):
    """Approved with all three smoke stages."""
    found = l09r.bind(smoke)
    for stage in l09r.STAGES:
        found = l09r.approve(smoke, found, stage)
    return found


def _cal_arrays():
    """(CLEAN maxima, arrays of every track), with X2 maxima of twice the CLEAN ones."""
    clean = 1.0 + np.random.default_rng(0).random((20, 2))
    return clean, {l09r.label(*track, l09.NONE, stratum): scale * clean
                   for track in l09r.TRACKS
                   for stratum, scale in ((CLEAN, 1.0), (PRIVATE_SCALE_X2, 2.0))}


def _fit_arms(refused=()):
    return {name: {"kernel_status": l09.REFUSED if name in refused else l09.ACCEPTED}
            for name in l09.ARMS}


def test_accepted_files_bind_at_the_registered_sizes_without_a_draw(monkeypatch):
    monkeypatch.setattr(l09, "draw_batch", None)
    found = l09r.bind(SimpleNamespace(
        published=PUBLISHED, scope=l09.PRODUCTION, pins=l09r.PUBLISHED))
    keys = l09r.COHORTS[l09.PRODUCTION]
    assert [keys[stage].n_base for stage in l09r.STAGES] == [512, 1024, 128]
    assert l09r.BATCH[l09.PRODUCTION] == 16 and len(found.dev_cells) == 72
    for stage in (HOLD, ALT):
        with pytest.raises(ValueError, match="approved records"):
            l09r.open_role(found, stage)


def test_batch_lock_follows_dev_cost_and_equal_scores():
    table = out.read_table((PUBLISHED / "DEV.csv").read_bytes())
    l09r.check_batch(table, {"16": 0.0}, l09.PRODUCTION)
    with pytest.raises(ValueError, match="gaps"):
        l09r.check_batch(table, {"16": 1e-12}, l09.PRODUCTION)
    table.loc[table["batch_bases"] == 16, "projected_seconds"] *= 2.0
    with pytest.raises(ValueError, match="lowest DEV cost"):
        l09r.check_batch(table, {"16": 0.0}, l09.PRODUCTION)


def test_cutoffs_rank_each_regime_and_endpoint_before_the_composite():
    (clean, arrays), arms = _cal_arrays(), _fit_arms()
    rows = l09r.seal_cuts(arms, arrays)
    statuses, cuts = l09r.read_cuts(arms, rows, arrays)
    assert set(statuses.values()) == {COMPLETE} and len(cuts) == 24
    for endpoint, top in ((pc.BASE_ANY, clean.max()), (pc.PLUS, clean[:, 0].max())):
        cut = cuts[ARM, l09.KERNEL, endpoint]
        assert cut.stratum_boundaries == {CLEAN: top, PRIVATE_SCALE_X2: 2.0 * top}
        assert cut.boundary == 2.0 * top and cut.binding == (PRIVATE_SCALE_X2,)
    rows[0]["cut"]["boundary"] += 1e-9
    with pytest.raises(ValueError, match="sealed"):
        l09r.read_cuts(arms, rows, arrays)


def test_invalid_and_refused_arms_keep_their_status():
    (_, arrays), arms = _cal_arrays(), _fit_arms(refused=(ARM,))
    name = l09r.label(ARM, l09.PAGE, l09.NONE, CLEAN)
    arrays[name] = arrays[name].copy()
    arrays[name][3, 1] = np.nan
    statuses, cuts = l09r.read_cuts(arms, l09r.seal_cuts(arms, arrays), arrays)
    assert statuses[ARM, l09.PAGE, pc.BASE_ANY] == r0.CAL_INVALID
    assert statuses[ARM, l09.PAGE, pc.PLUS] == COMPLETE
    assert {statuses[ARM, l09.KERNEL, one] for one in l09r.ENDPOINTS} == {l09.REFUSED}
    assert len(statuses) == 24 and len(cuts) == 21


def test_failed_path_is_invalid_from_its_first_bad_tick(toy):
    state = toy[1][ARM].kernel
    paths = np.random.default_rng(1).standard_normal((2, TICKS, 8))
    expected = l09.kernel_scores(state, paths)
    paths[1, 199] = 1e200
    scores = l09r.kernel_scores(state, paths)
    np.testing.assert_array_equal(scores[0], expected[0])
    np.testing.assert_array_equal(scores[1, :199], expected[1, :199])
    assert np.isnan(scores[1, 199:]).all()
    for boundary, hits in ((1e9, [monitor.NO_ALARM, monitor.INVALID]), (-1e9, [START + 1] * 2)):
        cut = monitor.Threshold(boundary, 0.05, 0.05, (CLEAN,), {CLEAN: boundary}, 20, TICKS)
        assert monitor.first_alarms(scores, cut).tolist() == hits


def test_direct_scores_repeat_both_detectors(toy):
    study, frozen = toy
    key, state = l09r.COHORTS[l09.TOY][ALT], l09r.state_arrays(frozen)
    cell, bases = l09.Cell(ALT, COVARIANCE, PRIVATE_SCALE_X2), range(key.first, key.first + 1)
    _, _, codes, scores = l09r.score_batch(study, frozen, key, cell, bases, {})
    for name, (transform, _) in frozen.items():
        path = l09.map_arm(name, transform, codes[pc.ARMS[name].view])[1]
        parts = [state[l09r.label("STATE", name, part)] for part in l09r.KERNEL_STATE]
        for detector, direct in ((l09.PAGE, l09r.direct_page(path)),
                                 (l09.KERNEL, l09r.direct_kernel(*parts, path))):
            np.testing.assert_allclose(
                direct[START:], scores[name, detector][1, START:], rtol=1e-9, atol=1e-9)


def test_interaction_subtracts_the_page_repair_on_each_base():
    sides = list(np.random.default_rng(2).choice([-1, 70, 126, 189, 190, 300], (4, 16, 2)))
    for stage, endpoint in ((HOLD, pc.BASE_ANY), (ALT, pc.BASE_ANY), (ALT, pc.PLUS)):
        read = [hits[:, [0, 0]] if endpoint == pc.PLUS else hits for hits in sides]
        for metric in l09r.METRICS[stage]:
            values = [l09r.base_values(stage, endpoint, hits)[metric] for hits in sides]
            found = l09r.compare(metric, values)
            repairs = [l09r.compare(metric, values[first:first + 2])["delta"] for first in (0, 2)]
            assert found["delta"] == pytest.approx(repairs[0] - repairs[1])
            for size in (2, 4):
                direct = l09r.direct_contrast(metric, [hits.tolist() for hits in read[:size]])
                measured = l09r.compare(metric, values[:size])
                assert all(out.agree(measured.get(name, math.nan), value)
                           for name, value in direct.items())
    sides[3][5, 0] = monitor.INVALID
    values = [l09r.base_values(ALT, pc.BASE_ANY, hits)[l09.f28.USEFUL_LOSS] for hits in sides]
    found = l09r.compare(l09.f28.USEFUL_LOSS, values)
    assert found == {"status": r0.PAIR_INVALID, "n_pairs": 15}


def test_smoke_reports_every_registered_row(smoke, approved):
    hold, alt = (out.read_table((smoke.published / f"{stage}.csv").read_bytes())
                 for stage in (HOLD, ALT))
    assert hold["record"].value_counts().to_dict() == {l09r.RISK: 48, l09r.RISK_CONTRAST: 60}
    assert alt["record"].value_counts().to_dict() == {r0.ARM: 96, r0.CONTRAST: 480}
    questions = alt["question"].value_counts().to_dict()
    assert questions == {l09r.DETECTOR: 192, l09r.REPAIR: 192, l09r.INTERACTION: 96}
    names = ["arm", "detector", "endpoint", "condition"]
    risks = hold[hold["record"] == l09r.RISK].set_index(names)["attained_risk"]
    for row in alt[alt["record"] == r0.ARM].to_dict("records"):
        assert row["attained_risk"] == risks[tuple(row[name] for name in names)]
    kernel = alt[(alt["record"] == r0.ARM) & (alt["detector"] == l09.KERNEL)]
    assert set(kernel["warm_start_rows"]) == {15}
    assert set(kernel["first_tick_without_fit_rows"]) == {80}
    assert set(alt["anytime_validity"]) == set(alt["risk_equivalence"]) == {"NOT_ESTABLISHED"}
    assert set(approved.statuses.values()) == {COMPLETE}
    assert list(approved.records) == list(l09r.STAGES)


def test_refused_arm_keeps_its_rows_and_empties_its_contrasts(approved):
    lost = [(ARM, l09.KERNEL, endpoint) for endpoint in l09r.ENDPOINTS]
    changed = approved._replace(
        cuts={place: cut for place, cut in approved.cuts.items() if place not in lost},
        statuses={**approved.statuses, **dict.fromkeys(lost, l09.REFUSED)})
    cohorts = approved.records[ALT]["cohorts"]
    table = out.read_table(out.fair_bytes(l09r.make_table(changed, ALT, cohorts, None)))
    l09r.check_direct(table, changed, ALT)
    counts = table["status"].value_counts().to_dict()
    assert counts == {COMPLETE: 472, r0.PAIR_UNUSABLE: 96, l09.REFUSED: 8}


def test_changed_first_hit_is_found(approved):
    name = l09r.label(ARM, l09.PAGE, pc.BASE_ANY, MEAN, CLEAN)
    hits = approved.values[ALT][name].copy()
    hits[0, 0] = 127 if hits[0, 0] != 127 else 128
    changed = approved._replace(
        values={**approved.values, ALT: {**approved.values[ALT], name: hits}})
    table = out.read_table(out.fair_bytes(l09r.make_table(
        approved, ALT, approved.records[ALT]["cohorts"], None)))
    with pytest.raises(ValueError, match="differences"):
        l09r.check_direct(table, changed, ALT)


def test_stages_refuse_reruns_and_other_digests(smoke):
    with pytest.raises(ValueError, match="still be closed"):
        l09r.run_stage(smoke, HOLD)
    other = SimpleNamespace(**{**vars(smoke), "cal_sha256": "0" * 64})
    with pytest.raises(ValueError, match="sha256"):
        l09r.run_verify(other)
    other.cal_sha256 = None
    with pytest.raises(ValueError, match="needs the approved"):
        l09r.approve(other, l09r.bind(other), CAL)


def test_projected_cost_stops_before_the_role_opens(smoke, toy, monkeypatch):
    monkeypatch.setattr(l09r, "STAGE_SECONDS", 0.0)
    with pytest.raises(ValueError, match="projects to"):
        l09r.requalify(l09r.bind(smoke), toy[0], CAL)

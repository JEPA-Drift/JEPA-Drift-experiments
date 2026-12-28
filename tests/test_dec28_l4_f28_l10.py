"""Focused F28-L10 checks on small synthetic codes; run `python -m pytest` from the root."""
import json
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b11 as b11
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l10 as l10
from experiments import masked_night_data as d0
from jepadrift.monitors import epoch_tail_bank as tails

ROOT, VIEW, RAW, ODD = Path(__file__).parents[1], "JEPA", l10.RAW, l10.ODD
READY = [path for path in (
    ROOT / "peer/f28-i04/READY.json",
    ROOT / "results/dec28_ia/f28_i04_tail_bank_pilot/READY.json") if path.is_file()]


@pytest.fixture(scope="module")
def codes():
    """Four bases of paired codes with another center and scale in every column."""
    z = np.random.default_rng(28).standard_normal((4, 2, 375, 8))
    return 3.0 + np.arange(1.0, 9.0) * z


@pytest.fixture(scope="module")
def fits(codes):
    """Raw and odd NORM maps of one view."""
    return {(VIEW, part): pc.fit_arm(f"{part}_{VIEW}8", codes) for part in (RAW, ODD)}


def test_design_pins_the_peer_and_its_arms():
    """The kernel has its published bytes, and only the union has cutoffs at alpha / 2."""
    fixed = l10.design()
    assert len(fixed["arms"]) == 9
    levels = {(arm["rule"], arm["level_per_cutoff"], arm["n_cutoffs"]) for arm in fixed["arms"]}
    assert levels == {("FOUR_DEV_MEAN", 0.05, 1), ("TAIL_UNIT", 0.05, 1),
                      ("MEMBER_UNION", 0.025, 2), ("ORACLE", 0.05, 1)}
    assert {arm["matched_target"] for arm in fixed["arms"] if arm["rule"] != "ORACLE"} == {"NONE"}
    assert all(l10.SPREAD in arm["channels"] for arm in fixed["arms"] if arm["rule"] != "ORACLE")


@pytest.mark.skipif(not READY, reason="the F28-I04 READY file is not in this checkout")
def test_the_ready_file_names_this_kernel():
    """The pinned READY file agrees with the clock and operators of the imported module."""
    l10.check_ready(READY[0])


def test_final_roles_are_closed_and_score_fit_bases_are_disjoint():
    """No stage draws a final role, W101 has no toy role, and a map entry is its own base."""
    l10.check_plans()
    closed = list(product(l10.PLANS, l10.CLOSED, l10.OPEN))
    closed += [(l10.PRODUCTION, role, l10.WITNESS) for role in l10.OPEN[l10.WITNESS]]
    for place in closed:
        with pytest.raises(ValueError, match="is closed in stage"):
            l10.open_key(*place)
    key = l10.PLANS[l10.PRODUCTION][l10.SCORE_FIT]
    clean, scaled = l10.regime_bases(key).values()
    assert len(clean) == len(scaled) == 512 and not set(clean) & set(scaled)
    assert sorted((*clean, *scaled)) == list(l10.key_bases(key))


def test_channels_are_the_accepted_scores(fits, codes):
    """Raw channels keep the B11 bits, the odd one is its Page score, and a failure raises."""
    scores = l10.channel_scores(fits, VIEW, codes)
    members = b11.member_scores(fits[VIEW, RAW], codes)
    for channel, member in l10.MEMBER.items():
        found = scores[..., l10.CHANNELS.index(channel)]
        np.testing.assert_array_equal(found, members[member].path)
    paths = b03.map_paths(fits[VIEW, ODD], pc.arm_codes(f"{ODD}_{VIEW}8", codes))
    expected = b03.score(b11.LOCATION, fits[VIEW, ODD], paths)
    np.testing.assert_array_equal(scores[..., 1], expected.reshape(4, 2, 375))
    broken = codes.copy()
    broken[1, 0, 200, 3] = np.nan
    with pytest.raises(ValueError, match="2 failed paths"):
        l10.channel_scores(fits, VIEW, broken)


def test_tail_units_are_conservative_causal_and_saturated():
    """A tie counts as reached, a drop keeps the maximum, and no unit passes log(n + 1)."""
    fitted = np.broadcast_to(np.arange(1.0, 5.0)[:, None, None], (4, 375, 3))
    tail_map = tails.fit_tail_map(fitted, l10.CLOCK, l10.CHANNELS)
    scores = np.full((1, 2, 375, 3), 0.5)
    scores[0, 0, :64], scores[0, 0, 100, 0], scores[0, 0, 200, 0] = 99.0, 2.0, 4.5
    units, expected = l10.tail_paths(tail_map, scores), np.zeros(375)
    expected[100:200], expected[200:] = np.log(5.0 / 4.0), np.log(5.0)
    np.testing.assert_allclose(units[0, 0, :, 0], expected)
    assert not units[0, 1].any() and not units[0, 0, :, 1:].any()
    prefix = l10.tail_paths(tail_map, scores[:, :, :150])
    np.testing.assert_array_equal(prefix, units[:, :, :150])
    stored = tails.epoch_maxima(fitted, l10.CLOCK)
    assert l10.restore_map(stored[::-1]).sha256() == tail_map.sha256()


def test_cutoffs_are_the_larger_regime_ranks_of_the_peer_rule():
    """Joint arms share one cutoff at alpha, and the union ranks each member at alpha / 2."""
    rng = np.random.default_rng(5)
    maxima = {stratum: scale * rng.gamma(2.0, size=(512, 3))
              for stratum, scale in zip(b01.STRATA, (1.0, 1.5))}
    paths = [np.broadcast_to(values[:, None], (512, 375, 3)) for values in maxima.values()]
    for arm in l10.ARMS.values():
        own = [part[..., l10.columns(arm)] for part in paths]
        if arm.rule == l10.UNION:
            peer = [tails.fit_member_thresholds(part, l10.CLOCK, l10.ALPHA) for part in own]
        else:
            peer = [[tails.fit_joint_threshold(part.max(axis=2), l10.CLOCK, l10.ALPHA)]
                    * len(arm.channels) for part in own]
        expected = [max(cut.cutoff for cut in pair) for pair in zip(*peer)]
        cuts = l10.rank_arm(arm, maxima, np.arange(512))
        assert [cuts[channel].boundary for channel in arm.channels] == expected
        assert {cut.rank for part in peer for cut in part} == {
            501 if arm.rule == l10.UNION else 488}


def test_first_members_ties_and_strict_cutoffs():
    """Equal ticks are ties, an equal score is no crossing, and early ticks are not read."""
    values = np.zeros((2, 2, 375, 2))
    values[0, 0, 129:, 0], values[0, 0, 199:, 1] = 2.0, 2.0
    values[0, 1, 259:] = 2.0
    values[1, 0, :64], values[1, 0, 64:] = 9.0, 1.0
    values[1, 1, 69:, 1] = 2.0
    members = l10.member_hits(values, [1.0, 1.0])
    assert members.tolist() == [[[130, 200], [260, 260]], [[-1, -1], [-1, 70]]]
    fields = l10.outcome_fields(l10.ARMS["RAW_TAIL_UNIT"], d0.ALT, members)
    expected = {
        "n_signed_paths": 4, "n_first_location": 1, "n_first_covariance": 1, "n_first_tie": 1,
        "n_useful_first_location": 1, "n_useful_first_covariance": 0, "n_useful_first_tie": 0,
        "n_cross_location": 2, "n_cross_covariance": 3, "mean_cross_tick_location": 195.0,
        "mean_loss": 95.0}
    assert {name: fields[name] for name in expected} == expected


def test_the_worst_target_is_the_larger_loss():
    """Both targets enter one row per regime, and an oracle has none."""
    shared = {"record": l10.TARGET, "view": VIEW, "condition": d0.CLEAN, "n_base": 2,
              **dict.fromkeys(b03.RISK, 0.0)}
    table = [{**shared, **l10.arm_fields(name), "target": target, "mean_loss": loss}
             for name, target, loss in (
                 ("ODD_TAIL_UNIT", d0.MEAN, 90.0), ("ODD_TAIL_UNIT", d0.COVARIANCE, 120.0),
                 ("ORACLE_ODD_LOCATION", d0.MEAN, 80.0))]
    (row,) = l10.worst_rows(table)
    found = [row[name] for name in ("worst_target", "worst_target_loss", "other_target_loss")]
    assert found == [d0.COVARIANCE, 120.0, 90.0]


def test_the_anchor_must_repeat_the_published_scales():
    """Equal B11 scales and transforms pass, and one changed scale is refused."""
    _, reference = l10.toy_study()
    sealed = l10.fit_anchor(reference)[2]
    scales = {view: {member: part["scales"][channel] for channel, member in l10.MEMBER.items()}
              for view, part in sealed.items()}
    body = {"transforms": {view: {"transform_sha256": part["transform_sha256"][RAW]}
                           for view, part in sealed.items()}}
    reference = reference._replace(locked=SimpleNamespace(body=body, scales=scales))
    assert l10.fit_anchor(reference)[2] == sealed
    scales["PCA"][b11.SPREAD] *= 2.0
    with pytest.raises(ValueError, match="PCA B11 scales is"):
        l10.fit_anchor(reference)


def test_smoke_exercises_every_record_on_toy_keys_only(tmp_path, monkeypatch):
    """The whole path runs on toy keys, first members add up, and nothing is overwritten."""
    drawn, rows, pair = [], d0.sample_rows, d0.sample_pair

    def sample_rows(world, role, n, *, replicate=0):
        drawn.append((role, replicate))
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        drawn.append((d0.ALT, replicate))
        return pair(world, target, replicate=replicate)

    monkeypatch.setattr(d0, "sample_rows", sample_rows)
    monkeypatch.setattr(d0, "sample_pair", sample_pair)
    public, private = tmp_path / "public", tmp_path / "private"
    public.mkdir()
    private.mkdir(mode=0o700)
    command = ["smoke", "--output-dir", str(public), "--private-dir", str(private)]
    assert l10.main(command) == 0
    keys = l10.PLANS[l10.TOY].values()
    allowed = {(key.role, base) for key in keys for base in l10.key_bases(key)}
    assert set(drawn) == allowed | {(d0.PRETRAIN, 0)}
    fit, dev = (pd.read_csv(public / f"{stage}.csv") for stage in ("FIT", "DEV"))
    assert fit["record"].value_counts().to_dict() == {"SCALE": 12, "TAIL_MAP": 12}
    assert dev["record"].value_counts().to_dict() == {
        "CHECK": 24, "TIMING": 4, "PROJECTION": 3, "RISK": 72, "TARGET": 120, "WORST": 48}
    cells = dev[dev["record"].isin(["RISK", "TARGET"])]
    first = cells[["n_first_location", "n_first_covariance", "n_first_tie"]].fillna(0).sum(axis=1)
    assert (first == cells["n_alarm_pos"] + cells["n_alarm_neg"]).all()
    record = json.loads((public / "DEV.json").read_text())
    assert (record["scope"], record["closed_roles"]) == (l10.TOY, ["CAL", "HOLD", "ALT"])
    with pytest.raises(FileExistsError):
        l10.main(command)

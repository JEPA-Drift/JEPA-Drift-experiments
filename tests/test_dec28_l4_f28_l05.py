"""Focused F28-L05-K checks on toy views and DEV keys; run `python -m pytest` from the root."""
import inspect
import json
from itertools import product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as input_center
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05 as l05
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments.masked_night_reconstruction import array_sha256

CLEAN, SCALED = b01.STRATA
JOINT, CODE = "ODD_JEPA8_PLUS_SKETCH8", "ODD_JEPA8"
HIDDEN = l05.KEYS[f28.DEV_EPISODE, l05.PRIVATE_MEAN]


@pytest.fixture(scope="module")
def toy():
    """Toy study with the fits of its NORM codes."""
    study = l05.toy_study()
    return SimpleNamespace(study=study, fits=l05.fit_channels(study)[0])


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """One toy pass through the command line, with every generator draw recorded."""
    path, draws = tmp_path_factory.mktemp("l05"), []
    rows, pair = d0.sample_rows, d0.sample_pair
    (path / "private").mkdir()

    def sample_rows(world, role, n, *, replicate=0):
        """Record the generator role and replicate of null rows."""
        draws.append((role, replicate))
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        """Record the replicate of an episode base."""
        draws.append((d0.ALT, replicate))
        return pair(world, target, replicate=replicate)

    table, hits, receipt = path / "dev.csv", path / "private" / "hits.csv", path / "dev.json"
    argv = ["toy", "--output", str(table), "--hits", str(hits), "--receipt", str(receipt)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(d0, "sample_rows", sample_rows)
        patch.setattr(d0, "sample_pair", sample_pair)
        assert l05.main(argv) == 0
    return SimpleNamespace(
        argv=argv, draws=draws, receipt=json.loads(receipt.read_text()),
        **{name: pd.read_csv(file, float_precision="round_trip")
           for name, file in (("table", table), ("hits", hits))})


def keep(_, scores):
    """Reader that keeps every score."""
    return scores


def test_the_contract_keeps_the_reserved_region(tmp_path):
    """The coordinates are disjoint, no other study is in the region, and finals are closed."""
    assert {place: tuple(key) for place, key in l05.KEYS.items() if place[0] not in l05.OPEN} == {
        ("CAL", "NONE"): ("CAL", 7110000, 512), ("HOLD", "NONE"): ("HOLD", 7120000, 1024),
        ("ALT", "SHARED_MEAN"): ("ALT", 7130000, 128),
        ("ALT", "PRIVATE_MEAN"): ("ALT", 7140000, 128)}
    groups = [b01.KEYS, b06.KEYS, b15.KEYS, f28.KEYS, input_center.RESERVED, *pc.KEYS.values(),
              *(plan.keys for plan in input_center.PLANS.values())]
    for key in (key for group in groups for key in group.values()):
        assert key.first + key.n_base <= 7100000
    for wrong in ((7199990, 20), (7110511, 4), (7099999, 1)):
        with pytest.raises(ValueError, match="must be disjoint and lie in"):
            l05.check_keys({**l05.KEYS, "wrong": b01.Key(d0.ALT, *wrong)})
    assert l05.main(["contract", "--output", str(tmp_path / "contract.json")]) == 0
    fixed = json.loads((tmp_path / "contract.json").read_text())
    closed = {part["role"] for part in fixed["coordinates"] if part["state"] != "OPEN"}
    assert closed == {"CAL", "HOLD", "ALT"} == set(fixed["gates"])
    assert l05.CASE in f28.CASES and fixed["case"] == ["EPISODE_126_64", 126, 64, 189]
    assert set(fixed["unavailable"]) == {"ODD_JEPA16", "ODD_RECONSTRUCTION16"}


def test_the_private_mean_doubles_with_its_noise():
    """One hidden column moves at ticks 126 to 189, with the KL of the shared mean everywhere."""
    source = b15.make_source()
    axis = l05.hidden_axis(source, HIDDEN.first)
    # Replicates of no coordinate, so that no final support is read.
    assert len({l05.hidden_axis(source, base) for base in range(7105000, 7105128)}) > 8
    for stratum, gain in ((CLEAN, 1.0), (SCALED, 2.0)):
        cell = l05.Cell(f28.DEV_EPISODE, l05.PRIVATE_MEAN, stratum)
        null, (plus, minus) = l05.draw_base(source, cell, HIDDEN.first)
        twin = r0.apply_stratum(null[None], stratum, False)[0]
        ticks, columns = np.nonzero(plus != twin)
        assert set(ticks + 1) == set(range(126, 190)) and set(columns) == {48 + axis}
        shift = (plus - twin)[ticks, columns]
        np.testing.assert_allclose(shift, gain * np.sqrt(2.0 * b01.KL), rtol=1e-12)
        np.testing.assert_array_equal(minus, -plus)
        for mean in (source.shift, l05.private_shift(axis)):
            assert l05.source_kl(source, mean, stratum) == pytest.approx(b01.KL, rel=1e-9)
    with pytest.raises(ValueError, match="is outside"):
        l05.draw_base(source, cell, HIDDEN.first + HIDDEN.n_base)


def test_the_raw_maps_use_pretrain_alone():
    """The basis is that of the frozen PCA family, and the sketch reads only its residual."""
    rows = d0.sample_rows(b15.make_source().world, d0.PRETRAIN, l05.TOY_PRETRAIN)
    maps, family = l05.fit_maps(rows, d0.PRETRAIN), l12.linear_family(rows).views
    for name, width in ((risk.PCA, 8), (l05.PCA16, 16)):
        state = family[l12.DIRECT, risk.PCA, width].fields["state_sha256"]
        assert l05.map_sha256(maps[name]) == state
    first, sketch = maps[risk.PCA], maps[l05.SKETCH8]
    z = (rows - first.mean) * first.gain
    residual = z - (z @ first.weights) @ first.weights.T
    np.testing.assert_allclose(residual @ sketch.weights, sketch.transform(rows), atol=1e-9)
    np.testing.assert_allclose(sketch.weights.T @ sketch.weights, np.eye(8), atol=1e-12)
    for name in (l05.SKETCH8, l05.RANDOM16):
        assert (np.sum(maps[name].weights[48:] ** 2, axis=1) > 0.0).all()
    assert not np.allclose(l05._gaussian(l05.SKETCH8), l05._gaussian(l05.RANDOM16)[:, :8])
    assert [arm for arm, parts in l05.ARMS.items() if l05.SKETCH8 in parts] == list(l05.CODE_OF)
    with pytest.raises(ValueError, match="fitted on PRETRAIN rows only"):
        l05.fit_maps(rows, d0.NORM)


def test_a_foreign_lineage_is_refused(monkeypatch):
    """The raw maps need the PRETRAIN rows and the PCA8 state of the frozen views."""
    source = b15.make_source()
    rows = d0.sample_rows(source.world, d0.PRETRAIN, 512)
    state = l12.linear_family(rows).views[l12.DIRECT, risk.PCA, 8].fields["state_sha256"]
    fields = {"n_pretrain": 512, "pretrain_sha256": array_sha256(rows), "state_sha256": state}

    def load(**changed):
        """Study of frozen views with changed metadata."""
        view = l24.FrozenView(
            MappingProxyType({**fields, **changed}), np.asarray, lambda part: part[:, :8].copy())
        frozen = f28.Encoders(dict.fromkeys((arm for _, arm, _ in risk.VIEWS), view), source)
        monkeypatch.setattr(f28, "load_encoders", lambda *args, device: frozen)
        return l05.load_study("l05.csv", "l13", "b03", device="cuda:0")

    assert load().identity["pca8_state_sha256"] == state
    for name in ("pretrain_sha256", "state_sha256"):
        with pytest.raises(ValueError, match="sha256 is .* expected 'other'"):
            load(**{name: "other"})


@pytest.mark.parametrize("tick", (65, 126, 190))
def test_a_changed_future_moves_no_earlier_score(toy, tick):
    """Rows from one tick on, changed before the encoders, leave every earlier score as it is."""
    cell, bases = l05.Cell(f28.DEV_RISK, l05.NONE, SCALED), (7101100, 7101101)
    paths = np.stack([l05.draw_base(toy.study.source, cell, base)[1] for base in bases])
    changed, found = paths.copy(), []
    changed[:, :, tick - 1:] *= -3.0
    for part in (paths, changed):
        codes = l05.encode(toy.study.views, part)
        found.append({**l05.operational_scores(toy.fits, codes),
                      **l05.privileged_scores(toy.fits, codes, [2, 9])})
    for arm in l05.SCORED:
        before, after = (scores[arm] for scores in found)
        assert not (before[..., :64] > 0.0).any() and np.isfinite(before).all()
        np.testing.assert_array_equal(after[..., :tick - 1], before[..., :tick - 1])
        assert (after[..., tick - 1:] != before[..., tick - 1:]).any()


def test_only_open_coordinates_are_drawn(toy, run):
    """The pass draws PRETRAIN, NORM and DEV keys alone, and every other use is refused."""
    expected = {(key.role, base) for (role, _), key in l05.KEYS.items() if role in l05.OPEN
                for base in range(key.first, key.first + key.n_base)}
    assert set(run.draws) == expected | {(d0.PRETRAIN, 0)}
    for place in [place for place in l05.KEYS if place[0] not in l05.OPEN]:
        with pytest.raises(ValueError, match="closed for drawing"):
            l05.audit(toy.study, toy.fits, {}, place)
    for role, use in ((d0.CAL, "drawing"), (f28.DEV_RISK, "ranking"), (d0.HOLD, "ranking")):
        with pytest.raises(ValueError, match=f"closed for {use}"):
            l05.rank_arms(toy.study, toy.fits, role)
    for place, message in (((f28.DEV_RISK, l05.SHARED_MEAN, CLEAN), "undeclared coordinate"),
                           ((d0.NORM, l05.NONE, SCALED), "undeclared condition")):
        with pytest.raises(ValueError, match=message):
            l05.scan(toy.study, toy.fits, l05.Cell(*place), keep, l05.OPEN)


def test_operational_arms_cannot_see_the_support(toy, monkeypatch):
    """Another hidden column changes the privileged benchmark and nothing operational."""
    cell, real = l05.Cell(f28.DEV_RISK, l05.NONE, CLEAN), l05.hidden_axis
    before = l05.scan(toy.study, toy.fits, cell, keep, l05.OPEN)[0]
    monkeypatch.setattr(l05, "hidden_axis", lambda *place: (real(*place) + 5) % 16)
    after = l05.scan(toy.study, toy.fits, cell, keep, l05.OPEN)[0]
    for arm in l05.ARMS:
        np.testing.assert_array_equal(after[arm], before[arm])
    assert (after[l05.KNOWN_AXIS] != before[l05.KNOWN_AXIS]).any()
    for name, fit in l05.fit_channels(toy.study)[0].items():
        digests = [b02.transform_sha256(part, b02.DIAGONAL) for part in (fit, toy.fits[name])]
        assert digests[0] == digests[1]
    assert set(inspect.signature(l05.operational_scores).parameters) == {"fits", "codes"}
    assert not any(l05.PRIVATE16 in channels for channels in (l05.BLIND, *l05.ARMS.values()))


def test_the_joint_cutoff_ranks_both_channels_and_both_signs(toy, run):
    """A hybrid ranks 40 base maxima of its complete search, and its cutoff is never lower."""
    levels, cuts = {}, run.receipt["cuts"]
    for stratum in b01.STRATA:
        cell, parts = l05.Cell(f28.DEV_RANK, l05.NONE, stratum), []
        for _, codes in l05.encode_cell(toy.study, cell, l05.row_digests(cell), l05.OPEN):
            scores = [l05.page_scores(name, b02.diagonal(
                toy.fits[name], parity.components(codes[name])[pc.ODD]))
                for name in (l05.JEPA8, l05.SKETCH8)]
            parts.append(np.stack(scores).max(axis=(0, 2, 3)))
        levels[stratum] = np.sort(np.concatenate(parts))[38]
    assert cuts[JOINT]["stratum_boundaries"] == levels
    assert cuts[JOINT]["boundary"] == max(levels.values())
    assert (cuts[JOINT]["n_base"], cuts[JOINT]["rank_level"]) == (40, 2 / 41)
    for joint, code in l05.CODE_OF.items():
        assert cuts[joint]["boundary"] >= cuts[code]["boundary"]


def test_a_failed_channel_invalidates_the_joint_path(toy):
    """An overflow in the sketch fails the hybrid from the next tick on and spares the code."""
    rng, codes = np.random.default_rng(3), {}
    for name in l05.BLIND:
        half = rng.standard_normal((1, 375, l05.WIDTHS[name]))
        codes[name] = np.stack([half, -half], axis=1)
    codes[l05.SKETCH8][:, :, 199] = np.array([1e200, -1e200])[:, None]
    scores = l05.operational_scores(toy.fits, codes)
    assert np.isfinite(scores[CODE]).all()
    assert np.isnan(scores[JOINT][..., 200:]).all()
    assert np.isfinite(scores[JOINT][..., :200]).all()
    cut = monitor.Threshold(1e300, 0.05, 0.05, (), {}, 40, 375)
    for arm, hit in ((JOINT, monitor.INVALID), (CODE, monitor.NO_ALARM)):
        assert monitor.first_alarms(scores[arm][0], cut).tolist() == [hit, hit]
    scores[JOINT][..., 99] = 1e301
    assert monitor.first_alarms(scores[JOINT][0], cut).tolist() == [100, 100]


def test_the_table_reports_search_cost_beside_risk(run):
    """The grid is complete, nested alarms are ordered and the rescue splits into its parts."""
    table = run.table
    assert table["record"].value_counts().to_dict() == {
        "RISK": 22, "RISK_CONTRAST": 26, "ARM": 44, "CONTRAST": 208, "UNAVAILABLE": 2}
    alarms = table[table["record"] == l05.RISK].set_index(
        ["arm", "cutoff_arm", "condition"])["risk_n_alarm_base"]
    for (joint, code), stratum in product(l05.CODE_OF.items(), b01.STRATA):
        low, plain, own, high = (alarms[(*pair, stratum)] for pair in (
            (code, joint), (code, code), (joint, joint), (joint, code)))
        assert low <= min(plain, own) and max(plain, own) <= high
    delta = table[table["record"] == r0.CONTRAST].set_index(
        ["cutoff_arm", "target", "condition", "metric", "question"])["delta"].unstack()
    delta = delta.dropna(subset=["RESCUE"])
    assert len(delta) == 32
    np.testing.assert_allclose(
        delta["RESCUE"], delta["HIGHER_CUTOFF"] + delta["ADDED_CHANNEL"], atol=1e-9)
    known = table["access"] == l05.ACCESS[True]
    assert set(table.loc[known, "arm"]) == {l05.KNOWN_AXIS}
    missing = table[table["record"] == l05.UNAVAILABLE]
    assert set(missing["reason"]) == {l05.NO_READOUT}
    assert run.receipt["profile"]["scored_base_cells"] == 112


def test_outcomes_follow_from_both_signed_hits(run):
    """Useful hits end at tick 189, other paths cost 125, and conditions share prealarms."""
    place = ["role", "target", "condition", "arm", "cutoff_arm"]
    hits = run.hits.set_index(place).sort_index()["first_hit"]
    assert len(hits) == 11 * 2 * (8 + 4 + 4) * 2
    arms = run.table[run.table["record"] == r0.ARM]
    for row in arms.itertuples():
        first = hits.loc[tuple(getattr(row, name) for name in place)]
        useful = first.between(126, 189)
        assert row.n_before_offset_pos + row.n_before_offset_neg == useful.sum()
        assert row.n_prealarm_pos + row.n_prealarm_neg == first.between(1, 125).sum()
        loss = (first - 125.0).where(useful, 125.0)
        assert row.useful_loss == pytest.approx(loss.mean())
    early = arms.pivot(
        index=["arm", "cutoff_arm", "target"], columns="condition", values="n_prealarm_pos")
    assert (early[CLEAN] == early[SCALED]).all()
    with pytest.raises(FileExistsError):
        l05.main(run.argv)

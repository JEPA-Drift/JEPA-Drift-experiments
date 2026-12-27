"""Focused B15 checks on toy views and smoke keys; run `python -m pytest` from the root."""
import copy
import json
from functools import partial
from itertools import combinations
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

SIZES = {"DEV": 2, "DEV_POSITIVE": 2, "DETECTOR_FIT": 2, "NORM": 4, "CAL": 40, "HOLD": 6, "ALT": 4}
WORLD, COMMIT = d0.make_world(e0.SEED, 101), "0123456789" * 4
FROZEN = dict(b15.KEYS), b15.SEAL_SHA256, dict(b01.KEYS)
TOY_ALT = b01.Key(d0.ALT, 3703010, 3)


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(**changed):
    """Four distinct toy views with the fields that B01 checks, and changed JEPA fields."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": 101,
              "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]},
                  **(changed if arm == "JEPA" else {})}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


@pytest.fixture(scope="module", autouse=True)
def root(tmp_path_factory):
    """Toy B03 study with its seal and HOLD table, to which B15 is anchored."""
    path = tmp_path_factory.mktemp("b03")
    with pytest.MonkeyPatch.context() as patch:
        for name, key in dict(b01.KEYS).items():
            patch.setitem(b01.KEYS, name, key._replace(n_base=SIZES[name]))
        for name in ("norm", *b03.PAIRS[d0.CAL], *b03.PAIRS[d0.HOLD]):
            b01.write_cohort(toy_views(), b03.COHORTS[name], path / name, world=WORLD,
                             code_commit=COMMIT)
        seal, common = path / "seal.json", ["--cache-root", str(path)]
        b03.main(["seal", *common, "--output", str(seal)])
        b03.main(["hold", *common, "--seal", str(seal), "--output", str(path / "hold.csv")])
        inputs = [json.loads((path / name / b01.READY_FILE).read_text())["input_sha256"]
                  for name in b03.PAIRS[d0.HOLD]]
        patch.setattr(b15, "SEAL_SHA256", json.loads(seal.read_text())["seal_sha256"])
        patch.setattr(b15, "HOLD_INPUTS", dict(zip(b01.STRATA, inputs)))
        patch.setitem(b15.KEYS, b15.SMOKE, b15.KEYS[b15.SMOKE]._replace(n_base=2))
        patch.setitem(b15.KEYS, b15.FULL, TOY_ALT)
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        yield path


def argv(path, stage, *extra, hold_sha256=None):
    """Command line of one stage on the toy study."""
    digest = hold_sha256 or e0._sha256((path / "hold.csv").read_bytes())
    found = [stage, "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--cache-root", path,
             "--seal", path / "seal.json", "--hold-table", path / "hold.csv",
             "--hold-sha256", digest, "--device", "cuda:0", "--code-commit", COMMIT, *extra]
    return [str(part) for part in found]


@pytest.fixture(scope="module")
def verified(root):
    """Verified toy setup."""
    digest = e0._sha256((root / "hold.csv").read_bytes())
    return b15.prepare(
        "l05.csv", "l13", root, root / "seal.json", root / "hold.csv", digest, device="cuda:0")


@pytest.fixture(scope="module")
def records(verified):
    """Records of all twelve cells at the smoke keys."""
    return b15.collect(verified, b15.KEYS[b15.SMOKE], b15.CELLS, COMMIT)


def test_the_grid_and_keys_are_frozen(monkeypatch):
    """Six declared supports, reserved keys apart from the B01 keys, and the published seal."""
    keys, seal, earlier = FROZEN
    assert [(*case, case.last) for case in b15.CASES] == [
        ("EPISODE_126_32", 126, 32, 157), ("EPISODE_126_64", 126, 64, 189),
        ("EPISODE_126_125", 126, 125, 250), ("EPISODE_97_64", 97, 64, 160),
        ("EPISODE_189_64", 189, 64, 252), ("PERSISTENT_126", 126, 250, 375)]
    assert len(b15.CELLS) == 12 and b15.PREFIX == 96 and b15.ALPHA == 0.05
    assert keys == {"smoke": ("ALT", 3703000, 4), "alt": ("ALT", 3700000, 128)}
    assert seal == "5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe"
    spans = [range(key.first, key.first + key.n_base)
             for key in (*keys.values(), *earlier.values())]
    assert not any(set(left) & set(right) for left, right in combinations(spans, 2))
    for moved in (b15.Case("BAD", 300, 64), b15.Case("BAD", 126, 250)):
        monkeypatch.setattr(b15, "CASES", (moved, *b15.CASES[1:]))
        with pytest.raises(ValueError, match="BAD"):
            b15.check_cases()


@pytest.mark.parametrize("cell", b15.CELLS, ids=b15.label)
def test_the_episode_moves_and_ends_exactly(cell):
    """Only the declared rows move, the nuisance stays at 126 and the signs are negatives."""
    (case, stratum), source, base = cell, b15.make_source(), 3703000
    target, first, stop = source.target, case.first - 1, case.first - 1 + case.n_changed
    twin, persistent = d0.sample_pair(WORLD, target, replicate=base)
    expected = twin.copy()
    expected[first:stop] += target.strength * (WORLD.loadings @ np.array(target.direction))
    if case.name == "PERSISTENT_126":
        np.testing.assert_array_equal(expected, persistent)
    innovation, (positive, negative) = b15.draw_base(source, cell, base)
    np.testing.assert_array_equal(innovation, twin)
    if stratum == d0.PRIVATE_SCALE_X2:
        for rows in (twin, expected):
            rows[125:, 48:] *= 2.0
    np.testing.assert_array_equal(positive, expected)
    np.testing.assert_array_equal(negative, -expected)
    np.testing.assert_array_equal(positive[:first], twin[:first])
    np.testing.assert_array_equal(positive[stop:], twin[stop:])
    assert (positive[first:stop] != twin[first:stop]).any(axis=1).all()
    with pytest.raises(ValueError, match="failed checks"):
        b15.draw_base(source._replace(shift=2.0 * source.shift), cell, base)


def test_onset_offset_and_cap_are_separate_endpoints():
    """A hit on the first changed row costs 1, and a late hit keeps its capped delay."""
    case, moved, persistent = b15.CASES[0], b15.CASES[4], b15.CASES[5]
    hits = np.array([[125, 126], [157, 158], [250, 251], [-1, 65]])
    found = b15.outcomes(case, hits)
    expected = {
        "prealarm": [[1, 0], [0, 0], [0, 0], [0, 1]], "late": [[0, 0], [0, 1], [1, 1], [0, 0]],
        "before_offset": [[0, 1], [1, 0], [0, 0], [0, 0]],
        "cap125_hit": [[0, 1], [1, 1], [1, 0], [0, 0]],
        "missed": [[0, 0], [0, 0], [0, 0], [1, 0]],
        "loss": [[125, 1], [32, 33], [125, 125], [125, 125]]}
    for name, values in expected.items():
        assert found[name].tolist() == values, name
    assert sum(found[name].astype(int) for name in b15.PARTS[:5]).tolist() == [[1, 1]] * 4
    late = b15.outcomes(moved, np.array([[188, 189], [252, 253], [313, 314]]))
    assert late["loss"].tolist() == [[125, 1], [64, 65], [125, 125]]
    assert late["before_offset"].tolist() == [[0, 1], [1, 0], [0, 0]]
    assert late["cap125_hit"].tolist() == [[0, 1], [1, 1], [1, 0]]
    last = b15.outcomes(persistent, np.array([[375, 251]]))
    assert last["before_offset"].all() and last["loss"].tolist() == [[125, 125]]
    fields = b15.arm_fields(case, hits)
    assert (fields["before_offset_recall"], fields["prealarm_rate"]) == (0.25, 0.25)
    assert fields["mean_loss"] == 86.375 and fields["mean_delay"] == 16.5
    assert fields["before_offset_recall_se"] == pytest.approx(np.std([1, 1, 0, 0], ddof=1) / 4)
    hits[0, 1] = monitor.INVALID
    fields = b15.arm_fields(case, hits)
    assert fields["status"] == risk.WITHHELD and fields["mean_loss"] is None
    assert "mean_delay" not in fields and fields["n_invalid_neg"] == 1


def test_constant_scores_need_a_strict_exceedance(verified, monkeypatch):
    """A constant score at the cutoff is silent, and one ulp above it hits at tick 65."""
    key, cuts = b15.KEYS[b15.SMOKE], verified.sealed.cuts
    for shift, expected in ((False, monitor.NO_ALARM), (True, 65)):
        def constant(detector, fit, paths, above=shift):
            """Zero before tick 65 and one level from there on, as the Page scores start."""
            level = cuts[fit.lineage["view"], detector, b15.ALPHA].boundary
            scores = np.zeros(paths.shape[:2])
            scores[:, 64:] = np.nextafter(level, np.inf) if above else level
            return scores

        monkeypatch.setattr(b03, "score", constant)
        found = b15.collect(verified, key, b15.CELLS, COMMIT)
        members = b15.check_members(verified, key, found)
        assert {int(hit) for member in members for hits in member.values()
                for hit in hits.ravel()} == {expected}
        table = b15.build_table(verified, key, found, members)
        assert len(table) == 432 and set(table["mean_loss"].dropna()) == {125.0}
        rate = set(table["prealarm_rate"].dropna())
        assert rate == {float(expected == 65)}


CHANGES = {
    "number of cells": lambda found: found.pop(),
    "EPISODE_126_64-CLEAN case": lambda found: found.__setitem__(2, found[0]),
    "EPISODE_126_32-CLEAN design_sha256": lambda found: found[0].update(design_sha256="other"),
    "EPISODE_189_64-PRIVATE_SCALE_X2 innovation_sha256":
        lambda found: found[9].update(innovation_sha256="other"),
    "JEPA MEAN_BANK equal early hits":
        lambda found: found[0]["hits"]["JEPA"]["MEAN_BANK"].__setitem__(0, [66, 67])}


@pytest.mark.parametrize("message", CHANGES)
def test_a_foreign_member_or_chronology_is_refused(verified, records, message):
    """The twelve cells share bases and innovations, and their hits agree until rows differ."""
    key = b15.KEYS[b15.SMOKE]
    assert len(b15.check_members(verified, key, records)) == 12
    found = copy.deepcopy(records)
    CHANGES[message](found)
    with pytest.raises(ValueError, match=f"{message} is"):
        b15.check_members(verified, key, found)


@pytest.mark.parametrize("message", (
    "published seal sha256", "HOLD table sha256", "input_sha256", "loaded views"))
def test_an_anchor_mismatch_draws_no_alt_row(root, tmp_path, monkeypatch, message):
    """A foreign seal, HOLD table, HOLD cohort or encoder state stops before sample_pair."""
    digest, drawn = None, []
    if message == "published seal sha256":
        monkeypatch.setattr(b15, "SEAL_SHA256", "f" * 64)
    elif message == "HOLD table sha256":
        digest = "f" * 64
    elif message == "input_sha256":
        monkeypatch.setitem(b15.HOLD_INPUTS, d0.CLEAN, "f" * 64)
    else:
        views = toy_views(state_sha256="other")
        monkeypatch.setattr(l24, "load_views", lambda *args, device: views)
    monkeypatch.setattr(d0, "sample_pair", lambda *args, **kwargs: drawn.append(args))
    output = tmp_path / "alt.csv"
    with pytest.raises(ValueError, match=f"{message} is"):
        b15.main(argv(root, "alt", "--output", output, hold_sha256=digest))
    assert not drawn and not output.exists()


def test_smoke_then_staged_alt(root, tmp_path):
    """Smoke has no outcomes, and a staged ALT agrees with a direct computation."""
    assert b15.main(argv(root, "smoke", "--output", tmp_path / "smoke.csv")) == 0
    smoke = pd.read_csv(tmp_path / "smoke.csv")
    assert len(smoke) == 144 and set(smoke["status"]) == {"PASS"}
    assert not {"mean_loss", "delta", "before_offset_recall"} & set(smoke)
    stage, output = tmp_path / "stage", tmp_path / "alt.csv"
    cell = "--stage-dir", stage, "--cell", "EPISODE_97_64", "CLEAN"
    assert b15.main(argv(root, "alt", *cell)) == 0
    assert [file.name for file in stage.glob("*.json")] == ["EPISODE_97_64-CLEAN.json"]
    full = argv(root, "alt", "--stage-dir", stage, "--output", output)
    assert b15.main(full) == 0 and len(list(stage.glob("*.json"))) == 12
    table = pd.read_csv(output, float_precision="round_trip")
    arms = table[table["record"] == r0.ARM].set_index(["case", "condition", "view", "detector"])
    contrasts = table[table["record"] == r0.CONTRAST]
    assert (len(arms), len(contrasts)) == (144, 288) and "first_hit" not in table
    source, case = b15.make_source(), b15.CASES[3]
    rows = np.concatenate([b15.draw_base(source, (case, d0.CLEAN), base)[1]
                           for base in range(TOY_ALT.first, TOY_ALT.first + 3)])
    norm = np.array(b01.load_arrays(root / "norm")["JEPA"]).reshape(-1, 8)
    reference = monitor.fit_reference(norm, d0.NORM)
    codes = toy_codes(0, rows.reshape(-1, 64)).reshape(-1, 375, 8)
    for detector in b03.DETECTORS:
        if detector == monitor.MEAN_BANK:
            scores = monitor.score_paths(reference, codes)[0][detector]
        else:
            scaled = (codes - reference.center) / reference.scale
            scores = kernels.score_arm(detector, scaled).path
        arm = arms.loc[(case.name, d0.CLEAN, "JEPA", detector)]
        crossed = scores > arm["boundary"]
        hits = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
        useful, delay = (hits >= 97) & (hits <= 160), hits - 96.0
        loss = np.where((delay >= 1) & (delay <= 125), delay, 125.0)
        assert arm["before_offset_recall"] == pytest.approx(useful.mean())
        assert arm["mean_loss"] == pytest.approx(loss.mean())
    for row in contrasts[contrasts["metric"] == r0.LOSS].itertuples():
        page, bank = (arms.loc[(row.case, row.condition, row.view, name)]
                      for name in (row.detector, monitor.MEAN_BANK))
        assert row.delta == pytest.approx(page["mean_loss"] - bank["mean_loss"])
        risks = page["hold_risk_base_any"], bank["hold_risk_base_any"]
        assert (row.hold_risk_base_any, row.reference_hold_risk_base_any) == risks
    loss = arms["mean_loss"].unstack("case")
    pd.testing.assert_series_equal(
        loss["EPISODE_126_125"], loss["PERSISTENT_126"], check_names=False)
    with pytest.raises(FileExistsError):
        b15.main(full)
    staged = stage / "EPISODE_97_64-CLEAN.json"
    staged.write_text(staged.read_text().replace('"base_range"', '"other_range"'))
    with pytest.raises(ValueError, match="EPISODE_97_64-CLEAN.json record_sha256 is"):
        b15.main(argv(root, "alt", "--stage-dir", stage, "--output", tmp_path / "again.csv"))

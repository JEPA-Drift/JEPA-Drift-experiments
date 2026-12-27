"""Focused B03 checks on one reduced synthetic study; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

SIZES = {"DEV": 2, "DEV_POSITIVE": 2, "DETECTOR_FIT": 2, "NORM": 4, "CAL": 40, "HOLD": 6, "ALT": 4}
WORLD, COMMIT, LOAD = d0.make_world(e0.SEED, 101), "0123456789" * 4, b01.load_arrays
PLACE, PCA = ["view", "detector", "condition", "alpha"], risk.PCA
OPENED = {
    "smoke": ["norm", "dev-null", "dev-mean"], "seal": ["norm", "cal-clean", "cal-x2"],
    "hold": ["norm", "hold-clean", "hold-x2"],
    "alt": ["norm", "alt-mean-clean", "alt-mean-x2"]}
CACHES = {
    "hold-x2 role": lambda found: found.update(role=d0.CAL),
    "hold-x2 stratum": lambda found: found.update(stratum=d0.CLEAN),
    "hold-x2 base_range": lambda found: found.update(base_range=[0, 6]),
    "hold-x2 signs": lambda found: found.update(signs=[-1, 1]),
    "hold-x2 shape": lambda found: found.update(shape=[6, 2, 375, 7]),
    "hold-x2 source": lambda found: found["source"].update(manifest_sha256="other"),
    "hold-x2 views": lambda found: found["views"]["JEPA"].update(state_sha256="other"),
    f"hold-x2 {PCA} view": lambda found: found["views"][PCA].update(array="JEPA.npy"),
    "HOLD pair prefix_sha256": lambda found: found.update(prefix_sha256="other"),
    f"HOLD pair {PCA} prefix_codes_sha256":
        lambda found: found["views"][PCA].update(prefix_codes_sha256="other")}
# Change, whether its digest is renewed, and the arrays opened before the refusal.
SEALS = {
    "seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False, []),
    "seal alphas": (lambda seal: seal["design"].update(alphas=[0.1, 0.025]), True, []),
    "seal sources": (lambda seal: seal["design"].update(sources={}), True, []),
    "seal cutoffs": (lambda seal: seal["cuts"].pop(), True, []),
    "sealed transforms": (
        lambda seal: seal["transforms"]["JEPA"].update(transform_sha256="other"), True, ["norm"])}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views():
    """Four distinct toy views with the fields that B01 checks."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": WORLD.world_id,
              "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


@pytest.fixture(scope="module", autouse=True)
def root(tmp_path_factory):
    """Every cache of the study with few bases, at the reserved keys."""
    path = tmp_path_factory.mktemp("caches")
    with pytest.MonkeyPatch.context() as patch:
        for name, key in dict(b01.KEYS).items():
            patch.setitem(b01.KEYS, name, key._replace(n_base=SIZES[name]))
        for name, cohort in b03.COHORTS.items():
            b01.write_cohort(toy_views(), cohort, path / name, world=WORLD, code_commit=COMMIT)
        yield path


def argv(caches, out, stage):
    """Command line of one stage with its files in out."""
    name = "seal.json" if stage == "seal" else f"{stage}.csv"
    found = [stage, "--cache-root", str(caches), "--output", str(out / name)]
    if stage in ("hold", "alt"):
        found += ["--seal", str(out / "seal.json")]
    if stage == "alt":
        found += ["--hold-table", str(out / "hold.csv"), "--base-output", str(out / "hits.csv")]
    return found


def record(patch):
    """List that receives the name of every cache directory whose arrays are opened."""
    names = []
    patch.setattr(b01, "load_arrays", lambda path: names.append(path.name) or LOAD(path))
    return names


@pytest.fixture(scope="module")
def study(root, tmp_path_factory):
    """Directory of the files of all four stages, and the arrays that each stage opened."""
    out, opened = tmp_path_factory.mktemp("study"), {}
    with pytest.MonkeyPatch.context() as patch:
        for stage in OPENED:
            opened[stage] = record(patch)
            assert b03.main(argv(root, out, stage)) == 0
    return out, opened


def direct(caches, name, detector):
    """(base, sign, tick) JEPA scores, all paths at once, by the historical reference path."""
    rows = np.array(LOAD(caches / "norm")["JEPA"]).reshape(-1, 8)
    reference = monitor.fit_reference(rows, d0.NORM)
    codes = np.array(LOAD(caches / name)["JEPA"]).reshape(-1, 375, 8)
    if detector == monitor.MEAN_BANK:
        scores = monitor.score_paths(reference, codes)[0][detector]
    else:
        scores = kernels.score_arm(
            detector, (codes - reference.center) / reference.scale).path
    return scores.reshape(-1, 2, 375)


def test_three_stage_study(root, study):
    """Sealed cutoffs, first hits, contrasts and attained risks agree with a direct computation."""
    out, opened = study
    assert opened == OPENED
    seal = json.loads((out / "seal.json").read_text())
    smoke, hold, alt, hits = (pd.read_csv(out / f"{name}.csv", float_precision="round_trip")
                              for name in ("smoke", "hold", "alt", "hits"))
    assert [len(table) for table in (smoke, hold, alt, hits)] == [24, 72, 84, 384]
    assert set(smoke["status"]) == {"PASS"}
    clock = ["first_score_tick", "onset_tick", "useful_last_tick", "loss_cap"]
    for table in (hold, alt):
        assert set(table["seal_sha256"]) == {seal["seal_sha256"]}
        assert table[clock].drop_duplicates().to_numpy().tolist() == [[65, 126, 250, 125]]
    cuts = {(row["view"], row["detector"], row["cut"]["alpha"]): row["cut"]
            for row in seal["cuts"]}
    paths = hits.groupby(PLACE)
    for detector in b03.DETECTORS:
        cal, changed = ([direct(root, name, detector) for name in b03.PAIRS[role]]
                        for role in (d0.CAL, d0.ALT))
        for alpha, rank in zip(b03.ALPHAS, (2, 1)):
            cut = cuts["JEPA", detector, alpha]
            components = [np.sort(scores.max(axis=(1, 2)))[40 - rank] for scores in cal]
            assert cut["stratum_boundaries"] == dict(zip(b01.STRATA, components))
            assert (cut["boundary"], cut["rank_level"]) == (max(components), rank / 41)
            for stratum, scores in zip(b01.STRATA, changed):
                crossed = scores > cut["boundary"]
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1.0, np.nan)
                rows = paths.get_group(("JEPA", detector, stratum, alpha))
                np.testing.assert_array_equal(rows["first_hit"], first.reshape(-1))
                assert list(rows["sign"]) == [1, -1] * 4
    loss = paths["loss"].mean()
    risks = hold[hold["record"] == r0.ARM].set_index(PLACE)["hold_risk_base_any"]
    for row in alt[alt["metric"] == r0.LOSS].itertuples():
        left, right = ((view, row.detector, row.condition, row.alpha) for view in b03.CONTRASTED)
        assert row.delta == pytest.approx(loss[left] - loss[right]) and row.n_pairs == 4
        assert (row.hold_risk_base_any, row.reference_hold_risk_base_any) == (
            risks[left], risks[right])
    for stage in OPENED:
        with pytest.raises(FileExistsError):
            b03.main(argv(root, out, stage))


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_array(root, study, tmp_path, monkeypatch, message):
    """A seal with another content, choice or transform is refused before HOLD."""
    change, renewed, expected = SEALS[message]
    seal = json.loads((study[0] / "seal.json").read_text())
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    (tmp_path / "seal.json").write_text(json.dumps(seal))
    opened = record(monkeypatch)
    with pytest.raises(ValueError, match=f"{message} is"):
        b03.main(argv(root, tmp_path, "hold"))
    assert opened == expected and not (tmp_path / "hold.csv").exists()


def test_alt_needs_the_complete_hold_table_of_its_seal(root, study, tmp_path, monkeypatch):
    """A missing, foreign, other-stage or incomplete HOLD table is refused before ALT."""
    shutil.copy(study[0] / "seal.json", tmp_path / "seal.json")
    opened, table = record(monkeypatch), (study[0] / "hold.csv").read_text()
    with pytest.raises(FileNotFoundError):
        b03.main(argv(root, tmp_path, "alt"))
    digest = json.loads((tmp_path / "seal.json").read_text())["seal_sha256"]
    header, _, rest = table.split("\n", 2)
    bad = {"seal": (table.replace(digest, "f" * 64), (study[0] / "alt.csv").read_text()),
           "arms": (f"{header}\n{rest}",)}
    for message, texts in bad.items():
        for text in texts:
            (tmp_path / "hold.csv").write_text(text)
            with pytest.raises(ValueError, match=f"HOLD table {message} is"):
                b03.main(argv(root, tmp_path, "alt"))
    assert not opened and not (tmp_path / "alt.csv").exists()


def copy_hold(caches, target):
    """Own copy of both HOLD caches."""
    for name in b03.PAIRS[d0.HOLD]:
        shutil.copytree(caches / name, target / name)


@pytest.mark.parametrize("message", CACHES)
def test_a_foreign_cache_opens_no_array(root, study, tmp_path, monkeypatch, message):
    """Another role, layout, lineage or prefix is refused on the manifests alone."""
    copy_hold(root, tmp_path)
    path = tmp_path / "hold-x2" / b01.READY_FILE
    manifest = json.loads(path.read_text())
    CACHES[message](manifest)
    path.write_text(json.dumps(manifest))
    expected = json.loads((study[0] / "seal.json").read_text())["lineage"]
    opened = record(monkeypatch)
    with pytest.raises(ValueError, match=f"{message} is"):
        b03.load_pair(tmp_path, d0.HOLD, expected)
    assert not opened


def test_changed_codes_are_refused(root, study, tmp_path):
    """The content of an array must match the digest of its manifest."""
    copy_hold(root, tmp_path)
    codes = np.load(tmp_path / "hold-x2" / "JEPA.npy", mmap_mode="r+")
    codes[0, 0, 0, 0] += 1.0
    codes.flush()
    expected = json.loads((study[0] / "seal.json").read_text())["lineage"]
    with pytest.raises(ValueError, match="hold-x2 JEPA codes_sha256 is"):
        b03.load_pair(tmp_path, d0.HOLD, expected)


def test_strict_rank_cutoffs_of_two_sign_maxima():
    """One maximum per base, ties at the cutoff do not alarm, and the larger stratum binds."""
    ranks = np.arange(40.0)
    maxima = {d0.CLEAN: np.stack([np.full(40, -1.0), ranks], axis=1),
              d0.PRIVATE_SCALE_X2: np.stack([np.minimum(ranks, 37.0), -ranks], axis=1)}
    cuts = b03.cutoffs(maxima, np.arange(40))
    for alpha, boundary, rank in ((0.05, 38.0, 2), (0.025, 39.0, 1)):
        cut = cuts[alpha]
        assert (cut.boundary, cut.binding, cut.n_base) == (boundary, (d0.CLEAN,), 40)
        assert cut.stratum_boundaries[d0.PRIVATE_SCALE_X2] == 37.0
        assert cut.rank_level == rank / 41
        scores = np.array([[boundary, boundary + 0.5], [boundary, boundary]])
        assert monitor.first_alarms(scores, cut).tolist() == [2, -1]
    maxima[d0.CLEAN][3, 0] = np.nan
    with pytest.raises(ValueError, match="finite numeric vector"):
        b03.cutoffs(maxima, np.arange(40))


def test_outcomes_and_contrast_use_one_value_per_base():
    """Losses count from tick 125, signs are averaged first, and a failed path withholds."""
    hits = np.array([[126, 250], [125, -1], [251, 130]])
    found, losses = b03.arm_fields(d0.ALT, hits), b03.base_values(d0.ALT, hits)[r0.LOSS]
    assert losses.tolist() == [63.0, 125.0, 65.0]
    names = "n_prealarm_pos", "n_useful_pos", "n_late_pos", "n_useful_neg", "n_no_alarm_neg"
    assert [found[name] for name in names] == [1, 1, 1, 2, 1]
    assert (found["useful_recall"], found["mean_delay"], found["n_delay_base"]) == (0.5, 34.0, 2)
    paired = b03.contrast(r0.LOSS, losses, np.full(3, 125.0))
    assert paired["delta"] == pytest.approx(-122 / 3) and paired["n_pairs"] == 3
    assert paired["se"] == pytest.approx(np.std([-62, 0, -60], ddof=1) / 3 ** 0.5)
    hits[1, 1] = monitor.INVALID
    found, losses = b03.arm_fields(d0.ALT, hits), b03.base_values(d0.ALT, hits)[r0.LOSS]
    assert found["status"] == risk.WITHHELD and np.isnan(found["mean_loss"])
    assert "mean_delay" not in found and found["n_invalid_neg"] == 1
    assert b03.contrast(r0.LOSS, losses, losses) == {"status": r0.PAIR_INVALID, "n_pairs": 2}
    cases = ([[5, 0], [-1, -1]], 0, 0.5), ([[0, -1], [5, 5]], 1, np.nan)
    for rows, n_invalid, expected in cases:
        found = b03.arm_fields(d0.HOLD, np.array(rows))
        assert (found["n_alarm_any"], found["n_invalid_any"]) == (1, n_invalid)
        assert np.isnan(found["hold_risk_sign_mean"])
        np.testing.assert_equal(found["hold_risk_base_any"], expected)


@pytest.mark.parametrize("detector", b03.DETECTORS)
def test_scores_are_causal_and_fail_from_the_bad_tick(detector):
    """The first hit is one-based, and a nonfinite code only stops its own path from there on."""
    rng = np.random.default_rng(20261227)
    fit = b02.fit_geometry(rng.standard_normal((500, 8)), role=d0.NORM)
    codes = rng.standard_normal((1, 2, 375, 8))
    codes[0, 0, 125:] += 2.0
    changed, broken = codes.copy(), codes.copy()
    changed[:, :, 125:] *= -3.0
    broken[0, 0, 200, 3] = np.nan
    path, changed, broken = (b03.score(detector, fit, b03.map_paths(fit, rows))
                             for rows in (codes, changed, broken))
    np.testing.assert_array_equal(changed[:, :125], path[:, :125])
    np.testing.assert_array_equal(broken[0, :200], path[0, :200])
    np.testing.assert_array_equal(broken[1], path[1])
    assert np.isnan(broken[0, 200:]).all() and np.isfinite(path[:, 64:]).all()
    assert not (path[:, :64] > 0.0).any()
    level = path[0, :125].max()
    cut = monitor.Threshold(level, 0.05, 0.05, (), {}, 40, 375)
    hit = monitor.first_alarms(path, cut)[0]
    assert hit == np.flatnonzero(path[0] > level)[0] + 1 and 126 <= hit <= 250
    never = monitor.Threshold(1e12, 0.05, 0.05, (), {}, 40, 375)
    assert monitor.first_alarms(broken, never).tolist() == [monitor.INVALID, monitor.NO_ALARM]

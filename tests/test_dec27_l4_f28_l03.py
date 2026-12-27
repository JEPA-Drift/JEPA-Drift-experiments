"""Focused F28-L03-K checks on toy encoders and DEV keys; run `python -m pytest` from the root."""
import inspect
import json
from functools import partial
from itertools import combinations
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

WORLD, COMMIT = d0.make_world(e0.SEED, 101), "0123456789" * 4
CLEAN, SCALED, PLUS, ANY = d0.CLEAN, d0.PRIVATE_SCALE_X2, pc.PLUS, pc.BASE_ANY
DEV = f28.DEV_RANK, f28.DEV_RISK, f28.DEV_EPISODE
BANDS = {
    d0.NORM: (4400000, 4401000), **dict.fromkeys(DEV, (4401000, 4410000)),
    d0.CAL: (4410000, 4420000), d0.HOLD: (4420000, 4430000), d0.ALT: (4430000, 4440000)}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views():
    """Four toy views with the fields that B01 checks."""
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


def drifting():
    """Paired codes (2, 2, 375, 8) with a persistent odd drift, so that Page scores stay up."""
    odd = 0.7 + np.random.default_rng(7).standard_normal((2, 375, 8))
    return np.stack([odd, -odd], axis=1)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """One DEV witness through the command line, with every generator draw recorded."""
    path, draws = tmp_path_factory.mktemp("f28"), []
    found = SimpleNamespace(
        cache=path / "fresh", lineage=path / "b03", table=path / "dev.csv",
        receipt=path / "dev.json", draws=draws)
    found.cache.mkdir()
    found.lineage.mkdir()
    b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=WORLD,
                     code_commit=COMMIT)
    rows, pair = d0.sample_rows, d0.sample_pair

    def sample_rows(world, role, n, *, replicate=0):
        """Record the generator role and key of a null path."""
        draws.append((role, replicate))
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        """Record the key of an episode base."""
        draws.append((d0.ALT, replicate))
        return pair(world, target, replicate=replicate)

    found.argv = [
        "dev", "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--lineage-root",
        str(found.lineage), "--cache-root", str(found.cache), "--device", "cuda:0",
        "--code-commit", COMMIT, "--output", str(found.table), "--receipt", str(found.receipt)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b01, "sample_rows", sample_rows)
        patch.setattr(d0, "sample_pair", sample_pair)
        assert f28.main(found.argv) == 0
    found.rows = pd.read_csv(found.table, float_precision="round_trip")
    return found


def test_the_contract_is_fixed(tmp_path):
    """Fresh disjoint bands, seven arms, nine tracks, six cases and closed final roles."""
    assert {role: tuple(key) for role, key in f28.KEYS.items()} == {
        "NORM": ("NORM", 4400000, 32), "DEV_RANK": ("DIAG", 4401000, 40),
        "DEV_RISK": ("DIAG", 4401100, 8), "DEV_EPISODE": ("ALT", 4401200, 4),
        "CAL": ("CAL", 4410000, 512), "HOLD": ("HOLD", 4420000, 1024),
        "ALT": ("ALT", 4430000, 128)}
    for role, key in f28.KEYS.items():
        assert BANDS[role][0] <= key.first < key.first + key.n_base <= BANDS[role][1]
    keys = [*f28.KEYS.values(), *b01.KEYS.values(), *b06.KEYS.values(), *b15.KEYS.values(),
            *pc.KEYS[pc.PRIMARY].values(), *pc.KEYS[pc.SMOKE].values()]
    spans = [set(range(key.first, key.first + key.n_base)) for key in keys]
    assert not any(left & right for left, right in combinations(spans, 2))
    assert [(*case, case.last, f28.case_role(case)) for case in f28.CASES] == [
        ("EPISODE_126_32", 126, 32, 157, "PRIMARY"), ("EPISODE_126_64", 126, 64, 189, "PRIMARY"),
        ("EPISODE_126_125", 126, 125, 250, "DIAGNOSTIC"),
        ("EPISODE_189_32", 189, 32, 220, "PRIMARY"), ("EPISODE_189_64", 189, 64, 252, "PRIMARY"),
        ("EPISODE_189_125", 189, 125, 313, "DIAGNOSTIC")]
    assert [track.arm for track in f28.TRACKS if track.detector == f28.PAGE] == list(f28.ARMS)
    assert [track.arm for track in f28.TRACKS if track.detector == f28.BANK] == [
        "RAW_JEPA8", "ODD_JEPA8"]
    assert f28.main(["contract", "--output", str(tmp_path / "contract.json")]) == 0
    fixed = json.loads((tmp_path / "contract.json").read_text())
    closed = {role for role, part in fixed["roles"].items() if part["state"] != "OPEN"}
    assert closed == {"CAL", "HOLD", "ALT"} and fixed["seed"] == e0.SEED
    assert fixed["endpoints"][PLUS][0] == "PRIMARY"
    assert fixed["clock"] == {"first_score_tick": 65, "last_score_tick": 375,
                              "null_horizon_ticks": 375, "clock_restart": "NONE"}


def test_reflected_pairs_share_one_base(study):
    """Stored cohorts encode x and -x of each base, and counts keep the base as the unit."""
    cohorts = [f28.Cohort(d0.NORM, CLEAN), *(f28.Cohort(f28.DEV_RISK, name) for name in b01.STRATA)]
    for cohort in cohorts:
        bases = range(cohort.key.first, cohort.key.first + cohort.key.n_base)
        blocks = np.stack([b01.draw_base(WORLD, cohort, None, base) for base in bases])
        np.testing.assert_array_equal(blocks[:, 1], -blocks[:, 0])
        folder = study.cache / "-".join(cohort).lower()
        manifest = json.loads((folder / b01.READY_FILE).read_text())
        assert manifest["input_sha256"] == b01.array_sha256(blocks)
        codes = b01.load_arrays(folder)["JEPA"]
        expected = toy_codes(0, blocks.reshape(-1, 64)).reshape(codes.shape)
        np.testing.assert_allclose(codes, expected, rtol=1e-12)
    cells = json.loads(study.receipt.read_text())["episodes"]["cells"]
    assert len(cells) == 14 and len({part["innovation_sha256"] for part in cells.values()}) == 1
    arms = study.rows[study.rows["record"] == r0.ARM]
    assert set(arms["n_base"]) == {4} and set(arms["n_rank_base"]) == {40}
    for side in b03.SIDES:
        read = arms if side == "pos" else arms[arms["endpoint"] == ANY]
        parts = [f"n_{part}_{side}" for part in ("prealarm", "before_offset", "late", "missed")]
        assert (read[parts].sum(axis=1) == 4).all()
        assert (read[parts[:3]].sum(axis=1) == read[f"n_full_horizon_{side}"]).all()
    assert arms.loc[arms["endpoint"] == PLUS, "n_before_offset_neg"].isna().all()


def test_the_primary_cutoff_ranks_sign_plus_alone(study):
    """Each endpoint repeats its own ranking of 40 bases, and other roles are never ranked."""
    caches = {stratum: SimpleNamespace(
        manifest={"role": f28.DEV_RANK, "base_range": [4401000, 4401040]},
        arrays=b01.load_arrays(study.cache / f"{f28.DEV_RANK}-{stratum}".lower()))
        for stratum in b01.STRATA}
    norm = SimpleNamespace(
        manifest={"role": d0.NORM}, arrays=b01.load_arrays(study.cache / "norm-clean"))
    fits = f28.fit_arms(norm)
    cuts = {(row["arm"], row["detector"], row["endpoint"]): row["cut"]
            for row in json.loads(study.receipt.read_text())["cuts"]}
    reads = {PLUS: lambda part: part[:, 0], ANY: lambda part: part.max(axis=1)}
    for track in f28.TRACKS:
        maxima = [f28.scan(track, fits[track.arm], caches[stratum].arrays[track.view]).max(axis=2)
                  for stratum in b01.STRATA]
        for endpoint, read in reads.items():
            levels = [np.sort(read(part))[38] for part in maxima]
            cut = cuts[(*track, endpoint)]
            assert list(cut["stratum_boundaries"].values()) == levels
            assert (cut["boundary"], cut["n_base"]) == (max(levels), 40)
    for role in (d0.NORM, f28.DEV_RISK, d0.HOLD, d0.ALT):
        caches[CLEAN].manifest["role"] = role
        with pytest.raises(ValueError, match="closed for ranking"):
            f28.rank_tracks(caches, fits)
    norm.manifest["role"] = f28.DEV_RANK
    with pytest.raises(ValueError, match="fitted role is"):
        f28.fit_arms(norm)


@pytest.mark.parametrize("track", f28.TRACKS, ids=" ".join)
def test_scores_never_look_ahead_or_restart(track):
    """A change from tick t on moves no score before t, and rows before an onset still count."""
    taken = set(inspect.signature(f28.scan).parameters)
    assert taken == {"track", "fit", "codes", "read"}
    fit = pc.fit_arm(track.arm, np.random.default_rng(5).standard_normal((4, 2, 375, 8)))
    codes = drifting()
    scores = f28.scan(track, fit, codes)
    assert not (scores[..., :64] > 0.0).any() and np.isfinite(scores[..., 64:]).all()
    for first in (65, 126, 189):
        changed = codes.copy()
        changed[:, :, first - 1:] *= -3.0
        again = f28.scan(track, fit, changed)
        np.testing.assert_array_equal(again[..., :first - 1], scores[..., :first - 1])
        assert (again[..., first - 1] != scores[..., first - 1]).any()
    early = codes.copy()
    early[:, :, 99] *= -3.0
    assert (f28.scan(track, fit, early)[..., 125] != scores[..., 125]).any()


def test_the_declared_windows_hold():
    """An adjacent-window score reads its last 128 rows, and Page reads tick 1 at tick 65."""
    page, bank = (f28.Track("ODD_JEPA8", name) for name in (f28.PAGE, f28.BANK))
    assert f28.MEMORY[f28.BANK]["mean_rows"] == 128
    assert [f28.MEMORY[f28.PAGE][name] for name in ("mean_rows", "variance_rows")] == [128, 64]
    fit = pc.fit_arm("ODD_JEPA8", np.random.default_rng(5).standard_normal((4, 2, 375, 8)))
    codes = drifting()
    older, edge, first = (codes.copy() for _ in range(3))
    older[:, :, :172] *= -1.5
    edge[:, :, 172] *= 50.0
    first[:, :, 0] *= 5.0
    base, moved, oldest = (f28.scan(bank, fit, part)[..., 299] for part in (codes, older, edge))
    np.testing.assert_allclose(moved, base, rtol=1e-9)
    assert (oldest > 2.0 * base).all()
    left, right = (f28.scan(page, fit, part)[..., 64] for part in (codes, first))
    assert (left != right).any()


def test_first_hits_at_both_ends_of_an_episode():
    """Onset and last changed tick are useful, their neighbors are not, and crossing is strict."""
    for case, early, late in zip((f28.CASES[0], *f28.CASES[4:]), (125, 188, 188), (158, 253, 314)):
        hits = [early, case.first, case.last, late, 375, -1]
        paired = np.stack([hits, [-1] * 6], axis=1)
        fields, both = (f28.arm_fields(case, endpoint, paired) for endpoint in (PLUS, ANY))
        parts = "prealarm", "before_offset", "late", "missed", "full_horizon"
        assert [fields[f"n_{part}_pos"] for part in parts] == [1, 2, 2, 1, 5]
        assert (fields["n_delay_base"], fields["mean_delay"]) == (2, (1 + case.n_changed) / 2)
        useful, credited = 1 + case.n_changed, min(case.n_changed + 1, 125)
        assert fields["useful_loss"] == pytest.approx((useful + 4 * 125) / 6)
        assert fields["mean_loss"] == pytest.approx((useful + credited + 3 * 125) / 6)
        assert not [name for name in fields if name.endswith("_neg")]
        assert both["before_offset_recall"] == pytest.approx(2 / 12)
    scores = np.zeros((1, 2, 375))
    scores[0, 0, 125], scores[0, 1, 125] = 2.0, 1.0
    cut = monitor.Threshold(1.0, 0.05, 0.05, (), {}, 40, 375)
    found = f28.first_hits(scores, dict.fromkeys(f28.ENDPOINTS, cut))
    assert found[PLUS].tolist() == [[126, -1]]


def test_only_declared_dev_keys_are_drawn(study, tmp_path):
    """The witness draws NORM and DEV keys alone, and the final roles refuse before any draw."""
    expected = {(key.role, base) for role, key in f28.KEYS.items() if role in f28.OPEN
                for base in range(key.first, key.first + key.n_base)}
    assert set(study.draws) == expected
    assert sorted(folder.name for folder in study.cache.iterdir()) == [
        "dev_rank-clean", "dev_rank-private_scale_x2", "dev_risk-clean",
        "dev_risk-private_scale_x2", "norm-clean"]
    encoders = f28.Encoders(toy_views(), b15.make_source())
    for role in (d0.CAL, d0.HOLD, d0.ALT):
        with pytest.raises(ValueError, match="closed for drawing"):
            f28.encode_null(encoders, role, tmp_path, COMMIT)
        with pytest.raises(ValueError, match="closed for drawing"):
            f28.audit_episodes(encoders, role, {}, {})
    with pytest.raises(ValueError, match="generator role is"):
        f28.audit_episodes(encoders, f28.DEV_RISK, {}, {})
    assert not list(tmp_path.iterdir())


def test_the_witness_table_follows_from_the_scores(study):
    """The grid is complete, contrasts are paired, and one cell agrees with a direct reading."""
    arms, contrasts = (study.rows[study.rows["record"] == kind] for kind in (r0.ARM, r0.CONTRAST))
    assert (len(arms), len(contrasts)) == (9 * 2 * 12, 7 * 2 * 12 * 4)
    assert set(zip(study.rows["scope"], study.rows["status"])) == {(f28.WITNESS, b03.COMPLETE)}
    assert [set(study.rows[name]) for name in f28.CLOCK] == [{part} for part in f28.CLOCK.values()]
    assert set(zip(study.rows["risk_role"], study.rows["risk_n_base"])) == {(f28.DEV_RISK, 8)}
    unmatched = contrasts["width"] != contrasts["reference_width"]
    assert set(contrasts.loc[unmatched, "arm"]) == {"RAW_PCA4"}
    indexed = arms.set_index(["arm", "detector", "endpoint", "case", "condition"])
    recalls = indexed["before_offset_recall"]
    for row in contrasts[contrasts["metric"] == b15.BEFORE_OFFSET].itertuples():
        place = row.endpoint, row.case, row.condition
        left = recalls[(row.arm, row.detector, *place)]
        right = recalls[(row.reference_arm, row.reference_detector, *place)]
        assert row.delta == pytest.approx(left - right)
    case, source = f28.CASES[3], b15.make_source()
    rows = np.stack([b15.draw_base(source, (case, SCALED), base)[1]
                     for base in range(4401200, 4401204)])
    codes = toy_codes(0, rows.reshape(-1, 64)).reshape(4, 2, 375, 8)
    norm = np.array(b01.load_arrays(study.cache / "norm-clean")["JEPA"])
    half, fitted = ((part[:, 0] - part[:, 1]) / 2.0 for part in (codes, norm))
    scaled = half / np.sqrt((fitted ** 2).mean(axis=(0, 1)))
    unit = monitor.Reference(np.zeros(8), np.ones(8), np.ones(8, dtype=bool))
    scores = {f28.PAGE: kernels.score_arm(f28.PAGE, scaled).path,
              f28.BANK: monitor.score_paths(unit, scaled)[0][f28.BANK]}
    for detector, part in scores.items():
        row = indexed.loc[("ODD_JEPA8", detector, PLUS, case.name, SCALED)]
        crossed = part > row["boundary"]
        first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
        assert row["n_before_offset_pos"] == ((first >= 189) & (first <= 220)).sum()
        assert row["n_late_pos"] == (first > 220).sum()
        assert row["n_full_horizon_pos"] == (first > 0).sum()
    with pytest.raises(FileExistsError):
        f28.main(study.argv)

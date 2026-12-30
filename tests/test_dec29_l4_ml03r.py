"""Focused ML03-R checks on toy views and one small JEPA state whose tangent was withheld."""
import json
import shutil
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml03 as ml
from experiments import dec29_l4_ml03r as ml03r
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_train as j1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2)
from experiments.masked_night_reconstruction import JEPA, array_sha256

SPEC, CELL, LOCK = ml02.SMOKE, ml02.SMOKE.cells[0], "a" * 64


def load(path):
    """Content of one JSON record."""
    return json.loads(path.read_text())


@pytest.fixture(scope="module")
def toy():
    """The toy study after NORM."""
    return ml03r.prepare(ml03r.SMOKE, ml03r.toy_inputs())


@pytest.fixture(scope="module")
def sealed(tmp_path_factory):
    """ML02-like directories of one fitted cell whose derivative was withheld."""
    root = tmp_path_factory.mktemp("ml02")
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    path, rows = places["private_dir"] / CELL.name / f"{JEPA}.pt", ml02.train_rows(SPEC, CELL)
    places["run_dir"].mkdir()
    path.parent.mkdir(parents=True)
    found = ml01.fit_matched(
        JEPA, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=ml02.TRAIN_SEED, world_id=CELL.world, recipe=SPEC.recipe,
        architecture=SPEC.architecture, init_id=CELL.init)
    j1.save_checkpoint(found.fit.checkpoint, path)
    view = ml02.token_view(
        JEPA, path, rows[PRETRAIN], found.digests["initial_encoder"], "cpu")[0]
    digest = ml02.write_json(places["run_dir"] / f"{CELL.name}.json", {
        "schema": ml02.SCHEMA, "lock_sha256": LOCK, "cell": CELL._asdict(),
        "status": tg.UNSTABLE, "tangent": {"status": tg.UNSTABLE},
        "center_sha256": array_sha256(ml02.center_of(SPEC, CELL.world)),
        "fits": {JEPA: {
            "status": found.fit.status, "digests": found.digests,
            "file_sha256": ml02.e0._sha256(path.read_bytes()),
            "readout_sha256": view.fields["readout_sha256"]}}})
    source = {"lock_sha256": LOCK, "cell": CELL.name, "cell_sha256": digest, "device": "cpu"}
    return SimpleNamespace(places=places, source=source)


def test_the_band_is_fresh_and_every_role_is_disjoint(monkeypatch):
    """No other source names a replicate of the band, and a moved stream is refused."""
    found = ml03r.preflight()
    assert found["used_by"] == [] and set(found["streams"]) == {*ml02.COUNTS, "SMOKE"}
    used = [base for name in ("AIM", "SMOKE") for world in found["streams"][name].values()
            for _, first, stop in world.values() for base in range(first, stop)]
    assert len(set(used)) == len(used) and set(used) <= set(ml03r.BAND)
    kinds = {role: kind for role, (kind, *_) in found["streams"]["AIM"]["151"].items()}
    assert [kinds[role] for role in (NORM, CAL, HOLD, ALT)] == [NORM, CAL, HOLD, ALT]
    assert (ml03r.BAND.start, ml03r.BAND.stop) == (188 * 10 ** 5, 189 * 10 ** 5)
    moved = ml03r.SMOKE._replace(firsts={CELL.world: ml02.BAND.start})
    with pytest.raises(ValueError, match="^replicates outside the ML03-R band"):
        ml03r.check_streams(moved)
    monkeypatch.setitem(ml03r.OFFSETS, HOLD, ml03r.OFFSETS[CAL])
    with pytest.raises(ValueError, match="^number of distinct replicates"):
        ml03r.check_streams(ml03r.SMOKE)


def test_the_rejected_band_and_any_shared_replicate_are_refused(monkeypatch):
    """The first band held the ML04 streams, and one shared replicate is an overlap."""
    rejected = range(187 * 10 ** 5, 188 * 10 ** 5)
    assert ml03r.band_clashes(rejected) == ["ML04"] and ml03r.band_clashes(ml03r.BAND) == []
    assert {"ML01-P", "ML02", "F28-L14", "F28-L04", "R29-L02"} < set(ml03r.EXCLUDED)
    for name, band in ml03r.EXCLUDED.items():
        for edge in (band.start, band.stop):
            assert name in ml03r.band_clashes(range(edge - 1, edge + 1))
        for apart in (range(band.start - 1, band.start), range(band.stop, band.stop + 1)):
            assert name not in ml03r.band_clashes(apart)
    monkeypatch.setattr(ml03r, "BAND", rejected)
    assert "dec29_l4_ml04.py" in ml03r.band_users()
    with pytest.raises(ValueError, match="^declared bands that meet the ML03-R band"):
        ml03r.preflight()


def test_codes_are_centered_raw_and_odd_in_common_odd_units(toy):
    """Both codes follow their formulas, and the primary recipe has one scale and center zero."""
    inputs, rows = toy.inputs, np.random.default_rng(0).normal(size=(2, 70, 64))
    codes = ml03r.encode_codes(inputs, rows)
    for view, call in inputs.views.items():
        at, here, there = (call(part.reshape(-1, 64)).reshape(*part.shape[:-1], 8) for part in (
            inputs.center[None], rows, ic.reflect(rows, inputs.center)))
        for kind, expected in ((ml03r.RAW, here - at), (ml03r.ODD, (here - there) / 2.0)):
            np.testing.assert_allclose(codes[view, kind], expected, rtol=0.0, atol=1e-12)
    norm = ml03r.encode_codes(inputs, tp.draw(
        toy.plan, NORM, CLEAN, ml02.bases_of(toy.plan, NORM)))
    for arm, transform in toy.transforms.items():
        scale = norm[arm.view, ml03r.ODD].std(axis=(0, 1))
        mean = norm[arm.view, arm.kind].mean(axis=(0, 1))
        center = mean if arm.recipe == ml03r.OWN_MEAN else np.zeros(8)
        np.testing.assert_allclose(transform.scale, scale, rtol=1e-12)
        np.testing.assert_allclose(transform.center, center, rtol=0.0, atol=1e-12)


def test_the_affine_witness_agrees_and_a_curved_one_is_refused(toy):
    """Equal codes give equal scores under each recipe, and an even part is noticed."""
    rows = tp.draw(toy.plan, HOLD, PRIVATE_SCALE_X2, ml02.bases_of(toy.plan, HOLD))
    ml03r.check_affine(toy.inputs, ml03r.encode_codes(toy.inputs, rows))
    scores = ml03r.score_all(toy, rows)
    for recipe in ml03r.RECIPES:
        raw, odd = (scores[ml03r.Arm(ml03r.WITNESS, recipe, kind)] for kind in ml03r.KINDS)
        np.testing.assert_allclose(raw, odd, rtol=0.0, atol=1e-8)
    curved = dict.fromkeys(ml03r.VIEWS, toy.inputs.views[ml03r.ENCODER])
    inputs = ml03r.make_inputs(*curved.values(), toy.inputs.center, **toy.inputs.identity)
    with pytest.raises(ValueError, match="affine witness has two codes"):
        ml03r.prepare(ml03r.SMOKE, inputs)


def test_scores_are_predictable_and_ties_do_not_cross(toy):
    """Later rows move no earlier score, and a path at its cut has no alarm."""
    ml03r.check_causal(toy)
    views = toy.inputs.views
    leaking = {**views, ml03r.ENCODER: lambda rows: views[ml03r.ENCODER](rows) + rows.mean()}
    with pytest.raises(ValueError, match="reads later rows"):
        ml03r.check_causal(toy._replace(inputs=toy.inputs._replace(views=leaking)))
    assert ml03r.EPISODE == ml.Episode(126, 189, 125, 375)
    arm, ranks = ml03r.ARMS[0], np.arange(1.0, 21.0)
    maxima = {(arm, CAL, CLEAN): ranks, (arm, CAL, PRIVATE_SCALE_X2): ranks + 5.0}
    cut = ml02.rank_cut(toy.plan, CAL, maxima, arm)
    assert (cut.boundary, tuple(cut.binding)) == (25.0, (PRIVATE_SCALE_X2,))
    scores = np.zeros((2, 375))
    scores[:, 64:] = cut.boundary
    scores[1, 125] += 1.0
    hits = ml03r.first_hits(ml.summarize(scores, cut, ml03r.EPISODE))
    assert hits.tolist() == [monitor.NO_ALARM, 126]


def test_access_needs_the_generator_contract(toy):
    """X2 rows fit the CLEAN moments and still have geometry alone, and other laws no score."""
    target = tg.target_shift(toy.plan)[0]
    world = d0.make_world(target.seed, target.world_id)
    score = ml03r.location_score(world, target, CLEAN)
    assert score.energy == pytest.approx(2.0 * target.kl_alt_null)
    assert all(ml03r.fits_null(score, paths)
               for paths in ml03r.probe_paths(toy.plan, PRIVATE_SCALE_X2))
    curved = d0.make_world(target.seed, target.world_id, nonlinear=True)
    spread = d0.make_target(world, d0.COVARIANCE, target.kl_alt_null)
    for place in ((world, target, PRIVATE_SCALE_X2), (curved, target, CLEAN),
                  (world, spread, CLEAN)):
        assert ml03r.location_score(*place) is None
    table = ml03r.geometry(toy)
    own = {(row["view"], row["kind"]): row["explained"] for row in table
           if row["condition"] == CLEAN and row.get("rank_rule") == "OWN_RANK"
           and row["record"] == "ACCESS"}
    assert len(own) == 4 and own[ml03r.ENCODER, ml03r.ODD] > 0.0
    raw, odd = (own[ml03r.WITNESS, kind] for kind in ml03r.KINDS)
    assert raw == pytest.approx(odd, abs=1e-9)
    withheld = [row for row in table if row["condition"] == PRIVATE_SCALE_X2
                and row["record"].startswith("ACCESS")]
    assert [row["status"] for row in withheld] == [ml03r.OUTSIDE_CONTRACT] * 2
    shapes = [row for row in table if row["record"] == ml03r.GEOMETRY]
    assert len(shapes) == 2 * 2 * 2
    for row in shapes:
        assert row["response_reading"] == ml.FINITE and row["response_norm"] > 0.0
        assert np.shape(row["covariance"]) == (8, 8) and len(row["center_offset"]) == 8
        assert row["numerical_rank"] == 8 and 1.0 <= row["effective_rank"] <= 8.0


def test_a_misfitting_score_and_shared_probe_rows_are_visible(toy, monkeypatch):
    """A wrong energy or mean has its own status, and a row in both probe roles raises."""
    target = tg.target_shift(toy.plan)[0]
    score = ml03r.location_score(d0.make_world(target.seed, target.world_id), target, CLEAN)
    for wrong in (score._replace(energy=2.0 * score.energy),
                  score._replace(call=lambda rows: score.call(rows) + 1.0)):
        monkeypatch.setattr(ml03r, "location_score", lambda *args, found=wrong: found)
        rows = [row for row in ml03r.geometry(toy) if row["record"].startswith("ACCESS")]
        assert [row["status"] for row in rows] == [ml03r.SCORE_MISFIT] * 4
    monkeypatch.setitem(toy.plan.keys, ml03r.PROBE_CHECK, toy.plan.keys[ml03r.PROBE_FIT])
    with pytest.raises(ValueError, match="distinct across"):
        ml03r.geometry(toy)


def test_access_and_score_errors_count_independent_bases():
    """Repeated rows of a path add no precision, and RAW minus ODD is paired by base."""
    def codes(paths):
        """RAW codes with the score column and ODD codes without it."""
        return {ml03r.RAW: paths[..., :8], ml03r.ODD: paths[..., 1:9]}

    draws = np.random.default_rng(3)
    score = ml.Score(lambda rows: rows[..., 0], 2.0 * ml03r.b01.KL, "TOY")
    fit, once = draws.normal(size=(6, 50, 64)), draws.normal(size=(5, 1, 64))
    many = np.repeat(once, 40, axis=1)
    single, table = (ml03r.access_rows(codes(fit), codes(part), score, fit, part)
                     for part in (once, many))
    assert len(table) == len(single) == 6
    for row, expected in zip(table, single):
        assert row["n_base"] == 5 and row["unit"] == ml03r.BASE_UNIT
        assert [row["explained"], row["se"]] == pytest.approx(
            [expected["explained"], expected["se"]])
    held, target = once[:, 0, 0], fit[..., 0].reshape(-1)
    probe = ml.fit_probe(fit[..., 1:9].reshape(-1, 8), target)[0]
    paired = (held - probe(once[:, 0, 1:9])) ** 2
    for row, gains in ((table[0], held ** 2), (table[2], paired)):
        assert [row["explained"], row["se"]] == pytest.approx(
            [gains.mean(), gains.std(ddof=1) / np.sqrt(5.0)])
    size = np.sqrt([0.5, 1.5] * 4) * [1, 1, 1, 1, -1, -1, 1, -1]
    paths = np.zeros((8, 250, 64))
    paths[..., 0] = (np.sqrt(score.energy) * size)[:, None]
    assert ml03r.fits_null(score, paths)
    assert not ml03r.fits_null(score, paths.reshape(-1, 1, 64))


def test_ranks_follow_their_named_formulas():
    """The numerical rank is relative, and the effective rank is no exponential of an entropy."""
    rows = np.random.default_rng(4).normal(size=(400, 8))
    spread, axes = np.array([2.0, *[1.0] * 6, 1e-6]), np.linalg.qr(rows - rows.mean(axis=0))[0]
    codes, weights = 20.0 * axes * spread, spread ** 2 / (spread ** 2).sum()
    entropy_rank = np.exp(-(weights * np.log(weights)).sum())
    for scale in (1.0, 1e3):
        paths = (scale * codes).reshape(4, 100, 8)
        row = ml03r.shape_rows(
            dict.fromkeys(ml03r.KINDS, paths), dict.fromkeys(ml03r.KINDS, paths + 1.0))[0]
        assert [row[name] for name in ("numerical_rank", "n_base", "n_rows")] == [7, 4, 400]
        assert row["effective_rank"] == pytest.approx(100.0 / 22.0)
        assert row["effective_rank"] < entropy_rank - 1.0
        assert row["effective_rank_formula"] == ml03r.EFFECTIVE_RANK
        assert row["response_norm"] == pytest.approx(np.sqrt(8.0))


def test_a_withheld_tangent_does_not_block_a_verified_state(sealed, tmp_path, monkeypatch):
    """The whole CLI runs without a derivative, freezes cuts before HOLD and keeps every row."""
    for module, name in ((tg, "neural_control"), (tg, "differentiate"), (tg, "jacobian"),
                         (tg, "central_difference"), (tg, "tangent_codes"), (ml, "freeze"),
                         (ml02, "qualify_tangent"), (ml02, "check_fits")):
        monkeypatch.setattr(module, name, lambda *args, **kwargs: pytest.fail("used a tangent"))
    run, draws, draw = tmp_path / "run", [], tp.draw

    def logged(plan, role, *args):
        """Note the role and the stage records that exist, then draw."""
        draws.append((role, {path.stem for path in run.glob("*.json")} - {"LOCK"}))
        return draw(plan, role, *args)

    monkeypatch.setattr(tp, "draw", logged)
    monkeypatch.setattr(ml02, "read_lock", lambda *args: (SPEC, {"device": "cpu"}))
    monkeypatch.setattr(ml03r, "size_for", lambda name: ml03r.SMOKE)
    monkeypatch.setattr(ml03r, "seconds_left", lambda now: 600.0)
    places = ["--source-run-dir", str(sealed.places["run_dir"]), "--source-private-dir",
              str(sealed.places["private_dir"]), "--run-dir", str(run),
              "--private-dir", str(tmp_path / "private")]
    assert ml03r.main(["lock", *places, "--source-lock-sha256", LOCK, "--cell", CELL.name,
                       "--cell-sha256", sealed.source["cell_sha256"], "--counts", "PILOT",
                       "--device", "cpu"]) == 0
    assert not draws and load(run / "LOCK.json")["identity"]["ml02_cell_status"] == tg.UNSTABLE
    digest = ml02.e0._sha256((run / "LOCK.json").read_bytes())
    assert ml03r.main(["run", *places, "--lock-sha256", digest]) == 0
    needed = {CAL: {"GEOMETRY"}, HOLD: {"GEOMETRY", CAL}, ALT: {"GEOMETRY", CAL, HOLD}}
    assert {role for role, _ in draws} == set(ml03r.OFFSETS)
    assert all(stages == needed.get(role, set()) for role, stages in draws)
    cuts = load(run / "CAL.json")["cuts"]
    assert len(cuts) == 8 and all(
        cut["boundary"] == max(cut["stratum_boundaries"].values()) for cut in cuts)
    for stage in (HOLD, ALT):
        rows = load(run / f"{stage}.json")["contrasts"]
        assert len(rows) == 8 and sum(row["reading_role"] == "PRIMARY" for row in rows) == 1
        for row in rows:
            if row["reading_role"] == "AFFINE_CONTROL":
                assert row["n_first_hit_differences"] == 0 and row["largest_margin_gap"] < 1e-6


def test_a_changed_state_or_record_is_refused(sealed, tmp_path):
    """A wrong record digest and one changed checkpoint byte stop before any new row."""
    with pytest.raises(ValueError, match="^ML02 cell sha256"):
        ml03r.load_sealed(SPEC, {**sealed.source, "cell_sha256": "0" * 64}, **sealed.places)
    shutil.copytree(sealed.places["private_dir"], tmp_path / "private")
    with open(tmp_path / "private" / CELL.name / f"{JEPA}.pt", "ab") as file:
        file.write(b"0")
    with pytest.raises(ValueError, match="^ML02 JEPA file"):
        ml03r.load_sealed(SPEC, sealed.source, run_dir=sealed.places["run_dir"],
                          private_dir=tmp_path / "private")


def test_the_synthetic_stage_and_the_freeze(capsys):
    """The toy run prints each primary, companion and control row, and a late start is refused."""
    assert ml03r.main(["synthetic"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["reading_role"] for row in rows].count("AFFINE_CONTROL") == 4
    assert {"L125", "L64", "crossover"} <= set(rows[0])
    freeze = ml03r.datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp()
    assert ml03r.seconds_left(freeze - 60.0) == pytest.approx(60.0)
    with pytest.raises(ValueError, match="freeze has passed"):
        ml03r.seconds_left(freeze)

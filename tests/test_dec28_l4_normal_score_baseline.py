"""Focused R29-L03 checks on toy, smoke and DEV keys; run `python -m pytest`."""
import json
import shutil
from functools import partial
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec28_l4_normal_score_baseline as nb
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, DIAG, HOLD, LINEAR_SHARED, MEAN, NONLINEAR_SHARED, NORM,
    PRIVATE_SCALE_X2)

PLAN, COMMIT = nb.PLANS[nb.SYNTHETIC], "0123456789" * 4
IDENTITY = {"lock_sha256": "a" * 64, "code_commit": COMMIT, "device": "cpu"}


def bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def record(patch, results):
    """List of (replicate, JSON files at that moment) of every later generator draw."""
    draws = []

    def note(function, *args, replicate=0):
        """Keep the replicate and the records that exist now, then draw."""
        draws.append((replicate, {path.name for path in results.glob("*.json")}))
        return function(*args, replicate=replicate)

    for name in ("sample_rows", "sample_pair"):
        patch.setattr(d0, name, partial(note, getattr(d0, name)))
    return draws


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """The whole staged toy run, with a job that can repeat its later stages."""
    path = tmp_path_factory.mktemp("r29l03")
    places = {"results": path / "results", "private": path / "private"}
    with pytest.MonkeyPatch.context() as patch:
        draws = record(patch, places["results"])
        inputs = nb.toy_inputs(PLAN)
        table, evidence = nb.run_job(PLAN, inputs, **IDENTITY, **places)
    stored = {}
    for role, cell in ((role, cell) for role in (CAL, HOLD, ALT) for cell in nb.CELLS):
        with np.load(places["private"] / f"{role}-{cell}.npz") as arrays:
            stored[role, cell] = dict(arrays)
    return SimpleNamespace(
        job=nb.prepare(PLAN, inputs, **IDENTITY, **places)[0], inputs=inputs, draws=draws,
        table=table, evidence=evidence, stored=stored, **places)


def test_roles_and_choices_are_the_registered_ones(monkeypatch):
    """Final sizes, episode, strong targets and pilot tables are fixed, and overlaps raise."""
    final = nb.PLANS[nb.FINAL]
    assert final.world_id == 101
    assert [final.keys[role][1:] for role in (NORM, CAL, HOLD, ALT)] == [
        (4941000, 32), (4942000, 512), (4944000, 1024), (4946000, 128)]
    assert (nb.CASE.first, nb.CASE.last, b01.KL) == (126, 189, d0.KL_LEVELS[1])
    assert nb.STUDIES[LINEAR_SHARED] is l12.PRIMARY and not set(nb.BAND) & set(tp.BAND)
    assert set(nb.ARMS[LINEAR_SHARED]) == set(nb.ARMS[NONLINEAR_SHARED]) and len(nb.OWNERS) == 18
    nb.check_fixed()
    monkeypatch.setitem(nb.PLANS[nb.DEV].keys, HOLD, final.keys[HOLD])
    with pytest.raises(ValueError, match="share a replicate"):
        nb.check_fixed()


@pytest.mark.parametrize("target", [nb.NONE, MEAN, COVARIANCE])
@pytest.mark.parametrize("condition", b01.STRATA)
def test_cells_observe_one_source_and_bounded_changes(target, condition):
    """sinh maps the nonlinear rows to the linear ones, and each change keeps its own ticks."""
    role = HOLD if target == nb.NONE else ALT
    used, world = bases(PLAN.keys[role])[:2], nb.make_world(PLAN, LINEAR_SHARED)
    linear, nonlinear = (nb.draw(PLAN, cell, role, (target, condition), used)
                         for cell in nb.CELLS)
    np.testing.assert_array_equal(nonlinear[..., ::2], linear[..., ::2])
    np.testing.assert_allclose(np.sinh(nonlinear[..., 1::2]), linear[..., 1::2], rtol=1e-12)
    if target == nb.NONE:
        null = [d0.sample_rows(world, DIAG, 375, replicate=base) for base in used]
    else:
        goal = d0.make_target(world, target, b01.KL)
        null = [d0.sample_pair(world, goal, replicate=base)[0] for base in used]
    moved, tick = linear != np.stack(null), np.arange(1, 376)
    episode = (tick >= 126) & (tick <= 189) & (target != nb.NONE)
    np.testing.assert_array_equal(moved[..., :48].any(axis=(0, 2)), episode)
    np.testing.assert_array_equal(moved[..., 48:].any(axis=(0, 2)),
                                  (tick >= 126) & (condition == PRIVATE_SCALE_X2))


def test_only_the_privileged_arm_reads_the_inverse(study, monkeypatch):
    """Normal scores agree across cells, and a changed inverse moves INVERSE_PCA8 alone."""
    used, place = bases(PLAN.keys[HOLD])[:2], (nb.NONE, CLEAN)
    rows = {cell: nb.draw(PLAN, cell, HOLD, place, used) for cell in nb.CELLS}
    linear, nonlinear = (nb.encode(cell, study.inputs[cell], rows[cell])[0] for cell in nb.CELLS)
    pairs = (("NORMAL_SCORE_PCA8", "NORMAL_SCORE_PCA8"), ("INVERSE_PCA8", "RAW_PCA8"))
    for left, right in pairs:
        np.testing.assert_allclose(nonlinear[left], linear[right], rtol=0.0, atol=1e-9)
    np.testing.assert_array_equal(linear["INVERSE_PCA8"], linear["RAW_PCA8"])
    assert not np.allclose(nonlinear["RAW_PCA8"], linear["RAW_PCA8"], rtol=0.0, atol=1e-3)
    for part in (linear, nonlinear):
        for name in ("RAW_PCA", "NORMAL_SCORE_PCA"):
            np.testing.assert_array_equal(part[f"{name}4"], part[f"{name}8"][..., :4])
    monkeypatch.setattr(nb, "known_inverse", np.array)
    moved = nb.encode(NONLINEAR_SHARED, study.inputs[NONLINEAR_SHARED], rows[NONLINEAR_SHARED])[0]
    changed = {name for name in moved if not np.array_equal(moved[name], nonlinear[name])}
    assert changed == {"INVERSE_PCA8"}


def test_odd_codes_use_a_center_of_the_observed_cell(study):
    """Each cell reflects about the mean of its own separate rows, with a latent center of zero."""
    for cell in nb.CELLS:
        part, key = study.inputs[cell], PLAN.keys[nb.ic.CENTER_FIT]
        fitted = d0.sample_rows(nb.make_world(PLAN, cell), DIAG, 1024, replicate=key.first)
        np.testing.assert_array_equal(part.center.value, fitted.mean(axis=0))
        rows = nb.draw(PLAN, cell, HOLD, (nb.NONE, CLEAN), bases(PLAN.keys[HOLD])[:2])
        codes, flat = nb.encode(cell, part, rows)[0], rows.reshape(-1, 64)
        for name in nb.NEURAL:
            view = part.views[name]
            expected = (view(flat) - view(2.0 * part.center.value - flat)) / 2.0
            np.testing.assert_allclose(
                codes[f"ODD_{name}8"].reshape(-1, 8), expected, rtol=0.0, atol=1e-12)
            assert not study.job.fits[cell][f"ODD_{name}8"].reference.center.any()


def test_clipping_is_counted_by_tick_range_and_column(study):
    """Entries beyond the PRETRAIN range count once at their side, column and tick range."""
    normal = study.inputs[NONLINEAR_SHARED].normal
    low, high = normal.sorted_train[[0, -1]]
    rows = np.tile((low + high) / 2.0, (2, 375, 1))
    rows[0, 10, 3], rows[1, 125, 3] = low[3] - 1.0, high[3] + 1.0
    rows[:, 188, 5], rows[1, 189, 63], rows[0, 20, 7] = high[5] + 1.0, low[63] - 1.0, low[7]
    expected = {phase: np.zeros((2, 64), dtype=int) for phase in nb.PHASES}
    expected["TICKS_1_125"][0, 3] = expected["TICKS_190_375"][0, 63] = 1
    expected["TICKS_126_189"][1, [3, 5]] = 1, 2
    scored, counts = nb.score_marginals(normal, rows)
    np.testing.assert_array_equal(scored[0], normal.transform(rows[0]).z)
    for phase, part in expected.items():
        np.testing.assert_array_equal(counts[phase], part)


def test_fits_and_cuts_are_frozen_before_final_roles(study):
    """Every draw finds exactly the records of the earlier stages, and cuts are strict ranks."""
    where = {base: role for role, key in PLAN.keys.items() for base in bases(key)}
    needed = {nb.ic.CENTER_FIT: set(), NORM: set(), CAL: set(), HOLD: {"CAL.json"},
              ALT: {"CAL.json", "HOLD.json"}}
    seen = [(where[base], files) for base, files in study.draws if base in where]
    assert all(files == needed[role] for role, files in seen)
    assert list(dict.fromkeys(role for role, _ in seen)) == list(needed)
    for row in json.loads((study.results / "CAL.json").read_text())["cuts"]:
        cell, arm, cut = row.values()
        own = study.stored[CAL, cell]
        ranked = [np.sort(own[f"{arm}-{nb.NONE}-{condition}-values"])[-2]
                  for condition in b01.STRATA]
        assert list(cut["stratum_boundaries"].values()) == ranked
        assert cut["boundary"] == max(ranked) and cut["n_base"] == 40
        for role in (HOLD, ALT):
            for target, condition in nb.PLACES[role]:
                scores, hits = (study.stored[role, cell][f"{arm}-{target}-{condition}-{part}"]
                                for part in ("scores", "values"))
                crossed = scores > cut["boundary"]
                first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
                np.testing.assert_array_equal(hits[:nb.SAMPLE], first)


def test_a_changed_cut_is_refused_before_any_draw(study, tmp_path, monkeypatch):
    """An edited cut fails its digest or its composite, and ALT needs the HOLD record."""
    source, path = study.results / "CAL.json", tmp_path / "CAL.json"
    job, digest = study.job._replace(results=tmp_path), e0._sha256(source.read_bytes())
    monkeypatch.setattr(nb, "draw", None)
    shutil.copy(source, path)
    with pytest.raises(FileNotFoundError):
        nb.run_alt(job, digest, "f" * 64)
    body = json.loads(source.read_text())
    body["cuts"][0]["cut"]["boundary"] *= 0.5
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="^CAL.json sha256 is"):
        nb.run_hold(job, digest)
    with pytest.raises(ValueError, match="composite cut is"):
        nb.run_hold(job, e0._sha256(path.read_bytes()))


def test_scores_before_the_change_cannot_read_later_rows(study):
    """A batch mean leaks later rows into earlier codes, which the paired prefix catches."""
    part = study.inputs[NONLINEAR_SHARED]
    curved = part.views["JEPA"]
    leaking = part._replace(views={
        **part.views, "JEPA": lambda rows: curved(rows) * (2.0 + np.tanh(rows.mean()))})
    job = study.job._replace(inputs={**study.inputs, NONLINEAR_SHARED: leaking})
    with pytest.raises(ValueError, match="ODD_JEPA8 scores differ before tick 126"):
        nb.stream(job, NONLINEAR_SHARED, CAL, lambda cell, name, scores: scores.max(axis=1))


def test_tables_pair_bases_cells_and_attained_risks(study, capsys):
    """Deltas are per shared base, the primary ones add up, and every side shows both risks."""
    table = pd.read_csv(study.results / "ALT.csv")
    arms, pairs = (table[table["record"] == kind] for kind in ("ARM", "CONTRAST"))
    assert (len(arms), len(pairs), len(study.table)) == (72, 580, 652)
    assert (arms[list(tp.PARTS.values())].sum(axis=1) == 6).all()
    loss = pairs[pairs["metric"] == f28.USEFUL_LOSS]
    for row in loss.to_dict("records"):
        values = []
        for side in ("", "reference_"):
            cell, arm = row[f"{side}cell"], row[f"{side}arm"]
            hits = study.stored[ALT, cell][f"{arm}-{row['target']}-{row['condition']}-values"]
            values.append(np.where((hits >= 126) & (hits <= 189), hits - 125.0, 125.0))
            for condition, tag in ((CLEAN, "clean"), (PRIVATE_SCALE_X2, "x2")):
                null = study.stored[HOLD, cell][f"{arm}-{nb.NONE}-{condition}-values"]
                assert row[f"{side}hold_risk_{tag}"] == pytest.approx((null > 0).mean())
        assert row["delta"] == pytest.approx((values[0] - values[1]).mean())
    primary = loss[loss["pair_role"] == "PRIMARY"].groupby(["cell", "target", "condition"])
    assert len(primary) == 8
    for _, part in primary:
        gap, residual, closed = part["delta"]
        assert gap == pytest.approx(residual + closed)
    own = loss[(loss["pair_role"] == "PRIMARY") & (loss["cell"] == NONLINEAR_SHARED)]
    points = json.loads((study.results / "ALT.json").read_text())["evidence"]["points"]
    assert list(own["delta"]) == pytest.approx(
        [row["delta"] for point in points for row in point["contrasts"]])
    nb.report(study.table, study.evidence)
    output = capsys.readouterr().out
    assert output.count(" minus ") == 24 and f"review={nb.REVIEW}" in output


def test_saturation_keeps_every_denominator(study):
    """Counts cover every entry of every role, and a monotone map leaves them unchanged."""
    table = pd.read_csv(study.results / "SATURATION.csv")
    counts = ["lower_clipped", "upper_clipped"]
    assert len(table) == 2 * 9 * 3 * 64
    assert (table[counts].sum(axis=1) <= table["n_entries"]).all() and table[counts].sum().all()
    totals = table.groupby(["cell", "role"])["n_entries"].sum()
    for cell in nb.CELLS:
        found = [int(totals[cell, role]) for role in (NORM, CAL, HOLD, ALT)]
        assert found == [paths * 375 * 64 for paths in (4, 80, 16, 24)]
    linear, nonlinear = (table.loc[table["cell"] == cell, counts] for cell in nb.CELLS)
    np.testing.assert_array_equal(nonlinear, linear)


def test_paired_evidence_keeps_every_state_without_a_verdict():
    """Ordinary, degenerate and invalid contrasts keep their helper fields under one status."""
    early, missed = np.arange(130, 138), np.full(8, -1)

    def read(jepa, normal):
        """{pair: fields} of equal hits at every place, with a silent raw PCA."""
        hits = {nb.JEPA8: jepa, nb.NORMAL8: normal, nb.RAW8: missed}
        found = nb.read_evidence({(name, *place): part for name, part in hits.items()
                                  for place in nb.PLACES[ALT]})
        assert set(found) == {"status", "points"} and found["status"] == nb.REVIEW
        contrasts = [point.pop("contrasts") for point in found["points"]]
        assert found["points"] == [{"target": target, "condition": condition}
                                   for target, condition in nb.PLACES[ALT]]
        assert all(part == contrasts[0] for part in contrasts)
        return {(row.pop("arm"), row.pop("reference_arm")): row for row in contrasts[0]}

    pairs = (("ODD_JEPA8", "RAW_PCA8"), ("ODD_JEPA8", "NORMAL_SCORE_PCA8"),
             ("NORMAL_SCORE_PCA8", "RAW_PCA8"))
    gap, residual, closed = pairs
    ordinary = read(early, early[::-1])
    assert tuple(ordinary) == pairs
    assert [part["delta"] for part in ordinary.values()] == [-116.5, 0.0, -116.5]
    for part in ordinary.values():
        assert (part["status"], part["n_pairs"]) == (nb.train.COMPLETE, 8)
        assert part["lo95"] < part["delta"] < part["hi95"]
        assert part["interval"].startswith("ASYMPTOTIC_WALD")
    constant = read(early, early + 1)
    assert constant[residual] == {
        "status": nb.train.COMPLETE, "n_pairs": 8, "delta": -1.0, "se": None, "lo95": None,
        "hi95": None, "discordant_up": None, "discordant_down": None,
        "interval": "DEGENERATE_NO_INTERVAL"}
    invalid = read(np.append(early[1:], 0), early)
    assert invalid[gap] == invalid[residual] == {"status": r0.PAIR_INVALID, "n_pairs": 7}
    assert invalid[closed]["status"] == nb.train.COMPLETE


def test_the_fit_stage_must_repeat_the_pilot(tmp_path, monkeypatch):
    """Smoke fits repeat a smoke pilot table, and another cell or state is refused."""
    csv, directory, output = (tmp_path / name for name in ("pilot.csv", "states", "FIT.csv"))
    table, _ = l03.run_cell(NONLINEAR_SHARED, None, device="cpu")
    study = l12.Study(r0.SMOKE, 0, "cpu", len(table), e0.publish(table, csv))
    monkeypatch.setitem(nb.STUDIES, NONLINEAR_SHARED, study)
    options = ["--nonlinear-csv", str(csv), "--checkpoint-dir", str(directory), "--device", "cpu"]
    assert nb.main(["fit", *options, "--output", str(output)]) == 0
    assert nb.main(["verify", "--cell", NONLINEAR_SHARED, *options]) == 0
    fitted = pd.read_csv(output)
    assert list(fitted["state_sha256"]) == list(fitted["pilot_state_sha256"])
    lineage = nb.read_cell(NONLINEAR_SHARED, csv)
    other = lineage._replace(manifest={**lineage.manifest, "cell": LINEAR_SHARED})
    with pytest.raises(ValueError, match="^manifest cell is"):
        nb.load_views(NONLINEAR_SHARED, other, directory, device="cpu")
    changed = {**lineage.source["JEPA"], "state_sha256": "0" * 64}
    other = lineage._replace(source={**lineage.source, "JEPA": changed})
    with pytest.raises(ValueError, match="^source JEPA state_sha256 is"):
        nb.load_views(NONLINEAR_SHARED, other, directory, device="cpu")
    with pytest.raises(FileExistsError):
        nb.main(["fit", *options, "--output", str(tmp_path / "again.csv")])


def test_the_dev_command_draws_no_final_role(tmp_path, monkeypatch):
    """lock and dev draw DEV keys alone, and a wrong lock or a repository path is refused."""
    lock, results, plan = tmp_path / "LOCK.json", tmp_path / "dev", nb.PLANS[nb.DEV]
    pinned = dict.fromkeys((*nb.NEURAL, nb.PCA), dict.fromkeys(nb.PINNED, "0" * 64))
    inputs, draws = nb.toy_inputs(plan), record(monkeypatch, results)
    monkeypatch.setattr(nb, "read_cell", lambda cell, csv: nb.Lineage({}, pinned, {}))
    monkeypatch.setattr(nb, "load_inputs", lambda *args, **options: inputs)
    assert nb.main(["lock", "--output", str(lock)]) == 0
    options = {
        "lock": lock, "lock-sha256": json.loads(lock.read_text())["lock_sha256"],
        "linear-checkpoint-dir": "l13", "nonlinear-checkpoint-dir": "l03", "device": "cuda:0",
        "code-commit": COMMIT, "results-dir": results, "private-dir": tmp_path / "private"}

    def command(**changed):
        """Command line of stage dev with some options replaced."""
        found = {**options, **{name.replace("_", "-"): value for name, value in changed.items()}}
        return ["dev", *(text for name, value in found.items()
                         for text in (f"--{name}", str(value)))]

    with pytest.raises(SystemExit):
        nb.main(command(private_dir=nb.ROOT / "r29-l03-private"))
    with pytest.raises(ValueError, match="^published lock sha256 is"):
        nb.main(command(lock_sha256="f" * 64))
    assert nb.main(command()) == 0
    assert {base for base, _ in draws} == {base for role, key in plan.keys.items()
                                           if role != nb.ic.CENTER_FIT for base in bases(key)}
    assert sorted(path.name for path in results.iterdir()) == [
        "ALT.csv", "ALT.json", "CAL.json", "HOLD.csv", "HOLD.json", "RUN.json", "SATURATION.csv"]
    run = json.loads((results / "RUN.json").read_text())
    assert run["scope"] == f28.WITNESS and run["evidence"]["status"] == nb.REVIEW
    assert set(run["usage"]["projected_final_stage_seconds"]) == {CAL, HOLD, ALT}

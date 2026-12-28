"""Focused R29-L07 checks on one smoke fit and its staged run; run `python -m pytest`."""
import json
import re
import shutil
import stat
import time
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_r29_l07 as l07
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2
from experiments.masked_night_reconstruction import RECONSTRUCTION
from experiments.masked_night_train import COMPLETE, INCOMPLETE_NONFINITE

COMMIT, PLAN = "0123456789" * 4, l07.PLANS[l07.SMOKE, l07.SMOKE_WORLD]


def bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


def command(stage, **options):
    """Command line of one stage; an option that is True has no value."""
    parts = [stage]
    for name, value in options.items():
        parts.append(f"--{name.replace('_', '-')}")
        if value is not True:
            parts.append(str(value))
    return parts


def record(patch, results):
    """List of (replicate, JSON files at that moment) of every later generator draw."""
    draws, rows, pair = [], d0.sample_rows, d0.sample_pair

    def note(replicate):
        """Keep the replicate and the names of the records that exist now."""
        draws.append((replicate, {path.name for path in results.glob("*.json")}))

    def sample_rows(world, role, n, *, replicate=0):
        """Note and draw a null path."""
        note(replicate)
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        """Note and draw an episode base."""
        note(replicate)
        return pair(world, target, replicate=replicate)

    patch.setattr(d0, "sample_rows", sample_rows)
    patch.setattr(d0, "sample_pair", sample_pair)
    return draws


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """One lock, smoke fit and staged smoke run from the command line, with the stored arrays."""
    root, fitted, fit = tmp_path_factory.mktemp("r29l07"), [], l04.fit_unit
    lock, options = root / "LOCK.json", {"smoke": True, "device": "cpu", "code_commit": COMMIT}

    def kept(*args):
        """Keep and return one fit."""
        fitted.append(fit(*args))
        return fitted[0]

    with pytest.MonkeyPatch.context() as patch:
        draws = record(patch, root / "run")
        patch.setattr(l04, "fit_unit", kept)
        assert l07.main(command("lock", output=lock)) == 0
        by_lock = len(draws)
        options.update(lock=lock, lock_sha256=json.loads(lock.read_text())["lock_sha256"])
        assert l07.main(command("fit", **options, results_dir=root / "fit",
                                private_dir=root / "states")) == 0
        del draws[:]
        options.update(fit_dir=root / "fit", fit_sha256=sha(root / "fit" / b10k.STAGE_JSON),
                       checkpoint_dir=root / "states")
        assert l07.main(command("dev", **options, results_dir=root / "run",
                                private_dir=root / "arrays")) == 0
    stored = {}
    for stage in (CAL, HOLD, ALT):
        with np.load(root / "arrays" / f"{stage}.npz") as arrays:
            stored[stage] = dict(arrays)
    return SimpleNamespace(root=root, lock=json.loads(lock.read_text()), by_lock=by_lock,
                           draws=draws, options=options, fitted=fitted[0], stored=stored,
                           fit=json.loads((root / "fit" / b10k.STAGE_JSON).read_text()),
                           run=json.loads((root / "run" / "RUN.json").read_text()))


def test_roles_are_fresh_disjoint_and_of_the_planned_size():
    """Both worlds have the same offsets in their own bands, and no other source names a band."""
    for world, first in ((151, 5010000), (152, 5030000)):
        final = l07.PLANS[l07.FINAL, world]
        assert final.world_id == world and final.keys == {
            NORM: (NORM, first + 2000, 32), CAL: (CAL, first + 4000, 2048),
            HOLD: (HOLD, first + 8000, 4096), ALT: (ALT, first + 14000, 256)}
        used = [base for name in (l07.FIT, l07.DEV, l07.FINAL)
                for key in l07.PLANS[name, world].keys.values() for base in bases(key)]
        assert len(set(used)) == len(used) and set(used) <= set(range(first, first + 20000))
    l07.check_domains()
    assert not set(l07.WORLD_IDS) & {101, *b10k.WORLD_IDS, *l04.WORLD_IDS, l07.SMOKE_WORLD}
    own = {Path(l07.__file__).name, Path(__file__).name}
    literal = re.compile(r"(?<![\w.])5_?0[1-4]\d_?\d{3}(?!\w|\.\d)")
    found = [path.name for folder in ("experiments", "tests")
             for path in (tp.ROOT / folder).rglob("*.py")
             if path.name not in own and literal.search(path.read_text(encoding="utf-8"))]
    assert found == []


def test_the_lock_fixes_one_contrast_before_any_row(study):
    """No row is drawn, and recipe, arms, cut rank, loss and limits are the requested ones."""
    lock, original = study.lock, l12.PRIMARY.screen.profile
    assert study.by_lock == 0 and (lock["world_ids"], lock["init_id"]) == ([151, 152], 0)
    assert lock["recipe"] == json.loads(json.dumps(e0.recipe_payload(original)))
    assert lock["selected_epoch"] == {
        "JEPA": 40, "RECONSTRUCTION": 40, "SHUFFLED_JEPA": 40, "FROZEN_RANDOM": 0}
    assert sorted(lock["arms"]) == sorted([
        *(f"{kind}_{view}8" for kind in ("RAW", "ODD")
          for view in ("JEPA", "RECONSTRUCTION", "SHUFFLED_JEPA", "FROZEN_RANDOM", "PCA")),
        "TANGENT_JEPA8", "RAW_PCA4"])
    assert [name for name, arm in lock["arms"].items() if not arm["dim_matched"]] == ["RAW_PCA4"]
    primary = lock["primary"]
    assert (primary["pair"], primary["condition"], primary["metric"]) == (
        ["TANGENT_JEPA8", "ODD_JEPA8"], PRIVATE_SCALE_X2, f28.USEFUL_LOSS)
    assert primary["world_level_interval"] is None and lock["alpha"] == 0.05
    assert (lock["episode"]["first"], lock["episode"]["last"]) == (126, 189)
    assert lock["loss_caps"] == {"useful_loss": 125, "episode_loss": 64}
    for world in l07.WORLD_IDS:
        assert lock["rank_and_n_cal"][f"FINAL {world}"] == [102, 2048]
    assert {"dec28_l4_r29_l07", "dec26_l4_l13", "dec28_l4_tangent"} <= set(lock["sources"])


def test_the_smoke_fit_is_qualified_and_keeps_its_states_private(study):
    """Five COMPLETE fits pass their probes, and no row, state or private path is published."""
    views = [*l07.NEURAL, tp.PCA]
    assert (study.fit["status"], study.fit["stage"], study.fit["error"]) == (
        b10k.QUALIFIED, tp.TANGENT, None)
    assert study.fit["fit_status"] == dict.fromkeys(views, COMPLETE)
    assert study.fit["probe_status"] == dict.fromkeys(views, "PASS")
    assert study.fit["tangent"]["status"] == tg.QUALIFIED
    assert study.fit["lock_sha256"] == study.lock["lock_sha256"]
    states = study.root / "states"
    assert stat.S_IMODE(states.stat().st_mode) == 0o700
    assert {path.name for path in states.iterdir()} == {
        e0.MANIFEST, *(f"{view}.pt" for view in l07.NEURAL), l07.TANGENT_DIR}
    assert {path.name for path in (study.root / "fit").iterdir()} == {
        "fit.csv", "dev.csv", "stage.json"}
    text = "".join(path.read_text() for folder in ("fit", "run")
                   for path in (study.root / folder).iterdir())
    assert str(study.root) not in text and ".npz" not in text


def test_cuts_precede_hold_and_hold_precedes_alt(study):
    """Every base is drawn at its stage, once per condition, and each cut is the locked rank."""
    roles = {**l07.PLANS[l07.FIT, l07.SMOKE_WORLD].keys, **PLAN.keys}
    where = {base: role for role, key in roles.items() for base in bases(key)}
    needed = {"CENTER_FIT": set(), NORM: set(), tp.WITNESS: set(), CAL: set(),
              HOLD: {"CAL.json"}, ALT: {"CAL.json", "HOLD.json"}}
    drawn = [base for base, _ in study.draws]
    assert {where[base] for base in drawn} == set(needed)
    assert all(files == needed[where[base]] for base, files in study.draws)
    assert all(drawn.count(base) == 2 for role in (CAL, HOLD, ALT)
               for base in bases(PLAN.keys[role]))
    cuts = json.loads((study.root / "run" / "CAL.json").read_text())["cuts"]
    assert [row["arm"] for row in cuts] == list(l07.ARMS)
    for row in cuts:
        ranked = [np.sort(study.stored[CAL][f"{row['arm']}-{condition}-values"])[-2]
                  for condition in b01.STRATA]
        assert (row["rank"], row["cut"]["boundary"]) == (2, max(ranked))
        for role, condition in product((HOLD, ALT), b01.STRATA):
            scores, hits = (study.stored[role][f"{row['arm']}-{condition}-{part}"]
                            for part in ("scores", "values"))
            crossed = scores > row["cut"]["boundary"]
            first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
            np.testing.assert_array_equal(hits[:tp.SAMPLE], first)


def test_the_primary_is_tangent_minus_odd_beside_both_risks(study):
    """Both tables are complete, and the two locked cells follow from the stored first hits."""
    hold, alt = (pd.read_csv(study.root / "run" / f"{role}.csv", float_precision="round_trip")
                 for role in (HOLD, ALT))
    assert (len(hold), len(alt)) == (56, 184)
    arms = alt[alt["record"] == "ARM"]
    assert (arms[list(tp.PARTS.values())].sum(axis=1) == 6).all()
    assert set(arms["arm"]) == set(l07.ARMS) and set(alt["world_id"]) == {l07.SMOKE_WORLD}
    cells = study.run["primary"]
    assert [(cell["reading_role"], cell["condition"]) for cell in cells] == [
        ("COMPANION", CLEAN), ("PRIMARY", PRIVATE_SCALE_X2)]
    for cell in cells:
        losses = []
        for arm, prefix in (("TANGENT_JEPA8", ""), ("ODD_JEPA8", "reference_")):
            assert cell[f"{prefix}arm"] == arm
            hits = study.stored[ALT][f"{arm}-{cell['condition']}-values"]
            losses.append(np.where((hits >= 126) & (hits <= 189), hits - 125.0, 125.0))
            risks = [(study.stored[HOLD][f"{arm}-{condition}-values"] > 0).mean()
                     for condition in b01.STRATA]
            assert [cell[f"{prefix}hold_risk_{name}"] for name in ("clean", "x2", "max")] == (
                pytest.approx([*risks, max(risks)]))
        assert cell["delta"] == pytest.approx((losses[0] - losses[1]).mean(), abs=1e-9)
        assert cell["result"] == l07.read_delta(cell)
    assert (alt["reading_role"] == "PRIMARY").sum() == 1
    assert study.run["projected_final"] is None and study.run["world_level_interval"] is None


def test_each_reading_comes_from_its_own_interval():
    """An inversion, an interval over zero and a withheld pair keep their own names."""
    for low, high, expected in (
            (-3.0, -1.0, l07.LOWER), (1.0, 3.0, l07.HIGHER), (-1.0, 3.0, l07.INCONCLUSIVE),
            (None, None, l07.INCONCLUSIVE), (np.nan, np.nan, l07.INCONCLUSIVE)):
        assert l07.read_delta({"status": COMPLETE, "lo95": low, "hi95": high}) == expected
    assert l07.read_delta({"status": "PAIR_INVALID"}) == l07.WITHHELD


def test_changed_lineage_or_cuts_are_refused(study, tmp_path, monkeypatch):
    """Each reviewed digest covers its file, and an edited cut fails against the maxima."""
    for name in ("fit", "states", "run", "arrays"):
        shutil.copytree(study.root / name, tmp_path / name)
    unit, lineage = l07.unit_for(None, "cpu"), {
        name: study.options[name] for name in ("fit_sha256", "lock_sha256")}
    places = unit, tmp_path / "fit", tmp_path / "states"
    job = l07.prepare(PLAN, l07.load_inputs(*places, **lineage), **lineage, code_commit=COMMIT,
                      device="cpu", results=tmp_path / "run", private=tmp_path / "arrays")
    monkeypatch.setattr(tp, "draw", None)
    with pytest.raises(ValueError, match="^fit stage lock_sha256 is"):
        l07.load_inputs(*places, **{**lineage, "lock_sha256": "f" * 64})
    for name, message in (
            ("states/tangent/tangents.npz", "tangent arrays sha256"), ("fit/fit.csv", "fit.csv"),
            ("fit/stage.json", "fit stage sha256")):
        with open(tmp_path / name, "ab") as file:
            file.write(b"\n")
        with pytest.raises(ValueError, match=f"^{message}"):
            l07.load_inputs(*places, **lineage)
    path = tmp_path / "run" / "CAL.json"
    digest, body = sha(path), json.loads(path.read_text())
    body["cuts"][0]["cut"]["boundary"] *= 0.5
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="^CAL.json sha256 is"):
        l07.run_hold(job, digest)
    with pytest.raises(ValueError, match="^CAL cuts agreement is"):
        l07.run_hold(job, sha(path))


def test_a_fit_that_fails_or_exceeds_a_limit_is_not_qualified(study, tmp_path, monkeypatch):
    """A failed arm, a withheld tangent, a timeout and excess memory each leave FAILED."""
    unit, digest = l07.unit_for(None, "cpu"), study.lock["lock_sha256"]
    table, results, manifest = study.fitted

    def run(name, fit):
        """Stage record of one unit with its fit replaced."""
        monkeypatch.setattr(l04, "fit_unit", fit)
        try:
            l07.run_unit(unit, digest, tmp_path / name, tmp_path / f"{name}-states",
                         code_commit=COMMIT)
        except TimeoutError:
            pass
        return json.loads((tmp_path / name / b10k.STAGE_JSON).read_text())

    broken = table.copy()
    broken.loc[broken["arm"] == RECONSTRUCTION, "status"] = INCOMPLETE_NONFINITE
    found = run("arm", lambda *args: (broken, results, manifest))
    assert (found["status"], found["stage"]) == (b10k.FAILED, b10k.FIT)
    with monkeypatch.context() as patch:
        patch.setattr(tg, "differentiate", lambda *args: tg.Derivative(
            None, {"status": tg.UNSTABLE}))
        found = run("tangent", lambda *args: study.fitted)
    assert (found["status"], found["tangent"]["status"]) == (b10k.FAILED, tg.UNSTABLE)
    assert not (tmp_path / "tangent-states" / l07.TANGENT_DIR).exists()
    with monkeypatch.context() as patch:
        patch.setitem(l07.LIMITS, "peak_rss_kib", 1)
        found = run("memory", lambda *args: study.fitted)
    assert (found["status"], found["exceeded_limits"]) == (b10k.FAILED, ["peak_rss_kib"])
    with monkeypatch.context() as patch:
        patch.setitem(l07.LIMITS, "seconds", 0.05)
        found = run("time", lambda *args: time.sleep(5.0))
    assert (found["status"], found["error"]) == (b10k.FAILED, "TimeoutError")
    assert "seconds" in found["exceeded_limits"]


def test_final_needs_a_dev_profile_of_its_own_world_and_fit(tmp_path):
    """The projection is linear in bases, and another or an excessive profile is refused."""
    plan = l07.PLANS[l07.DEV, 151]
    usage = {"seconds": 100.0, "peak_rss_kib": 5, "peak_cuda_bytes": 7,
             "stage_seconds": {CAL: 16.0, HOLD: 8.0, ALT: 2.0}}
    projected = l07.project(plan, usage)
    assert projected == {"seconds": 1370.0, "peak_rss_kib": 5, "peak_cuda_bytes": 7}
    profile = l07.replace(l12.PRIMARY.screen.profile, world_id=151)
    unit, path = b10k.Unit("", profile, "cuda:0", 0), tmp_path / "RUN.json"
    lineage = {"fit_sha256": "a" * 64, "lock_sha256": "b" * 64}
    run = {"schema": l07.SCHEMA, "stage": tp.RUN, "plan": l07.DEV, "world_id": 151, **lineage,
           "status": COMPLETE, "device": "cuda:0", "versions": l07.versions(),
           "exceeded_limits": [], "projected_final": projected}
    for change, message in (
            ({}, None), ({"world_id": 152}, "DEV run world_id"),
            ({"plan": l07.SMOKE}, "DEV run plan"),
            ({"fit_sha256": "c" * 64}, "DEV run fit_sha256"),
            ({"projected_final": {"seconds": 1.0}}, "projected resources"),
            ({"projected_final": {**projected, "seconds": 1e9}}, "projected excess")):
        path.write_text(json.dumps({**run, **change}))
        if message is None:
            assert l07.check_profile(path, sha(path), unit, **lineage) == sha(path)
            continue
        with pytest.raises(ValueError, match=f"^{message}"):
            l07.check_profile(path, sha(path), unit, **lineage)
    with pytest.raises(ValueError, match="^DEV run sha256"):
        l07.check_profile(path, "d" * 64, unit, **lineage)


def test_the_command_line_refuses_other_runs(study, tmp_path, monkeypatch):
    """Foreign worlds, a final smoke, another device and a changed lock stop before any fit."""
    monkeypatch.setattr(l04, "fit_unit", lambda *args: pytest.fail("fitted"))
    options = {name: study.options[name] for name in ("lock", "lock_sha256", "code_commit")}
    options.update(results_dir=tmp_path / "fit", private_dir=tmp_path / "states", device="cpu")
    for parts in (command("fit", **options), command("fit", world_id=121, **options),
                  command("fit", world_id=151, smoke=True, **options),
                  command("final", smoke=True, **options),
                  command("fit", smoke=True, **{**options, "private_dir": tp.ROOT / "states"})):
        with pytest.raises(SystemExit):
            l07.main(parts)
    for world_id in l07.WORLD_IDS:
        with pytest.raises(ValueError, match="^device is"):
            l07.main(command("fit", world_id=world_id, **options))
    edited = tmp_path / "LOCK.json"
    edited.write_text(json.dumps({**study.lock, "alpha": 0.1}))
    with pytest.raises(ValueError, match="^lock alpha is"):
        l07.main(command("fit", smoke=True, **{**options, "lock": edited}))
    assert [path.name for path in tmp_path.iterdir()] == ["LOCK.json"]

"""Focused R29-L06 checks on toy views at toy and DEV keys; run `python -m pytest`."""
import json
import re
import shutil
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_frontier as fr
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2

PLAN, COMMIT = fr.PLANS[tp.SYNTHETIC], "0123456789" * 4
IDENTITY = {"lock_sha256": "a" * 64, "code_commit": COMMIT, "device": "cpu"}


def bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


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
    """The whole staged run of the toy plan, with a job that can repeat its later stages."""
    path, inputs = tmp_path_factory.mktemp("r29l06"), fr.select(tp.toy_inputs())
    places = {"results": path / "results", "private": path / "private"}
    with pytest.MonkeyPatch.context() as patch:
        draws = record(patch, places["results"])
        fr.run_job(PLAN, inputs, **IDENTITY, **places)
    stored = {}
    for stage in (CAL, HOLD, ALT):
        with np.load(places["private"] / f"{stage}.npz") as arrays:
            stored[stage] = dict(arrays)
    return SimpleNamespace(job=fr.prepare(PLAN, inputs, **IDENTITY, **places), draws=draws,
                           stored=stored, **places)


def test_roles_are_fresh_and_of_the_planned_size():
    """Final roles have their sizes, and no declared key or source literal is in the band."""
    final = fr.PLANS[tp.FINAL]
    assert final.world_id == 101 and final.keys == {
        NORM: (NORM, 4980000, 32), CAL: (CAL, 4981000, 2048), HOLD: (HOLD, 4984000, 4096),
        ALT: (ALT, 4988500, 256)}
    plans = (b01.KEYS, b06.KEYS, b15.KEYS, f28.KEYS, ic.RESERVED, *pc.KEYS.values(),
             *pt.KEYS.values(), *cr.KEYS.values(), *(plan.keys for plan in (
                 *ic.PLANS.values(), *tg.PLANS.values(), *tp.PLANS.values())))
    used = {base for keys in plans for key in keys.values() for base in bases(key)}
    assert not used & set(fr.BAND)
    own = {Path(fr.__file__).name, Path(__file__).name}
    literal = re.compile(r"(?<![\w.])4_?98\d_?\d{3}(?!\w|\.\d)")
    found = [path.name for folder in ("experiments", "tests")
             for path in (tp.ROOT / folder).rglob("*.py")
             if path.name not in own and literal.search(path.read_text(encoding="utf-8"))]
    assert found == []
    fr.check_domains()


def test_the_lock_names_two_contrasts_and_one_grid():
    """R29-L02 is as published, and the lock has four arms, four levels and the final ranks."""
    ready = tp.read_ready()
    fr.check_base(ready)
    lock = fr.make_lock(ready)
    assert lock["base_lock_sha256"] == fr.BASE_LOCK
    assert lock["pairs"] == [
        ["ODD_JEPA8", "TANGENT_JEPA8", "PRIMARY_MECHANISM"],
        ["ODD_RECONSTRUCTION8", "TANGENT_RECONSTRUCTION8", "MATCHED_NON_JEPA"]]
    assert list(lock["arms"]) == [name for pair in lock["pairs"] for name in pair[:2]]
    assert list(lock["encoders"]) == ["JEPA", "RECONSTRUCTION"]
    assert lock["levels"] == [[0.01, "DESCRIPTIVE"], [0.025, "SECONDARY"], [0.05, "PRIMARY"],
                              [0.1, "DESCRIPTIVE"]]
    assert lock["ranks"][tp.FINAL] == [20, 51, 102, 204]


def test_only_two_views_are_encoded_into_the_codes_of_r29_l02(study):
    """The four arms have the codes of the reviewed encoder at a nominal center of zero."""
    rows = tp.draw(PLAN, HOLD, PRIVATE_SCALE_X2, bases(PLAN.keys[HOLD])[:2])
    found, expected = fr.encode(study.job.inputs, rows)[0], tp.encode(tp.toy_inputs(), rows)[0]
    assert tuple(study.job.inputs.views) == fr.VIEWS and list(found) == list(fr.ARMS)
    for name, codes in found.items():
        np.testing.assert_array_equal(codes, expected[name])
        assert not study.job.fits[name].reference.center.any()


def test_every_level_ranks_one_cal_pass_before_hold_and_hold_precedes_alt(study):
    """Each base is drawn once per condition, at its stage, and lower cuts never alarm later."""
    where = {base: role for role, key in PLAN.keys.items() for base in bases(key)}
    needed = {NORM: set(), tp.WITNESS: set(), CAL: set(), HOLD: {"CAL.json"},
              ALT: {"CAL.json", "HOLD.json"}}
    drawn = [base for base, _ in study.draws]
    assert {where[base] for base in drawn} == set(needed)
    assert all(files == needed[where[base]] for base, files in study.draws)
    assert all(drawn.count(base) == 2 for role in (CAL, HOLD, ALT)
               for base in bases(PLAN.keys[role]))
    cuts = json.loads((study.results / "CAL.json").read_text())["cuts"]
    assert [(row["alpha"], row["arm"]) for row in cuts] == list(product(fr.LEVELS, fr.ARMS))
    for row, rank in zip(cuts, np.repeat([1, 3, 6, 12], len(fr.ARMS))):
        ranked = [np.sort(study.stored[CAL][f"{row['arm']}-{condition}-values"])[-rank]
                  for condition in b01.STRATA]
        assert (row["rank"], row["cut"]["boundary"]) == (rank, max(ranked))
        assert list(row["cut"]["stratum_boundaries"].values()) == ranked
        column = list(fr.LEVELS).index(row["alpha"])
        for role, condition in product((HOLD, ALT), b01.STRATA):
            scores, hits = (study.stored[role][f"{row['arm']}-{condition}-{part}"]
                            for part in ("scores", "values"))
            crossed = scores > row["cut"]["boundary"]
            first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
            np.testing.assert_array_equal(hits[:tp.SAMPLE, column], first)
            for strict, loose in zip(hits.T, hits.T[1:]):
                assert ((strict < 0) | ((loose > 0) & (loose <= strict))).all()


def test_a_changed_cut_or_maximum_is_refused_before_any_draw(study, tmp_path, monkeypatch):
    """An edited cut fails its digest, then its rank, and ALT needs the HOLD record."""
    for name in ("results", "private"):
        shutil.copytree(getattr(study, name), tmp_path / name)
    job = study.job._replace(results=tmp_path / "results", private=tmp_path / "private")
    path = job.results / "CAL.json"
    digest, text = sha(path), path.read_text()
    monkeypatch.setattr(tp, "draw", None)
    (job.results / "HOLD.json").unlink()
    with pytest.raises(FileNotFoundError):
        fr.run_alt(job, digest, "f" * 64)
    body = json.loads(text)
    body["cuts"][0]["cut"]["boundary"] *= 0.5
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="^CAL.json sha256 is"):
        fr.run_hold(job, digest)
    with pytest.raises(ValueError, match="^CAL cuts agreement is"):
        fr.run_hold(job, sha(path))
    path.write_text(text)
    with open(job.private / "CAL.npz", "ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match="^CAL maxima sha256 is"):
        fr.run_hold(job, digest)


def test_every_level_shows_both_risks_beside_paired_differences(study):
    """Both tables are complete, and deltas, intervals and risks follow from the first hits."""
    hold, alt = (pd.read_csv(study.results / f"{role}.csv", float_precision="round_trip")
                 for role in (HOLD, ALT))
    assert (len(hold), len(alt)) == (48, 112)
    arms, pairs = (alt[alt["record"] == kind] for kind in (r0.ARM, r0.CONTRAST))
    assert (arms[list(tp.PARTS.values())].sum(axis=1) == 6).all()
    for row in pairs[pairs["metric"] == f28.USEFUL_LOSS].to_dict("records"):
        column, losses = list(fr.LEVELS).index(row["alpha"]), []
        for side, prefix in (("arm", ""), ("reference_arm", "reference_")):
            hits = study.stored[ALT][f"{row[side]}-{row['condition']}-values"][:, column]
            useful = (hits >= 126) & (hits <= 189)
            losses.append(np.where(useful, hits - 125.0, 125.0))
            risks = [(study.stored[HOLD][f"{row[side]}-{condition}-values"][:, column] > 0).mean()
                     for condition in b01.STRATA]
            assert [row[f"{prefix}hold_risk_{name}"] for name in ("clean", "x2", "max")] == (
                pytest.approx([*risks, max(risks)]))
        gaps = losses[0] - losses[1]
        assert row["delta"] == pytest.approx(gaps.mean(), abs=1e-9)
        se = gaps.std(ddof=1) / np.sqrt(len(gaps))
        if se > 0.0:
            assert row["hi95"] - row["lo95"] == pytest.approx(2.0 * 1.959963984540054 * se)


def test_a_failed_path_is_withheld_and_an_adverse_delta_is_kept(study):
    """An invalid base empties its means, and a loss that favors the tangent stays."""
    cuts = fr.read_cuts(study.job, sha(study.results / "CAL.json"))
    hits = {place: np.full((6, 4), 150) for place in product(fr.ARMS, b01.STRATA)}
    hits["ODD_JEPA8", CLEAN][0] = 0
    hits["ODD_RECONSTRUCTION8", CLEAN][:] = 180
    risks = {place: tp.alarm_fields(np.array([200, -1, -1, -1]))
             for place in product(fr.LEVELS, fr.ARMS, b01.STRATA)}
    risks[0.05, "TANGENT_JEPA8", PRIVATE_SCALE_X2] = tp.alarm_fields(np.array([200, 0, -1, -1]))
    table = fr.build_table(study.job, ALT, tp.Found(hits, {}, {}), cuts, risks)
    own = table[(table["alpha"] == 0.05) & (table["condition"] == CLEAN)]
    arms = own[own["record"] == r0.ARM].set_index("arm")
    assert arms.loc["ODD_JEPA8", "status"] == risk.WITHHELD
    assert pd.isna(arms.loc["ODD_JEPA8", "useful_loss"])
    assert arms.loc["ODD_JEPA8", "hold_risk_max"] == 0.25
    assert pd.isna(arms.loc["TANGENT_JEPA8", "hold_risk_max"])
    pairs = own[own["metric"] == f28.USEFUL_LOSS].set_index("pair_role")
    assert pairs.loc["PRIMARY_MECHANISM", "status"] == r0.PAIR_INVALID
    assert pairs.loc["MATCHED_NON_JEPA", "delta"] == 30.0


def test_dev_is_bounded_and_final_needs_its_profile(tmp_path, monkeypatch, capsys):
    """dev draws DEV keys alone, and final refuses another or a slow profile before any draw."""
    lock, results, inputs = tmp_path / "LOCK.json", tmp_path / "dev", tp.toy_inputs()
    draws = record(monkeypatch, results)
    monkeypatch.setattr(tp, "load_inputs", lambda *args, **options: inputs)
    assert fr.main(["lock", "--output", str(lock)]) == 0
    options = {
        "lock": lock, "lock-sha256": json.loads(lock.read_text())["lock_sha256"],
        "source-csv": "l05.csv", "checkpoint-dir": "l13", "tangents": "tangents.npz",
        "device": "cuda:0", "code-commit": COMMIT, "results-dir": results,
        "private-dir": tmp_path / "private"}

    def command(stage, **changed):
        """Command line of one stage with some options replaced or added."""
        found = {**options, **{name.replace("_", "-"): value for name, value in changed.items()}}
        return [stage, *(text for name, value in found.items()
                         for text in (f"--{name}", str(value)))]

    with pytest.raises(ValueError, match="^published lock sha256 is"):
        fr.main(command("dev", lock_sha256="f" * 64))
    with pytest.raises(SystemExit):
        fr.main(command("final"))
    capsys.readouterr()
    assert fr.main(command("dev")) == 0
    assert capsys.readouterr().out.count(" minus TANGENT_") == 20
    used = {base for base, _ in draws} & set(fr.BAND)
    assert used == {base for key in fr.PLANS[tp.DEV].keys.values() for base in bases(key)}
    assert sorted(path.name for path in results.iterdir()) == [
        "ALT.csv", "ALT.json", "CAL.json", "HOLD.csv", "HOLD.json", "RUN.json"]
    run, receipt = json.loads((results / "RUN.json").read_text()), tmp_path / "RUN.json"
    assert run["projected_final_seconds"] > run["usage"]["seconds"]
    assert run["witness_equal_ticks"] == {CLEAN: 125, PRIVATE_SCALE_X2: 125}
    del draws[:]
    places = {"results_dir": tmp_path / "final", "private_dir": tmp_path / "hidden"}
    for change, message in (
            ({"projected_final_seconds": 1e9}, "projected final job of"),
            ({"lock_sha256": "f" * 64}, "DEV run lock_sha256 is"),
            ({"plan": tp.SYNTHETIC}, "DEV run plan is")):
        receipt.write_text(json.dumps({**run, **change}))
        with pytest.raises(ValueError, match=f"^{message}"):
            fr.main(command("final", dev_run=receipt, **places))
    assert not {base for base, _ in draws} & set(fr.BAND)
    assert not (tmp_path / "final").exists()

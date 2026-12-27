"""Focused F28-L03-R checks on toy encoders and DEV-band keys; run `python -m pytest`."""
import json
import shutil
from functools import partial
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l03_outcomes as run
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary

WORLD, COMMIT = d0.make_world(e0.SEED, 101), "0123456789" * 4
CLEAN, SCALED, CASE = *b01.STRATA, "EPISODE_126_32"
# Toy roles inside the F28 DEV band. No production CAL, HOLD or ALT key is ever drawn.
KEYS = {d0.CAL: b01.Key(d0.DIAG, 4409000, 40), d0.HOLD: b01.Key(d0.DIAG, 4409100, 6),
        d0.ALT: b01.Key(d0.ALT, 4409200, 5)}
CLOSED = range(4410000, 4440000)
# Loud ticks of the first three ALT bases: a prealarm, a useful and a late hit of CASE. The
# fourth base stays quiet, and the last one overflows at tick 127 in CLEAN only.
LOUD, FAILED = {0: range(100, 121), 1: range(130, 151), 2: range(200, 221)}, (4, 127)
SCRIPT = {}


def script():
    """{|last column|: code level} of every ALT row; the target never moves that column."""
    source, levels = b15.make_source(), {}
    for place in range(KEYS[d0.ALT].n_base):
        null = d0.sample_pair(source.world, source.target, replicate=KEYS[d0.ALT].first + place)[0]
        for tick, value in enumerate(np.abs(null[:, -1]).tolist(), 1):
            level = 1.5 if tick in LOUD.get(place, ()) else 0.0
            levels[value] = 8e307 if (place, tick) == FAILED else level
            if tick > d0.ONSET:
                levels[2.0 * value] = level
    return levels


def toy_codes(index, rows):
    """Small codes with an even leak for JEPA; scripted rows are quiet, loud or overflowing."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    codes = 0.1 * (np.tanh(linear) if index == 1 else linear)
    if index == 0:
        codes += 0.02 * rows[:, 56:] ** 2
    for place, value in enumerate(rows[:, -1].tolist()):
        level = SCRIPT.get(abs(value))
        if level is not None:
            codes[place] = 0.01 * codes[place] + np.copysign(level, value)
    return codes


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


def digest(path):
    """SHA-256 of one file, the stand-in for an approval."""
    return e0._sha256(path.read_bytes())


def argv(study, stage, **changed):
    """Command line of one stage, with some of its options replaced."""
    found = {"published": study.published, "norm-root": study.norm,
             "private-root": study.private, "results": study.results}
    if stage != "replay":
        found.update({
            "source-csv": "l05.csv", "checkpoint-dir": "l13", "lineage-root": study.lineage,
            "device": "cuda:0", "code-commit": COMMIT})
    needed = {"cal": (), "hold": ("seal",), "alt": ("seal", "hold"),
              "replay": ("seal", "hold", "alt")}
    found.update({f"{name}-sha256": study.digests[name] for name in needed[stage]})
    found.update({name.replace("_", "-"): value for name, value in changed.items()})
    return [stage, *(text for name, value in found.items() for text in (f"--{name}", str(value)))]


def qualify(study, patch):
    """Publish a toy contract and DEV receipt, and fix their digests in the runner."""
    encoders = f28.Encoders(toy_views(), b15.make_source())
    b01.write_cohort(encoders.views, b03.COHORTS["norm"], study.lineage / "norm", world=WORLD,
                     code_commit=COMMIT)
    norm = f28.encode_null(encoders, d0.NORM, study.norm, COMMIT)[CLEAN]
    contract, receipt = study.published / "CONTRACT.json", study.published / "DEV.json"
    f28.main(["contract", "--output", str(contract)])
    content = json.loads(contract.read_text())["contract_sha256"]
    receipt.write_text(json.dumps({
        "schema": f28.SCHEMA, "scope": f28.WITNESS, "contract_sha256": content,
        "csv_sha256": "c" * 64, "cohorts": {d0.NORM: {CLEAN: pc.identity(norm.manifest)}},
        "transforms": {arm: b02.transform_sha256(fit, b02.DIAGONAL)
                       for arm, fit in f28.fit_arms(norm).items()}}))
    patch.setattr(run, "PUBLISHED", {file.name: digest(file) for file in (contract, receipt)})
    patch.setattr(run, "CONTRACT_SHA256", content)
    patch.setattr(run, "DEV_CSV_SHA256", "c" * 64)
    patch.setattr(run, "RANK", 2)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """The three stages through the command line, with every generator draw recorded."""
    path, draws = tmp_path_factory.mktemp("f28r"), []
    found = SimpleNamespace(
        published=path / "published", norm=path / "dev", lineage=path / "b03",
        private=path / "private", results=path / "results", digests={}, draws=draws)
    for folder in (found.published, found.norm, found.lineage, found.results):
        folder.mkdir()
    rows, pair = d0.sample_rows, d0.sample_pair

    def sample_rows(world, role, n, *, replicate=0):
        """Record the key of a null path."""
        draws.append(replicate)
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        """Record the key of an episode base."""
        draws.append(replicate)
        return pair(world, target, replicate=replicate)

    with pytest.MonkeyPatch.context() as patch:
        for role, key in KEYS.items():
            patch.setitem(f28.KEYS, role, key)
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b01, "sample_rows", sample_rows)
        patch.setattr(d0, "sample_pair", sample_pair)
        SCRIPT.update(script())
        qualify(found, patch)
        for stage, name in (("cal", "seal"), ("hold", "hold"), ("alt", "alt")):
            assert run.main(argv(found, stage)) == 0
            found.digests[name] = digest(found.results / f"{stage.upper()}.json")
        yield found
    SCRIPT.clear()


def test_the_published_qualification_is_the_first_gate(tmp_path):
    """The real files pass, one added byte fails, and the locked rank is the 25th of 512."""
    folder = Path(run.__file__).parents[1] / "results" / "dec28_l4_f28_l03"
    dev = run.read_published(folder)
    assert dev["cohorts"]["NORM"][CLEAN]["base_range"] == [4400000, 4400032]
    assert [f28.KEYS[role].n_base for role in run.STAGES] == [512, 1024, 128]
    assert rank_boundary(np.arange(512.0), pc.ALPHA) == (487.0, run.RANK / 513)
    for name in run.PUBLISHED:
        changed = tmp_path / name[:3]
        shutil.copytree(folder, changed)
        (changed / name).write_text((folder / name).read_text() + "\n")
        with pytest.raises(ValueError, match=f"published {name} sha256"):
            run.read_published(changed)


def test_every_outcome_class_keeps_its_own_reading(study):
    """Prealarm, useful, late and missed paths count once, and an invalid one withholds means."""
    table = pd.read_csv(study.results / "ALT.csv", float_precision="round_trip")
    arms, contrasts = (table[table["record"] == kind] for kind in (r0.ARM, r0.CONTRAST))
    assert (len(arms), len(contrasts)) == (9 * 2 * 12, 7 * 2 * 12 * 4)
    indexed = arms.set_index(["arm", "detector", "endpoint", "case", "condition"])
    parts = [f"n_{part}_pos" for part in ("prealarm", "before_offset", "late", "missed", "invalid")]
    means = ["useful_loss", "mean_loss", "before_offset_recall", "prealarm_rate", "mean_delay"]
    for detector in f28.MEMORY:
        for endpoint in f28.ENDPOINTS:
            clean, scaled = (indexed.loc[("ODD_JEPA8", detector, endpoint, CASE, stratum)]
                             for stratum in b01.STRATA)
            assert (clean[parts].tolist(), clean["status"]) == ([1, 1, 1, 1, 1], risk.WITHHELD)
            assert clean[means].isna().all() and clean["n_full_horizon_pos"] == 3
            assert (scaled[parts].tolist(), scaled["status"]) == ([1, 1, 1, 2, 0], b03.COMPLETE)
            assert 5 <= scaled["mean_delay"] <= 25 and scaled["n_delay_base"] == 1
            assert scaled["useful_loss"] == pytest.approx((scaled["mean_delay"] + 4 * 125) / 5)
            assert scaled["mean_loss"] < scaled["useful_loss"]
            assert (scaled["target_first_tick"], scaled["target_last_tick"]) == (126, 157)
    own = contrasts[(contrasts["case"] == CASE) & (contrasts["arm"] == "ODD_JEPA8")]
    for stratum, status in ((CLEAN, r0.PAIR_INVALID), (SCALED, b03.COMPLETE)):
        part = own[own["condition"] == stratum]
        assert set(part["status"]) == {status}
        assert part["delta"].isna().all() == (stratum == CLEAN)
    hold = pd.read_csv(study.results / "HOLD.csv", float_precision="round_trip")
    names = ["arm", "detector", "endpoint", "condition"]
    risks = hold.set_index(names)["attained_risk"]
    assert len(hold) == 9 * 2 * 2 and set(hold["risk_status"]) == {b03.COMPLETE}
    places = zip(*(arms[name] for name in names))
    assert arms["attained_risk"].tolist() == [risks[place] for place in places]


def test_an_invalid_base_is_never_capped():
    """An invalid base has no loss and no risk, unless a read sign alarmed."""
    hits = np.array([[130, 130], [0, 0], [-1, -1]])
    for endpoint in f28.ENDPOINTS:
        found = run.base_values(f28.CASES[0], endpoint, hits)[f28.USEFUL_LOSS]
        np.testing.assert_array_equal(found, [5.0, np.nan, 125.0])
        assert run.null_risk(endpoint, hits)["attained_risk"] is None
    either = np.array([[0, 70], [-1, -1]])
    assert run.null_risk(pc.BASE_ANY, either)["attained_risk"] == 0.5
    assert run.null_risk(pc.PLUS, either)["attained_risk"] is None


def test_stages_open_once_and_only_their_toy_keys(study):
    """No production key is drawn, only aggregates are published, and no stage runs twice."""
    assert not [key for key in study.draws if key in CLOSED]
    assert sorted(path.name for path in study.results.iterdir()) == [
        "ALT.csv", "ALT.json", "CAL.json", "HOLD.csv", "HOLD.json"]
    for stage in ("cal", "hold", "alt"):
        with pytest.raises(ValueError, match="must still be closed"):
            run.main(argv(study, stage))


@pytest.mark.parametrize("stage, name, edit, renew, message", [
    ("hold", "CAL", lambda body: body["cuts"][0]["cut"].update(boundary=1e9), False,
     "approved CAL.json sha256"),
    ("hold", "CAL", lambda body: body["cuts"][0]["cut"].update(boundary=1e9), True,
     "composite is"),
    ("hold", "CAL", lambda body: body["design"].update(sources={}), True, "seal sources"),
    ("hold", "CAL", lambda body: body["cohorts"][CLEAN].update(role=d0.HOLD), True,
     "CAL CLEAN identity"),
    ("alt", "CAL", lambda body: body.update(cuts=[]), False, "approved CAL.json sha256"),
    ("alt", "HOLD", lambda body: body.update(rows=1), False, "approved HOLD.json sha256"),
    ("alt", "HOLD", lambda body: body["cohorts"][CLEAN].update(base_range=[4409000, 4409040]),
     True, "HOLD CLEAN identity"),
    ("alt", "HOLD", lambda body: body.update(seal_sha256="f" * 64), True, "HOLD seal_sha256"),
    ("alt", "HOLD", lambda body: body.update(csv_sha256="f" * 64), True, "HOLD.csv sha256")])
def test_an_altered_gate_stops_before_any_draw(study, tmp_path, stage, name, edit, renew, message):
    """A changed file fails its digest, and a renewed digest does not hide wrong content."""
    results, private = tmp_path / "results", tmp_path / "private"
    results.mkdir()
    for file in ("CAL.json", "HOLD.json", "HOLD.csv")[:1 if stage == "hold" else 3]:
        shutil.copy(study.results / file, results / file)
    altered, changed = results / f"{name}.json", {"results": results, "private_root": private}
    body = json.loads(altered.read_text())
    edit(body)
    altered.write_text(json.dumps(body))
    if renew:
        changed["seal_sha256" if name == "CAL" else "hold_sha256"] = digest(altered)
    drawn, listed = len(study.draws), sorted(results.iterdir())
    with pytest.raises(ValueError, match=message):
        run.main(argv(study, stage, **changed))
    assert (len(study.draws), sorted(results.iterdir())) == (drawn, listed)
    assert not private.exists()


def test_replay_rejects_changed_codes_and_another_role(study, tmp_path):
    """All three stages replay, but not with one changed code or CAL codes in place of HOLD."""
    assert run.main(argv(study, "replay")) == 0
    private = tmp_path / "private"
    shutil.copytree(study.private, private)
    file = private / "alt" / f"{CASE}-{CLEAN}" / "JEPA.npy"
    codes = np.load(file)
    codes[0, 0, 0, 0] += 1.0
    np.save(file, codes)
    with pytest.raises(ValueError, match="JEPA codes_sha256"):
        run.main(argv(study, "replay", private_root=private))
    shutil.rmtree(private / "hold-clean")
    shutil.copytree(private / "cal-clean", private / "hold-clean")
    with pytest.raises(ValueError, match="HOLD CLEAN cohort"):
        run.main(argv(study, "replay", private_root=private))

"""Focused R29-L02 checks on toy views at toy and DEV keys; run `python -m pytest`."""
import json
import shutil
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2

PLAN, COMMIT = tp.PLANS[tp.SYNTHETIC], "0123456789" * 4
IDENTITY = {"lock_sha256": "a" * 64, "code_commit": COMMIT, "device": "cpu"}


def bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def record(patch, results):
    """List of (replicate, published files at that moment) of every later generator draw."""
    draws, rows, pair = [], d0.sample_rows, d0.sample_pair

    def note(replicate):
        """Keep the replicate and the names of the files that exist now."""
        draws.append((replicate, {path.name for path in results.glob("*")}))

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
    path, inputs = tmp_path_factory.mktemp("r29l02"), tp.toy_inputs()
    places = {"results": path / "results", "private": path / "private"}
    with pytest.MonkeyPatch.context() as patch:
        draws = record(patch, places["results"])
        table = tp.run_job(PLAN, inputs, **IDENTITY, **places)
    stored = {}
    for stage in (CAL, HOLD, ALT):
        with np.load(places["private"] / f"{stage}.npz") as arrays:
            stored[stage] = dict(arrays)
    return SimpleNamespace(
        job=tp.prepare(PLAN, inputs, **IDENTITY, **places), draws=draws, table=table,
        stored=stored, **places)


def test_roles_are_fresh_disjoint_and_of_the_planned_size(monkeypatch):
    """Final roles have their sizes, and no role touches another or an earlier study."""
    final = tp.PLANS[tp.FINAL]
    assert final.world_id == 101 and final.keys == {
        NORM: (NORM, 4910000, 32), CAL: (CAL, 4912000, 512), HOLD: (HOLD, 4914000, 1024),
        ALT: (ALT, 4916000, 128)}
    plans = (b01.KEYS, b06.KEYS, b15.KEYS, f28.KEYS, ic.RESERVED, *pc.KEYS.values(),
             *pt.KEYS.values(), *cr.KEYS.values(),
             *(plan.keys for plan in (*ic.PLANS.values(), *tg.PLANS.values())))
    used = {base for keys in plans for key in keys.values() for base in bases(key)}
    assert not used & set(tp.BAND)
    assert tp.CASE in f28.CASES and (tp.CASE.first, tp.CASE.last) == (126, 189)
    tp.check_domains()
    monkeypatch.setitem(tp.PLANS[tp.DEV].keys, HOLD, final.keys[HOLD])
    with pytest.raises(ValueError, match="share a replicate"):
        tp.check_domains()


def test_only_the_published_tangents_and_their_encoders_are_accepted(tmp_path):
    """The real qualification passes, and another file, encoder or readout does not."""
    ready, path = tp.read_ready(), tmp_path / tg.READY_FILE
    lineage = tp.check_parent(ready)
    views = {view: SimpleNamespace(fields=ready["encoders"][view]) for view in b03.VIEWS}
    tp.check_lineage(views, ready)
    for view in b03.VIEWS:
        found = lineage["views"][view]["state_sha256"]
        assert found == ready["encoders"][view]["state_sha256"]
    views["JEPA"] = SimpleNamespace(
        fields={**ready["encoders"]["JEPA"], "readout_sha256": "other"})
    with pytest.raises(ValueError, match="^JEPA readout_sha256 is"):
        tp.check_lineage(views, ready)
    path.write_bytes((tp.PARENT / tg.READY_FILE).read_bytes() + b"\n")
    with pytest.raises(ValueError, match="^tangent READY sha256 is"):
        tp.read_ready(path)


def test_each_arm_has_its_own_codes_and_norm_fit(study):
    """Raw, odd and tangent codes follow their formulas, and PCA4 is the head of PCA8."""
    inputs, key = study.job.inputs, PLAN.keys[HOLD]
    rows = tp.draw(PLAN, HOLD, PRIVATE_SCALE_X2, bases(key)[:2])
    codes, flat = tp.encode(inputs, rows)[0], rows.reshape(-1, 64)
    for view in tp.NEURAL:
        raw, reflected = (inputs.views[view](part) for part in (flat, 2.0 * inputs.center - flat))
        expected = {"RAW": raw, "ODD": (raw - reflected) / 2.0,
                    "TANGENT": (flat - inputs.center) @ inputs.tangents[view].jacobian}
        for kind, part in expected.items():
            found = codes[f"{kind}_{view}8"].reshape(-1, 8)
            np.testing.assert_allclose(found, part, rtol=0.0, atol=1e-12)
            center = study.job.fits[f"{kind}_{view}8"].reference.center
            assert center.any() == (kind == "RAW")
    np.testing.assert_array_equal(codes["RAW_PCA4"], codes["RAW_PCA8"][..., :4])
    assert (len(tp.ARMS), len(tp.PAIRS)) == (11, 14)


def test_cuts_are_frozen_before_hold_and_hold_before_alt(study):
    """Every draw finds exactly the records of the earlier stages, and cuts are strict ranks."""
    where = {base: role for role, key in PLAN.keys.items() for base in bases(key)}
    needed = {NORM: set(), tp.WITNESS: set(), CAL: set(), HOLD: {"CAL.json"},
              ALT: {"CAL.json", "HOLD.json"}}
    assert {where[base] for base, _ in study.draws} == set(needed)
    for base, files in study.draws:
        assert {name for name in files if name.endswith(".json")} == needed[where[base]]
    for row in json.loads((study.results / "CAL.json").read_text())["cuts"]:
        arm, cut = row["arm"], row["cut"]
        ranked = [np.sort(study.stored[CAL][f"{arm}-{condition}-values"])[-2]
                  for condition in b01.STRATA]
        assert list(cut["stratum_boundaries"].values()) == ranked
        assert cut["boundary"] == max(ranked) and cut["n_base"] == 40
        for role, condition in ((role, name) for role in (HOLD, ALT) for name in b01.STRATA):
            scores, hits = (study.stored[role][f"{arm}-{condition}-{part}"]
                            for part in ("scores", "values"))
            crossed = scores > cut["boundary"]
            first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
            np.testing.assert_array_equal(hits[:tp.SAMPLE], first)


def test_a_changed_cut_is_refused_before_any_draw(study, tmp_path, monkeypatch):
    """An edited cut fails its digest or its composite, and ALT needs the HOLD record."""
    source, path = study.results / "CAL.json", tmp_path / "CAL.json"
    job, digest = study.job._replace(results=tmp_path), e0._sha256(source.read_bytes())
    monkeypatch.setattr(tp, "draw", None)
    shutil.copy(source, path)
    with pytest.raises(FileNotFoundError):
        tp.run_alt(job, digest, "f" * 64)
    body = json.loads(source.read_text())
    body["cuts"][0]["cut"]["boundary"] *= 0.5
    path.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="^CAL.json sha256 is"):
        tp.run_hold(job, digest)
    with pytest.raises(ValueError, match="composite cut is"):
        tp.run_hold(job, e0._sha256(path.read_bytes()))


def test_episode_boundaries_partition_every_base():
    """Ticks 125, 126, 189 and 190 and a miss fall into their own classes and losses."""
    hits = np.array([125, 126, 189, 190, -1])
    found, values = tp.arm_fields(hits), tp.base_values(hits)
    assert [found[name] for name in tp.PARTS.values()] == [1, 2, 1, 1, 0]
    assert values[f28.USEFUL_LOSS].tolist() == [125, 1, 64, 125, 125]
    assert values[tp.EPISODE_LOSS].tolist() == [64, 1, 64, 64, 64]
    assert found["before_offset_recall"] == pytest.approx(0.4)
    assert found["prealarm_rate"] == pytest.approx(0.2)
    assert found["useful_loss"] - found["episode_loss"] == pytest.approx(61 * 0.6)
    assert found["mean_delay"] == 32.5 and found["status"] == b03.COMPLETE
    withheld = tp.arm_fields(np.append(hits, 0))
    assert withheld["n_invalid"] == 1 and withheld["status"] == risk.WITHHELD
    assert withheld["useful_loss"] is None and "mean_delay" not in withheld
    assert tp.alarm_fields(np.append(hits, 0))["attained_risk"] is None
    with pytest.raises(ValueError, match="first hits must be integers"):
        tp.arm_fields(np.array([126, 376]))


def test_contrasts_pair_the_same_bases(study):
    """Deltas and discordant counts are per base, beside both attained risks of both arms."""
    left, right = np.array([126, -1, 189, 100]), np.array([-1, 126, 189, 189])
    rows = {row["metric"]: row for row in tp.contrast_fields(tp.base_values, left, right)}
    recall = rows[b15.BEFORE_OFFSET]
    assert (recall["delta"], recall["discordant_up"], recall["discordant_down"]) == (-0.25, 1, 2)
    assert rows[f28.USEFUL_LOSS]["delta"] == 15.25
    table = pd.read_csv(study.results / "ALT.csv")
    arms, pairs = (table[table["record"] == kind] for kind in ("ARM", "CONTRAST"))
    assert (len(arms), len(pairs), len(table)) == (22, 140, len(study.table))
    assert (arms[list(tp.PARTS.values())].sum(axis=1) == 6).all()
    own = pairs[(pairs["pair_role"] == "PRIMARY") & (pairs["metric"] == b15.BEFORE_OFFSET)]
    assert len(own) == 6
    for row in own.to_dict("records"):
        found = [study.stored[ALT][f"{row[side]}-{row['condition']}-values"]
                 for side in ("arm", "reference_arm")]
        useful = [((hits >= 126) & (hits <= 189)).astype(float) for hits in found]
        assert row["delta"] == pytest.approx((useful[0] - useful[1]).mean())
        for side, prefix in (("arm", ""), ("reference_arm", "reference_")):
            for condition, tag in cr.TAGS.items():
                hits = study.stored[HOLD][f"{row[side]}-{condition}-values"]
                assert row[f"{prefix}hold_risk_{tag}"] == pytest.approx((hits > 0).mean())


def test_a_view_that_reads_other_rows_fails(study):
    """A batch mean leaks later rows into earlier codes, which both checks catch."""
    inputs = study.job.inputs
    curved = inputs.views["JEPA"]
    leaking = inputs._replace(views={
        **inputs.views, "JEPA": lambda rows: curved(rows) + rows.mean()})
    job = study.job._replace(inputs=leaking)
    with pytest.raises(ValueError, match="rows outside its own past"):
        tp.witness(job)
    with pytest.raises(ValueError, match="differ before the first changed row"):
        tp.stream(job, CAL, b03._maxima)


def test_the_dev_command_opens_no_final_role(tmp_path, monkeypatch):
    """lock and dev draw DEV keys alone, and a private directory in the repository is refused."""
    lock, results = tmp_path / "LOCK.json", tmp_path / "dev"
    inputs, draws = tp.toy_inputs(), record(monkeypatch, results)
    monkeypatch.setattr(tp, "load_inputs", lambda *args, **options: inputs)
    assert tp.main(["lock", "--output", str(lock)]) == 0
    options = {
        "lock": lock, "lock-sha256": json.loads(lock.read_text())["lock_sha256"],
        "source-csv": "l05.csv", "checkpoint-dir": "l13", "tangents": "tangents.npz",
        "device": "cuda:0", "code-commit": COMMIT, "results-dir": results,
        "private-dir": tmp_path / "private"}

    def command(**changed):
        """Command line of stage dev with some options replaced."""
        found = {**options, **{name.replace("_", "-"): value for name, value in changed.items()}}
        return ["dev", *(text for name, value in found.items()
                         for text in (f"--{name}", str(value)))]

    with pytest.raises(SystemExit):
        tp.main(command(private_dir=tp.ROOT / "r29-l02-private"))
    with pytest.raises(ValueError, match="^published lock sha256 is"):
        tp.main(command(lock_sha256="f" * 64))
    assert tp.main(command()) == 0
    used = {base for base, _ in draws} & set(tp.BAND)
    assert used == {base for key in tp.PLANS[tp.DEV].keys.values() for base in bases(key)}
    assert sorted(path.name for path in results.iterdir()) == [
        "ALT.csv", "ALT.json", "CAL.json", "HOLD.csv", "HOLD.json", "RUN.json"]
    run = json.loads((results / "RUN.json").read_text())
    assert run["scope"] == f28.WITNESS
    assert run["witness_equal_ticks"] == {CLEAN: 125, PRIVATE_SCALE_X2: 125}
    with pytest.raises(FileExistsError):
        tp.main(command())


def test_the_synthetic_stage_reports_every_primary_contrast(capsys):
    """The toy command runs all stages and prints three views, two conditions, five metrics."""
    assert tp.main(["synthetic"]) == 0
    assert capsys.readouterr().out.count(" minus TANGENT_") == 30

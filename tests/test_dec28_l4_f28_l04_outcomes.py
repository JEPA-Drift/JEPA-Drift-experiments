"""Focused F28-L04-R checks on two toy worlds; run `python -m pytest` from the root."""
import json
import shutil
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_f28_l04_outcomes as out
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, DIAG, HOLD, NORM, PRIVATE_SCALE_X2
from experiments.masked_night_linear import PCA

RESULTS = Path(out.__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l04"
TOY, COMMIT, OTHER = (990001, 990002), "0123456789" * 4, "f" * 64
SIZES = {ic.CENTER_FIT: 1, NORM: 4, CAL: 40, HOLD: 6, ALT: 4}
# Keys of worlds that are no study world, so no test draws a row of W121 or W122.
KEYS = {world: {name: b01.Key(role, first + 100 * place, SIZES[name.split("_X")[0]])
                for place, (name, (_, role, _)) in enumerate(l04.CLOSED.items())}
        for world, first in zip(TOY, (7295000, 7297000))}
STEPS = ("norm", "cal", "hold", "alt", "replay")
NEEDED = {"cal": ("norm",), "hold": ("seal",), "alt": ("seal", "hold"),
          "replay": ("seal", "hold", "alt")}
RECORDS = {"norm": NORM, "seal": CAL, "hold": HOLD, "alt": ALT}
# The study as imported, before a toy world replaces any part of it.
APPROVE, PINNED, LOCKED = out.approve, dict(out.STAGE_SHA256), dict(l04.CLOSED_KEYS)


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


def rolled(base, shift, rows):
    """Codes of a toy view that reads other columns."""
    return base(np.roll(rows, shift, axis=1))


def toy_views(world):
    """Four curved views and an affine one as PCA, with state digests of their own world."""
    affine, curved = ic.toy_views().values()
    return {arm: l24.FrozenView({"state_sha256": f"{arm}-{world}"}, partial(
        rolled, affine if arm == PCA else curved, 8 * place), np.copy)
        for place, arm in enumerate(out.VIEWS)}


def install(patch, log):
    """Put the toy worlds in place of the study, and log every draw and every view load."""
    draw = d0._draw_source

    def logged(world, role, n, replicate):
        """Record and forward one draw."""
        log.append((world.world_id, role, replicate))
        return draw(world, role, n, replicate)

    def loaded(world, publication, directory, **digests):
        """Record one load of the frozen views."""
        log.append((world, "VIEWS", publication.name))
        return toy_views(world)

    patch.setattr(l04, "WORLD_IDS", TOY)
    patch.setattr(l04, "load_frozen", loaded)
    patch.setattr(d0, "_draw_source", logged)
    for world in TOY:
        patch.setitem(l04.CLOSED_KEYS, world, KEYS[world])
    patch.setattr(out, "STAGE_SHA256", dict(zip(TOY, ("1" * 64, "2" * 64))))
    patch.setattr(out, "approve", lambda published: {
        world: {"versions": out.versions()} for world in TOY})


def file(study, root, world, name):
    """Path of one published or private file of a toy world."""
    return study.path / root / f"w{world}" / name


def argv(study, stage, world, **edits):
    """Command line of one stage on the files of study, by default with their own digests."""
    options = {"published": "published", "results": study.path / "results"}
    if stage != "report":
        options.update(world_id=world, private_root=study.path / "private")
    if stage not in ("replay", "report"):
        options.update(checkpoint_dir="states", device="cpu")
    if stage != "replay":
        options["code_commit"] = COMMIT
    for name in NEEDED.get(stage, ()):
        options[f"{name}_sha256"] = edits.get(f"{name}_sha256") or sha(
            file(study, "results", world, f"{RECORDS[name]}.json"))
    return [stage, *(text for name, value in {**options, **edits}.items()
                     for text in (f"--{name.replace('_', '-')}", str(value)))]


def run(study, stage, world, **edits):
    """Run one stage and return what it drew and loaded."""
    del study.log[:]
    assert out.main(argv(study, stage, world, **edits)) == 0
    return list(study.log)


def report(study):
    """Command line of the report of both toy worlds."""
    digests = [sha(file(study, "results", world, "ALT.json")) for world in TOY]
    return [*argv(study, "report", None), "--alt-sha256", *digests]


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Every stage of both toy worlds from the command line, with what each stage drew."""
    found = SimpleNamespace(path=tmp_path_factory.mktemp("study"), log=[], seen={})
    with pytest.MonkeyPatch.context() as patch:
        install(patch, found.log)
        for world in TOY:
            for stage in STEPS:
                found.seen[world, stage] = run(found, stage, world)
        assert out.main(report(found)) == 0
        yield found


@pytest.fixture
def copied(study, tmp_path):
    """Editable copy of the study."""
    for root in ("results", "private"):
        shutil.copytree(study.path / root, tmp_path / root)
    return SimpleNamespace(path=tmp_path, log=study.log)


@pytest.fixture
def published(tmp_path, monkeypatch):
    """Copy of the real publication under the original pins, where no row may be drawn."""
    monkeypatch.setattr(out, "STAGE_SHA256", PINNED)
    monkeypatch.setattr(l04, "WORLD_IDS", tuple(LOCKED))
    monkeypatch.setattr(l04, "CLOSED_KEYS", LOCKED)
    monkeypatch.setattr(d0, "_draw_source", lambda *args: pytest.fail("drawn"))
    shutil.copytree(RESULTS, tmp_path / "published")
    return tmp_path / "published"


def drop(study, world, *roles):
    """Remove every output of these roles, as if they had not run."""
    for role in roles:
        for path in (*(study.path / "results" / f"w{world}").glob(f"{role}.*"),
                     *(study.path / "private" / f"w{world}").glob(f"{role.lower()}*")):
            shutil.rmtree(path) if path.is_dir() else path.unlink()


def refuse(study, stage, world, message, roles=(), **edits):
    """The stage raises the message after it drew these generator roles only, without a view."""
    del study.log[:]
    with pytest.raises(ValueError, match=f"^{message}"):
        out.main(argv(study, stage, world, **edits))
    assert {entry[1] for entry in study.log} <= set(roles)


def opened(study, world):
    """Reopened sealed world."""
    return out.reopen(out._parser().parse_args(argv(study, "hold", world)))


def codes_of(study, world, role, conditions):
    """{condition: {view: private codes}} of one role."""
    return {condition: {view: np.load(file(
        study, "private", world, f"{role}-{condition}".lower()) / f"{view}.npy")
        for view in out.VIEWS} for condition in conditions}


def table_of(study, world, role):
    """Published table of one role."""
    return co.read_table(file(study, "results", world, f"{role}.csv").read_bytes())


def record_of(study, world, stage):
    """Published record of one stage."""
    return json.loads(file(study, "results", world, f"{stage}.json").read_text())


def hits_of(study, world, role):
    """Private first hits of one role."""
    with np.load(file(study, "private", world, f"{role.lower()}_hits.npz")) as found:
        return {tuple(key.split("/")): found[key] for key in found.files}


def keys_of(world, *names):
    """(world, generator role, replicate) of every base of some closed roles."""
    return {(world, key.role, base) for key in map(KEYS[world].get, names)
            for base in range(key.first, key.first + key.n_base)}


def test_the_design_and_both_stages_are_required(published):
    """One changed byte of the design or of either world stops both worlds before any draw."""
    stages = APPROVE(published)
    assert {world: stage["status"] for world, stage in stages.items()} == {
        121: "QUALIFIED", 122: "QUALIFIED"}
    assert stages[121]["manifest_sha256"] != stages[122]["manifest_sha256"]
    for name, message in (
            ("DESIGN.json", "DESIGN.json sha256"), ("w121/stage.json", "W121 stage sha256"),
            ("w122/stage.json", "W122 stage sha256"), ("w122/fit.csv", "W122 fit.csv sha256")):
        original = (published / name).read_bytes()
        (published / name).write_bytes(original + b"\n")
        with pytest.raises(ValueError, match=f"^{message}"):
            APPROVE(published)
        (published / name).write_bytes(original)


def test_every_stage_needs_the_approved_record_before_it(copied):
    """A wrong digest stops each stage before its role is drawn, and no stage runs twice."""
    world = TOY[0]
    for stage in STEPS[:4]:
        refuse(copied, stage, world, "files of a stage that must still be closed")
    drop(copied, world, ALT)
    refuse(copied, "alt", world, "approved CAL.json sha256", seal_sha256=OTHER)
    refuse(copied, "alt", world, "approved HOLD.json sha256", (DIAG,), hold_sha256=OTHER)
    drop(copied, world, HOLD)
    refuse(copied, "hold", world, "approved CAL.json sha256", seal_sha256=OTHER)
    drop(copied, world, CAL)
    refuse(copied, "cal", world, "approved NORM.json sha256", norm_sha256=OTHER)


def test_an_edited_hold_aggregate_opens_no_alt(copied):
    """A table with renewed digests must still follow from the private first hits."""
    world = TOY[0]
    path, receipt = (file(copied, "results", world, f"HOLD.{end}") for end in ("csv", "json"))
    table_of(copied, world, HOLD).assign(attained_risk=0.987).to_csv(path, index=False)
    receipt.write_text(json.dumps({**record_of(copied, world, HOLD), "csv_sha256": sha(path)}))
    drop(copied, world, ALT)
    refuse(copied, "alt", world, "HOLD.csv rebuilt from the first hits", (DIAG,))


def test_a_moved_cutoff_opens_no_hold(copied):
    """A renewed digest does not repair a composite that is not the larger sealed cutoff."""
    world, path = TOY[0], file(copied, "results", TOY[0], "CAL.json")
    body = json.loads(path.read_text())
    body["cuts"][0]["cut"]["boundary"] *= 2.0
    path.write_text(json.dumps(body))
    drop(copied, world, HOLD, ALT)
    refuse(copied, "hold", world, "sealed composite cutoffs agreement", (DIAG,))


def test_each_world_draws_its_own_keys_and_refuses_the_other(study, copied):
    """Every stage opens one role of one world, and no record passes between the worlds."""
    roles = {"norm": NORM, "cal": CAL, "hold": HOLD, "alt": ALT}
    for world, (stage, role) in product(TOY, roles.items()):
        seen, names = study.seen[world, stage], out.COHORTS[role].values()
        drawn = {entry for entry in seen if entry[1] != "VIEWS"}
        assert drawn == keys_of(world, ic.CENTER_FIT, *names)
        assert [entry for entry in seen if entry[1] == "VIEWS"] == [(world, "VIEWS", f"w{world}")]
    first, second = (record_of(study, world, NORM) for world in TOY)
    assert first["centers"] != second["centers"]
    assert not set(first["states"].values()) & set(second["states"].values())
    for name in ("NORM.json", "CAL.json"):
        shutil.copy(file(copied, "results", TOY[0], name), file(copied, "results", TOY[1], name))
    drop(copied, TOY[1], HOLD, ALT)
    refuse(copied, "hold", TOY[1], "CAL.json world_id")


def test_the_center_and_the_transforms_read_their_own_rows(study):
    """FIT1024 is the mean of its 1024 rows, and odd NORM codes get a scale but no center."""
    world = TOY[0]
    state, key = opened(study, world), KEYS[world][ic.CENTER_FIT]
    rows = d0.sample_rows(state.source.world, DIAG, 1024, replicate=key.first)
    np.testing.assert_array_equal(state.centers["FIT1024"], rows.mean(axis=0))
    own = codes_of(study, world, NORM, (CLEAN,))[CLEAN]["JEPA"][:, 0]
    odd = (own[:, 0] - own[:, 1 + ic.CENTERS.index("FIT1024")]) / 2.0
    raw, stress = (state.fits["JEPA", name].reference for name in (l04.RAW, l04.STRESS))
    assert raw.center.all() and not stress.center.any()
    np.testing.assert_allclose(raw.center, own[:, 0].reshape(-1, 8).mean(axis=0), rtol=1e-12)
    np.testing.assert_allclose(stress.scale, odd.reshape(-1, 8).std(axis=0), rtol=1e-12)


def test_later_rows_move_no_earlier_code_or_hit(study):
    """The scale from tick 126 on, or any change from tick 201 on, leaves earlier hits alone."""
    world = TOY[0]
    state = opened(study, world)
    low = {place: replace(cut, boundary=1.0) for place, cut in state.cuts.items()}
    for role in (HOLD, ALT):
        codes = codes_of(study, world, role, l04.CALIBRATED)
        hits = out.first_hits(codes, state.fits, low)
        early = {key: np.where(part <= 125, part, -1) for key, part in hits.items()}
        assert any((part > 0).any() for part in early.values())
        for track in out.TRACKS:
            pair = [early[(condition, *track)] for condition in l04.CALIBRATED]
            np.testing.assert_array_equal(*pair)
        clean, scaled = (codes[condition]["JEPA"] for condition in l04.CALIBRATED)
        assert np.array_equal(clean[..., :125, :], scaled[..., :125, :])
        assert not np.array_equal(clean, scaled)
    changed = {CLEAN: {view: part.copy() for view, part in codes[CLEAN].items()}}
    for part in changed[CLEAN].values():
        part[..., 200:, :] *= -3.0
    for key, part in out.first_hits(changed, state.fits, low).items():
        np.testing.assert_array_equal(*(np.where(found <= 200, found, -1)
                                        for found in (part, hits[key])))
    codes[PRIVATE_SCALE_X2]["JEPA"][0, 0, 0, 3, 0] += 1.0
    with pytest.raises(ValueError, match="^JEPA equal codes before the onset"):
        out.check_prefix(codes)


def test_each_endpoint_ranks_and_reads_its_own_signs(study):
    """PLUS uses sign +1 of each of 40 bases, and BASE_ANY the larger sign, for rank and risk."""
    world = TOY[0]
    reads = {pc.PLUS: lambda part: part[:, 0], pc.BASE_ANY: lambda part: part.max(axis=1)}
    state, codes = opened(study, world), codes_of(study, world, CAL, l04.CALIBRATED)
    assert list(out.ENDPOINTS.items()) == [(pc.PLUS, "PRIMARY"), (pc.BASE_ANY, "SECONDARY")]
    for track in out.TRACKS:
        fit, view, width = out.track_fit(state.fits, track)
        peaks = {condition: cr.maxima(track[1], fit, part[view][..., :width], out.CENTERS)
                 for condition, part in codes.items()}
        for endpoint, read in reads.items():
            levels = {name: np.sort(read(part))[-2] for name, part in peaks.items()}
            cut = state.cuts[(*track, endpoint)]
            assert cut.stratum_boundaries == levels and cut.boundary == max(levels.values())
    assert any(state.cuts[(*track, pc.PLUS)] != state.cuts[(*track, pc.BASE_ANY)]
               for track in out.TRACKS)
    table = table_of(study, world, HOLD)
    arms = table[table["record"] == r0.ARM].set_index(["condition", "endpoint", "input", "arm"])
    counts = arms["n_alarm_base"].to_dict()
    for (condition, *track), part in hits_of(study, world, HOLD).items():
        alarm = part > 0
        assert counts[(condition, pc.PLUS, *track)] == alarm[:, 0, 0].sum()
        assert counts[(condition, pc.BASE_ANY, *track)] == alarm[:, :, 1].any(axis=1).sum()
    assert table.loc[table["endpoint"] == pc.PLUS, "n_alarm_neg"].isna().all()


def test_unseen_scales_read_the_sealed_composites(study):
    """CAL holds x1 and x2 only, and x1.5 and x3 repeat its cutoffs on rows of their own."""
    for world in TOY:
        seal = record_of(study, world, CAL)
        cuts = {(row["input"], row["arm"], row["endpoint"]): row["cut"] for row in seal["cuts"]}
        assert list(seal["cohorts"]) == [CLEAN, PRIVATE_SCALE_X2] and len(cuts) == 36
        for cut in cuts.values():
            assert list(cut["stratum_boundaries"]) == [CLEAN, PRIVATE_SCALE_X2]
        for role in (HOLD, ALT):
            table = table_of(study, world, role)
            assert set(table["condition"]) == set(l04.SCALES)
            for row in table.to_dict("records"):
                cut = cuts[row["input"], row["arm"], row["endpoint"]]
                own = row["condition"] in l04.CALIBRATED
                assert row["boundary"] == cut["boundary"]
                assert row["cutoff"] == ("OWN_COMPOSITE" if own else "TRANSPORTED")
    cohort, source = out.Cohort(TOY[0], "HOLD_X3", l04.X3), out.make_source(TOY[0])
    (rows,), first = out.draw(cohort, source), cohort.key.first
    path = d0.sample_rows(source.world, HOLD, d0.TICKS, replicate=first)
    path[125:, 48:] *= 3.0
    np.testing.assert_array_equal(rows[0], [path, -path])


def test_every_table_names_its_role_and_truth_access(study, monkeypatch):
    """ODD_KNOWN alone is privileged, null and episode rows are labeled, and a leak is refused."""
    tables = [co.read_table((study.path / "results" / "WORLDS.csv").read_bytes())]
    for world, (role, path_role, target) in product(TOY, (
            (HOLD, "NULL_PATH", "NONE"), (ALT, "EPISODE_126_64", "MEAN"))):
        table = table_of(study, world, role)
        labels = set(zip(table["role"], table["path_role"], table["target"]))
        assert labels == {(role, path_role, target)}
        assert (table["depends_on_truth"] == (table["arm"] == l04.KNOWN)).all()
        tables.append(table)
    for table in tables:
        contrasts = table[table["record"] == r0.CONTRAST]
        for rows, prefix in ((table, ""), (contrasts, "reference_")):
            privileged = rows[f"{prefix}arm"] == l04.KNOWN
            assert ((rows[f"{prefix}access"] == ic.PRIVILEGED) == privileged).all()
    for stage, name in ((NORM, "transforms"), (CAL, "cuts")):
        for row in record_of(study, TOY[0], stage)[name]:
            assert (row["access"] == ic.PRIVILEGED) == (row["arm"] == l04.KNOWN)
    norm = codes_of(study, TOY[0], NORM, (CLEAN,))[CLEAN]
    monkeypatch.setitem(ic.ARMS, l04.STRESS, ic.Arm(ic.TRUE, ic.ZERO))
    with pytest.raises(ValueError, match="^JEPA ODD_FIT1024 access"):
        out.fit_arms(norm)


def test_the_episode_is_a_shared_mean_on_ticks_126_to_189(study):
    """The shift has the accepted size, no private column and no later tick."""
    source, base = out.make_source(TOY[0]), KEYS[TOY[0]][ALT].first
    null, _ = d0.sample_pair(source.world, source.target, replicate=base)
    gap = out.episode(source, base) - null
    assert np.flatnonzero(gap.any(axis=1)).tolist() == list(range(125, 189))
    assert not gap[:, 48:].any() and source.target.kl_alt_null == b01.KL
    np.testing.assert_allclose(gap[125:189], np.tile(source.shift, (64, 1)), atol=1e-12)


def test_the_grid_has_two_families_and_a_separate_pca4(study):
    """JEPA meets each matched control in the same arm, and PCA4 meets only its own RAW."""
    for role, n_contrasts in ((HOLD, 192), (ALT, 768)):
        table = table_of(study, TOY[0], role)
        arms, contrasts = (table[table["record"] == name] for name in (r0.ARM, r0.CONTRAST))
        assert (len(arms), len(contrasts)) == (144, n_contrasts)
        assert set(arms.loc[~arms["dim_matched"], "input"]) == {"PCA4"}
        matched = contrasts["family"] == "jepa_minus_matched_control"
        controls, own = contrasts[matched], contrasts[~matched]
        assert set(zip(controls["input"], controls["reference_input"])) == {
            ("JEPA", control) for control in out.VIEWS[1:]}
        assert (controls["arm"] == controls["reference_arm"]).all()
        assert (own["input"] == own["reference_input"]).all()
        assert set(own["reference_arm"]) == {l04.RAW}


def test_readings_follow_the_first_hits_and_failed_paths_are_withheld(study):
    """Ticks 126 and 189 are useful, 190 is not, and a failed path gets no capped loss."""
    world = TOY[0]
    state, record = opened(study, world), record_of(study, world, ALT)
    risks, hits = out.attained(hits_of(study, world, HOLD)), hits_of(study, world, ALT)
    own = hits[CLEAN, "JEPA", l04.RAW]
    for first, status in ((125, "COMPLETE"), (0, risk.WITHHELD)):
        own[:, 0, 0] = [first, 126, 189, 190]
        table = out.build_table(ALT, state, record["cohorts"], hits, risks, record["links"])
        out.check_direct(ALT, hits, table)
        assert table.loc[0, ["status", "n_before_offset_pos"]].tolist() == [status, 2]
        found = table.reindex(columns=[
            "before_offset_recall", "useful_loss", "mean_loss", "mean_delay"]).loc[0]
        if first:
            assert found.tolist() == [0.5, 78.75, 63.75, 32.5]
    assert found.isna().all() and table.loc[0, "n_invalid_pos"] == 1
    assert table.loc[len(out.cells(ALT)) * len(out.TRACKS), "status"] == r0.PAIR_INVALID
    table["useful_loss"] += 1.0
    with pytest.raises(ValueError, match="^direct ALT CLEAN ORIENTATION_PLUS"):
        out.check_direct(ALT, hits, table)


def test_codes_and_hits_stay_private_and_a_replay_finds_a_change(copied):
    """Published files are aggregate, and one moved code fails the CPU replay."""
    world = TOY[0]
    files = list((copied.path / "results" / f"w{world}").iterdir())
    assert {path.name for path in files} == {
        "NORM.json", "CAL.json", "HOLD.csv", "HOLD.json", "ALT.csv", "ALT.json"}
    assert not any("private/" in path.read_text() for path in files)
    hits = file(copied, "private", world, "hold_hits.npz")
    assert hits.stat().st_mode & 0o777 == 0o400
    path = file(copied, "private", world, "hold-private_scale_x3") / "JEPA.npy"
    codes = np.load(path)
    codes[0, 0, 0, 300, 0] += 1.0
    np.save(path, codes)
    refuse(copied, "replay", world, "HOLD PRIVATE_SCALE_X3 JEPA codes_sha256",
           (DIAG, NORM, CAL, HOLD))


def test_the_report_sets_both_worlds_side_by_side(study):
    """Every reading has both values, their range and a direction, and no average."""
    table = co.read_table((study.path / "results" / "WORLDS.csv").read_bytes())
    assert len(table) == 144 + 192 + 144 * 5 + 768
    assert not any(word in name for name in table for word in ("mean", "average", "pooled"))
    values = table[[f"value_w{world}" for world in TOY]]
    known = values.notna().all(axis=1)
    for name, found in (("range_low", values.min(axis=1)), ("range_high", values.max(axis=1))):
        np.testing.assert_array_equal(table.loc[known, name], found[known])
    contrasts = table["record"] == r0.CONTRAST
    for world in TOY:
        assert table.loc[~contrasts, f"direction_w{world}"].isna().all()
        own = table_of(study, world, ALT)
        np.testing.assert_array_equal(
            table.loc[contrasts & (table["role"] == ALT), f"value_w{world}"],
            own.loc[own["record"] == r0.CONTRAST, "delta"])
    for command, error in ((report(study)[:-1], SystemExit), (report(study), FileExistsError)):
        with pytest.raises(error):
            out.main(command)

"""Bounded F28-L05-R checks on toy views and small unused keys; run `python -m pytest`."""
import copy
import json
import shutil
from itertools import groupby, product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec28_l4_f28_l05 as l05
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRETRAIN

COMMIT, OTHER = "0123456789" * 4, "f" * 64
RESULTS = Path(l05.__file__).parents[1] / "results" / "dec28_l4_f28_l05"
# The production values, as the toy study below replaces them.
PINNED = {"KEYS": dict(l05.KEYS), "PUBLISHED": out.PUBLISHED,
          "CONTRACT_SHA256": out.CONTRACT_SHA256}
# Few replicates inside the region of the study, and none of a production coordinate.
SMALL = {
    (CAL, l05.NONE): b01.Key(CAL, 7115000, 40), (HOLD, l05.NONE): b01.Key(HOLD, 7125000, 8),
    (ALT, l05.SHARED_MEAN): b01.Key(ALT, 7135000, 4),
    (ALT, l05.PRIVATE_MEAN): b01.Key(ALT, 7145000, 4)}
QUALIFY = [PRETRAIN, NORM, f28.DEV_RANK, f28.DEV_RISK, f28.DEV_EPISODE]
EARLIER = ("CONTRACT.json", "DEV.json", "DEV.csv", "CAL.json", "HOLD.csv", "HOLD.json")
NULL = HOLD, l05.NONE


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


def owner(draw):
    """Logical role of one drawn (generator role, replicate)."""
    for place, key in l05.KEYS.items():
        if key.role == draw[0] and key.first <= draw[1] < key.first + key.n_base:
            return place[0]
    return draw[0]


def record_draws(patch):
    """List that receives the generator role and replicate of every drawn path."""
    draws, rows, pair = [], d0.sample_rows, d0.sample_pair

    def sample_rows(world, role, n, *, replicate=0):
        """Record a null path."""
        draws.append((role, replicate))
        return rows(world, role, n, replicate=replicate)

    def sample_pair(world, target, *, replicate=0):
        """Record an episode."""
        draws.append((ALT, replicate))
        return pair(world, target, replicate=replicate)

    patch.setattr(d0, "sample_rows", sample_rows)
    patch.setattr(d0, "sample_pair", sample_pair)
    return draws


def argv(files, stage, **edits):
    """Command line of one stage on these directories, at the digests of their files."""
    options = {"published": files.public}
    roles = {"cal": (), "hold": (CAL,), "alt": (CAL, HOLD), "verify": (CAL, HOLD, ALT)}[stage]
    for role in roles:
        options[f"{role.lower()}_sha256"] = sha(files.public / f"{role}.json")
    if stage != "cal":
        options["private_dir"] = files.private
    if stage != "verify":
        options.update(output_dir=files.public, source_csv="L05.csv", checkpoint_dir="L13",
                       lineage_root="B03", device="cpu", code_commit=COMMIT)
    options.update(edits)
    return [stage, *(text for name, value in options.items()
                     for text in (f"--{name.replace('_', '-')}", str(value)))]


def renew(files, stage):
    """Write the digests of a changed table and receipt into the receipt."""
    path = files.public / f"{stage}.json"
    record = json.loads(path.read_text())
    record["csv_sha256"] = sha(files.public / f"{stage}.csv")
    body = {name: value for name, value in record.items() if name not in out.UNSEALED}
    path.write_text(json.dumps({**record, "content_sha256": risk._json_sha256(body)}))


def rewrite(files, stage, edit):
    """Write a changed table in another number spelling, with renewed digests."""
    path = files.public / f"{stage}.csv"
    edit(out.read_table(path.read_bytes())).to_csv(path, index=False, na_rep="NaN")
    renew(files, stage)


def change(name, row, value):
    """Edit of one cell of a table."""
    def edit(table):
        """The table with its new cell."""
        table.loc[row, name] = value
        return table
    return edit


# Edit of HOLD.csv with renewed digests, by the start of its refusal.
EDITS = {
    "HOLD risk rows": lambda table: table.drop(index=5),
    "HOLD.csv boundary": change("boundary", 0, 1e9),
    "HOLD.csv risk_n_alarm_base": change("risk_n_alarm_base", 0, 7),
    "HOLD.csv attained_risk": change("attained_risk", 0, 0.123),
    "is no count": change("risk_n_alarm_base", 0, 0.5),
    "HOLD contrast RESCUE CLEAN": change("delta", 22, 0.77)}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """All three stages of one toy study from the command line, with what each one drew."""
    path = tmp_path_factory.mktemp("outcomes")
    found = SimpleNamespace(public=path / "public", private=path / "private", draws={})
    for folder in (found.public, found.private, path / "dev"):
        folder.mkdir(mode=0o700)
    with pytest.MonkeyPatch.context() as patch:
        for place, key in SMALL.items():
            patch.setitem(l05.KEYS, place, key)
        patch.setattr(l05, "load_study", lambda *args, device: l05.toy_study())
        files = {name: str(found.public / name) for name in EARLIER[:3]}
        assert l05.main(["contract", "--output", files["CONTRACT.json"]]) == 0
        assert l05.main(["toy", "--output", files["DEV.csv"], "--receipt", files["DEV.json"],
                         "--hits", str(path / "dev" / "hits.csv")]) == 0
        patch.setattr(out, "PUBLISHED", {name: sha(found.public / name) for name in out.PUBLISHED})
        fixed = json.loads((found.public / "CONTRACT.json").read_text())
        patch.setattr(out, "CONTRACT_SHA256", fixed["contract_sha256"])
        for stage in ("cal", "hold", "alt"):
            with pytest.MonkeyPatch.context() as inner:
                found.draws[stage] = record_draws(inner)
                assert out.main(argv(found, stage)) == 0
        found.args = out._parser().parse_args(argv(found, "verify"))
        found.published = out.read_published(found.public)
        found.seal = out.read_seal(found.args, found.published)
        yield found


@pytest.fixture(scope="module")
def toy(run):
    """Toy study with the fits of its NORM codes."""
    study = l05.toy_study()
    return SimpleNamespace(study=study, fits=l05.fit_channels(study)[0])


@pytest.fixture
def fresh(run, tmp_path, monkeypatch):
    """(copies of the files before ALT with an empty private directory, record of all draws)."""
    files = SimpleNamespace(public=tmp_path / "public", private=tmp_path / "private")
    for folder in (files.public, files.private):
        folder.mkdir(mode=0o700)
    for name in EARLIER:
        shutil.copy(run.public / name, files.public / name)
    return files, record_draws(monkeypatch)


def refuse(fresh, stage, message, roles, **edits):
    """The stage raises the message after it drew these roles only, and writes nothing."""
    files, draws = fresh
    before = {path.name for path in files.public.iterdir()}
    with pytest.raises(ValueError, match=message):
        out.main(argv(files, stage, **edits))
    assert {owner(draw) for draw in draws} <= set(roles)
    assert {path.name for path in files.public.iterdir()} == before
    assert not list(files.private.iterdir())


def unfinish(files):
    """Remove the HOLD table and receipt, so that only the seal is published."""
    for name in ("HOLD.csv", "HOLD.json"):
        (files.public / name).unlink()


def test_the_pins_are_the_accepted_files(monkeypatch):
    """The code repeats the accepted contract, and the production cohorts have their full size."""
    monkeypatch.setattr(l05, "KEYS", PINNED["KEYS"])
    for name in ("PUBLISHED", "CONTRACT_SHA256"):
        monkeypatch.setattr(out, name, PINNED[name])
    published = out.read_published(RESULTS)
    assert published.dev["code_commit"] == "ebfdb207c4aa7490b36d3217cb4da7fb7bd8f382"
    assert set(published.dev["transforms"]) == set(l05.WIDTHS)
    assert {"mean_delay", "discordant_up", "reason"} <= set(published.columns)
    assert out.rank_level() == 25 / 513
    assert out.design()["keys"] == {
        "CAL NONE": ["CAL", 7110000, 512], "HOLD NONE": ["HOLD", 7120000, 1024],
        "ALT SHARED_MEAN": ["ALT", 7130000, 128], "ALT PRIVATE_MEAN": ["ALT", 7140000, 128]}


def test_each_stage_opens_its_roles_in_order(run):
    """The seal and the whole DEV pass precede each new cohort, and HOLD precedes ALT."""
    found = {stage: [role for role, _ in groupby(map(owner, draws))]
             for stage, draws in run.draws.items()}
    assert found == {"cal": [*QUALIFY, CAL], "hold": [CAL, *QUALIFY, HOLD],
                     "alt": [CAL, HOLD, *QUALIFY, ALT]}


def test_the_seal_ranks_each_complete_hybrid(run, toy):
    """A sealed cutoff is the second largest of 40 base maxima over both channels and signs."""
    for stratum in b01.STRATA:
        cell, parts = l05.Cell(CAL, l05.NONE, stratum), {joint: [] for joint in l05.CODE_OF}
        for _, codes in l05.encode_cell(toy.study, cell, l05.row_digests(cell), (CAL,)):
            for joint, kept in parts.items():
                scores = [l05.page_scores(name, l05._mapped(toy.fits, codes, name))
                          for name in l05.ARMS[joint]]
                kept.append(np.stack(scores).max(axis=(0, 2, 3)))
        for joint, kept in parts.items():
            level = np.sort(np.concatenate(kept))[38]
            assert run.seal.cuts[joint].stratum_boundaries[stratum] == level
    for cost in run.seal.record["search_cost"].values():
        assert cost["composite"] >= 1.0


@pytest.mark.parametrize("message, field, value", (
    ("positive and finite", "stratum_boundaries", dict(zip(b01.STRATA, (0.0, 1.0)))),
    ("composite is", "boundary", 1e9), ("composite is", "n_base", 39)))
def test_a_changed_cutoff_is_refused(run, message, field, value):
    """A sealed cutoff must be positive, the larger condition cutoff and of the locked rank."""
    rows = copy.deepcopy(run.seal.record["cuts"])
    rows[l05.KNOWN_AXIS][field] = value
    with pytest.raises(ValueError, match=message):
        out.read_cuts(rows)


def test_the_published_files_are_aggregate_and_linked(run):
    """Hits stay private, every grid is complete, and ALT carries the published HOLD risks."""
    assert {path.name for path in run.public.iterdir()} == {*EARLIER, "ALT.csv", "ALT.json"}
    assert {path.name for path in run.private.iterdir()} == {"HOLD_HITS.csv", "ALT_HITS.csv"}
    tables, names = {}, [*out.LINKS, *run.published.columns]
    sizes = {HOLD: {"RISK": 22, "RISK_CONTRAST": 26, "UNAVAILABLE": 2},
             ALT: {"ARM": 44, "CONTRAST": 208, "UNAVAILABLE": 2}}
    for stage, expected in sizes.items():
        record = json.loads((run.public / f"{stage}.json").read_text())
        table = tables[stage] = out.read_table((run.public / f"{stage}.csv").read_bytes())
        assert table["record"].value_counts().to_dict() == expected
        assert list(table)[:len(names)] == names and set(table["scope"]) == {l05.TOY}
        private = run.private / f"{stage}_HITS.csv"
        assert sha(private) == record["hits_sha256"]
        assert private.stat().st_mode & 0o777 == 0o400
        assert set(table["cal_sha256"]) == {record["cal_sha256"]} == {run.args.cal_sha256}
        known = table[table["access"] == l05.ACCESS[True]]
        assert set(known["arm"]) == {l05.KNOWN_AXIS}
        missing = table[table["record"] == l05.UNAVAILABLE]
        assert set(missing["arm"]) == set(l05.MISSING)
    place = ["arm", "cutoff_arm", "condition"]
    held = tables[HOLD][tables[HOLD]["record"] == l05.RISK]
    held = held.set_index(place)["attained_risk"].to_dict()
    arms = tables[ALT][tables[ALT]["record"] == r0.ARM]
    assert set(arms["target"]) == set(l05.TARGETS)
    for row in arms.to_dict("records"):
        assert row["attained_risk"] == held[tuple(row[name] for name in place)]


def test_blind_arms_ignore_the_hidden_column(run, toy, monkeypatch):
    """Another hidden column moves the privileged scores alone, and a rerun repeats every hit."""
    real, record = l05.hidden_axis, json.loads((run.public / "HOLD.json").read_text())
    private = out.read_hits(run.args, HOLD, record["hits_sha256"])
    hits, cells = l05.audit(toy.study, toy.fits, run.seal.cuts, NULL, (HOLD,))
    assert record["cells"] == {"HOLD NONE": cells}
    monkeypatch.setattr(l05, "hidden_axis", lambda *place: (real(*place) + 5) % 16)
    others, moved = l05.audit(toy.study, toy.fits, run.seal.cuts, NULL, (HOLD,))
    for key, found in hits.items():
        np.testing.assert_array_equal(private[key], found)
        if key[1].arm in l05.ARMS:
            np.testing.assert_array_equal(others[key], found)
    for stratum in b01.STRATA:
        early = [part[stratum]["score_prefix_sha256"] for part in (cells, moved)]
        changed = {arm for arm in l05.SCORED if early[0][arm] != early[1][arm]}
        assert changed == {l05.KNOWN_AXIS}


@pytest.mark.parametrize("tick", (65, 126, 190))
def test_no_score_reads_a_later_row(toy, tick):
    """ALT rows from one tick on leave every earlier score of both access levels as it is."""
    cell, found = l05.Cell(ALT, l05.PRIVATE_MEAN, b01.STRATA[1]), []
    rows = l05.draw_base(toy.study.source, cell, cell.key.first)[1][None]
    for factor in (1.0, -3.0):
        part = rows.copy()
        part[:, :, tick - 1:] *= factor
        codes = l05.encode(toy.study.views, part)
        found.append({**l05.operational_scores(toy.fits, codes),
                      **l05.privileged_scores(toy.fits, codes, [2])})
    for arm in l05.SCORED:
        before, after = (scores[arm] for scores in found)
        assert not (before[..., :64] > 0.0).any()
        np.testing.assert_array_equal(after[..., :tick - 1], before[..., :tick - 1])
        assert (after[..., tick - 1:] != before[..., tick - 1:]).any()


def test_first_hits_keep_the_score_clock(run):
    """No alarm precedes tick 65, and both conditions share every hit before tick 126."""
    record = json.loads((run.public / "ALT.json").read_text())
    hits = out.read_hits(run.args, ALT, record["hits_sha256"])
    for (place, one, _), found in hits.items():
        assert ((found == monitor.NO_ALARM) | (found >= 65)).all()
        clean = hits[place, one, CLEAN]
        np.testing.assert_array_equal(
            np.where(found < 126, found, -1), np.where(clean < 126, clean, -1))


def test_an_unapproved_file_opens_no_later_role(fresh):
    """Each digest is checked before the role that it guards, from the contract to HOLD.csv."""
    files, draws = fresh
    refuse(fresh, "alt", "HOLD.json sha256 is", (CAL,), hold_sha256=OTHER)
    table = files.public / "HOLD.csv"
    table.write_text(table.read_text() + "\n")
    refuse(fresh, "alt", "HOLD.csv sha256 is", (CAL, HOLD))
    draws.clear()
    refuse(fresh, "alt", "CAL.json sha256 is", (), cal_sha256=OTHER)
    unfinish(files)
    for name in EARLIER[:3]:
        path = files.public / name
        original = path.read_bytes()
        path.write_bytes(original + b"\n")
        refuse(fresh, "hold", f"{name} sha256 is", ())
        path.write_bytes(original)


def test_a_receipt_of_another_role_is_no_seal(fresh):
    """The receipt of HOLD cannot stand for the CAL seal, even at its own digest."""
    files, _ = fresh
    shutil.copy(files.public / "HOLD.json", files.public / "CAL.json")
    unfinish(files)
    refuse(fresh, "hold", "CAL stage is 'HOLD'", ())


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_opens_no_alt(fresh, message):
    """A changed row, cutoff, count, risk or contrast fails even with renewed digests."""
    rewrite(fresh[0], HOLD, EDITS[message])
    refuse(fresh, "alt", message, (CAL, HOLD))


@pytest.mark.parametrize("part", ("study", "transforms"))
def test_a_foreign_view_or_transform_opens_no_hold(fresh, monkeypatch, part):
    """Another identity, or codes of another scale with equal scores, stops before HOLD."""
    study = l05.toy_study()
    if part == "study":
        study = study._replace(identity={**study.identity, "neural": OTHER})
    else:
        view = study.views[l05.JEPA8]
        study = study._replace(views={**study.views, l05.JEPA8: lambda rows: 2.0 * view(rows)})
    monkeypatch.setattr(l05, "load_study", lambda *args, device: study)
    unfinish(fresh[0])
    refuse(fresh, "hold", f"requalified DEV {part} agreement", (CAL, PRETRAIN, NORM))


def test_a_stage_runs_once_and_keeps_its_hits_apart(run, fresh):
    """A finished stage is closed, and the private directory is separate and closed to others."""
    for stage in ("cal", "hold", "alt"):
        with pytest.raises(ValueError, match="must still be closed"):
            out.main(argv(run, stage))
    files, _ = fresh
    inside = files.public / "private"
    inside.mkdir(mode=0o700)
    for folder in (inside, files.public, files.public.parent):
        with pytest.raises(ValueError, match="must be apart"):
            out.main(argv(files, "alt", private_dir=folder))
    files.private.chmod(0o755)
    with pytest.raises(ValueError, match="must have mode 0700"):
        out.main(argv(files, "alt"))
    with pytest.raises(SystemExit):
        out.main(["hold", "--published", str(files.public)])


def test_a_count_may_be_spelled_as_a_float(run, fresh):
    """HOLD.csv with 8.0 in place of 8 is the same table, once its new digest is approved."""
    files, _ = fresh
    rewrite(files, HOLD, lambda table: table)
    assert sha(files.public / "HOLD.csv") != sha(run.public / "HOLD.csv")
    args = out._parser().parse_args(argv(files, "alt"))
    assert len(out.read_hold(args, run.published, run.seal).table) == 50


@pytest.mark.parametrize("value, same", (
    (2.0, True), (2.0 + 1e-10, False), (None, False), ("2", False)))
def test_numbers_agree_by_value_alone(value, same):
    """2 and 2.0 are one count, and nothing else is near enough."""
    found, expected = (pd.DataFrame({"n_pairs": [part, 4]}) for part in (2, value))
    if same:
        out.same_table("T.csv", found, expected)
        return
    with pytest.raises(ValueError, match="^T.csv n_pairs agreement is"):
        out.same_table("T.csv", found, expected)


def test_verify_repeats_the_tables_from_the_private_hits(run, tmp_path, capsys):
    """Both tables follow from the private hits, and a moved mean or a changed hit file fails."""
    assert out.main(argv(run, "verify")) == 0
    assert "ALT verified rows=254" in capsys.readouterr().out
    files = SimpleNamespace(public=tmp_path / "public", private=tmp_path / "private")
    for name in ("public", "private"):
        shutil.copytree(getattr(run, name), getattr(files, name))
    rewrite(files, ALT, change("useful_loss", 0, 7.5))
    with pytest.raises(ValueError, match="^ALT.csv useful_loss agreement is"):
        out.main(argv(files, "verify"))
    path = files.private / "HOLD_HITS.csv"
    path.chmod(0o600)
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="^HOLD_HITS.csv sha256 is"):
        out.main(argv(files, "verify"))


@pytest.mark.parametrize("stage, lost, reading", (
    (HOLD, "risk_n_invalid_base", "attained_risk"), (ALT, "n_invalid_pos", "useful_loss")))
def test_failed_paths_are_counted_and_withheld(run, stage, lost, reading):
    """Random hits with failed paths pass the direct check, and a changed count does not."""
    rng, hits = np.random.default_rng(20261228), {}
    for place, one, stratum in product((NULL, *out.places(ALT)), l05.READINGS, b01.STRATA):
        ticks = [-1, 0, 70, 125, 126, 189, 190, 250, 251]
        hits[place, one, stratum] = rng.choice(ticks, size=(l05.KEYS[place].n_base, 2))
    first = (out.places(stage)[0], l05.READINGS[0], CLEAN)
    hits[first][0] = monitor.INVALID
    table = out.read_table(out.fair_bytes(out.make_table(
        run.published, run.seal.cuts, stage, {}, COMMIT, hits)))
    out.check_direct(table, hits)
    assert table.loc[0, "status"] == risk.WITHHELD and np.isnan(table.loc[0, reading])
    assert r0.PAIR_INVALID in set(table["status"])
    with pytest.raises(ValueError, match=rf"differences is \['{lost}'\]"):
        out.check_direct(change(lost, 0, table.loc[0, lost] + 1)(table), hits)

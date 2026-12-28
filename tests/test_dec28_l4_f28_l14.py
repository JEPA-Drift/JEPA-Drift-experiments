"""Focused F28-L14-K checks on toy views; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_f28_l04_outcomes as out
from experiments import dec28_l4_f28_l14 as l14
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, DIAG, HOLD, NORM, PRIVATE_SCALE_X2
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION

PUBLISHED = Path(out.__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l04"
COMMIT, OTHER = "0123456789" * 4, "f" * 64
# The locked keys as imported, then small ones of the same region that no locked role has.
LOCKED = {scope: dict(keys) for scope, keys in l14.KEYS.items()}
TOY = {"CAL_A": b01.Key(DIAG, 8495000, 40), "CAL_B": b01.Key(DIAG, 8495100, 40),
       HOLD: b01.Key(DIAG, 8495200, 6), ALT: b01.Key(ALT, 8495300, 4)}
NORM_KEY = b01.Key(DIAG, 8496000, 4)
NEEDED = {
    "design": (), "smoke": ("design",), "cal": ("design",), "hold": ("design", "cal_a", "cal_b"),
    "alt": ("design", "cal_a", "cal_b", "hold"),
    "replay": ("design", "cal_a", "cal_b", "hold", "alt")}
STEPS = (("design", {}), ("smoke", {}), ("cal", {"panel": "A"}), ("cal", {"panel": "B"}),
         ("hold", {}), ("alt", {}), ("replay", {}))


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


def rolled(base, shift, rows):
    """Codes of a toy view that reads other columns."""
    return base(np.roll(rows, shift, axis=1))


def toy_views():
    """Two curved views with states of their own."""
    curved = ic.toy_views()["CURVED"]
    return {view: l24.FrozenView({"state_sha256": f"toy-{view}"}, partial(
        rolled, curved, 8 * place), np.copy) for place, view in enumerate(l14.VIEWS)}


def toy_world():
    """World of the toy views, with NORM transforms from their own DIAG rows."""
    views, source = toy_views(), out.make_source(l14.WORLD_ID)
    centers = {ic.TRUE: ic.true_center("SOURCE")}
    rows = np.stack([d0.sample_rows(source.world, DIAG, d0.TICKS, replicate=NORM_KEY.first + base)
                     for base in range(NORM_KEY.n_base)])
    fits = {(view, l14.ARM): ic.fit_arm(l14.ARM, codes, role=NORM)
            for view, codes in ic.encode(views, rows, centers).items()}
    norm = {"states": {view: f"toy-{view}" for view in views}, "transforms": [
        {"input": view, "arm": l14.ARM, "transform_sha256": "0" * 64} for view in views]}
    return out.World(l14.WORLD_ID, l14.PINNED[NORM], norm, centers, fits, source)


def install(patch, study):
    """Put toy views and keys in place of the private W121 files, and log every draw and load."""
    draw, study.world = d0._draw_source, toy_world()

    def logged(world, role, n, replicate):
        """Record and forward one draw."""
        study.log.append((role, replicate))
        return draw(world, role, n, replicate)

    def opened(own, approved):
        """The toy world, for the pinned W121 NORM alone."""
        assert (own.world_id, approved) == (121, l14.PINNED[NORM])
        return study.world

    def loaded(own, stages, states):
        """Record one load of the frozen views."""
        study.log.append(("VIEWS", own.world_id))
        return toy_views()

    patch.setitem(l14.KEYS, l14.PRODUCTION, TOY)
    patch.setattr(d0, "_draw_source", logged)
    patch.setattr(out, "open_world", opened)
    patch.setattr(out, "load_views", loaded)


def argv(study, stage, **edits):
    """Command line of one stage on the files of study, by default with their own digests."""
    results = study.path / "results"
    options = {"l04_published": PUBLISHED, "results": results}
    if stage != "design":
        options.update(l04_private_root=study.path / "l04", private_root=study.path / "private")
    if stage not in ("design", "replay"):
        options.update(checkpoint_dir="states", device="cpu", code_commit=COMMIT)
    for name in NEEDED[stage]:
        options[f"{name}_sha256"] = edits.get(f"{name}_sha256") or sha(
            results / f"{name.upper()}.json")
    return [stage, *(text for name, value in {**options, **edits}.items()
                     for text in (f"--{name.replace('_', '-')}", str(value)))]


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Every stage from the command line, with what each one drew and loaded."""
    found = SimpleNamespace(path=tmp_path_factory.mktemp("study"), log=[], seen={})
    with pytest.MonkeyPatch.context() as patch:
        install(patch, found)
        for stage, edits in STEPS:
            del found.log[:]
            assert l14.main(argv(found, stage, **edits)) == 0
            found.seen[stage + edits.get("panel", "")] = list(found.log)
        yield found


@pytest.fixture
def copied(study, tmp_path):
    """Editable copy of the study."""
    for root in ("results", "private"):
        shutil.copytree(study.path / root, tmp_path / root)
    return SimpleNamespace(path=tmp_path, log=study.log, world=study.world)


def drop(study, *stages):
    """Remove every output of these stages, as if they had not run."""
    for stage in stages:
        for path in (*(study.path / "results").glob(f"{stage}*"),
                     *(study.path / "private").glob(f"{stage.lower()}*")):
            shutil.rmtree(path) if path.is_dir() else path.unlink()


def refuse(study, stage, message, **edits):
    """The stage raises the message before it loads a view or draws any row."""
    del study.log[:]
    with pytest.raises(ValueError, match=f"^{message}"):
        l14.main(argv(study, stage, **edits))
    assert not study.log


def options_of(study, stage):
    """Parsed options of one stage."""
    return l14._parser().parse_args(argv(study, stage))


def record_of(study, stage):
    """Published record of one stage."""
    return json.loads((study.path / "results" / f"{stage}.json").read_text())


def table_of(study, name):
    """Published table."""
    return co.read_table((study.path / "results" / f"{name}.csv").read_bytes())


def hits_of(study, role):
    """Private first hits of one role."""
    with np.load(study.path / "private" / f"{role.lower()}_hits.npz") as found:
        return {tuple(name.split("/")): found[name] for name in found.files}


def test_the_roles_are_fresh_disjoint_and_of_the_locked_sizes(monkeypatch):
    """Both panels, HOLD and ALT have replicates of their own, outside every F28-L04 band."""
    keys = LOCKED[l14.PRODUCTION]
    assert {name: tuple(key) for name, key in keys.items()} == {
        "CAL_A": (CAL, 8400000, 512), "CAL_B": (CAL, 8410000, 512),
        HOLD: (HOLD, 8420000, 1024), ALT: (ALT, 8430000, 128)}
    used = [base for own in (*LOCKED.values(), TOY) for key in own.values()
            for base in range(key.first, key.first + key.n_base)]
    assert len(set(used)) == len(used) and set(used) <= set(l14.REGION)
    assert not set(l14.REGION) & set(l04.BAND)
    monkeypatch.setitem(l14.KEYS, l14.PRODUCTION, {**keys, "CAL_B": keys["CAL_A"]})
    with pytest.raises(ValueError, match="^number of distinct replicates"):
        l14.check_keys()


def test_the_design_locks_both_arms_and_the_published_contrast(copied):
    """The prior W121 reading comes from the pinned tables, and an edited choice is refused."""
    body = record_of(copied, "DESIGN")
    found = [(row["input"], row["width"], row["arm"], row["access"]) for row in body["comparators"]]
    assert found == [(view, 8, "ODD_KNOWN", ic.PRIVILEGED) for view in (JEPA, RECONSTRUCTION)]
    prior = {(row["role"], row["condition"], row["metric"]): row for row in body["published_w121"]}
    primary = prior[ALT, PRIVATE_SCALE_X2, f28.USEFUL_LOSS]
    assert primary["delta"] == 7.953125
    assert (primary["attained_risk"], primary["reference_attained_risk"]) == (43 / 1024, 52 / 1024)
    path = copied.path / "results" / "DESIGN.json"
    path.write_text(json.dumps({**body, "stop": "ONE_MORE_PANEL"}))
    drop(copied, "CAL", HOLD, ALT)
    refuse(copied, "cal", "design stop agreement", panel="A")


def test_hold_needs_both_seals_and_alt_needs_hold(copied):
    """No stage runs twice, and a wrong or missing approval stops before any view or row."""
    for stage, edits in STEPS[2:6]:
        refuse(copied, stage, "files of a stage that must still be closed", **edits)
    drop(copied, ALT)
    refuse(copied, "alt", "approved HOLD.json file sha256", hold_sha256=OTHER)
    drop(copied, HOLD)
    for panel in ("A", "B"):
        refuse(copied, "hold", f"approved CAL_{panel}.json file sha256",
               **{f"cal_{panel.lower()}_sha256": OTHER})
    command = argv(copied, "hold")
    place = command.index("--cal-b-sha256")
    with pytest.raises(SystemExit):
        l14.main(command[:place] + command[place + 2:])
    shutil.copy(*(copied.path / "results" / f"CAL_{panel}.json" for panel in ("A", "B")))
    refuse(copied, "hold", "CAL_B.json stage")


def test_each_stage_opens_one_role(study):
    """Each base is drawn once per condition, both panels are apart, and views load once."""
    stages = {"calA": "CAL_A", "calB": "CAL_B", "hold": HOLD, "alt": ALT}
    for stage, name in stages.items():
        seen, key = study.seen[stage], TOY[name]
        bases = [(key.role, base) for base in range(key.first, key.first + key.n_base)]
        assert seen == [("VIEWS", 121), *bases, *bases]
    assert study.seen["design"] == []
    rows = [record_of(study, f"CAL_{panel}")["cohorts"] for panel in ("A", "B")]
    for condition in (CLEAN, PRIVATE_SCALE_X2):
        assert rows[0][condition]["input_sha256"] != rows[1][condition]["input_sha256"]


def scores_of(study, view, folder):
    """(base, 375) Page scores of one arm from its stored codes at x and -x."""
    codes = np.load(study.path / "private" / folder / f"{view}.npy")
    fit, odd = study.world.fits[view, l14.ARM], (codes[:, :, 0] - codes[:, :, 1]) / 2.0
    return b03.score(f28.PAGE, fit, b03.map_paths(fit, odd))


def test_each_panel_has_its_own_strict_composite(study):
    """A cutoff is the second largest of 40 maxima per condition, then the larger of both."""
    boundaries = {}
    for panel in ("A", "B"):
        for row in record_of(study, f"CAL_{panel}")["cuts"]:
            peaks = {condition: np.sort(scores_of(
                study, row["input"], f"cal_{panel}-{condition}".lower()).max(axis=1))[-2]
                for condition in (CLEAN, PRIVATE_SCALE_X2)}
            cut = row["cut"]
            assert cut["stratum_boundaries"] == pytest.approx(peaks, rel=1e-12)
            assert cut["boundary"] == max(cut["stratum_boundaries"].values())
            boundaries[panel, row["input"]] = cut["boundary"]
    assert len(set(boundaries.values())) == 4


def test_both_cutoffs_read_one_scoring_pass(study, monkeypatch):
    """Four passes serve both panels, and a lower cutoff never alarms later."""
    args, calls, score = options_of(study, "hold"), [], b03.score
    monkeypatch.setattr(b03, "score", lambda *found: calls.append(1) or score(*found))
    cuts = l14.read_seals(args, study.world)
    codes = l14.open_codes(args, HOLD, study.world, record_of(study, HOLD)["cohorts"])
    hits, stored = l14.first_hits(codes, study.world, cuts), hits_of(study, HOLD)
    assert len(calls) == 4
    for (condition, view), part in hits.items():
        np.testing.assert_array_equal(part, stored[condition, view])
        levels = [cuts[panel, view].boundary for panel in ("A", "B")]
        low, high = (part[:, 0, place] for place in np.argsort(levels))
        assert ((high < 0) | ((low > 0) & (low <= high))).all()
        scores = scores_of(study, view, f"hold-{condition}".lower())
        for place, level in enumerate(levels):
            np.testing.assert_array_equal(part[:, 0, place] > 0, (scores > level).any(axis=1))


def test_every_contrast_belongs_to_one_panel(study):
    """Each panel has its own risk and paired interval on the same bases, and none is pooled."""
    held, hits = hits_of(study, HOLD), hits_of(study, ALT)
    for role, n_rows in ((HOLD, 12), (ALT, 24)):
        table = table_of(study, role)
        assert list(table) == list(l14.COLUMNS[role]) and len(table) == n_rows
        assert table["panel"].value_counts().to_dict() == {"A": n_rows / 2, "B": n_rows / 2}
    primary = table[table["family"] == "PRIMARY"]
    assert list(primary["panel"]) == ["A", "B"]
    for place, row in enumerate(primary.to_dict("records")):
        assert (row["condition"], row["metric"]) == (PRIVATE_SCALE_X2, f28.USEFUL_LOSS)
        first = [hits[PRIVATE_SCALE_X2, view][:, 0, place] for view in l14.VIEWS]
        left, right = (np.where((part >= 126) & (part <= 189), part - 125.0, 125.0)
                       for part in first)
        gaps = left - right
        se = gaps.std(ddof=1) / 2.0
        assert row["delta"] == pytest.approx(gaps.mean(), abs=1e-12)
        if se > 0.0:
            assert row["lo95"] == pytest.approx(gaps.mean() - co.Z95 * se, abs=1e-9)
            assert row["hi95"] == pytest.approx(gaps.mean() + co.Z95 * se, abs=1e-9)
        for prefix, view in (("", JEPA), ("reference_", RECONSTRUCTION)):
            alarms = held[PRIVATE_SCALE_X2, view][:, 0, place] > 0
            assert row[f"{prefix}attained_risk"] == alarms.mean()


def test_a_reversed_ranking_is_kept_and_a_failed_path_is_withheld(study):
    """A forged reversal between the panels is labeled, and no reading is capped."""
    args = options_of(study, "alt")
    cuts, record = l14.read_seals(args, study.world), record_of(study, ALT)
    _, _, risks, held = l14.read_role(args, HOLD, study.world, cuts)
    published = record_of(study, "DESIGN")["published_w121"]
    for first, status, ranking in ((130, "COMPLETE", "REVERSED"),
                                   (0, r0.PAIR_INVALID, "NOT_AVAILABLE")):
        hits = {(condition, view): np.full((4, 1, 2), 150) for condition, view in product(
            (CLEAN, PRIVATE_SCALE_X2), l14.VIEWS)}
        hits[PRIVATE_SCALE_X2, JEPA][:, 0] = [first, 180]
        table = l14.build_table(
            args, ALT, study.world, cuts, record["cohorts"], hits, risks, COMMIT)
        l14.check_direct(ALT, hits, table)
        found = l14.ranking_table(args, published, {HOLD: held, ALT: table}, COMMIT)
        row = found[found["family"] == "PRIMARY"].iloc[0]
        assert (row["status_a"], row["panel_ranking"]) == (status, ranking)
        assert row["direction_b"] == row["published_w121_direction"] == "FAVORS_REFERENCE"
    assert table.loc[2, ["panel", "condition", "input", "status"]].tolist() == [
        "A", PRIVATE_SCALE_X2, JEPA, risk.WITHHELD]
    assert np.isnan(table["useful_loss"].astype(float)[2])
    ranking = table_of(study, "ALT_RANKING")
    assert list(ranking) == list(l14.RANKING) and len(ranking) == 10


def test_only_aggregates_are_published_and_replay_finds_a_change(copied):
    """The smoke leaves one record without outcomes, and one moved code fails the replay."""
    results = copied.path / "results"
    assert {path.name for path in results.iterdir()} == {
        "DESIGN.json", "SMOKE.json", "CAL_A.json", "CAL_B.json", "HOLD.csv", "HOLD.json",
        "ALT.csv", "ALT.json", "ALT_RANKING.csv"}
    smoke = record_of(copied, "SMOKE")
    assert smoke["scope"] == l14.SMOKE and list(smoke["projected_production_seconds"]) == list(
        l14.STAGES)
    assert not {"cuts", "cohorts", "csv_sha256"} & set(smoke)
    path = copied.path / "private" / "hold-clean" / f"{JEPA}.npy"
    codes = np.load(path)
    codes[0, 0, 0, 300, 0] += 1.0
    np.save(path, codes)
    with pytest.raises(ValueError, match="^HOLD CLEAN JEPA codes_sha256"):
        l14.main(argv(copied, "replay"))

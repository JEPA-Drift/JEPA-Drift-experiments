"""Focused F28-L07 outcome checks on toy codes; run `python -m pytest` from the root."""
import json
import shutil
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l07 as l07
from experiments import dec28_l4_f28_l07_outcomes as l07r
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, HOLD


def sha(path):
    """File SHA-256, or None for a missing file."""
    return e0._sha256(path.read_bytes()) if path.exists() else None


def arguments(public, private, **changes):
    """Arguments of a toy stage that approve every record as it is on disk."""
    found = {"scope": l07.TOY, "published": public, "output_dir": public, "private_dir": private,
             "device": "cpu", "code_commit": None,
             "pins": {stage: sha(public / f"{stage}.json") for stage in (l07.FIT, l07.DEV)},
             **{f"{stage.lower()}_sha256": sha(public / f"{stage}.json") for stage in l07r.STAGES}}
    return SimpleNamespace(**{**found, **changes})


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """(public, private, drawn keys) of one complete smoke, which ends with its own verify."""
    root, drawn = tmp_path_factory.mktemp("l07r"), []
    public, private = root / "public", root / "private"
    public.mkdir()
    private.mkdir(mode=0o700)

    def logged(world, role, n, replicate, real=d0._draw_source):
        """The real row source after its (role, replicate) log entry."""
        drawn.append((role, replicate))
        return real(world, role, n, replicate)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(d0, "_draw_source", logged)
        command = ["smoke", "--output-dir", str(public), "--private-dir", str(private)]
        assert l07r.main(command) == 0
    return public, private, drawn


@pytest.fixture(scope="module")
def approved(smoke):
    """Approved with the smoke CAL and HOLD."""
    args = arguments(*smoke[:2])
    found = l07r.bind(args)
    for stage in (CAL, HOLD):
        found = l07r.approve(args, found, stage)
    return found


@pytest.fixture
def before_hold(smoke, tmp_path):
    """Copies of both directories as they were when HOLD could be opened."""
    folders = []
    for source in smoke[:2]:
        folder = tmp_path / source.name
        shutil.copytree(source, folder)
        for path in (*folder.glob("HOLD*"), *folder.glob("ALT*")):
            path.unlink()
        folders.append(folder)
    return folders


def test_cells_roles_and_contrasts_are_the_registered_ones():
    """All 37 cells, the three closed keys and the full grid of registered contrasts remain."""
    assert l07r.COHORTS[l07.PRODUCTION] == l07.CLOSED and len(l07r.CELLS) == 37
    assert [key.n_base for key in l07.CLOSED.values()] == [512, 1024, 128]
    counts = pd.Series([name for name, _, _ in l07r.CONTRASTS]).value_counts().to_dict()
    assert counts == {
        "JEPA8_MINUS_CONTROL": 3, "SQUARED17_MINUS_LINEAR9": 16, "START_MIXTURE_MINUS_PAGE": 18,
        "TRUE_P0_MINUS_FITTED_P0": 18, "TRUE_H_MINUS_EACH_INPUT": 32}
    for _, left, right in l07r.CONTRASTS:
        assert left != right and {left, right} <= set(l07.CELLS)
    primary = l07.design()["primary"]
    assert [[left[0].direction, right[0].direction] for _, left, right in l07r.CONTRASTS[:3]] == (
        primary["contrasts"])
    assert {(left[0].p0, left[0].rung, left[1]) for _, left, _ in l07r.CONTRASTS[:3]} == {
        (primary["p0"], primary["rung"], primary["statistic"])}


def test_production_keys_open_in_order_and_draw_only_their_bases(monkeypatch, approved):
    """Each role needs exactly its predecessors, and a batch asks for declared bases alone."""
    final = approved._replace(scope=l07.PRODUCTION)
    with pytest.raises(ValueError, match="before CAL"):
        l07r.open_role(final, CAL)
    key = l07r.open_role(final, ALT)
    assert key == l07.CLOSED[ALT]
    for records in ({}, {CAL: {}}):
        with pytest.raises(ValueError, match="before ALT"):
            l07r.open_role(final._replace(records=records), ALT)
    asked, path = [], (np.zeros((1, 1)), np.zeros(1, dtype=int))
    monkeypatch.setattr(y0, "sample_labeled", lambda concept, role, n, *, replicate: (
        asked.append((role, n, replicate)) or path))
    monkeypatch.setattr(y0, "sample_pair", lambda concept, *, replicate: (
        asked.append((ALT, d0.TICKS, replicate)) or (path, path)))
    for role, key in l07.CLOSED.items():
        asked.clear()
        twins = [twin is not None for _, twin in l07r.draw(None, key)]
        assert asked == [(role, d0.TICKS, key.first + i) for i in range(key.n_base)]
        assert set(twins) == {role == ALT}


def test_smoke_repeats_the_accepted_witness_and_keeps_arrays_private(smoke):
    """On the toy DEV cohorts the stages give the cutoffs, risks and outcomes of DEV.csv."""
    public, private, drawn = smoke
    declared = {(key.role, key.first + i) for key in l07.PLANS[l07.TOY].values()
                for i in range(key.n_base)}
    assert {place for place in drawn if place[1] > 1} == declared
    assert not {CAL, HOLD} & {role for role, _ in drawn}
    witness = pd.read_csv(public / "DEV.csv", float_precision="round_trip")
    witness = witness[witness["record"] == l07.WITNESS].reset_index(drop=True)
    cal = json.loads((public / "CAL.json").read_text())
    assert [row["boundary"] for row in cal["cuts"]] == witness["boundary"].tolist()
    hold, alt = (pd.read_csv(public / f"{stage}.csv", float_precision="round_trip")
                 for stage in (HOLD, ALT))
    assert (len(hold), len(alt)) == (37 + 87, 37 + 3 * 87)
    arms = alt[alt["record"] == "ARM"]
    assert hold["n_alarm"][:37].tolist() == witness["risk_n_alarm"].tolist()
    assert arms["hold_n_alarm"].tolist() == witness["risk_n_alarm"].tolist()
    for name in ("n_prealarm", "n_useful", "n_late", "n_no_alarm", "mean_loss"):
        assert arms[name].tolist() == witness[name].tolist()
    assert arms["oracle_access"].sum() == 20 and arms["label_law_negative_control"].sum() == 1
    assert (alt["family"] == "PRIMARY").sum() == 3
    files = {"SEAL.npz", *l07r.PRIVATE.values()}
    assert {path.name for path in private.iterdir()} == files
    assert all(path.stat().st_mode & 0o077 == 0 for path in private.iterdir())
    assert not [path for path in public.iterdir() if path.suffix == ".npz"]


@pytest.mark.parametrize("fault", (
    "ABSENT", "NO_DIGEST", "CHANGED", "FOREIGN", "UNSEALED", "CUTOFF", "SEAL", "MAXIMA", "PINS"))
def test_hold_rejects_a_foreign_changed_or_absent_predecessor(
        monkeypatch, smoke, before_hold, fault):
    """Every fault raises before a view is loaded, a row is drawn or a file is written."""
    public, private = before_hold
    args, record = arguments(public, private), public / "CAL.json"
    if fault == "ABSENT":
        record.unlink()
    elif fault == "NO_DIGEST":
        args.cal_sha256 = None
    elif fault == "CHANGED":
        record.write_text(record.read_text() + "\n")
    elif fault == "FOREIGN":
        record.write_bytes((smoke[0] / "HOLD.json").read_bytes())
        args.cal_sha256 = sha(record)
    elif fault in ("UNSEALED", "CUTOFF"):
        body = json.loads(record.read_text())
        body["cuts"][0]["boundary"] += 1.0
        if fault == "CUTOFF":
            body["content_sha256"] = risk._json_sha256({
                name: value for name, value in body.items() if name not in out.UNSEALED})
        record.write_text(json.dumps(body))
        args.cal_sha256 = sha(record)
    elif fault == "PINS":
        args.pins = l07r.PUBLISHED
    else:
        path = private / ("SEAL.npz" if fault == "SEAL" else l07r.PRIVATE[CAL])
        path.chmod(0o600)
        path.write_bytes(path.read_bytes() + b"0")
    monkeypatch.setattr(l07r, "draw", lambda *_: pytest.fail("drew a row"))
    monkeypatch.setattr(l07, "toy_study", lambda: pytest.fail("loaded a view"))
    with pytest.raises((ValueError, FileNotFoundError)):
        l07r.run_stage(args, HOLD)
    assert not [*public.glob("HOLD*"), *private.glob("HOLD*")]


def test_an_opened_stage_is_never_opened_again(smoke):
    """A stage with files of its own or of a later stage is refused."""
    for stage in l07r.STAGES:
        with pytest.raises(ValueError, match="closed"):
            l07r.run_stage(arguments(*smoke[:2]), stage)


def test_an_invalid_path_is_counted_and_withheld(approved):
    """A lost path empties only the readings that need it, and plain arithmetic agrees."""
    lost, cohort = l07r.CONTRASTS[0][1], {"role": ALT, "first": 0, "n_base": 4}
    own = {cell: np.array([130, -1, 70, 260]) for cell in l07r.CELLS}
    own[lost] = np.array([130, 0, 70, 260])
    values = {HOLD: approved.values[HOLD], ALT: own}
    table = out.read_table(out.fair_bytes(
        l07r.make_table(approved, ALT, cohort, None, values)))
    l07r.check_direct(table, ALT, values)
    row = table.iloc[list(l07r.CELLS).index(lost)]
    assert row["status"] == risk.WITHHELD and row["n_invalid"] == 1 and np.isnan(row["mean_loss"])
    first = table.iloc[0]
    assert (first["useful_recall"], first["mean_loss"], first["mean_delay"]) == (0.25, 95.0, 5.0)
    pairs = table[table["question"] == l07r.JEPA_MINUS_CONTROL]
    assert set(pairs["status"]) == {"PAIR_INVALID"} and pairs["delta"].isna().all()
    table.loc[0, "mean_loss"] += 1.0
    with pytest.raises(ValueError, match="differences"):
        l07r.check_direct(table, ALT, values)


def test_replay_rule_accepts_only_the_first_crossing():
    """A stored maximum or first hit must be the one of the replayed path."""
    path = np.array([-np.inf, 1.0, 3.0, 2.0])
    assert l07r.follows(CAL, 3.0, path, 0.0) and not l07r.follows(CAL, 2.9, path, 0.0)
    assert l07r.follows(HOLD, 3, path, 2.0) and l07r.follows(HOLD, -1, path, 3.0)
    assert not any(l07r.follows(HOLD, hit, path, 2.0) for hit in (4, 2, -1, 0))

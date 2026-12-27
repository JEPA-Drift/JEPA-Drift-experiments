"""Focused B06-R checks on one reduced paired study; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from itertools import product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_b06_outcomes as b06r
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

FULL, SIZES = dict(b06.KEYS), {d0.CAL: 40, d0.HOLD: 6, d0.ALT: 4}
WORLD, COMMIT = d0.make_world(e0.SEED, 101), "0123456789" * 4
SCORE, LOAD, ARM = b03.score, b01.load_arrays, ["view", "detector", "condition", "policy"]
WRITER = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
          "--code-commit", COMMIT]
READING = {r0.ALARM: "hold_risk_sign_mean", b03.ALARM_ANY: "hold_risk_base_any",
           r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall", r0.PREALARM: "prealarm_rate"}


def change(name, row, value):
    """Edit of one cell of a table."""
    def edit(table):
        table.loc[row, name] = value
        return table
    return edit


def swap(name):
    """Edit that reverses one column, which swaps the two conditions."""
    return lambda table: table.assign(**{name: table[name].to_numpy()[::-1]})


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="n_active"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD seal_sha256": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD condition": swap("condition"),
    "HOLD input_sha256": swap("input_sha256"),
    "HOLD boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    "HOLD JEPA MEAN_BANK CLEAN KNOWN_REGIME counts": change("n_invalid_pos", 0, 1),
    "HOLD JEPA MEAN_BANK CLEAN KNOWN_REGIME risks": change("hold_risk_base_any", 0, 0.123),
    "HOLD PCA DIAGONAL_LR_JS PRIVATE_SCALE_X2 ALARM_BASE_ANY contrast": change("delta", 95, 0.5)}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views():
    """Four distinct toy views with the fields that B01 checks."""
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


def run(study, stage, cohort="alt-mean-clean"):
    """Exit status of one outcome stage on the files of study."""
    found = [stage, "--norm-root", str(study.norm), "--cache-root", str(study.cache),
             "--seal", str(study.seal)]
    if stage != "hold":
        found += ["--hold-table", str(study.hold), "--hold-sha256", study.digest]
    if stage == "cache-alt":
        return b06r.main([*found, "--cohort", cohort, *WRITER])
    return b06r.main([*found, "--output", str(study.hold if stage == "hold" else study.alt)])


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def arms_of(table):
    """ARM rows by view, detector, condition and policy."""
    return table[table["record"] == r0.ARM].set_index(ARM)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All stages of one reduced study, with the number of scored paths of HOLD and ALT."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(
        norm=path / "b03", cache=path / "b06", seal=path / "seal.json", hold=path / "hold.csv",
        alt=path / "alt.csv", scored={})

    def score(detector, fit, paths):
        """Count the paths and score them."""
        scored.append(len(paths))
        return SCORE(detector, fit, paths)

    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(b01.KEYS, d0.NORM, b01.KEYS[d0.NORM]._replace(n_base=4))
        for role, n_base in SIZES.items():
            patch.setitem(b06.KEYS, role, FULL[role]._replace(n_base=n_base))
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        found.norm.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.norm / "norm", world=WORLD,
                         code_commit=COMMIT)
        roots = ["--norm-root", str(found.norm), "--cache-root", str(found.cache)]
        for name in b03.PAIRS[d0.CAL]:
            assert b06.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert b06.main(["seal", *roots, "--output", str(found.seal)]) == 0
        for name in b03.PAIRS[d0.HOLD]:
            assert b06.main(["cache", *roots, "--cohort", name, *WRITER,
                             "--seal", str(found.seal)]) == 0
        digest = json.loads(found.seal.read_text())["seal_sha256"]
        patch.setattr(b06r, "SEAL_SHA256", digest)
        scored.clear()
        assert run(found, "hold") == 0
        found.scored[d0.HOLD] = sum(scored)
        found.digest = e0._sha256(found.hold.read_bytes())
        for name in b03.PAIRS[d0.ALT]:
            assert run(found, "cache-alt", name) == 0
        scored.clear()
        assert run(found, "alt") == 0
        found.scored[d0.ALT] = sum(scored)
        yield found


def test_complete_policy_grid(study):
    """All 48 arms and both policy labels in each table, and the risks of HOLD beside ALT."""
    assert (FULL[d0.HOLD].n_base, FULL[d0.ALT].n_base) == (4096, 256)
    hold, alt = read(study.hold), read(study.alt)
    assert [len(hold), len(alt)] == [48 + 24 * 2, 48 + 24 * 3]
    expected = list(product(b03.VIEWS, b03.DETECTORS, b01.STRATA, b06.POLICIES))
    for table in (hold, alt):
        arms = table[table["record"] == r0.ARM]
        assert list(arms[ARM].itertuples(index=False, name=None)) == expected
        assert dict(zip(arms["policy"], arms["regime_input"])) == b06.POLICIES
        assert set(table["status"]) == {b03.COMPLETE}
        assert set(table["risk_equivalence"]) == {risk.NOT_ESTABLISHED}
    assert hold["hold_csv_sha256"].isna().all()
    assert set(alt["hold_csv_sha256"]) == {study.digest}
    risks = [arms_of(table)[list(b03.RISK)] for table in (hold, alt)]
    pd.testing.assert_frame_equal(*risks)
    for stage in ("hold", "cache-alt", "alt"):
        with pytest.raises(FileExistsError):
            run(study, stage)


def test_one_score_stream_gives_both_policies(study):
    """Each path is scored once, and every arm agrees with a direct reading of those scores."""
    assert study.scored == {role: 4 * 3 * 2 * 2 * SIZES[role] for role in (d0.HOLD, d0.ALT)}
    sealed, fits = b06.verify_seal(study.seal, study.norm)
    for role, path in ((d0.HOLD, study.hold), (d0.ALT, study.alt)):
        arms, places = arms_of(read(path)), tuple(zip(b01.STRATA, b03.PAIRS[role]))
        for view, detector, (stratum, name) in product(b03.VIEWS, b03.DETECTORS, places):
            paths = b03.map_paths(fits[view], LOAD(study.cache / name)[view])
            scores = SCORE(detector, fits[view], paths).reshape(-1, 2, 375)
            for policy, regime in ((b06.KNOWN, stratum), (b06.COMPOSITE, None)):
                row = arms.loc[(view, detector, stratum, policy)]
                boundary = sealed.cuts[view, detector, policy, regime].boundary
                crossed = scores > boundary
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                useful, early = (first >= 126) & (first <= 250), (first > 0) & (first < 126)
                expected = {"boundary": boundary}
                if role == d0.HOLD:
                    expected.update(hold_risk_base_any=(first > 0).any(axis=1).mean(),
                                    hold_risk_sign_mean=(first > 0).mean())
                else:
                    expected.update(mean_loss=np.where(useful, first - 125, 125).mean(),
                                    useful_recall=useful.mean(), prealarm_rate=early.mean())
                assert {field: row[field] for field in expected} == pytest.approx(expected)


def test_contrasts_are_composite_minus_known_regime(study):
    """Every delta is a paired arm difference, and equal cutoffs keep a degenerate zero."""
    for path in (study.hold, study.alt):
        table, equal = read(path), 0
        arms, contrasts = arms_of(table), table[table["record"] == r0.CONTRAST]
        for row in contrasts.itertuples():
            place, reading = (row.view, row.detector, row.condition), READING[row.metric]
            left, right = (arms.loc[(*place, policy)] for policy in (b06.COMPOSITE, b06.KNOWN))
            assert (row.policy, row.reference_policy) == (b06.COMPOSITE, b06.KNOWN)
            assert row.delta == pytest.approx(left[reading] - right[reading], abs=1e-12)
            assert (row.hold_risk_base_any, row.reference_hold_risk_base_any) == (
                left["hold_risk_base_any"], right["hold_risk_base_any"])
            assert row.boundary >= row.reference_boundary
            if row.boundary == row.reference_boundary:
                equal += 1
                assert (row.delta, row.interval) == (0.0, "DEGENERATE_NO_INTERVAL")
        assert 2 * equal >= len(contrasts)


def test_strict_crossing_without_a_reset_and_failed_paths():
    """Both cutoffs read the same scores, equality is no alarm, and a late failure raises."""
    arm, scores = ("JEPA", monitor.MEAN_BANK), np.zeros((2, 375))
    cuts = {(*arm, policy, regime): monitor.Threshold(level, 0.05, 0.05, (), {}, 40, 375)
            for policy, regime, level in (
                (b06.KNOWN, d0.CLEAN, 30.0), (b06.COMPOSITE, None, 38.0))}
    scores[0, [99, 109, 129, 139]] = 30.0, 30.5, 38.0, 38.5
    scores[1, 200] = 30.0
    read_both = partial(b06r.first_hits, cuts, "JEPA", d0.CLEAN, monitor.MEAN_BANK)
    assert read_both(scores).tolist() == [[110, 140], [-1, -1]]
    scores[0, 300:] = np.nan
    with pytest.raises(ValueError, match="complete paths is"):
        read_both(scores)


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The study before ALT, with the HOLD manifests alone and a record of what is opened."""
    found = SimpleNamespace(**{
        **vars(study), "cache": tmp_path / "b06", "hold": tmp_path / "hold.csv",
        "alt": tmp_path / "alt.csv", "opened": []})
    for name in b03.PAIRS[d0.HOLD]:
        (found.cache / name).mkdir(parents=True)
        shutil.copy(study.cache / name / b01.READY_FILE, found.cache / name)
    shutil.copy(study.hold, found.hold)
    monkeypatch.setattr(
        b01, "load_arrays", lambda path: found.opened.append(path.name) or LOAD(path))
    monkeypatch.setattr(
        l24, "load_views", lambda *args, device: found.opened.append("views") or toy_views())
    return found


def refuse(closed, error, message):
    """Neither ALT stage draws, opens or writes anything."""
    for stage in ("cache-alt", "alt"):
        with pytest.raises(error, match=message):
            run(closed, stage)
    assert set(closed.opened) == {"norm"} and not closed.alt.exists()
    assert {path.name for path in closed.cache.iterdir()} == set(b03.PAIRS[d0.HOLD])


def test_alt_needs_the_published_hold_table(closed, monkeypatch):
    """Another digest, a missing table and another seal are refused before ALT."""
    digest, closed.digest = closed.digest, "f" * 64
    refuse(closed, ValueError, "HOLD file sha256 is")
    closed.digest = digest
    closed.hold.unlink()
    refuse(closed, FileNotFoundError, "hold.csv")
    monkeypatch.setattr(b06r, "SEAL_SHA256", "f" * 64)
    refuse(closed, ValueError, "published seal is")


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, message):
    """A missing cell, altered risk, other cutoff or swapped digest fails with a renewed digest."""
    EDITS[message](read(closed.hold)).to_csv(closed.hold, index=False)
    closed.digest = e0._sha256(closed.hold.read_bytes())
    refuse(closed, ValueError, f"{message} ")

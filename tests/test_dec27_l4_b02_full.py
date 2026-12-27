"""Focused B02-FULL checks on the smoke keys; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b02_full as full
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

WORLD, COMMIT = d0.make_world(e0.SEED, 101), "0123456789" * 4
SCORE, LOAD, JEPA, PCA = b03.score, b01.load_arrays, "JEPA", "PCA"
ARM = ["view", "geometry", "condition", "policy"]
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


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="boundary"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD seal_sha256": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    "HOLD codes_sha256": lambda table: table.assign(
        codes_sha256=table["codes_sha256"].to_numpy()[::-1]),
    "HOLD JEPA DIAGONAL CLEAN KNOWN_REGIME counts": change("n_invalid_pos", 0, 1),
    # A column of zero risks can be read as int64, which refuses a fraction.
    "HOLD JEPA DIAGONAL CLEAN KNOWN_REGIME risks": lambda table: change(
        "hold_risk_base_any", 0, 0.123)(table.astype({"hold_risk_base_any": float})),
    "HOLD PCA PRIVATE_SCALE_X2 COMPOSITE ALARM_BASE_ANY contrast": change("delta", 31, 9.0),
    "HOLD other parity tables": lambda table: table.assign(parity_hold_csv_sha256="f" * 64)}
# Change of a seal, and whether its own digest is renewed.
SEALS = {
    "follow-up seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False),
    "follow-up seal alpha": (lambda seal: seal["design"].update(alpha=0.025), True),
    "follow-up seal sources": (lambda seal: seal["design"].update(sources={}), True),
    "follow-up seal arms": (lambda seal: seal.update(cuts=seal["cuts"][:9]), True),
    "follow-up seal cuts": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True),
    "sealed transforms": (
        lambda seal: seal["transforms"][PCA][b02.FULL].update(transform_sha256="other"), True),
    "sealed cal": (lambda seal: seal["cal"][d0.CLEAN].update(input_sha256="other"), True)}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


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


def run(study, stage, output=None, *extra):
    """Exit status of one stage on the files of study."""
    found = [stage, "--lineage-root", str(study.lineage), "--cache-root", str(study.cache),
             "--parity-seal", str(study.parity_seal), "--parity-seal-sha256", study.parity_sha256,
             "--output", str(output or getattr(study, stage)), *(extra or ("--smoke",))]
    if stage != "seal":
        found += ["--seal", str(study.seal), "--seal-sha256", study.seal_sha256]
        if study.parity_hold is not None:
            found += ["--parity-hold-table", str(study.parity_hold),
                      "--parity-hold-sha256", study.parity_hold_sha256]
    if stage == "alt":
        found += ["--hold-table", str(study.hold), "--hold-sha256", study.hold_sha256]
    return full.main(found)


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def arms_of(table):
    """ARM rows by view, geometry, condition and policy."""
    return table[table["record"] == r0.ARM].set_index(ARM)


def direct_scores(study, name, view, geometry):
    """(base, sign, tick) scores of one cohort from the definitions of both geometries."""
    norm = np.asarray(LOAD(study.cache / "norm")[view]).reshape(-1, 8)
    z = (np.asarray(LOAD(study.cache / name)[view]) - norm.mean(axis=0)) / norm.std(axis=0)
    if geometry == b02.FULL:
        shrunk = 0.95 * np.corrcoef(norm, rowvar=False) + 0.05 * np.eye(8)
        values, basis = np.linalg.eigh(shrunk)
        z = z @ ((basis / np.sqrt(values)) @ basis.T)
    return kernels.score_arm(kernels.DIAGONAL, z.reshape(-1, 375, 8)).path.reshape(-1, 2, 375)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """The parity smoke study with every stage of this one, and the paths that each scored."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(
        lineage=path / "b03", cache=path / "fresh", parity_seal=path / "parity.json",
        parity_hold=path / "parity.csv", seal=path / "seal.json", hold=path / "hold.csv",
        alt=path / "alt.csv", scored={})
    roots = ["--smoke", "--lineage-root", str(found.lineage), "--cache-root", str(found.cache)]

    def score(detector, fit, paths):
        """Record the detector of every path and score them."""
        scored.extend([detector] * len(paths))
        return SCORE(detector, fit, paths)

    def stage(name):
        """Run one stage of this study and keep what it scored."""
        scored.clear()
        assert run(found, name) == 0
        found.scored[name] = list(scored)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        found.lineage.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=WORLD,
                         code_commit=COMMIT)
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert pc.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert pc.main(["seal", *roots, "--output", str(found.parity_seal)]) == 0
        found.parity_sha256 = json.loads(found.parity_seal.read_text())["seal_sha256"]
        sealed = ["--seal", str(found.parity_seal), "--seal-sha256", found.parity_sha256]
        for name in b03.PAIRS[d0.HOLD]:
            assert pc.main(["cache", *roots, "--cohort", name, *WRITER, *sealed]) == 0
        stage("seal")
        found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
        assert pr.main(["hold", *roots, *sealed, "--output", str(found.parity_hold)]) == 0
        found.parity_hold_sha256 = e0._sha256(found.parity_hold.read_bytes())
        stage("hold")
        found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        gate = ["--hold-table", str(found.parity_hold), "--hold-sha256", found.parity_hold_sha256]
        for name in b03.PAIRS[d0.ALT]:
            assert pr.main(["cache-alt", *roots, *sealed, *gate, "--cohort", name, *WRITER]) == 0
        stage("alt")
        yield found


@pytest.fixture
def opened(study):
    """(Study, b03.Sealed) of the smoke files."""
    found = full.open_study(
        study.cache, study.lineage, study.parity_seal, study.parity_sha256, pc.SMOKE)
    return found, full.open_seal(study.seal, study.seal_sha256, found)


def test_scope_is_the_declared_grid(study):
    """Two raw views, two geometries, two regimes and two policies at one level, and no more."""
    assert full.PARITY_ARMS == {JEPA: "RAW_JEPA8", PCA: "RAW_PCA8"}
    assert full.GEOMETRIES == ("DIAGONAL", "FULL") and len(set(full.KEYS)) == 16
    fixed = full.design(pc.PRIMARY)
    assert (fixed["alpha"], fixed["rank"], fixed["n_cal_bases"]) == (0.05, 25, 512)
    assert fixed["roles"] == pc.design(pc.PRIMARY)["roles"]
    assert not any("first_hit" in name for name in full.COLUMNS)
    hold, alt = read(study.hold), read(study.alt)
    assert [len(hold), len(alt)] == [16 + 8 * 2, 16 + 8 * 3]
    for table in (hold, alt):
        assert list(arms_of(table).index) == list(full.KEYS)
        assert set(table["status"]) == {b03.COMPLETE}
        assert set(table["risk_equivalence"]) == {risk.NOT_ESTABLISHED}
        assert set(table["parity_hold_csv_sha256"]) == {study.parity_hold_sha256}
    assert set(alt["hold_csv_sha256"]) == {study.hold_sha256}
    # One pass of the one accepted kernel over every signed path of each arm.
    assert {name: len(paths) for name, paths in study.scored.items()} == {
        "seal": 4 * 2 * 40 * 2, "hold": 4 * 2 * 4 * 2, "alt": 4 * 2 * 2 * 2}
    assert set().union(*study.scored.values()) == {kernels.DIAGONAL}


def test_identity_of_both_geometries(study, opened):
    """DIAGONAL codes are the B03 codes bit by bit, and FULL whitens the shrunk correlation."""
    found, sealed = opened
    transforms = json.loads(study.parity_seal.read_text())["transforms"]
    for view, name in full.PARITY_ARMS.items():
        fit, codes = found.fits[view], LOAD(study.cache / "cal-x2")[view][:3]
        historical = b03.map_paths(fit, codes)
        np.testing.assert_array_equal(full.map_paths(fit, b02.DIAGONAL, codes), historical)
        mapped = full.map_paths(fit, b02.FULL, codes)
        np.testing.assert_allclose(mapped, historical @ fit.whitener, atol=1e-9)
        assert np.abs(mapped - historical).max() > 1e-3
        norm = np.asarray(LOAD(study.cache / "norm")[view]).reshape(-1, 8)
        shrunk = 0.95 * np.corrcoef(norm, rowvar=False) + 0.05 * np.eye(8)
        np.testing.assert_allclose(fit.whitener @ shrunk @ fit.whitener, np.eye(8), atol=1e-9)
        plain, white = (sealed.body["transforms"][view][name] for name in full.GEOMETRIES)
        assert plain["transform_sha256"] == transforms[name]["transform_sha256"]
        assert plain["transform_sha256"] != white["transform_sha256"]
        assert (white["raw_rank"], white["n_active"], white["floor_count"]) == (8, 8, 0)
        assert white["shrunk_max"] == pytest.approx(0.95 * white["raw_max"] + 0.05)
        assert white["eigenvalue_floor"] == b02.EIGENVALUE_FLOOR
        assert "shrunk_max" not in plain


def test_rank_selection_is_independent_by_geometry(study, opened):
    """Each arm ranks its own 40 base maxima per regime, and DIAGONAL repeats the parity seal."""
    found, sealed = opened
    for view, geometry in full.ARMS:
        levels = [np.sort(direct_scores(study, name, view, geometry).max(axis=(1, 2)))[38]
                  for name in b03.PAIRS[d0.CAL]]
        known = [sealed.cuts[view, geometry, b06.KNOWN, stratum].boundary
                 for stratum in b01.STRATA]
        assert known == pytest.approx(levels, rel=1e-6)
        composite = sealed.cuts[view, geometry, b06.COMPOSITE, None]
        assert composite.boundary == max(known) and composite.n_base == 40
        parity = found.parity.cuts[full.PARITY_ARMS[view], pc.BASE_ANY, b06.COMPOSITE, None]
        assert (composite == parity) == (geometry == b02.DIAGONAL)
    assert {row["rank"] for row in sealed.body["cuts"]} == {2}
    assert sealed.body["final_cohorts_present"] == list(b03.PAIRS[d0.HOLD])


def test_tables_agree_with_a_direct_reading(study, opened):
    """Strict crossings of direct scores give every risk, recall, prealarm rate and loss."""
    cuts = opened[1].cuts
    for role, path in ((d0.HOLD, study.hold), (d0.ALT, study.alt)):
        arms = arms_of(read(path))
        for (view, geometry), (stratum, name) in product(
                full.ARMS, zip(b01.STRATA, b03.PAIRS[role])):
            scores = direct_scores(study, name, view, geometry)
            for policy, regime in ((b06.KNOWN, stratum), (b06.COMPOSITE, None)):
                crossed = scores > cuts[view, geometry, policy, regime].boundary
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                useful, early = (first >= 126) & (first <= 250), (first > 0) & (first < 126)
                expected = {"hold_risk_base_any": (first > 0).any(axis=1).mean(),
                            "hold_risk_sign_mean": (first > 0).mean()}
                if role == d0.ALT:
                    expected = {"mean_loss": np.where(useful, first - 125, 125).mean(),
                                "useful_recall": useful.mean(), "prealarm_rate": early.mean()}
                row = arms.loc[(view, geometry, stratum, policy)]
                assert {field: row[field] for field in expected} == pytest.approx(expected)


def test_contrasts_and_hold_risks_are_bound(study):
    """Every delta is FULL minus DIAGONAL in one place, beside both HOLD risks of that place."""
    hold = arms_of(read(study.hold))
    for path in (study.hold, study.alt):
        table = read(path)
        arms = arms_of(table)
        pd.testing.assert_frame_equal(arms[list(b03.RISK)], hold[list(b03.RISK)])
        for row in table[table["record"] == r0.CONTRAST].itertuples():
            assert (row.geometry, row.reference_geometry) == ("FULL", "DIAGONAL")
            left, right = ((row.view, geometry, row.condition, row.policy)
                           for geometry in full.CONTRASTED)
            name = READING[row.metric]
            assert row.delta == pytest.approx(
                arms.loc[left][name] - arms.loc[right][name], abs=1e-12)
            assert (row.hold_risk_base_any, row.reference_hold_risk_base_any) == (
                hold.loc[left]["hold_risk_base_any"], hold.loc[right]["hold_risk_base_any"])


def test_hold_runs_before_the_parity_table_is_published(study, tmp_path):
    """Without the parity table HOLD gives the same numbers and leaves its digest empty."""
    early = SimpleNamespace(**{**vars(study), "parity_hold": None})
    assert run(early, "hold", tmp_path / "early.csv") == 0
    found, name = read(tmp_path / "early.csv"), "parity_hold_csv_sha256"
    assert found[name].isna().all()
    pd.testing.assert_frame_equal(found.drop(columns=name), read(study.hold).drop(columns=name))
    with pytest.raises(SystemExit):
        run(early, "alt", tmp_path / "alt.csv")
    with pytest.raises(FileExistsError):
        run(study, "hold")


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """Copies of the published files, NORM and the CAL and HOLD manifests, but no other array."""
    found = SimpleNamespace(**{**vars(study), "cache": tmp_path / "fresh", "opened": []})
    for name in ("seal", "hold", "parity_hold"):
        setattr(found, name, tmp_path / getattr(study, name).name)
        shutil.copy(getattr(study, name), getattr(found, name))
    shutil.copytree(study.cache / "norm", found.cache / "norm")
    for name in (*b03.PAIRS[d0.CAL], *b03.PAIRS[d0.HOLD]):
        (found.cache / name).mkdir()
        shutil.copy(study.cache / name / b01.READY_FILE, found.cache / name)
    monkeypatch.setattr(
        b01, "load_arrays", lambda path: found.opened.append(path.name) or LOAD(path))
    return found


def refuse(closed, stage, error, message, *extra, arrays=("norm",)):
    """The stage raises after it opened these arrays only, and publishes nothing."""
    closed.opened.clear()
    output = closed.cache.parent / "refused"
    with pytest.raises(error, match=message):
        run(closed, stage, output, *extra)
    assert closed.opened == list(arrays) and not output.exists()


@pytest.mark.parametrize("name, message", (
    ("seal", "published follow-up seal sha256 is"), ("parity_hold", "HOLD file sha256 is"),
    ("hold", "follow-up HOLD file sha256 is")))
def test_bad_digests_and_missing_artifacts_open_no_final_role(closed, name, message):
    """Each published input of ALT needs its exact digest and its file, before ALT is read."""
    field = f"{name}_sha256"
    digest = getattr(closed, field)
    setattr(closed, field, "f" * 64)
    refuse(closed, "alt", ValueError, message)
    if name != "hold":
        refuse(closed, "hold", ValueError, message)
    setattr(closed, field, digest)
    getattr(closed, name).unlink()
    refuse(closed, "alt", FileNotFoundError, "No such file")


def test_parity_gates(closed, monkeypatch):
    """PRIMARY takes the published parity seal alone, and other alarm counts close ALT."""
    refuse(closed, "seal", ValueError, "published parity seal is", "--cohort-check", arrays=()) \
        if False else None
    with pytest.raises(ValueError, match="published parity seal is"):
        full.open_study(closed.cache, closed.lineage, closed.parity_seal, closed.parity_sha256)
    assert not closed.opened
    refuse(closed, "alt", FileNotFoundError, "alt-mean-clean")
    counts = full.read_parity_hold
    monkeypatch.setattr(full, "read_parity_hold", lambda *args: {
        place: [value + 1 for value in found] for place, found in counts(*args).items()})
    refuse(closed, "alt", ValueError, "HOLD DIAGONAL alarm counts is")


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, message):
    """An altered cell, risk, cutoff or lineage fails even with a renewed file digest."""
    table = EDITS[message](read(closed.hold))
    closed.hold = closed.hold.with_name("edited.csv")
    table.to_csv(closed.hold, index=False)
    closed.hold_sha256 = e0._sha256(closed.hold.read_bytes())
    refuse(closed, "alt", ValueError, message)


@pytest.mark.parametrize("message", SEALS)
def test_an_edited_seal_opens_no_final_role(closed, message):
    """An altered choice, cutoff or input fails, even with a renewed seal digest."""
    (edit, renewed), seal = SEALS[message], json.loads(closed.seal.read_text())
    edit(seal)
    if renewed:
        del seal["seal_sha256"]
        closed.seal_sha256 = seal["seal_sha256"] = risk._json_sha256(seal)
    closed.seal = closed.seal.with_name("edited.json")
    closed.seal.write_text(json.dumps(seal))
    for stage in ("hold", "alt"):
        refuse(closed, stage, ValueError, message)

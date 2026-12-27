"""Focused B-PARITY-3-R checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec27_l4_parity_transfer_outcomes as po
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import array_sha256

ENCODERS, RETURNS = (d0.make_world(e0.SEED, world_id) for world_id in (101, 113))
COMMIT, SCORE, DRAW, LOAD = "0123456789" * 4, b03.score, b01.draw_base, b01.load_arrays
SMOKE, CLEAN, HOLD, ALT = pt.SMOKE, d0.CLEAN, d0.HOLD, d0.ALT
ANY, PLUS, STAGES = pc.BASE_ANY, pc.PLUS, ("hold", "cache-alt", "alt")
SIZES = {role: pt.KEYS[SMOKE][role].n_base for role in (HOLD, ALT)}
ARM = ["arm", "endpoint", "condition", "policy"]
WRITER = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
          "--code-commit", COMMIT]
READING = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
           r0.PREALARM: "prealarm_rate"}
COUNTS = ["n_alarm_pos", "n_no_alarm_pos", "n_alarm_neg", "n_no_alarm_neg", "n_alarm_base",
          "hold_risk"]
# Signed first hits of four HOLD bases at the lower cutoff, so that no contrast sign is missing.
HITS = {
    pc.RAW: [[5, -1], [-1, 7], [9, 9], [-1, -1]], pc.ODD: [[5, 5], [7, 7], [-1, -1], [-1, -1]],
    "RAW_PCA4": [[5, 5], [7, -1], [9, 9], [3, 3]]}


def change(row, names, values):
    """Edit of some cells of one row of a table."""
    def edit(table):
        table.loc[row, names] = values
        return table
    return edit


def more_alarms_at_the_higher_cutoff(table):
    """Consistent counts of two rows that alarm at the composite cutoff only."""
    table = change(0, COUNTS, [0, 4, 0, 4, 0, 0.0])(table)
    return change(1, COUNTS, [4, 0, 4, 0, 4, 1.0])(table)


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
FIRST, PAIR = f"RAW_JEPA8 {ANY} {CLEAN}", f"ODD_JEPA8 RAW_JEPA8 {ANY} {CLEAN} KNOWN_REGIME ALARM"
EDITS = {
    "columns": lambda table: table.drop(columns="n_active"),
    "rows": lambda table: table.drop(index=5),
    "seal_sha256": lambda table: table.assign(seal_sha256="f" * 64),
    "role": lambda table: table.assign(role=d0.CAL),
    "condition": lambda table: table.assign(condition=table["condition"].to_numpy()[::-1]),
    "boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    "encoder_source_world_id": lambda table: table.assign(encoder_source_world_id=113),
    "return_generator_world_id": lambda table: table.assign(return_generator_world_id=101),
    "encoder_lineage_sha256": lambda table: table.assign(encoder_lineage_sha256="f" * 64),
    "outcome_source_sha256": lambda table: table.assign(outcome_source_sha256="f" * 64),
    f"{FIRST} KNOWN_REGIME base count in range": change(0, "n_alarm_base", 1),
    f"{FIRST} KNOWN_REGIME n_no_alarm_pos": change(0, "n_no_alarm_pos", 1),
    f"{FIRST} KNOWN_REGIME n_invalid_pos": change(0, "n_invalid_pos", 1),
    f"{FIRST} KNOWN_REGIME hold_risk": change(0, "hold_risk", 0.123),
    f"RAW_JEPA8 {PLUS} {CLEAN} KNOWN_REGIME n_alarm_neg": change(4, "n_alarm_neg", 1),
    f"ODD_JEPA8 {ANY} {CLEAN} KNOWN_REGIME bases with one alarmed sign": change(
        32, ["n_alarm_neg", "n_no_alarm_neg"], [1, 3]),
    f"{FIRST} policy order": more_alarms_at_the_higher_cutoff,
    f"{PAIR} pair counts": change(72, "discordant_down", 2),
    f"{PAIR} delta": change(72, "delta", 0.25),
    f"{PAIR} se": change(72, ["discordant_up", "discordant_down"], [1, 2])}
# Edit of the PRIVATE_SCALE_X2 manifest of HOLD or ALT, by the start of its refusal.
MANIFESTS = {
    "hold-x2 role is": lambda found: found.update(role=d0.CAL),
    "hold-x2 generator is": lambda found: found["generator"].update(world_id=101),
    "hold-x2 transfer is": lambda found: found["transfer"].update(encoder_lineage_sha256="other"),
    "HOLD pair prefix_sha256 is": lambda found: found.update(prefix_sha256="other"),
    "alt-mean-x2 role is": lambda found: found.update(role=HOLD),
    "alt-mean-x2 target_sha256 is": lambda found: found.update(target_sha256="other"),
    "alt-mean-x2 signs is": lambda found: found.update(signs=[-1, 1]),
    "ALT pair prefix_sha256 is": lambda found: found.update(prefix_sha256="other"),
    "alt-mean-x2 raw input_sha256 is": lambda found: found.update(input_sha256="other")}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views():
    """Four toy views with the W101 identity that L24 gives to the real ones."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": ENCODERS.seed, "world_id": 101,
              "init_id": 0, "cell": ENCODERS.kind, "source_csv_sha256": l12.PRIMARY.source_sha256}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        neural = readout == l12.TOKEN
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN,
                  "readout_fit_role": d0.PRETRAIN if neural else l24.l03.NOT_FITTED,
                  **({"checkpoint_epoch": 40} if neural else {}),
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def run(study, stage, cohort="alt-mean-clean", extra=()):
    """Exit status of one outcome stage on the files of study."""
    found = [stage, "--smoke", "--lineage-root", str(study.lineage), "--cache-root",
             str(study.cache), "--seal", str(study.seal), "--seal-sha256", study.seal_sha256]
    if stage != "hold":
        found += ["--hold-table", str(study.hold), "--hold-sha256", study.hold_sha256]
    if stage == "cache-alt":
        return po.main([*found, "--cohort", cohort, *WRITER])
    output = study.hold if stage == "hold" else study.alt
    return po.main([*found, "--output", str(output), *extra])


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def arms_of(table):
    """ARM rows by arm, endpoint, condition and policy."""
    return table[table["record"] == r0.ARM].set_index(ARM)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All stages of one smoke study, from the toy W101 reference to the W113 ALT table."""
    path = tmp_path_factory.mktemp("study")
    found = SimpleNamespace(
        lineage=path / "b03", cache=path / "fresh", seal=path / "seal.json",
        hold=path / "hold.csv", alt=path / "alt.csv", base=path / "base.csv")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        found.lineage.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=ENCODERS,
                         code_commit=COMMIT)
        roots = ["--smoke", "--lineage-root", str(found.lineage), "--cache-root", str(found.cache)]
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert pt.main(["seal", *roots, "--output", str(found.seal)]) == 0
        found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
        sealed = ["--seal", str(found.seal), "--seal-sha256", found.seal_sha256]
        for name in b03.PAIRS[HOLD]:
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER, *sealed]) == 0
        assert run(found, "hold") == 0
        found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        for name in b03.PAIRS[ALT]:
            assert run(found, "cache-alt", name) == 0
        assert run(found, "alt", extra=("--base-output", str(found.base))) == 0
        found.sealed, found.fits = pt.verify_seal(
            found.seal, found.cache, found.lineage, SMOKE, found.seal_sha256)
        yield found


def test_complete_primary_grid_names_both_worlds(study):
    """All 72 arms and 40 pairs in both tables, each with its worlds, states, bases and risks."""
    hold, alt, lineage = read(study.hold), read(study.alt), study.sealed.body["lineage"]
    assert [len(hold), len(alt)] == [72 + 40, 72 + 40 * 3]
    shared = {
        "schema": po.SCHEMA, "analysis": "PRIMARY_SYMMETRIC_RETURNS", "status": b03.COMPLETE,
        "encoder_source_world_id": 101, "return_generator_world_id": 113,
        "encoder_source_seed": e0.SEED, "return_generator_seed": e0.SEED,
        "encoder_lineage_sha256": risk._json_sha256(lineage), "seal_sha256": study.seal_sha256,
        "risk_equivalence": risk.NOT_ESTABLISHED,
        "outcome_source_sha256": e0._sha256(Path(po.__file__).read_bytes())}
    for table in (hold, alt):
        arms, contrasts = (table[table["record"] == kind] for kind in (r0.ARM, r0.CONTRAST))
        assert list(arms[ARM].itertuples(index=False, name=None)) == list(
            product(pc.ARMS, pc.ENDPOINTS, b01.STRATA, b06.POLICIES))
        assert list(dict.fromkeys(zip(contrasts["arm"], contrasts["reference_arm"]))) == [
            *((f"ODD_{view}8", f"RAW_{view}8") for view in b03.VIEWS), ("RAW_PCA4", "RAW_PCA8")]
        assert {name: set(table[name]) for name in shared} == {
            name: {value} for name, value in shared.items()}
        assert not {"seed", "world_id", "cell"} & set(table)
        for row in arms.itertuples():
            view = lineage["views"][row.view]
            assert row.state_sha256 == view["state_sha256"]
            assert row.regime_input == b06.POLICIES[row.policy]
            assert row.encoder_passes_per_raw_row == (2 if row.component == pc.ODD else 1)
            assert pd.isna(row.readout_sha256) == (row.view == risk.PCA)
            assert row.view == risk.PCA or row.readout_sha256 == view["readout_sha256"]
    target = d0.make_target(RETURNS, d0.MEAN, b01.KL)
    assert set(alt["target_sha256"]) == {risk._json_sha256(asdict(target))}
    assert hold["hold_csv_sha256"].isna().all()
    assert set(alt["hold_csv_sha256"]) == {study.hold_sha256}
    pd.testing.assert_series_equal(arms_of(hold)["hold_risk"], arms_of(alt)["hold_risk"])
    assert set(alt["base_csv_sha256"]) == {e0._sha256(study.base.read_bytes())}
    assert len(read(study.base)) == 9 * 2 * 2 * SIZES[ALT]


def test_tables_agree_with_a_direct_reading(study):
    """Cutoffs, risks, losses and paired base differences follow from the scores alone."""
    sealed = study.sealed
    for role, path in ((HOLD, study.hold), (ALT, study.alt)):
        table, values = read(path), {}
        arms, places = arms_of(table), tuple(zip(b01.STRATA, b03.PAIRS[role]))
        for (name, arm), (stratum, folder) in product(pc.ARMS.items(), places):
            codes = pc.arm_codes(name, LOAD(study.cache / folder)[arm.view])
            paths = b03.map_paths(study.fits[name], codes)
            scores = SCORE(kernels.DIAGONAL, study.fits[name], paths).reshape(-1, 2, 375)
            for endpoint, policy in pr.CUTS:
                regime = stratum if policy == b06.KNOWN else None
                boundary = sealed.cuts[name, endpoint, policy, regime].boundary
                crossed = scores[:, :2 if endpoint == ANY else 1] > boundary
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                useful, early = (first >= 126) & (first <= 250), (first > 0) & (first < 126)
                found = {r0.ALARM: (first > 0).any(axis=1).astype(float)}
                if role == ALT:
                    found = {r0.LOSS: np.where(useful, first - 125, 125).mean(axis=1),
                             r0.USEFUL: useful.mean(axis=1), r0.PREALARM: early.mean(axis=1)}
                values[name, endpoint, stratum, policy] = found
                row = arms.loc[(name, endpoint, stratum, policy)]
                clean = sealed.cuts[name, endpoint, b06.KNOWN, CLEAN].boundary
                assert (row["boundary"], row["cutoff_over_clean"]) == (boundary, boundary / clean)
                assert {metric: row[READING[metric]] for metric in found} == pytest.approx(
                    {metric: value.mean() for metric, value in found.items()})
        for row in table[table["record"] == r0.CONTRAST].itertuples():
            place, names = (row.endpoint, row.condition, row.policy), (row.arm, row.reference_arm)
            left, right = (values[(name, *place)][row.metric] for name in names)
            risks = [arms.loc[(name, *place)]["hold_risk"] for name in names]
            assert [row.hold_risk, row.reference_hold_risk] == risks
            assert row.n_pairs == SIZES[role]
            assert row.delta == pytest.approx((left - right).mean(), abs=1e-12)


def test_alt_rows_are_reflected_w113_mean_paths(study, monkeypatch):
    """Both conditions hold x and -x of the W113 target, and differ after the onset only."""
    manifests = pt.read_role(study.cache, ALT, SMOKE, study.sealed.body["lineage"])
    clean, scaled = manifests.values()
    target = d0.make_target(RETURNS, d0.MEAN, b01.KL)
    paths = [d0.sample_pair(RETURNS, target, replicate=4039000 + base)[1] for base in range(2)]
    rows = np.stack([[path, -path] for path in paths])
    prefix = array_sha256(np.ascontiguousarray(rows[:, :, :125]))
    assert clean["prefix_sha256"] == scaled["prefix_sha256"] == prefix
    assert clean["input_sha256"] == array_sha256(rows)
    rows[:, :, 125:, 48:] *= 2.0
    assert scaled["input_sha256"] == array_sha256(rows)
    codes = [LOAD(study.cache / name) for name in manifests]
    for view in b03.VIEWS:
        left, right = (part[view] for part in codes)
        np.testing.assert_array_equal(left[:, :, :125], right[:, :, :125])
        assert (left[:, :, 125] != right[:, :, 125]).any()
    po.replay_alt(SMOKE, manifests)
    monkeypatch.setattr(b01, "draw_base", lambda *args: DRAW(*args)[[0, 0]])
    with pytest.raises(ValueError, match="not the reflected pair"):
        po.replay_alt(SMOKE, manifests)


def test_an_invalid_path_stops_the_stage(study, monkeypatch):
    """One nonfinite score gives no first hits, so no table can count it."""
    def score(*args):
        """Fail the last tick of one path."""
        scores = SCORE(*args)
        scores[0, -1] = np.nan
        return scores
    monkeypatch.setattr(b03, "score", score)
    with pytest.raises(ValueError, match="needs finite scores"):
        po.audit(study.cache, HOLD, SMOKE, study.sealed, study.fits)


@pytest.fixture(scope="module")
def counted(study, tmp_path_factory):
    """A published HOLD table with alarms at every arm, from given first hits of four bases."""
    sealed, hits, path = study.sealed, {}, tmp_path_factory.mktemp("counted") / "hold.csv"
    manifests = {manifest["stratum"]: manifest for manifest in pt.read_role(
        study.cache, HOLD, SMOKE, sealed.body["lineage"]).values()}
    for name, endpoint, stratum, policy in pr.KEYS:
        found = np.array(HITS.get(name, HITS[pc.ARMS[name].component]))
        known, level = (pr.cut_of(sealed.cuts, name, endpoint, stratum, each).boundary
                        for each in (b06.KNOWN, policy))
        if level > known:
            found[1:] = -1
        hits[name, endpoint, stratum, policy] = found
    reflection = {(name, stratum): {
        "sign_scores": pr.EXACT if arm.component == pc.ODD else pr.UNCONSTRAINED,
        "largest_sign_gap": 0.0 if arm.component == pc.ODD else 1.0, "largest_score": 2.0}
        for (name, arm), stratum in product(pc.ARMS.items(), b01.STRATA)}
    e0.publish(po.build_table(HOLD, sealed, (manifests, hits, reflection)), path)
    return path


def accept(study, path):
    """HOLD risks of one table at its own file digest."""
    return po.read_hold(path, e0._sha256(path.read_bytes()), study.cache, SMOKE, study.sealed)


def test_signed_counts_give_the_risks_and_every_contrast(study, counted):
    """Both endpoints keep their own risk, and adverse, null and favorable differences stay."""
    risks, table = accept(study, counted), read(counted)
    assert tuple(risks) == pr.KEYS
    names = "RAW_JEPA8", "ODD_JEPA8", "RAW_PCA4"
    found = [[risks[name, endpoint, CLEAN, b06.KNOWN] for name in names]
             for endpoint in (ANY, PLUS)]
    assert found == [[0.75, 0.5, 1.0], [0.5, 0.5, 1.0]]
    rows = table[(table["record"] == r0.CONTRAST) & (table["policy"] == b06.KNOWN)]
    assert {place: set(part["delta"]) for place, part in rows.groupby("endpoint")} == {
        ANY: {-0.25, 0.25}, PLUS: {0.0, 0.5}}


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_is_refused(study, counted, tmp_path, message):
    """Another world, role, seal, code or cell and altered counts fail with a renewed digest."""
    path = tmp_path / "hold.csv"
    EDITS[message](read(counted)).to_csv(path, index=False)
    with pytest.raises(ValueError, match=f"^HOLD {message} "):
        accept(study, path)


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_cohort_is_refused(study, tmp_path, message):
    """The manifests and raw rows alone decide: no array exists here that could be opened."""
    role, lineage = HOLD if "hold" in message.lower() else ALT, study.sealed.body["lineage"]
    for name in b03.PAIRS[role]:
        manifest = json.loads((study.cache / name / b01.READY_FILE).read_text())
        if name.endswith("x2"):
            MANIFESTS[message](manifest)
        (tmp_path / name).mkdir()
        (tmp_path / name / b01.READY_FILE).write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=message):
        if role == ALT:
            po.load_role(tmp_path, role, SMOKE, lineage)
        po.read_hold(study.hold, study.hold_sha256, tmp_path, SMOKE, study.sealed)


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The study before ALT, with a record of every opened cohort, loaded view and ALT draw."""
    found = SimpleNamespace(**{
        **vars(study), "cache": tmp_path / "fresh", "hold": tmp_path / "hold.csv",
        "alt": tmp_path / "alt.csv", "opened": []})
    shutil.copytree(study.cache, found.cache, ignore=shutil.ignore_patterns("alt-*"))
    shutil.copy(study.hold, found.hold)
    monkeypatch.setattr(
        b01, "load_arrays", lambda path: found.opened.append(path.name) or LOAD(path))
    monkeypatch.setattr(l24, "load_views", lambda *args, device: found.opened.append("views"))
    for module in (b01, d0):
        monkeypatch.setattr(
            module, "sample_pair", lambda *args, **options: found.opened.append("draw"))
    return found


def refuse(closed, error, message, stages=STAGES[1:]):
    """No stage draws, opens or writes a final role."""
    for stage in stages:
        with pytest.raises(error, match=message):
            run(closed, stage)
    assert set(closed.opened) <= {"norm", *b03.PAIRS[d0.CAL]} and not closed.alt.exists()
    assert not [name for name in b03.PAIRS[ALT] if (closed.cache / name).exists()]


def test_alt_needs_the_exact_seal_and_published_hold(closed):
    """Another HOLD digest, an edited table, a missing one and another seal open nothing."""
    closed.hold_sha256 = "f" * 64
    refuse(closed, ValueError, "HOLD file sha256 is")
    table = read(closed.hold).assign(return_generator_world_id=101)
    table.to_csv(closed.hold, index=False)
    closed.hold_sha256 = e0._sha256(closed.hold.read_bytes())
    refuse(closed, ValueError, "HOLD return_generator_world_id agreement is")
    closed.hold.unlink()
    refuse(closed, FileNotFoundError, "hold.csv")
    closed.seal_sha256 = "f" * 64
    refuse(closed, ValueError, "published seal sha256 is", STAGES)
    assert not closed.hold.exists()


def test_no_hold_table_is_written_after_alt(study, tmp_path):
    """A HOLD table cannot follow an ALT cohort, and no published file is replaced."""
    late = SimpleNamespace(**{**vars(study), "hold": tmp_path / "hold.csv"})
    with pytest.raises(ValueError, match="ALT cohorts before the HOLD table is"):
        run(late, "hold")
    assert not late.hold.exists()
    for stage in STAGES:
        with pytest.raises(FileExistsError):
            run(study, stage)

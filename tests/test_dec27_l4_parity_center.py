"""Focused B-PARITY-3-C checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from dataclasses import replace
from functools import partial
from itertools import combinations, product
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
from experiments import dec27_l4_parity_center as ce
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec27_l4_parity_transfer_outcomes as po
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import JEPA, array_sha256

ENCODERS, RETURNS = (d0.make_world(e0.SEED, world_id) for world_id in (101, 113))
COMMIT, LOAD, SMOKE = "0123456789" * 4, b01.load_arrays, ce.SMOKE
NORM, CAL, HOLD, ALT, CLEAN = d0.NORM, d0.CAL, d0.HOLD, d0.ALT, d0.CLEAN
ANY, PLUS, CELL = pc.BASE_ANY, pc.PLUS, ["arm", "endpoint", "condition", "policy"]
JEPA_ARM, PCA_ARM = ce.ARMS
WRITER = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
          "--code-commit", COMMIT]
READING = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
           r0.PREALARM: "prealarm_rate"}
SCORED = {NORM, CAL}
# Stage, the file whose digest is wrong, the refusal and the primary roles read until then.
GATES = (
    ("cache", "primary_seal", "^published seal sha256 is", set()),
    ("seal", "primary_seal", "^published seal sha256 is", set()),
    ("hold", "primary_seal", "^published seal sha256 is", set()),
    ("hold", "seal", "^published sensitivity seal sha256 is", SCORED),
    ("hold", "primary_hold", "^HOLD file sha256 is", SCORED),
    ("alt", "seal", "^published sensitivity seal sha256 is", SCORED),
    ("alt", "primary_hold", "^HOLD file sha256 is", SCORED),
    ("alt", "hold", "^sensitivity HOLD file sha256 is", {*SCORED, HOLD}))
# Edit of the dedicated NORM manifest, by its refusal; no array is there to be opened.
CENTERS = {
    "role is": lambda found: found.update(role=CAL),
    "generator is": lambda found: found["generator"].update(world_id=101),
    "transfer is": lambda found: found["transfer"].update(encoder_lineage_sha256="other"),
    "views is": lambda found: found["views"][JEPA].update(state_sha256="other"),
    "raw input_sha256 is": lambda found: found.update(input_sha256="other")}
# Edit of the sensitivity seal whose digest is then renewed, by its refusal.
SEALS = {
    "primary_seal_sha256": lambda seal: seal.update(primary_seal_sha256="f" * 64),
    "center_cohort generator first": (
        lambda seal: seal["center_cohort"]["generator"].update(first=4009000)),
    f"transforms {JEPA_ARM} center_sha256": (
        lambda seal: seal["transforms"][JEPA_ARM].update(center_sha256="f" * 64)),
    f"reflection {PCA_ARM} {CLEAN} sign_scores": (
        lambda seal: seal["reflection"][PCA_ARM][CLEAN].update(sign_scores=pr.EXACT)),
    "cuts 0 cut boundary": lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9)}
# Edit of the sensitivity HOLD table whose digest is then renewed, by its refusal.
TABLES = {
    "columns": lambda table: table.drop(columns="n_active"),
    "rows": lambda table: table.drop(index=5),
    "hold_risk": lambda table: table.assign(hold_risk=table["hold_risk"] + 0.25),
    "boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    "center_sha256": lambda table: table.assign(center_sha256="f" * 64),
    "primary_seal_sha256": lambda table: table.assign(primary_seal_sha256="f" * 64)}
# First hits of four HOLD bases with fewer, more and as many alarms as the reference.
HITS = {
    JEPA_ARM: [[5, -1], [-1, -1], [-1, -1], [-1, -1]],
    PCA_ARM: [[5, 5], [7, 9], [-1, 3], [-1, -1]],
    **dict.fromkeys(ce.ARMS.values(), [[5, 5], [7, 7], [-1, -1], [-1, -1]])}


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


def run(study, stage):
    """Exit status of one stage on the files and digests of study."""
    found = [stage, "--smoke"]
    for name in ("lineage", "cache", "center"):
        found += [f"--{name}-root", getattr(study, name)]
    for flag in ce.FILES[stage]:
        name = flag.replace("-", "_")
        found += [f"--{flag}", getattr(study, name), f"--{flag}-sha256", study.digests[name]]
    found += WRITER if stage == "cache" else ["--output", getattr(study, stage)]
    return ce.main([str(part) for part in found])


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def tree(study):
    """Digest of every primary file."""
    files = [path for root in (study.lineage, study.cache) for path in root.rglob("*")
             if path.is_file()]
    return {path: e0._sha256(path.read_bytes())
            for path in (*files, study.primary_seal, study.primary_hold)}


def direct_scores(study, name, folder):
    """(base, sign, tick) scores of one arm from the definition of its codes."""
    codes = LOAD(study.cache / folder)[pc.ARMS[ce.ARMS.get(name, name)].view]
    half, reference = (codes[:, 0] - codes[:, 1]) / 2.0, study.verified.fits[name].reference
    paths = (np.stack([half, -half], axis=1) - reference.center) / reference.scale
    return kernels.score_arm(
        kernels.DIAGONAL, paths.reshape(-1, 375, 8)).path.reshape(-1, 2, 375)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """The complete primary smoke study, then all four sensitivity stages and what each read."""
    path, opened, read_role = tmp_path_factory.mktemp("study"), [], pt.read_role
    found = SimpleNamespace(
        lineage=path / "b03", cache=path / "fresh", center=path / "center",
        primary_seal=path / "primary.json", primary_hold=path / "primary.csv",
        seal=path / "seal.json", hold=path / "hold.csv", alt=path / "alt.csv", digests={},
        opened=opened, read={})

    def record(root, role, *args):
        """Note the primary role and read it."""
        opened.append(role)
        return read_role(root, role, *args)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(pt, "read_role", record)
        for root in (found.lineage, found.cache, found.center):
            root.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=ENCODERS,
                         code_commit=COMMIT)
        roots = ["--smoke", "--lineage-root", str(found.lineage), "--cache-root", str(found.cache)]
        for name in ("norm", *b03.PAIRS[CAL]):
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert pt.main(["seal", *roots, "--output", str(found.primary_seal)]) == 0
        digest = json.loads(found.primary_seal.read_text())["seal_sha256"]
        sealed = ["--seal", str(found.primary_seal), "--seal-sha256", digest]
        for name in b03.PAIRS[HOLD]:
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER, *sealed]) == 0
        assert po.main(["hold", *roots, *sealed, "--output", str(found.primary_hold)]) == 0
        found.digests.update(primary_seal=digest,
                             primary_hold=e0._sha256(found.primary_hold.read_bytes()))
        table = ["--hold-table", str(found.primary_hold), "--hold-sha256",
                 found.digests["primary_hold"]]
        for name in b03.PAIRS[ALT]:
            assert po.main(["cache-alt", *roots, *sealed, *table, "--cohort", name, *WRITER]) == 0
        found.before = tree(found)
        for stage in ce.FILES:
            opened.clear()
            assert run(found, stage) == 0
            found.read[stage] = list(dict.fromkeys(opened))
            if stage == "seal":
                found.digests["seal"] = json.loads(found.seal.read_text())["seal_sha256"]
            elif stage == "hold":
                found.digests["hold"] = e0._sha256(found.hold.read_bytes())
        primary, fits = pt.verify_seal(
            found.primary_seal, found.cache, found.lineage, SMOKE, digest)
        sealed, centered = ce.verify_seal(found.seal, found.digests["seal"], found.cache,
                                          found.center, SMOKE, primary, fits)
        found.verified = ce.Study(primary, sealed, {**fits, **centered},
                                  found.digests["primary_hold"])
        yield found


def test_production_is_the_locked_design():
    """32 dedicated keys that no other cohort uses, two arms and the primary calibration rule."""
    assert ce.KEYS[ce.PRIMARY] == (NORM, 4050000, 32)
    spans = [set(range(key.first, key.first + key.n_base)) for key in (
        *ce.KEYS.values(), *(key for plan in pt.KEYS.values() for key in plan.values()))]
    spans.append(set(range(4040000, 4040512)))
    assert not any(left & right for left, right in combinations(spans, 2))
    fixed, primary = ce.design(ce.PRIMARY), pt.design(ce.PRIMARY)
    assert (fixed["rank"], fixed["n_cal_bases"], fixed["alpha"]) == (25, 512, 0.05)
    assert fixed["arms"] == {JEPA_ARM: "ODD_JEPA8", PCA_ARM: "ODD_PCA8"}
    assert fixed["primary_design_sha256"] == risk._json_sha256(primary)
    assert fixed["roles"]["norm-center"] == [NORM, CLEAN, "NONE", NORM, 4050000, 32]
    assert {role for role, *_ in fixed["roles"].values()} == {NORM, CAL}


def test_the_center_is_the_positive_mean_of_the_dedicated_norm(study):
    """Raw rows of the separate keys give both centers; scales and columns stay as they were."""
    primary, sealed, fits, _ = study.verified
    paths = [d0.sample_rows(RETURNS, NORM, 375, replicate=4059000 + base) for base in range(4)]
    rows, cohort = np.concatenate(paths), sealed.body["center_cohort"]
    assert cohort["generator"] == {
        "seed": 20261225, "world_id": 113, "role": NORM, "first": 4059000, "n_base": 4}
    assert cohort["input_sha256"] == array_sha256(np.stack([[path, -path] for path in paths]))
    assert sealed.body["lineage"] == primary.body["lineage"]
    for name, reference in ce.ARMS.items():
        view, found = pc.ARMS[reference].view, sealed.body["transforms"][name]
        index = b03.VIEWS.index(view)
        odd = (toy_codes(index, rows) - toy_codes(index, -rows)) / 2.0
        fit, zero = (fits[arm].reference for arm in (name, reference))
        np.testing.assert_allclose(fit.center, odd.mean(axis=0), rtol=1e-9)
        assert fit.center.all() and not zero.center.any()
        np.testing.assert_array_equal(fit.scale, zero.scale)
        np.testing.assert_array_equal(fit.active, zero.active)
        assert [found[field] for field in ("center_fit_role", "center_orientation",
                                           "center_first_replicate", "center_n_base")] == [
            NORM, 1, 4059000, 4]
        assert found["center_sha256"] == array_sha256(fit.center)
        assert found["center_codes_sha256"] == cohort["codes_sha256"][view]
        assert found["view_state_sha256"] == primary.body["lineage"]["views"][view]["state_sha256"]
        expected = primary.body["transforms"][reference]["transform_sha256"]
        assert found["reference_transform_sha256"] == expected != found["transform_sha256"]
        # A center of exactly zero is the reference and no estimate.
        with pytest.raises(ValueError, match="not exactly zero"):
            ce.fit_center(name, np.zeros((4, 2, 375, 8)), fits[reference])


@pytest.mark.parametrize("message", CENTERS)
def test_a_foreign_center_cohort_is_refused(study, tmp_path, message):
    """The manifest and the raw rows alone decide: no array exists here that could be opened."""
    manifest = json.loads((study.center / ce.NAME / b01.READY_FILE).read_text())
    CENTERS[message](manifest)
    (tmp_path / ce.NAME).mkdir()
    (tmp_path / ce.NAME / b01.READY_FILE).write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=f"^norm-center {message}"):
        ce.read_center(tmp_path, SMOKE, study.verified.primary.body["lineage"])


def test_the_primary_norm_is_no_center(study, tmp_path):
    """The cohort that gives the scales cannot also give the center."""
    shutil.copytree(study.cache / "norm", tmp_path / ce.NAME)
    with pytest.raises(ValueError, match="^norm-center generator is"):
        ce.read_center(tmp_path, SMOKE, study.verified.primary.body["lineage"])


def test_each_arm_and_endpoint_has_its_own_cutoffs(study):
    """Twelve cutoffs equal a direct ranking of one value per CAL base."""
    cuts = study.verified.sealed.cuts
    assert len(cuts) == 2 * 2 * 3 and {cut.n_base for cut in cuts.values()} == {40}
    for name in ce.ARMS:
        maxima = [direct_scores(study, name, folder).max(axis=2) for folder in b03.PAIRS[CAL]]
        reads = {ANY: [part.max(axis=1) for part in maxima], PLUS: [part[:, 0] for part in maxima]}
        for endpoint, values in reads.items():
            known = [cuts[name, endpoint, b06.KNOWN, stratum].boundary for stratum in b01.STRATA]
            assert known == pytest.approx([np.sort(value)[38] for value in values], rel=1e-9)
            assert cuts[name, endpoint, b06.COMPOSITE, None].boundary == max(known)


def test_an_estimated_center_breaks_the_sign_scores(study):
    """The two signs differ as the centers c and -c do, and agree again around zero."""
    for name, reference in ce.ARMS.items():
        codes = LOAD(study.cache / "cal-x2")[pc.ARMS[reference].view][:2]
        fit, zero = (study.verified.fits[arm] for arm in (name, reference))
        mirrored = replace(fit, reference=replace(
            fit.reference, center=-fit.reference.center))
        (found, signs), (other, _), (_, exact) = (
            ce.scan(name, each, codes, ce._maxima) for each in (fit, mirrored, zero))
        np.testing.assert_allclose(found[:, 0], other[:, 1], rtol=1e-9)
        assert signs["sign_scores"] == ce.BROKEN
        assert signs["largest_sign_gap"] > 1e-6 * signs["largest_score"]
        assert exact["sign_scores"] in (pr.EXACT, pr.WITHIN_RTOL)
    for path in (study.hold, study.alt):
        table = read(path)
        arms = table[table["record"] == r0.ARM]
        estimated = arms["arm"].isin(list(ce.ARMS))
        assert set(arms.loc[estimated, "sign_scores"]) == {ce.BROKEN}
        assert set(arms.loc[~estimated, "sign_scores"]) <= {pr.EXACT, pr.WITHIN_RTOL}


def test_tables_follow_from_the_scores(study):
    """Risks, losses and paired differences of both roles, from the scores of all four arms."""
    cuts = {**study.verified.primary.cuts, **study.verified.sealed.cuts}
    for role, path, size in ((HOLD, study.hold, 32 + 16), (ALT, study.alt, 32 + 16 * 3)):
        table, values = read(path), {}
        arms = table[table["record"] == r0.ARM].set_index(CELL)
        assert len(table) == size and list(arms.index) == list(ce.CELLS)
        for name, (stratum, folder) in product(ce.NAMES, zip(b01.STRATA, b03.PAIRS[role])):
            scores = direct_scores(study, name, folder)
            for endpoint, policy in pr.CUTS:
                cut = cuts[name, endpoint, policy, stratum if policy == b06.KNOWN else None]
                crossed = scores[:, :2 if endpoint == ANY else 1] > cut.boundary
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                useful, early = (first >= 126) & (first <= 250), (first > 0) & (first < 126)
                found = {r0.ALARM: (first > 0).any(axis=1).astype(float)}
                if role == ALT:
                    found = {r0.LOSS: np.where(useful, first - 125, 125).mean(axis=1),
                             r0.USEFUL: useful.mean(axis=1), r0.PREALARM: early.mean(axis=1)}
                values[name, endpoint, stratum, policy] = found
                row = arms.loc[(name, endpoint, stratum, policy)]
                assert row["boundary"] == cut.boundary
                assert {metric: row[READING[metric]] for metric in found} == pytest.approx(
                    {metric: value.mean() for metric, value in found.items()})
        for row in table[table["record"] == r0.CONTRAST].itertuples():
            assert ce.ARMS[row.arm] == row.reference_arm
            place = row.endpoint, row.condition, row.policy
            names = row.arm, row.reference_arm
            left, right = (values[(name, *place)][row.metric] for name in names)
            assert row.delta == pytest.approx((left - right).mean(), abs=1e-12)
            assert [row.hold_risk, row.reference_hold_risk] == [
                arms.loc[(name, *place), "hold_risk"] for name in names]


def test_references_are_the_primary_rows(study):
    """The original fit, center, cutoff and risk stay, and the primary HOLD table decides."""
    fields = ["center", "transform_sha256", "boundary", "cutoff_over_clean", "hold_risk",
              "largest_sign_gap"]
    tables = [read(path) for path in (study.hold, study.primary_hold)]
    ours, primary = (table[(table["record"] == r0.ARM) & table["arm"].isin(list(ce.ARMS.values()))]
                     .set_index(CELL)[fields] for table in tables)
    pd.testing.assert_frame_equal(ours, primary)
    risks = {("ODD_PCA8", PLUS, CLEAN, b06.COMPOSITE): 0.9}
    with pytest.raises(ValueError, match="^primary HOLD risk of ODD_PCA8"):
        ce.hold(study.cache, SMOKE, study.verified, risks)


def test_fewer_equal_and_more_alarms_all_stay(study, monkeypatch):
    """Favorable, null and adverse differences keep their rows, and so does sign discordance."""
    manifests = {found["stratum"]: found for found in pt.read_role(
        study.cache, HOLD, SMOKE, study.verified.primary.body["lineage"]).values()}
    signs = {key: {"sign_scores": "GIVEN"} for key in product(ce.NAMES, b01.STRATA)}
    hits = {cell: np.array(HITS[cell[0]]) for cell in ce.CELLS}
    monkeypatch.setattr(ce, "audit", lambda *args: (manifests, hits, signs))
    table = ce.evaluate(study.cache, HOLD, SMOKE, study.verified)[0]
    rows = table[table["record"] == r0.CONTRAST].groupby(["arm", "endpoint"])
    assert {place: set(part["delta"]) for place, part in rows} == {
        (JEPA_ARM, ANY): {-0.25}, (JEPA_ARM, PLUS): {-0.25},
        (PCA_ARM, ANY): {0.25}, (PCA_ARM, PLUS): {0.0}}
    assert set(rows.get_group((PCA_ARM, PLUS))["interval"]) == {"DEGENERATE_NO_INTERVAL"}
    arms = table[(table["record"] == r0.ARM) & (table["endpoint"] == ANY)]
    assert {name: set(part["n_sign_discordant"]) for name, part in arms.groupby("arm")} == {
        JEPA_ARM: {1}, PCA_ARM: {2}, "ODD_JEPA8": {0}, "ODD_PCA8": {0}}


def test_fit_and_cal_exclude_the_final_roles(study, tmp_path):
    """Each stage reads its declared roles, and a later role can be absent without any change."""
    assert study.read == {"cache": [], "seal": [NORM, CAL], "hold": [NORM, CAL, HOLD],
                          "alt": [NORM, CAL, HOLD, ALT]}
    for stage, absent in (("seal", ("hold-*", "alt-*")), ("hold", ("alt-*",))):
        root, output = tmp_path / stage, tmp_path / getattr(study, stage).name
        shutil.copytree(study.cache, root, ignore=shutil.ignore_patterns(*absent))
        again = SimpleNamespace(**{**vars(study), "cache": root, stage: output})
        assert run(again, stage) == 0
        assert output.read_bytes() == getattr(study, stage).read_bytes()


@pytest.mark.parametrize("stage, name, message, roles", GATES)
def test_every_gate_needs_the_exact_digest(study, tmp_path, stage, name, message, roles):
    """A wrong digest stops the stage before the next role is read, and nothing is written."""
    changed = {"digests": {**study.digests, name: "f" * 64}}
    changed["center" if stage == "cache" else stage] = (
        tmp_path if stage == "cache" else tmp_path / getattr(study, stage).name)
    study.opened.clear()
    with pytest.raises(ValueError, match=message):
        run(SimpleNamespace(**{**vars(study), **changed}), stage)
    assert set(study.opened) == roles and not list(tmp_path.iterdir())


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_is_refused(study, tmp_path, message):
    """A renewed digest does not help, as NORM and CAL give the whole seal again."""
    seal, path = json.loads(study.seal.read_text()), tmp_path / "seal.json"
    del seal["seal_sha256"]
    SEALS[message](seal)
    seal["seal_sha256"] = risk._json_sha256(seal)
    path.write_text(json.dumps(seal))
    primary, _, fits, _ = study.verified
    with pytest.raises(ValueError, match=f"^sensitivity seal {message} is"):
        ce.verify_seal(path, seal["seal_sha256"], study.cache, study.center, SMOKE, primary, fits)


@pytest.mark.parametrize("message", TABLES)
def test_a_changed_hold_table_is_refused(study, tmp_path, message):
    """A renewed digest does not help, as HOLD gives the whole table again."""
    path, expected = tmp_path / "hold.csv", read(study.hold)
    ce.check_hold(study.hold, study.digests["hold"], expected)
    TABLES[message](expected).to_csv(path, index=False)
    with pytest.raises(ValueError, match=f"^sensitivity HOLD {message} "):
        ce.check_hold(path, e0._sha256(path.read_bytes()), expected)


def test_an_all_zero_risk_column_keeps_its_published_form(study, tmp_path):
    """Paths scored again without an alarm agree with their own file; a changed risk does not."""
    primary, sealed = (part._replace(cuts={
        place: replace(cut, boundary=1e6 * cut.boundary) for place, cut in part.cuts.items()})
        for part in (study.verified.primary, study.verified.sealed))
    silent = study.verified._replace(primary=primary, sealed=sealed)
    (table, risks), (again, _) = (ce.hold(study.cache, SMOKE, silent, {}) for _ in range(2))
    path = tmp_path / "hold.csv"
    digest = e0.publish(table, path)
    # The writer drops the point of 0.0, so pandas reads the float risks back as integers.
    assert set(risks.values()) == {0.0} and table["hold_risk"].dtype.kind == "f"
    assert read(path)["hold_risk"].dtype.kind == "i"
    ce.check_hold(path, digest, again)
    for value in (0.25, 1.0):
        changed = tmp_path / f"{value}.csv"
        renewed = e0.publish(
            table.assign(hold_risk=table["hold_risk"].where(table.index != 5, value)), changed)
        with pytest.raises(ValueError, match="^sensitivity HOLD hold_risk agreement is False"):
            ce.check_hold(changed, renewed, again)
        with pytest.raises(ValueError, match="^sensitivity HOLD file sha256 is"):
            ce.check_hold(changed, digest, again)


def test_primary_files_stay_and_nothing_is_replaced(study):
    """The four stages change no primary file, and a second run writes nothing."""
    assert tree(study) == study.before
    for stage in ce.FILES:
        with pytest.raises(FileExistsError):
            run(study, stage)

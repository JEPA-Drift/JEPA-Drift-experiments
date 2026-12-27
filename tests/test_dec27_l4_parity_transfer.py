"""Focused B-PARITY-3-K checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from dataclasses import replace
from functools import partial
from itertools import combinations
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import JEPA, array_sha256

ENCODERS, RETURNS = (d0.make_world(e0.SEED, world_id) for world_id in (101, 113))
COMMIT, SCORE, DRAW = "0123456789" * 4, b03.score, b01.draw_base
SMOKE, CLEAN, SCALED, PCA = pt.SMOKE, d0.CLEAN, d0.PRIVATE_SCALE_X2, risk.PCA
ANY, PLUS = pc.BASE_ANY, pc.PLUS
MANIFESTS = {
    "cal-x2 role is": lambda found: found.update(role=d0.NORM),
    "cal-x2 generator is": lambda found: found["generator"].update(world_id=101),
    "cal-x2 base_range is": lambda found: found.update(base_range=[3819000, 3819040]),
    "cal-x2 interface is": lambda found: found["interface"].update(availability="NEXT_ROW"),
    "cal-x2 transfer is": lambda found: found["transfer"].update(encoder_lineage_sha256="other"),
    "cal-x2 source is": lambda found: found["source"].update(manifest_sha256="other"),
    "cal-x2 views is": lambda found: found["views"][JEPA].update(state_sha256="other"),
    "CAL pair prefix_sha256 is": lambda found: found.update(prefix_sha256="other"),
    "CAL pair PCA prefix_codes_sha256 is": lambda found: (
        found["views"][PCA].update(prefix_codes_sha256="other"))}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views(epoch=40, **changed):
    """Four toy views with the W101 identity that L24 gives to the real ones."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": ENCODERS.seed, "world_id": 101,
              "init_id": 0, "cell": ENCODERS.kind,
              "source_csv_sha256": l12.PRIMARY.source_sha256, **changed}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        neural = readout == l12.TOKEN
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN,
                  "readout_fit_role": d0.PRETRAIN if neural else l24.l03.NOT_FITTED,
                  **({"checkpoint_epoch": epoch} if neural else {}),
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def edit(arm, **fields):
    """The toy views with some changed fields of one of them."""
    views = toy_views()
    views[arm] = replace(views[arm], fields=MappingProxyType({**views[arm].fields, **fields}))
    return views


def rescale(seal):
    """Double both regime cutoffs of one odd arm, with every dependent row kept consistent."""
    composites = {
        (row["arm"], row["endpoint"]): pt.composite(row["cut"]["stratum_boundaries"], SMOKE)
        for row in seal["cuts"] if row["policy"] == b06.COMPOSITE}
    arm = "ODD_JEPA8", PLUS
    levels = composites[arm].stratum_boundaries
    composites[arm] = pt.composite({name: 2.0 * level for name, level in levels.items()}, SMOKE)
    seal["cuts"] = pc.cut_rows(composites)


FOREIGN = (
    ("loaded source is", lambda: toy_views(recipe_sha256="other")),
    ("source world is", lambda: toy_views(world_id=113)),
    ("loaded views is", lambda: toy_views(epoch=39)),
    ("loaded views is", lambda: edit(PCA, state_sha256="other")),
    ("loaded views is", lambda: edit(JEPA, readout_sha256="other")),
    ("must be a FrozenView", lambda: {**toy_views(), JEPA: lambda rows: rows[:, :8]}))
# Change of a seal, and whether its digest is renewed.
SEALS = {
    "seal sha256 is": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False),
    "seal worlds is": (
        lambda seal: seal["design"]["worlds"]["encoder_source"].update(world_id=113), True),
    "seal roles is": (lambda seal: seal["design"]["roles"].update({"cal-x2": []}), True),
    "seal sources is": (lambda seal: seal["design"].update(sources={}), True),
    "seal arms is": (lambda seal: seal.update(cuts=seal["cuts"][:51]), True),
    "seal cuts is": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True),
    "sealed lineage is": (
        lambda seal: seal["lineage"]["views"][JEPA].update(state_sha256="other"), True),
    "sealed transforms is": (
        lambda seal: seal["transforms"]["ODD_JEPA8"].update(center="NORM_MEAN"), True),
    "sealed cal is": (lambda seal: seal["cal"][CLEAN].update(input_sha256="other"), True),
    "sealed ODD_JEPA8 ORIENTATION_PLUS cutoffs differ": (rescale, True)}


def direct_codes(codes, odd, width):
    """Codes of one arm from its definition alone."""
    codes = np.array(codes[..., :width])
    half = (codes[:, 0] - codes[:, 1]) / 2.0
    return np.stack([half, -half], axis=1) if odd else codes


def run(study, stage, *extra, root=None, scope=("--smoke",)):
    """Exit status of one stage."""
    return pt.main([stage, *scope, "--lineage-root", str(study.lineage), "--cache-root",
                    str(root or study.cache), *map(str, extra)])


def cache(study, name, *extra, **options):
    """Exit status of the cache stage for one cohort."""
    return run(study, "cache", "--cohort", name, "--source-csv", "l05.csv", "--checkpoint-dir",
               "l13", "--device", "cuda:0", "--code-commit", COMMIT, *extra, **options)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Toy W101 reference, smoke W113 NORM and CAL, and their seal, with every scoring call."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(lineage=path / "b03", cache=path / "fresh", seal=path / "seal.json")

    def score(detector, fit, paths):
        """Record the detector and the number of paths, and score them."""
        scored.append((detector, len(paths)))
        return SCORE(detector, fit, paths)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        found.lineage.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm",
                         world=ENCODERS, code_commit=COMMIT)
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert cache(found, name) == 0
        assert run(found, "seal", "--output", found.seal) == 0
        found.scored = list(scored)
        found.digest = json.loads(found.seal.read_text())["seal_sha256"]
        yield found


def test_production_is_the_locked_design():
    """Locked W113 keys that nothing else uses, and every other choice of B-PARITY-2-K."""
    assert pt.KEYS[pt.PRIMARY] == {
        "NORM": ("NORM", 4000000, 32), "CAL": ("CAL", 4010000, 512),
        "HOLD": ("HOLD", 4020000, 1024), "ALT": ("ALT", 4030000, 128)}
    plans = *pt.KEYS.values(), *pc.KEYS.values(), b01.KEYS, b06.KEYS
    spans = [set(range(key.first, key.first + key.n_base))
             for plan in plans for key in plan.values()]
    # The asymmetric null and the estimated center of the outcome extension.
    spans += [set(range(4040000, 4040512)), set(range(4050000, 4050032))]
    assert not any(left & right for left, right in combinations(spans, 2))
    assert e0.SEED == 20261225 and l12.PRIMARY.screen.profile.recipe.epochs == pt.EPOCH == 40
    fixed, original = pt.design(pt.PRIMARY), pc.design(pc.PRIMARY)
    assert [world["world_id"] for world in fixed["worlds"].values()] == [101, 113]
    assert (len(fixed["arms"]), fixed["rank"], fixed["n_cal_bases"]) == (9, 25, 512)
    assert {name for name in fixed if fixed[name] != original.get(name)} == {
        "schema", "design", "worlds", "checkpoint_epoch", "asymmetric_null", "roles", "sources"}


def test_a_transfer_keeps_both_worlds_apart(study, tmp_path):
    """B01 still refuses the pair, and the new manifest holds a W101 fit and W113 returns."""
    with pytest.raises(ValueError, match="source world is"):
        b01.write_cohort(toy_views(), pt.COHORTS[SMOKE]["norm"], tmp_path / "norm",
                         world=RETURNS, code_commit=COMMIT)
    assert not (tmp_path / "norm").exists()
    reference = b03.read_manifest(study.lineage, "norm")
    manifest = json.loads((study.cache / "norm" / b01.READY_FILE).read_text())
    assert sorted(manifest) == sorted((*reference, "transfer"))
    assert b03.lineage(manifest) == b03.lineage(reference)
    assert manifest["source"]["world_id"] == 101
    assert manifest["generator"] == {
        "seed": 20261225, "world_id": 113, "role": "NORM", "first": 4009000, "n_base": 4}
    paths = [d0.sample_rows(RETURNS, d0.NORM, 375, replicate=4009000 + base) for base in range(4)]
    rows = np.stack([[path, -path] for path in paths])
    assert manifest["input_sha256"] == array_sha256(rows)
    assert manifest["prefix_sha256"] == array_sha256(np.ascontiguousarray(rows[:, :, :125]))
    arrays = b01.load_arrays(study.cache / "norm")
    for index, view in enumerate(b03.VIEWS):
        expected = toy_codes(index, rows.reshape(-1, 64)).reshape(4, 2, 375, 8)
        np.testing.assert_allclose(arrays[view], expected, rtol=1e-12)
    with pytest.raises(ValueError, match="norm fields is"):
        pc.read_manifest(study.cache, "norm", SMOKE, reference)


@pytest.mark.parametrize("message, load", FOREIGN)
def test_foreign_encoders_write_nothing(study, tmp_path, monkeypatch, message, load):
    """Another source, world, epoch, state, readout or type stops before a directory exists."""
    monkeypatch.setattr(l24, "load_views", lambda *args, device: load())
    with pytest.raises(ValueError, match=message):
        cache(study, "norm", root=tmp_path)
    assert not list(tmp_path.iterdir())


def test_a_foreign_reference_is_refused(study, tmp_path):
    """The reference must be the W101 NORM cohort of the pinned fit table at epoch 40."""
    changes = {
        "norm generator is": lambda found: found["generator"].update(world_id=113),
        "lineage source_csv_sha256 is": (
            lambda found: found["source"].update(source_csv_sha256="other")),
        "lineage JEPA checkpoint_epoch is": (
            lambda found: found["views"][JEPA].update(checkpoint_epoch=39))}
    ready = tmp_path / "norm" / b01.READY_FILE
    ready.parent.mkdir()
    for message, change in changes.items():
        manifest = json.loads((study.lineage / "norm" / b01.READY_FILE).read_text())
        change(manifest)
        ready.write_text(json.dumps(manifest))
        with pytest.raises(ValueError, match=message):
            pt.read_lineage(tmp_path)


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_manifest_is_refused(study, tmp_path, message):
    """The manifests alone decide: no array exists here, so opening one would fail otherwise."""
    for name in b03.PAIRS[d0.CAL]:
        manifest = json.loads((study.cache / name / b01.READY_FILE).read_text())
        if name == "cal-x2":
            MANIFESTS[message](manifest)
        (tmp_path / name).mkdir()
        (tmp_path / name / b01.READY_FILE).write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=message):
        pt.read_role(tmp_path, d0.CAL, SMOKE, pt.read_lineage(study.lineage))


def test_pairs_reflect_exactly_and_share_their_prefix(study, monkeypatch):
    """Regimes differ from tick 126 only, and odd arms score both signs alike around zero."""
    clean, scaled = (b01.load_arrays(study.cache / name) for name in b03.PAIRS[d0.CAL])
    for view in b03.VIEWS:
        np.testing.assert_array_equal(clean[view][:, :, :125], scaled[view][:, :, :125])
        assert (clean[view][:, :, 125] != scaled[view][:, :, 125]).any()
    sealed, fits = pt.verify_seal(study.seal, study.cache, study.lineage, SMOKE, study.digest)
    for name in (name for name, arm in pc.ARMS.items() if arm.component == pc.ODD):
        assert sealed.body["transforms"][name]["center"].startswith("KNOWN_ZERO")
        assert not fits[name].reference.center.any()
        paths = b03.map_paths(fits[name], pc.arm_codes(name, scaled[pc.ARMS[name].view][:2]))
        np.testing.assert_array_equal(paths[1::2], -paths[::2])
        paired, single = (sealed.cuts[name, endpoint, b06.COMPOSITE, None].boundary
                          for endpoint in (ANY, PLUS))
        assert paired == pytest.approx(single, rel=1e-9)
    raw = sealed.body["reflection"]["RAW_JEPA8"][SCALED]
    assert raw["largest_sign_gap"] > 1e-3 * raw["largest_score"]
    manifests = pt.read_role(study.cache, d0.CAL, SMOKE, sealed.body["lineage"])
    monkeypatch.setattr(b01, "draw_base", lambda *args: DRAW(*args)[[0, 0]])
    with pytest.raises(ValueError, match="not the reflected pair"):
        pt.replay(SMOKE, manifests)


def test_cutoffs_rank_one_value_per_base(study, capsys):
    """54 cutoffs from 40 bases per regime, equal to a direct ranking at each endpoint."""
    assert {detector for detector, _ in study.scored} == {kernels.DIAGONAL}
    # One pass for the seal and one for its verification.
    assert sum(count for _, count in study.scored) == 2 * 9 * 2 * 2 * 40
    assert run(study, "verify", "--seal", study.seal, "--seal-sha256", study.digest) == 0
    assert len(capsys.readouterr().out.splitlines()) == 9 * 2 + 2
    sealed = pt.read_seal(study.seal, SMOKE)
    assert len(sealed.cuts) == len(sealed.body["cuts"]) == 9 * 2 * 3
    assert {(row["rank"], row["cut"]["n_base"]) for row in sealed.body["cuts"]} == {(2, 40)}
    assert str(study.cache.parent) not in study.seal.read_text()
    norm, *cal = (b01.load_arrays(study.cache / name) for name in ("norm", *b03.PAIRS[d0.CAL]))
    for name, (view, component, width) in pc.ARMS.items():
        odd = component == pc.ODD
        rows, *paths = (direct_codes(arrays[view], odd, width) for arrays in (norm, *cal))
        rows = rows.reshape(-1, width)
        center, scale = 0.0 if odd else rows.mean(axis=0), rows.std(axis=0)
        maxima = [kernels.score_arm(
            kernels.DIAGONAL, ((part - center) / scale).reshape(80, 375, width)
            ).path.max(axis=1).reshape(40, 2) for part in paths]
        reads = {ANY: [part.max(axis=1) for part in maxima], PLUS: [part[:, 0] for part in maxima]}
        for endpoint, values in reads.items():
            known = [sealed.cuts[name, endpoint, b06.KNOWN, stratum].boundary
                     for stratum in b01.STRATA]
            assert known == pytest.approx([np.sort(value)[38] for value in values], rel=1e-9)
            assert sealed.cuts[name, endpoint, b06.COMPOSITE, None].boundary == max(known)


def test_hold_needs_the_exact_published_digest(study, tmp_path, monkeypatch):
    """Every refusal comes before the views load and leaves no directory; ALT has no way in."""
    seal, loads = ("--seal", study.seal), []
    full, smoke = (*seal, "--seal-sha256", study.digest), ("--smoke",)
    refused = (
        ("hold-clean", (), smoke, "HOLD needs"), ("hold-x2", seal, smoke, "HOLD needs"),
        ("hold-clean", (*seal, "--seal-sha256", "0" * 64), smoke, "published seal sha256 is"),
        ("hold-clean", full, (), "seal profile is"), ("cal-clean", full, smoke, "must precede"),
        ("alt-mean-clean", full, smoke, "ALT is closed"))
    monkeypatch.setattr(l24, "load_views", lambda *args, device: loads.append(args))
    for name, extra, scope, message in refused:
        with pytest.raises(ValueError, match=message):
            cache(study, name, *extra, root=tmp_path, scope=scope)
    with pytest.raises(SystemExit):
        cache(study, "hold-clean", *full, root=study.lineage)
    assert not loads and not list(tmp_path.iterdir())


def test_hold_opens_with_the_seal_and_ends_calibration(study, tmp_path):
    """Both HOLD regimes are W113 rows, the seal still verifies, and NORM, CAL and ALT close."""
    root, lineage = tmp_path / "root", pt.read_lineage(study.lineage)
    full = "--seal", study.seal, "--seal-sha256", study.digest
    shutil.copytree(study.cache, root)
    for name in b03.PAIRS[d0.HOLD]:
        assert cache(study, name, *full, root=root) == 0
    for found in pt.load_role(root, d0.HOLD, SMOKE, lineage).values():
        assert found.manifest["generator"]["world_id"] == 113
        assert found.manifest["base_range"] == [4029000, 4029004]
    assert run(study, "verify", *full, root=root) == 0
    with pytest.raises(ValueError, match="ALT is closed"):
        cache(study, "alt-mean-x2", *full, root=root)
    with pytest.raises(ValueError, match="final cohorts before the seal is"):
        pt.make_seal(root, study.lineage, SMOKE)
    shutil.rmtree(root / "cal-x2")
    with pytest.raises(ValueError, match="final cohorts before the seal is"):
        cache(study, "cal-x2", root=root)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(study, tmp_path, message):
    """A renewed digest does not help: content, choices, cohorts and cutoffs are all checked."""
    change, renewed = SEALS[message]
    seal, path = json.loads(study.seal.read_text()), tmp_path / "seal.json"
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    path.write_text(json.dumps(seal))
    with pytest.raises(ValueError, match=message):
        cache(study, "hold-clean", "--seal", path, "--seal-sha256", seal["seal_sha256"])
    assert not (study.cache / "hold-clean").exists()


def test_a_failed_encoding_leaves_no_ready_cohort(study, tmp_path):
    """A view that fails on the last padded batch leaves a directory that no reader accepts."""
    views, lineage = toy_views(), pt.read_lineage(study.lineage)
    views[PCA] = replace(
        views[PCA], _encode=lambda rows: np.where(rows[-1:].any(), rows[:, :8], np.nan))
    with pytest.raises(ValueError, match="codes must be finite"):
        pt.write_cohort(views, pt.COHORTS[SMOKE]["norm"], tmp_path / "norm", lineage=lineage,
                        code_commit=COMMIT)
    with pytest.raises(FileNotFoundError):
        pt.read_role(tmp_path, d0.NORM, SMOKE, lineage)

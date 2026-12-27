"""Focused B-PARITY-2-K checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from itertools import combinations, product
from pathlib import Path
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
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0

WORLD, COMMIT, SCORE = d0.make_world(e0.SEED, 101), "0123456789" * 4, b03.score
LOAD, SMOKE, CLEAN, SCALED = b01.load_arrays, pc.SMOKE, d0.CLEAN, d0.PRIVATE_SCALE_X2
ANY, PLUS = pc.BASE_ANY, pc.PLUS
MANIFESTS = {
    "cal-x2 role": lambda found: found.update(role=d0.NORM),
    "cal-x2 generator": lambda found: found["generator"].update(first=3809000),
    "cal-x2 shape": lambda found: found.update(shape=[40, 2, 375, 7]),
    "cal-x2 source": lambda found: found["source"].update(manifest_sha256="other"),
    "cal-x2 views": lambda found: found["views"][risk.PCA].update(state_sha256="other"),
    "CAL pair prefix_sha256": lambda found: found.update(prefix_sha256="other")}
# Change of a seal, and whether its digest is renewed.
SEALS = {
    "seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False),
    "seal alpha": (lambda seal: seal["design"].update(alpha=0.025), True),
    "seal sources": (lambda seal: seal["design"].update(sources={}), True),
    "seal arms": (lambda seal: seal.update(cuts=seal["cuts"][:51]), True),
    "seal RAW_JEPA8 BASE_ANY composite": (
        lambda seal: seal["cuts"][2]["cut"].update(boundary=1e9), True),
    "seal cuts": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True),
    "sealed transforms": (
        lambda seal: seal["transforms"]["RAW_PCA4"].update(columns=[0, 1, 2, 4]), True),
    "sealed cal": (lambda seal: seal["cal"][CLEAN].update(input_sha256="other"), True)}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views(**changed):
    """Four toy views with the fields that B01 checks."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": WORLD.world_id,
              "init_id": 0, "cell": WORLD.kind, **changed}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def direct_codes(codes, odd, width):
    """Codes of one arm from its definition alone."""
    codes = np.array(codes[..., :width])
    half = (codes[:, 0] - codes[:, 1]) / 2.0
    return np.stack([half, -half], axis=1) if odd else codes


def drifting(rng, spread):
    """Paired codes of 40 bases whose even and odd drifts almost cancel for sign +1 only."""
    odd = spread * rng.standard_normal((40, 375, 8))
    even = 0.3 * rng.standard_normal((40, 375, 8))
    odd[:, 125:] -= 0.9
    even[:, 125:] += 1.0
    return np.stack([even + odd, even - odd], axis=1)


def cache(study, root, name, *extra):
    """Exit status of the cache stage for one cohort."""
    return pc.main([
        "cache", "--lineage-root", str(study.lineage), "--cache-root", str(root), "--cohort", name,
        "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
        "--code-commit", COMMIT, *extra])


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Smoke NORM, CAL pair and seal, with the scored paths and the opened directories."""
    path, scored, opened = tmp_path_factory.mktemp("study"), [], []
    found = SimpleNamespace(lineage=path / "b03", cache=path / "fresh", seal=path / "seal.json")

    def score(detector, fit, paths):
        """Record the detector and the number of paths, and score them."""
        scored.append((detector, len(paths)))
        return SCORE(detector, fit, paths)

    def load(directory):
        """Record the directory and open its arrays."""
        opened.append("/".join(Path(directory).parts[-2:]))
        return LOAD(directory)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        patch.setattr(b01, "load_arrays", load)
        found.lineage.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=WORLD,
                         code_commit=COMMIT)
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert cache(found, found.cache, name, "--smoke") == 0
        assert pc.main(["seal", "--smoke", "--lineage-root", str(found.lineage), "--cache-root",
                        str(found.cache), "--output", str(found.seal)]) == 0
        found.scored, found.opened = list(scored), list(opened)
        found.digest = json.loads(found.seal.read_text())["seal_sha256"]
        yield found


def test_roles_are_fresh_and_independent(study, tmp_path):
    """Locked keys that B01 and B06 never use, separate draws, and transforms from NORM alone."""
    assert pc.KEYS[pc.PRIMARY] == {
        "NORM": ("NORM", 3800000, 32), "CAL": ("CAL", 3810000, 512),
        "HOLD": ("HOLD", 3820000, 1024), "ALT": ("ALT", 3830000, 128)}
    keys = [*pc.KEYS[pc.PRIMARY].values(), *pc.KEYS[SMOKE].values(), *b01.KEYS.values(),
            *b06.KEYS.values()]
    spans = [set(range(key.first, key.first + key.n_base)) for key in keys]
    assert not any(left & right for left, right in combinations(spans, 2))
    norm, cal = (d0.sample_rows(WORLD, role, 4, replicate=3800000) for role in (d0.NORM, d0.CAL))
    assert (norm != cal).all()
    for fields in ((d0.ALT, CLEAN, d0.COVARIANCE), (d0.CAL, CLEAN, d0.MEAN),
                   (b01.DEV, CLEAN, b01.NO_TARGET)):
        with pytest.raises(ValueError, match="undeclared"):
            pc.Cohort(*fields)
    assert study.opened == ["fresh/norm", "fresh/cal-clean", "fresh/cal-x2", "fresh/norm"]
    shutil.copytree(study.cache / "norm", tmp_path / "norm")
    reference = b03.read_manifest(study.lineage, "norm")
    fields = pc.load_norm(tmp_path, SMOKE, reference)[1]
    assert fields["transforms"] == pc.read_seal(study.seal, SMOKE).body["transforms"]


def test_one_pass_fills_the_whole_grid(study, capsys):
    """Nine arms, two endpoints and three cutoffs from one scoring of every CAL path."""
    assert {detector for detector, _ in study.scored} == {kernels.DIAGONAL}
    assert sum(count for _, count in study.scored) == 9 * 2 * 2 * 40
    sealed = pc.read_seal(study.seal, SMOKE, study.digest)
    places = ((b06.KNOWN, CLEAN), (b06.KNOWN, SCALED), (b06.COMPOSITE, None))
    arms = list(product(pc.ARMS, pc.ENDPOINTS))
    assert list(sealed.cuts) == [(*arm, *place) for arm, place in product(arms, places)]
    assert len(pc.ARMS) == 9 and len(sealed.cuts) == len(sealed.body["cuts"]) == 54
    for row in sealed.body["cuts"]:
        assert (row["rank"], row["cut"]["n_base"], row["cut"]["rank_level"]) == (2, 40, 2 / 41)
        assert row["regime_access"] == b06.POLICIES[row["policy"]]
        clean = sealed.cuts[row["arm"], row["endpoint"], b06.KNOWN, CLEAN].boundary
        assert row["cutoff_over_clean"] == row["cut"]["boundary"] / clean
    fixed = sealed.body["design"]
    assert (fixed["n_cal_bases"], fixed["n_cal_signed_paths"], fixed["profile"]) == (40, 80, SMOKE)
    assert pc.design(pc.PRIMARY)["rank"] == 25
    assert str(study.cache) not in study.seal.read_text()
    pc.report(sealed)
    assert len(capsys.readouterr().out.splitlines()) == 9 * 2 + 1


def test_cutoffs_agree_with_a_direct_ranking(study):
    """Each endpoint repeats its own ranking of 40 bases per regime, then takes the larger one."""
    sealed = pc.read_seal(study.seal, SMOKE)
    norm, *cal = (LOAD(study.cache / name) for name in ("norm", *b03.PAIRS[d0.CAL]))
    for name, (view, component, width) in pc.ARMS.items():
        odd = component == pc.ODD
        rows, *paths = (direct_codes(arrays[view], odd, width) for arrays in (norm, *cal))
        rows = rows.reshape(-1, width)
        center, scale = 0.0 if odd else rows.mean(axis=0), rows.std(axis=0)
        found = []
        for part in paths:
            mapped = ((part - center) / scale).reshape(80, 375, width)
            maxima = kernels.score_arm(kernels.DIAGONAL, mapped).path.max(axis=1)
            found.append(maxima.reshape(40, 2))
        reads = {ANY: [part.max(axis=1) for part in found], PLUS: [part[:, 0] for part in found]}
        for endpoint, values in reads.items():
            levels = [np.sort(value)[38] for value in values]
            known = [sealed.cuts[name, endpoint, b06.KNOWN, stratum].boundary
                     for stratum in b01.STRATA]
            assert known == pytest.approx(levels, rel=1e-9)
            composite = sealed.cuts[name, endpoint, b06.COMPOSITE, None]
            assert composite.boundary == max(known)


def test_odd_codes_and_scores_are_invariant_under_reflection(study, monkeypatch):
    """Exact negatives survive the zero-centered scale, and both signs then score the same."""
    sealed, fits = pc.verify_seal(study.seal, study.cache, study.lineage, SMOKE, study.digest)
    arrays = LOAD(study.cache / "cal-x2")
    for name in (name for name, arm in pc.ARMS.items() if arm.component == pc.ODD):
        stored = arrays[pc.ARMS[name].view][:2]
        assert not fits[name].reference.center.any()
        paths = b03.map_paths(fits[name], pc.arm_codes(name, stored))
        np.testing.assert_array_equal(paths[1::2], -paths[::2])
        scores = SCORE(kernels.DIAGONAL, fits[name], paths)
        np.testing.assert_allclose(scores[1::2], scores[::2], rtol=1e-9, atol=1e-12)
        for witness in sealed.body["reflection"][name].values():
            assert witness["largest_sign_gap"] <= pc.REFLECTION_RTOL * witness["largest_score"]
    raw = sealed.body["reflection"]["RAW_JEPA8"][SCALED]
    assert raw["largest_sign_gap"] > 1e-3 * raw["largest_score"]
    monkeypatch.setattr(
        b03, "score", lambda *args: SCORE(*args) + np.arange(len(args[2]))[:, None])
    with pytest.raises(ValueError, match="differ between signs"):
        pc.scan("ODD_PCA8", fits["ODD_PCA8"], arrays[risk.PCA][:2])


def test_pca4_is_the_leading_part_of_the_frozen_basis(study):
    """Cutting PCA8 codes equals a projection on the first four loadings of the same fit."""
    family = l12.linear_family(d0.sample_rows(WORLD, d0.PRETRAIN, 512))
    encoder = family.views[l12.DIRECT, risk.PCA, 8].project.__self__
    short = l12.LinearEncoder(
        risk.PCA, 4, encoder.mean, encoder.gain, encoder.weights[:, :4].copy())
    rows = d0.sample_rows(WORLD, d0.DIAG, 750, replicate=3809000)
    codes = encoder.transform(rows).reshape(1, 2, 375, 8)
    found = pc.arm_codes("RAW_PCA4", codes)
    np.testing.assert_allclose(found.reshape(-1, 4), short.transform(rows), rtol=1e-9, atol=1e-12)
    np.testing.assert_array_equal(found, codes[..., :4])
    transforms = pc.read_seal(study.seal, SMOKE).body["transforms"]
    small, full = transforms["RAW_PCA4"], transforms["RAW_PCA8"]
    assert small["columns"] == [0, 1, 2, 3] and small["n_active"] == 4
    assert small["view_state_sha256"] == full["view_state_sha256"]


def test_an_odd_pair_has_one_boundary_where_a_raw_pair_has_two():
    """An even drift separates the raw endpoints, and both odd rankings give the same cutoff."""
    rng, bases, found = np.random.default_rng(5), np.arange(40), {}
    norm = rng.standard_normal((4, 2, 375, 8))
    cal = {CLEAN: drifting(rng, 1.0), SCALED: drifting(rng, 1.5)}
    for name in ("RAW_JEPA8", "ODD_JEPA8"):
        fit = pc.fit_arm(name, norm)
        maxima = {stratum: pc.scan(name, fit, codes)[0]
                  for stratum, codes in cal.items()}
        found[name] = pc.calibrate(maxima, bases)
    raw, odd = found.values()
    for stratum in b01.STRATA:
        paired, single = (raw[endpoint].stratum_boundaries[stratum] for endpoint in (ANY, PLUS))
        assert paired > 2.0 * single
        paired, single = (odd[endpoint].stratum_boundaries[stratum] for endpoint in (ANY, PLUS))
        assert paired == pytest.approx(single, rel=1e-9)
    ranks = np.arange(40.0)
    pairs = np.stack([ranks, ranks + 100.0], axis=1), np.stack([ranks, ranks], axis=1)
    raw, odd = (pc.calibrate({CLEAN: pair, SCALED: pair / 2.0}, bases) for pair in pairs)
    assert [raw[endpoint].boundary for endpoint in (ANY, PLUS)] == [138.0, 38.0]
    assert [odd[endpoint].boundary for endpoint in (ANY, PLUS)] == [38.0, 38.0]
    assert {cut.n_base for cut in (*raw.values(), *odd.values())} == {40}
    with pytest.raises(ValueError, match="one value per base"):
        pc.calibrate(dict.fromkeys(b01.STRATA, pairs[0]), np.arange(80))


def test_invalid_channels_fail_closed():
    """A constant column, an absent odd part, a wrong width and a nonfinite path all raise."""
    codes = np.random.default_rng(6).standard_normal((4, 2, 375, 8))
    constant, narrow, shared, broken = (codes.copy() for _ in range(4))
    constant[..., 2], narrow[..., 6] = 1.0, 1.0
    shared[:, 1, :, 6] = shared[:, 0, :, 6]
    broken[0, 1, 300, 2] = np.nan
    for name, part in (("RAW_PCA4", constant), ("RAW_PCA8", narrow), ("ODD_PCA8", shared)):
        with pytest.raises(ValueError, match="constant column"):
            pc.fit_arm(name, part)
    assert pc.fit_arm("RAW_PCA4", narrow).reference.active.tolist() == [True] * 4
    assert pc.fit_arm("RAW_PCA8", shared).reference.active.all()
    with pytest.raises(ValueError, match="codes, got"):
        pc.fit_arm("RAW_PCA8", codes[..., :7])
    for name in ("RAW_PCA8", "ODD_PCA8"):
        with pytest.raises(ValueError, match="must be finite"):
            pc.scan(name, pc.fit_arm(name, codes), broken)


def test_final_roles_stay_closed_without_the_published_seal(study, tmp_path, monkeypatch):
    """Every refusal comes before the views load and leaves no directory; ALT has no way in."""
    seal, loads = ("--seal", str(study.seal)), []
    full = (*seal, "--seal-sha256", study.digest)
    refused = (
        ("hold-clean", ("--smoke",), "HOLD needs"), ("hold-x2", ("--smoke", *seal), "HOLD needs"),
        ("hold-clean", ("--smoke", *seal, "--seal-sha256", "0" * 64), "published seal sha256 is"),
        ("hold-clean", full, "seal profile is"), ("cal-clean", ("--smoke", *full), "must precede"),
        ("alt-mean-clean", ("--smoke", *full), "ALT is closed"))
    with monkeypatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: loads.append(args))
        for name, extra, message in refused:
            with pytest.raises(ValueError, match=message):
                cache(study, tmp_path, name, *extra)
    assert not loads and not list(tmp_path.iterdir())
    with pytest.raises(SystemExit):
        cache(study, study.lineage, "hold-clean", "--smoke", *full)


def test_hold_opens_with_the_seal_and_ends_calibration(study, tmp_path, monkeypatch):
    """HOLD needs the sealed lineage, keeps four arrays, and then closes NORM, CAL and sealing."""
    root = tmp_path / "root"
    full = "--smoke", "--seal", str(study.seal), "--seal-sha256", study.digest
    shutil.copytree(study.cache, root)
    with monkeypatch.context() as patch:
        patch.setattr(
            l24, "load_views", lambda *args, device: toy_views(manifest_sha256="other"))
        with pytest.raises(ValueError, match="hold-clean source is"):
            cache(study, root, "hold-clean", *full)
    for name in b03.PAIRS[d0.HOLD]:
        assert cache(study, root, name, *full) == 0
    caches = pc.load_role(root, d0.HOLD, SMOKE, b03.read_manifest(study.lineage, "norm"))
    pc.replay(SMOKE, caches)
    assert caches[SCALED].manifest["base_range"] == [3829000, 3829004]
    files = {path.name for path in (root / "hold-x2").glob("*.npy")}
    assert files == {f"{view}.npy" for view in b03.VIEWS}
    clean = caches[CLEAN]
    forged = clean._replace(manifest={**clean.manifest, "input_sha256": "other"})
    with pytest.raises(ValueError, match="CLEAN raw input_sha256 is"):
        pc.replay(SMOKE, {**caches, CLEAN: forged})
    with pytest.raises(ValueError, match="final cohorts before the seal is"):
        pc.make_seal(root, study.lineage, SMOKE)
    shutil.rmtree(root / "cal-x2")
    with pytest.raises(ValueError, match="final cohorts before the seal is"):
        cache(study, root, "cal-x2", "--smoke")


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_manifest_is_refused(study, tmp_path, message):
    """The manifests alone decide: no array exists here, so opening one would fail otherwise."""
    for name in b03.PAIRS[d0.CAL]:
        manifest = json.loads((study.cache / name / b01.READY_FILE).read_text())
        if name == "cal-x2":
            MANIFESTS[message](manifest)
        (tmp_path / name).mkdir()
        (tmp_path / name / b01.READY_FILE).write_text(json.dumps(manifest))
    reference = b03.read_manifest(study.lineage, "norm")
    with pytest.raises(ValueError, match=f"{message} is"):
        pc.read_role(tmp_path, d0.CAL, SMOKE, reference)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(study, tmp_path, message):
    """Another content, choice, cutoff, transform or cohort is refused before HOLD is drawn."""
    change, renewed = SEALS[message]
    seal = json.loads(study.seal.read_text())
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    path = tmp_path / "seal.json"
    path.write_text(json.dumps(seal))
    with pytest.raises(ValueError, match=f"{message} is"):
        cache(study, study.cache, "hold-clean", "--smoke", "--seal", str(path),
              "--seal-sha256", seal["seal_sha256"])
    assert not (study.cache / "hold-clean").exists()

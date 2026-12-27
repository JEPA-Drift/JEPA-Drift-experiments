"""Focused B06-K checks on one reduced synthetic study; run `python -m pytest` from the root."""
import json
from functools import partial
from itertools import combinations, product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION

KEYS, B01_KEYS = dict(b06.KEYS), dict(b01.KEYS)
BYTES = sum(map(b06.cache_bytes, b06.COHORTS.values()))
SIZES = {d0.CAL: 40, d0.HOLD: 4, d0.ALT: 2}
WORLD, COMMIT, SCORE = d0.make_world(e0.SEED, 101), "0123456789" * 4, b03.score
MANIFESTS = {
    "cal-x2 role": lambda found: found.update(role=d0.HOLD),
    "cal-x2 stratum": lambda found: found.update(stratum=d0.CLEAN),
    "cal-x2 generator": lambda found: found["generator"].update(first=3300000),
    "cal-x2 base_range": lambda found: found.update(base_range=found["base_range"][::-1]),
    "cal-x2 signs": lambda found: found.update(signs=[-1, 1]),
    "cal-x2 shape": lambda found: found.update(shape=[40, 2, 375, 7]),
    "cal-x2 source": lambda found: found["source"].update(manifest_sha256="other"),
    "cal-x2 views": lambda found: found["views"]["JEPA"].update(state_sha256="other"),
    "CAL pair prefix_sha256": lambda found: found.update(prefix_sha256="other")}
# Change of a seal, and whether its digest is renewed.
SEALS = {
    "seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False),
    "seal alpha": (lambda seal: seal["design"].update(alpha=0.025), True),
    "seal views": (lambda seal: seal["design"]["views"].pop(), True),
    "seal sources": (lambda seal: seal["design"].update(sources={}), True),
    "seal CAL cohorts": (lambda seal: seal["cal"][d0.CLEAN].update(role=d0.HOLD), True),
    "seal arms": (lambda seal: seal.update(cuts=seal["cuts"][:27]), True),
    "seal JEPA MEAN_BANK composite": (
        lambda seal: seal["cuts"][2]["cut"].update(boundary=1e9), True),
    "seal policies": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True),
    "sealed transforms": (
        lambda seal: seal["transforms"]["JEPA"].update(transform_sha256="other"), True)}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(**changed):
    """Four distinct toy views with the fields that B01 checks."""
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


def cache(study, root, name, *extra):
    """Exit status of the cache stage for one cohort."""
    return b06.main([
        "cache", "--norm-root", str(study.norm), "--cache-root", str(root), "--cohort", name,
        "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
        "--code-commit", COMMIT, *extra])


def seal_stage(study):
    """Exit status of the seal stage."""
    return b06.main(["seal", "--norm-root", str(study.norm), "--cache-root", str(study.cache),
                     "--output", str(study.seal)])


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Reduced NORM, CAL pair and seal, with the number of paths in each scoring call."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(norm=path / "b03", cache=path / "b06", seal=path / "seal.json")

    def score(detector, fit, paths):
        """Count the paths and score them."""
        scored.append(len(paths))
        return SCORE(detector, fit, paths)

    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(b01.KEYS, d0.NORM, B01_KEYS[d0.NORM]._replace(n_base=4))
        for role, n_base in SIZES.items():
            patch.setitem(b06.KEYS, role, KEYS[role]._replace(n_base=n_base))
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        found.norm.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.norm / "norm", world=WORLD,
                         code_commit=COMMIT)
        for name in b03.PAIRS[d0.CAL]:
            assert cache(found, found.cache, name) == 0
        assert seal_stage(found) == 0
        found.scored = list(scored)
        yield found


def test_fresh_keys_and_cache_size():
    """Locked sizes at keys that B01 and B03 never use, within 3 GiB for all six cohorts."""
    assert KEYS == {"CAL": ("CAL", 3600000, 2048), "HOLD": ("HOLD", 3610000, 4096),
                    "ALT": ("ALT", 3620000, 256)}
    spans = [set(range(key.first, key.first + key.n_base))
             for key in (*KEYS.values(), *B01_KEYS.values())]
    assert not any(left & right for left, right in combinations(spans, 2))
    assert BYTES == 2457600000 < 3 * 2 ** 30
    for fields in ((d0.ALT, d0.CLEAN, d0.COVARIANCE), (d0.HOLD, d0.CLEAN, d0.MEAN),
                   (d0.NORM, d0.CLEAN, b01.NO_TARGET)):
        with pytest.raises(ValueError, match="undeclared"):
            b06.Cohort(*fields)


def test_every_view_has_both_policies(study, capsys):
    """The four B03 views in order, each with every detector and both policies in the seal."""
    assert b06.VIEWS == b03.VIEWS and len(set(b06.VIEWS)) == 4
    assert {JEPA, RECONSTRUCTION, risk.PCA} < set(b06.VIEWS)
    sealed = b06.read_seal(study.seal)
    assert sealed.body["design"]["views"] == list(b03.VIEWS)
    assert set(sealed.body["transforms"]) == set(b03.VIEWS)
    places = {(b06.KNOWN, d0.CLEAN), (b06.KNOWN, d0.PRIVATE_SCALE_X2), (b06.COMPOSITE, None)}
    assert set(sealed.cuts) == {
        (*arm, *place) for arm in product(b03.VIEWS, b03.DETECTORS) for place in places}
    b06.report(sealed)
    assert len(capsys.readouterr().out.splitlines()) == 4 * 3 + 1


def test_one_scoring_gives_both_policies(study):
    """Each detector scores a CAL path once, and both cutoffs agree with a direct ranking."""
    assert sum(study.scored) == 4 * len(b03.DETECTORS) * 2 * 2 * 40 == 1920
    sealed, fits = b06.verify_seal(study.seal, study.norm)
    assert len(sealed.cuts) == len(sealed.body["cuts"]) == 36
    assert {row["rank"] for row in sealed.body["cuts"]} == {2}
    for view in b03.VIEWS:
        fit = fits[view]
        paths = [b03.map_paths(fit, b01.load_arrays(study.cache / name)[view])
                 for name in b03.PAIRS[d0.CAL]]
        for detector in b03.DETECTORS:
            components = [np.sort(SCORE(detector, fit, rows).reshape(40, -1).max(axis=1))[38]
                          for rows in paths]
            known = [sealed.cuts[view, detector, b06.KNOWN, stratum] for stratum in b01.STRATA]
            composite, level = sealed.cuts[view, detector, b06.COMPOSITE, None], max(components)
            assert [cut.boundary for cut in known] == components
            assert composite.boundary == level
            assert composite.binding == tuple(
                stratum for stratum, value in zip(b01.STRATA, components) if value == level)
            assert {cut.rank_level for cut in (*known, composite)} == {2 / 41}
    with pytest.raises(FileExistsError):
        seal_stage(study)
    with pytest.raises(FileExistsError):
        cache(study, study.cache, "cal-clean")


def test_sign_pairs_ties_and_strict_crossing():
    """One maximum per base, no alarm at equality, and the larger regime cutoff binds."""
    ranks, bases = np.arange(40.0), np.arange(40)
    maxima = {d0.CLEAN: np.stack([np.full(40, -1.0), ranks], axis=1),
              d0.PRIVATE_SCALE_X2: np.stack([np.minimum(ranks, 30.0), -ranks], axis=1)}
    composite = b06.calibrate(maxima, bases)
    assert (composite.binding, composite.rank_level) == ((d0.CLEAN,), 2 / 41)
    scores = np.array([[30.0, 30.5, 38.0, 38.5], [30.0, 30.0, 30.0, 30.0]])
    expected = {(b06.KNOWN, d0.CLEAN): (38.0, [4, -1]),
                (b06.KNOWN, d0.PRIVATE_SCALE_X2): (30.0, [2, -1]),
                (b06.COMPOSITE, None): (38.0, [4, -1])}
    assert {place: (cut.boundary, monitor.first_alarms(scores, cut).tolist())
            for place, cut in b06.policies(composite).items()} == expected
    swapped = {stratum: np.where(ranks[:, None] % 2, values[:, ::-1], values)
               for stratum, values in maxima.items()}
    assert b06.calibrate(swapped, bases) == composite
    tied = b06.calibrate(dict.fromkeys(b01.STRATA, maxima[d0.CLEAN]), bases)
    assert tied.binding == b01.STRATA


def test_final_roles_follow_the_seal(study, tmp_path, monkeypatch):
    """HOLD needs the seal and its lineage, ALT stays closed, and HOLD ends the sealing."""
    seal = "--seal", str(study.seal)
    refused = (("hold-clean", (), "HOLD needs"), ("cal-clean", seal, "CAL must precede"),
               ("alt-mean-clean", seal, "ALT is closed"))
    for name, extra, message in refused:
        with pytest.raises(ValueError, match=message):
            cache(study, tmp_path, name, *extra)
    with monkeypatch.context() as patch:
        patch.setattr(
            l24, "load_views", lambda *args, device: toy_views(manifest_sha256="other"))
        with pytest.raises(ValueError, match="hold-clean source is"):
            cache(study, tmp_path, "hold-clean", *seal)
    with pytest.raises(SystemExit):
        cache(study, study.norm, "hold-clean", *seal)
    assert not list(tmp_path.iterdir())
    assert cache(study, tmp_path, "hold-clean", *seal) == 0
    norm = b03.read_manifest(study.norm, "norm")
    manifest = b06.read_manifest(tmp_path, "hold-clean", norm)
    assert (manifest["role"], manifest["base_range"]) == (d0.HOLD, [3610000, 3610004])
    with pytest.raises(FileExistsError):
        cache(study, tmp_path, "hold-clean", *seal)
    with pytest.raises(ValueError, match="final cohorts before the seal is"):
        b06.make_seal(tmp_path, study.norm)


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_manifest_is_refused(study, tmp_path, message):
    """The manifests alone decide: no array exists here, so opening one would fail otherwise."""
    for name in b03.PAIRS[d0.CAL]:
        manifest = json.loads((study.cache / name / b01.READY_FILE).read_text())
        if name == "cal-x2":
            MANIFESTS[message](manifest)
        (tmp_path / name).mkdir()
        (tmp_path / name / b01.READY_FILE).write_text(json.dumps(manifest))
    norm = b03.read_manifest(study.norm, "norm")
    with pytest.raises(ValueError, match=f"{message} is"):
        b06.load_pair(tmp_path, d0.CAL, norm)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(study, tmp_path, message):
    """Another content, choice, cutoff or transform is refused before HOLD is drawn."""
    change, renewed = SEALS[message]
    seal = json.loads(study.seal.read_text())
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    root, path = tmp_path / "b06", tmp_path / "seal.json"
    root.mkdir()
    path.write_text(json.dumps(seal))
    with pytest.raises(ValueError, match=f"{message} is"):
        cache(study, root, "hold-clean", "--seal", str(path))
    assert not list(root.iterdir())

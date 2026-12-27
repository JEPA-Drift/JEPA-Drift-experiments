"""Focused B10-R1 checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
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
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b10r1 as r1
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0

WORLD_ID, COMMIT, FIT = b10k.SMOKE_PROFILE.world_id, "0123456789" * 4, b"toy fit\n"
CLEAN, SCALED, SCORE, LOAD = d0.CLEAN, d0.PRIVATE_SCALE_X2, b03.score, b10k.load_frozen
MANIFESTS = {
    "cal-x2 role": lambda found: found.update(role=d0.HOLD),
    "cal-x2 generator": lambda found: found["generator"].update(world_id=111),
    "cal-x2 base_range": lambda found: found.update(base_range=[3910000, 3910040]),
    "cal-x2 signs": lambda found: found.update(signs=[-1, 1]),
    "cal-x2 interface": lambda found: found["interface"].update(lookahead_rows=1),
    "cal-x2 source": lambda found: found["source"].update(manifest_sha256="other"),
    "cal-x2 views": lambda found: found["views"][risk.PCA].update(state_sha256="other"),
    "CAL pair prefix_sha256": lambda found: found.update(prefix_sha256="other"),
    f"CAL pair {risk.PCA} prefix_codes_sha256": lambda found: (
        found["views"][risk.PCA].update(prefix_codes_sha256="other"))}
# Change of a seal, and whether its digest is renewed.
SEALS = {
    "seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False),
    "seal world": (lambda seal: seal["world"].update(world_id=111), True),
    "seal tables": (lambda seal: seal["tables"].update(stage_sha256="other"), True),
    "seal lineage": (lambda seal: seal["lineage"]["source"].update(init_id=1), True),
    "seal alpha": (lambda seal: seal["design"].update(alpha=0.025), True),
    "seal clock": (lambda seal: seal["design"]["clock"].update(onset_tick=125), True),
    "seal sources": (lambda seal: seal["design"].update(sources={}), True),
    "seal arms": (lambda seal: seal.update(cuts=seal["cuts"][:21]), True),
    "seal JEPA MEAN_BANK composite": (
        lambda seal: seal["cuts"][2]["cut"].update(boundary=1e9), True),
    "seal cuts": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True),
    "sealed transforms": (
        lambda seal: seal["transforms"]["JEPA"].update(transform_sha256="other"), True),
    "sealed cal": (lambda seal: seal["cal"][CLEAN].update(input_sha256="other"), True)}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(world_id=WORLD_ID, **changed):
    """Four distinct toy views with the fields that B01 checks and the DEV table holds."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": e0.SEED, "world_id": world_id,
              "init_id": 0, "cell": d0.LINEAR_SHARED, "source_csv_sha256": e0._sha256(FIT),
              **changed}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        neural = readout == l12.TOKEN
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN,
                  "readout_fit_role": d0.PRETRAIN if neural else l24.l03.NOT_FITTED,
                  **({"checkpoint_epoch": 2} if neural else {}),
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def publish(path, world_id=WORLD_ID):
    """Digest of the stage.json of a toy B10-K publication in the reviewed file layout."""
    path.mkdir()
    (path / b10k.FIT_CSV).write_bytes(FIT)
    rows = [dict(view.fields) for view in toy_views(world_id).values()]
    pd.DataFrame(rows, columns=list(b10k.DEV_COLUMNS)).to_csv(path / b10k.DEV_CSV, index=False)
    names = b10k.FIT_CSV, b10k.DEV_CSV
    stage = {
        "schema": b10k.SCHEMA, "status": b10k.QUALIFIED, "seed": e0.SEED, "world_id": world_id,
        "scope": b10k.SCOPE if world_id in b10k.WORLD_IDS else r1.SMOKE, "init_id": 0,
        "files": {name: e0._sha256((path / name).read_bytes()) for name in names},
        "manifest_sha256": "toy", "code_commit": COMMIT, "locked_keys_drawn": False,
        "locked_keys": {role: key._asdict() for role, key in b10k.LOCKED_KEYS.items()}}
    (path / b10k.STAGE_JSON).write_text(json.dumps(stage))
    return e0._sha256((path / b10k.STAGE_JSON).read_bytes())


def run(study, stage, *extra, unit=("--smoke",)):
    """Exit status of one stage; a later option in extra replaces a default."""
    return r1.main([stage, *unit, "--publication-dir", str(study.publication), "--stage-sha256",
                    study.stage, "--cache-root", str(study.cache), *map(str, extra)])


def cache(study, name, *extra, **options):
    """Exit status of the cache stage for one cohort."""
    return run(study, "cache", "--cohort", name, "--checkpoint-dir", "private", "--device", "cpu",
               "--code-commit", COMMIT, *extra, **options)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Toy publication, smoke NORM, CAL pair and seal, with every load and scoring call."""
    path, loads, scored = tmp_path_factory.mktemp("study"), [], []
    found = SimpleNamespace(publication=path / "published", cache=path / "caches",
                            seal=path / "seal.json", loads=loads)

    def load(world_id, publication, directory, *, stage_sha256, device):
        """Record the binding and return the toy views."""
        loads.append((world_id, publication, stage_sha256, device))
        return toy_views()

    def score(detector, fit, paths):
        """Record the detector and the number of paths, and score them."""
        scored.append((detector, len(paths)))
        return SCORE(detector, fit, paths)

    found.stage = publish(found.publication)
    found.cache.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(b10k, "load_frozen", load)
        patch.setattr(b03, "score", score)
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert cache(found, name) == 0
        assert run(found, "seal", "--output", found.seal) == 0
        found.scored = list(scored)
        found.digest = json.loads(found.seal.read_text())["seal_sha256"]
        yield found


def test_production_is_the_locked_design():
    """Two worlds, four views, two detectors, the locked keys and separate smoke keys."""
    assert r1.KEYS[r1.PRIMARY] is b10k.LOCKED_KEYS and b10k.WORLD_IDS == (111, 112)
    locked = range(3900000, b10k.SMOKE_FIRST + 4)
    for key in r1.KEYS[r1.SMOKE].values():
        assert key.first not in locked and key.first + key.n_base - 1 not in locked
    fixed = r1.design(r1.PRIMARY)
    assert (fixed["rank"], fixed["n_cal_bases"], fixed["alpha"]) == (25, 512, 0.05)
    assert fixed["detectors"] == [monitor.MEAN_BANK, kernels.DIAGONAL]
    assert fixed["views"] == list(b03.VIEWS) and len(fixed["views"]) == 4
    assert fixed["roles"]["hold-x2"] == [d0.HOLD, SCALED, b01.NO_TARGET, d0.HOLD, 3920000, 1024]
    for fields in ((d0.ALT, CLEAN, d0.COVARIANCE), (b01.DEV, CLEAN, b01.NO_TARGET)):
        with pytest.raises(ValueError, match="undeclared"):
            r1.Cohort(*fields)
    with pytest.raises(ValueError, match="world_id must be"):
        r1.open_study(101, ".", ".", "0" * 64)


def test_one_pass_gives_the_reduced_ranking(study, capsys):
    """24 cutoffs from one scoring of 40 bases per regime, equal to a direct ranking."""
    assert {detector for detector, _ in study.scored} == set(r1.DETECTORS)
    assert sum(count for _, count in study.scored) == 4 * 2 * 2 * 80
    assert run(study, "verify", "--seal", study.seal, "--seal-sha256", study.digest) == 0
    assert "cutoffs=24" in capsys.readouterr().out
    smoke = r1.open_study(None, study.cache, study.publication, study.stage)
    sealed = r1.read_seal(study.seal, smoke, study.digest)
    assert len(sealed.cuts) == len(sealed.body["cuts"]) == 24
    assert str(study.cache.parent) not in study.seal.read_text()
    norm, *cal = (b01.load_arrays(study.cache / name) for name in ("norm", *b03.PAIRS[d0.CAL]))
    for view in b03.VIEWS:
        rows = np.array(norm[view]).reshape(-1, 8)
        reference = monitor.Reference(rows.mean(axis=0), rows.std(axis=0), np.ones(8, dtype=bool))
        paths = [np.array(part[view]).reshape(80, 375, 8) for part in cal]
        direct = {
            monitor.MEAN_BANK: [monitor.score_paths(reference, part)[0][monitor.MEAN_BANK]
                                for part in paths],
            kernels.DIAGONAL: [kernels.score_arm(
                kernels.DIAGONAL, (part - reference.center) / reference.scale).path
                for part in paths]}
        for detector, scores in direct.items():
            levels = [np.sort(part.reshape(40, -1).max(axis=1))[38] for part in scores]
            known = [sealed.cuts[view, detector, b06.KNOWN, stratum].boundary
                     for stratum in b01.STRATA]
            composite = sealed.cuts[view, detector, b06.COMPOSITE, None]
            assert known == pytest.approx(levels, rel=1e-9)
            assert (composite.boundary, composite.rank_level) == (max(known), 2 / 41)


def test_final_roles_stay_closed_without_the_published_seal(study, tmp_path):
    """Every refusal comes before the states load and leaves no directory; ALT has no way in."""
    seal, loads = ("--seal", study.seal), len(study.loads)
    full = (*seal, "--seal-sha256", study.digest)
    refused = (
        ("hold-clean", (), "HOLD needs"),
        ("hold-x2", seal, "HOLD needs"),
        ("hold-clean", (*seal, "--seal-sha256", "0" * 64), "published seal sha256 is"),
        ("cal-clean", full, "must precede"),
        ("alt-mean-clean", full, "ALT is closed"))
    for name, extra, message in refused:
        with pytest.raises(ValueError, match=message):
            cache(study, name, "--cache-root", tmp_path, *extra)
    assert len(study.loads) == loads and not list(tmp_path.iterdir())


def test_hold_opens_with_the_seal_and_ends_calibration(study, tmp_path, monkeypatch):
    """HOLD needs the sealed lineage, shares its prefix, and closes NORM, CAL and sealing."""
    root = tmp_path / "root"
    full = ("--cache-root", root, "--seal", study.seal, "--seal-sha256", study.digest)
    shutil.copytree(study.cache, root)
    with monkeypatch.context() as patch:
        patch.setattr(b10k, "load_frozen",
                      lambda *args, **options: toy_views(recipe_sha256="other"))
        with pytest.raises(ValueError, match="hold-clean source is"):
            cache(study, "hold-clean", *full)
    for name in b03.PAIRS[d0.HOLD]:
        assert cache(study, name, *full) == 0
    assert study.loads[-1] == (None, study.publication, study.stage, "cpu")
    smoke = r1.open_study(None, root, study.publication, study.stage)
    clean, scaled = r1.load_role(smoke, d0.HOLD).values()
    assert scaled.manifest["base_range"] == [3952000, 3952004]
    for view in b03.VIEWS:
        left, right = clean.arrays[view], scaled.arrays[view]
        np.testing.assert_array_equal(left[:, :, :125], right[:, :, :125])
        assert (left[:, :, 125:] != right[:, :, 125:]).any()
    with pytest.raises(ValueError, match="list of later cohorts is"):
        r1.make_seal(smoke)
    shutil.rmtree(root / "cal-x2")
    with pytest.raises(ValueError, match="list of later cohorts is"):
        cache(study, "cal-x2", "--cache-root", root)


def test_foreign_worlds_and_publications_are_refused(study, tmp_path):
    """A wrong world, digest, file or root stops before any state is loaded or code written."""
    root, published, loads = tmp_path / "root", tmp_path / "published", len(study.loads)
    shutil.copytree(study.cache / "norm", root / "norm")
    stage, here = publish(published, 111), ("--cache-root", root)
    place = (*here, "--publication-dir", published, "--stage-sha256", stage)
    wrong = (
        ("112", place, "stage world_id is"),
        ("111", here, "stage scope is"),
        ("111", (*place, "--stage-sha256", "0" * 64), "stage sha256 is"),
        ("111", place, "norm generator is"))
    for world_id, extra, message in wrong:
        with pytest.raises(ValueError, match=message):
            cache(study, "cal-x2", *extra, unit=("--world-id", world_id))
    with open(published / b10k.DEV_CSV, "ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match="dev.csv sha256 is"):
        cache(study, "cal-x2", *place, unit=("--world-id", "111"))
    assert len(study.loads) == loads
    assert [path.name for path in root.iterdir()] == ["norm"]


def test_the_seal_of_one_world_never_opens_the_other(study, tmp_path):
    """An intact production seal of world 111 is refused for world 112."""
    studies = {}
    for world_id in b10k.WORLD_IDS:
        published = tmp_path / str(world_id)
        stage = publish(published, world_id)
        studies[world_id] = r1.open_study(world_id, tmp_path, published, stage)
    seal, path = json.loads(study.seal.read_text()), tmp_path / "seal.json"
    del seal["seal_sha256"]
    seal.update(design=r1.design(r1.PRIMARY), tables=studies[111].tables,
                world=r1.world_identity(studies[111].world))
    seal["seal_sha256"] = risk._json_sha256(seal)
    path.write_text(json.dumps(seal))
    with pytest.raises(ValueError, match="seal world is"):
        r1.authorize(studies[112], "hold-clean", path, seal["seal_sha256"])


def test_changed_codes_and_raw_digests_stop_the_seal(study, tmp_path):
    """One changed code or one raw digest that the keys do not give publishes no seal."""
    root, output = tmp_path / "root", tmp_path / "seal.json"
    shutil.copytree(study.cache, root)
    codes = np.lib.format.open_memmap(root / "cal-clean" / "JEPA.npy", mode="r+")
    codes[-1, -1, -1, -1] += 1.0
    codes.flush()
    with pytest.raises(ValueError, match="cal-clean JEPA codes_sha256 is"):
        run(study, "seal", "--cache-root", root, "--output", output)
    ready = root / "norm" / b01.READY_FILE
    ready.write_text(json.dumps({**json.loads(ready.read_text()), "input_sha256": "other"}))
    with pytest.raises(ValueError, match="norm raw input_sha256 is"):
        run(study, "seal", "--cache-root", root, "--output", output)
    assert not output.exists()


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_manifest_is_refused(study, tmp_path, message):
    """The manifests alone decide: no array exists here, so opening one would fail otherwise."""
    for name in b03.PAIRS[d0.CAL]:
        manifest = json.loads((study.cache / name / b01.READY_FILE).read_text())
        if name == "cal-x2":
            MANIFESTS[message](manifest)
        (tmp_path / name).mkdir()
        (tmp_path / name / b01.READY_FILE).write_text(json.dumps(manifest))
    smoke = r1.open_study(None, tmp_path, study.publication, study.stage)
    with pytest.raises(ValueError, match=f"{message} is"):
        r1.read_role(smoke, d0.CAL)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(study, tmp_path, message):
    """Another world, table, choice, cutoff, transform or cohort is refused before HOLD."""
    change, renewed = SEALS[message]
    seal, loads = json.loads(study.seal.read_text()), len(study.loads)
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    path = tmp_path / "seal.json"
    path.write_text(json.dumps(seal))
    with pytest.raises(ValueError, match=f"{message} is"):
        cache(study, "hold-clean", "--seal", path, "--seal-sha256", seal["seal_sha256"])
    assert len(study.loads) == loads and not (study.cache / "hold-clean").exists()


def test_a_real_smoke_fit_feeds_one_cohort(study, tmp_path, monkeypatch):
    """The B10-K smoke publication and its private states pass the unpatched loader."""
    published, private, root = (tmp_path / name for name in ("published", "private", "root"))
    assert b10k.main(["--smoke", "--device", "cpu", "--code-commit", COMMIT, "--output-dir",
                      str(published), "--checkpoint-dir", str(private)]) == 0
    monkeypatch.setattr(b10k, "load_frozen", LOAD)
    root.mkdir()
    stage = e0._sha256((published / b10k.STAGE_JSON).read_bytes())
    assert cache(study, "norm", "--cache-root", root, "--publication-dir", published,
                 "--stage-sha256", stage, "--checkpoint-dir", private) == 0
    fits, fields = r1.load_norm(r1.open_study(None, root, published, stage))
    assert tuple(fits) == b03.VIEWS
    assert {row["n_rows"] for row in fields["transforms"].values()} == {4 * 2 * 375}
    assert {row["fit_role"] for row in fields["transforms"].values()} == {d0.NORM}

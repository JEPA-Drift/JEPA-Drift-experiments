"""Focused F28-L02 checks on toy views; run `python -m pytest` from the root."""
import json
import shutil
from itertools import combinations
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_asymmetric as pa
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_center_risk as cr
from experiments import masked_night_data as d0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM

COMMIT, SMOKE, KNOWN = "0123456789" * 4, cr.SMOKE, b06.KNOWN
FIT = ("A", cr.CENTER_FIT), ("B", cr.CENTER_FIT)
OPEN = (*FIT, ("A", NORM), ("B", NORM))
# Edit of the seal, whose digest is then renewed, by its refusal.
SEALS = {
    "seal lock_sha256 is": lambda body: body.update(lock_sha256="f" * 64),
    "seal cuts is": lambda body: body["cuts"][0]["cut"].update(boundary=1e9),
    "seal skew arms is": lambda body: body["skew_cuts"].pop(),
    "seal skew_cuts is": lambda body: body["skew_cuts"][0]["cut"].update(boundary=1e9)}


def coordinates(profile, *places):
    """(world, generator role, replicate) of every base of some owners and roles."""
    return {(cr.WORLDS[profile], key.role, base) for key in map(cr.KEYS[profile].get, places)
            for base in range(key.first, key.first + key.n_base)}


def record(patch):
    """Coordinates of every null row drawn from now on, while a draw with a target fails."""
    found, sample = set(), d0.sample_rows

    def draw(world, role, n, *, replicate=0):
        """Note the generator coordinates and draw."""
        found.add((world.world_id, role, replicate))
        return sample(world, role, n, replicate=replicate)

    for module in (d0, b01):
        patch.setattr(module, "sample_rows", draw)
        patch.setattr(module, "sample_pair", None)
    return found


def renew(body, path):
    """Write a changed seal under its own new digest, and return that."""
    body = {name: value for name, value in body.items() if name != "seal_sha256"}
    digest = risk._json_sha256(body)
    path.write_text(json.dumps({**body, "seal_sha256": digest}))
    return digest


@pytest.fixture(scope="module")
def sealed(tmp_path_factory):
    """The smoke study up to its seal, with the coordinates of every draw."""
    path = tmp_path_factory.mktemp("study")
    found = SimpleNamespace(root=path / "cache", path=path / "seal.json")
    found.root.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        found.drawn = record(patch)
        found.study = cr.make_study(SMOKE, None)
        for name, cohort in cr.COHORTS[SMOKE].items():
            if cohort.role in (NORM, CAL):
                cr.authorize(name, found.root, found.study)
                cr.write_cohort(cr.toy_views(), name, found.root, found.study, code_commit=COMMIT)
        seal = cr.make_seal(found.root, found.study)
    b03.write_seal(seal, found.path)
    found.digest = seal["seal_sha256"]
    found.seal = cr.read_seal(found.path, found.digest, found.study)
    return found


def test_the_published_lock_is_reproduced_exactly(tmp_path, monkeypatch):
    """Panel A has the L01 centers, closed roles and arms, and only FIT rows are drawn."""
    parent, drawn = json.loads(cr.PUBLISHED.read_text()), record(monkeypatch)
    lineage = parent["encoders"]
    study = cr.make_study(cr.PRIMARY, lineage)
    cr.check_parent(study, lineage)
    assert drawn == coordinates(cr.PRIMARY, *FIT)
    assert parent["lock_sha256"] == cr.L01_LOCK
    assert study.body["centers"]["A"] == parent["centers"]["SOURCE"] != study.body["centers"]["B"]
    foreign = json.loads(json.dumps(lineage))
    foreign["views"][risk.PCA]["state_sha256"] = "other"
    with pytest.raises(ValueError, match="^lock encoders is"):
        cr.check_parent(study, foreign)
    changed = tmp_path / "LOCK.json"
    changed.write_text(cr.PUBLISHED.read_text() + "\n")
    monkeypatch.setattr(cr, "PUBLISHED", changed)
    with pytest.raises(ValueError, match="^published L01 file sha256 is"):
        cr.check_parent(study, lineage)


def test_the_l02_lock_needs_its_exact_choices(sealed, tmp_path):
    """Another published digest and a changed choice under a new digest are refused."""
    body, path = json.loads(json.dumps(sealed.study.body)), tmp_path / "lock.json"
    path.write_text(json.dumps({**body, "lock_sha256": sealed.study.sha256}))
    assert cr.open_study(path, sealed.study.sha256, SMOKE, None).sha256 == sealed.study.sha256
    with pytest.raises(ValueError, match="^published L02 lock sha256 is"):
        cr.open_study(path, "f" * 64, SMOKE, None)
    body["pairs"].pop()
    digest = risk._json_sha256(body)
    path.write_text(json.dumps({**body, "lock_sha256": digest}))
    with pytest.raises(ValueError, match="^L02 lock pairs is"):
        cr.open_study(path, digest, SMOKE, None)


def test_generator_domains_are_complete_and_fresh(monkeypatch):
    """Every declared key, with no replicate of another role or of an earlier study."""
    own = cr.KEYS[cr.PRIMARY]
    assert own == {
        ("A", "CENTER_FIT"): ("DIAG", 4300000, 1), ("A", NORM): (NORM, 4303000, 32),
        ("A", CAL): (CAL, 4310000, 512), ("A", HOLD): (HOLD, 4320000, 1024),
        ("A", ALT): (ALT, 4330000, 128), ("B", "CENTER_FIT"): ("DIAG", 4340000, 1),
        ("B", NORM): (NORM, 4341000, 32), ("B", CAL): (CAL, 4350000, 512),
        ("B", HOLD): (HOLD, 4360000, 1024), ("B", ALT): (ALT, 4370000, 128),
        ("SHARED", "DEV"): ("DIAG", 4304000, 4), ("SKEWED", CAL): (CAL, 4380000, 512),
        ("SKEWED", HOLD): (HOLD, 4390000, 1024)}
    earlier = [key for plan in (b01.KEYS, b06.KEYS, pa.KEYS, *pc.KEYS.values(), *pt.KEYS.values())
               for key in plan.values()]
    earlier += [ic.PLANS[ic.W101].keys[role] for role in (NORM, ic.DEV)]
    spans = [set(range(key.first, key.first + key.n_base)) for key in (*own.values(), *earlier)]
    assert not any(left & right for left, right in combinations(spans, 2))
    assert len(cr.COHORTS[cr.PRIMARY]) == 18
    monkeypatch.setitem(own, ("B", CAL), own["A", CAL])
    with pytest.raises(ValueError, match="share a replicate"):
        cr.check_domains(cr.PRIMARY)


def test_each_sign_has_its_own_encoded_reflection(sealed):
    """The view receives x, -x and 2c - x of each, and a fitted center breaks the symmetry."""
    cohort, seen = cr.dev_cohorts(SMOKE, "B")[CLEAN], []
    centers, curved = sealed.study.centers["B"], cr.toy_views()["JEPA"]

    def view(batch):
        """Record the batch and encode it."""
        seen.append(batch)
        return curved(batch)

    rows, codes = cr.only_block({"JEPA": view}, cohort, sealed.study)
    np.testing.assert_array_equal(rows[:, 1], -rows[:, 0])
    expected = np.stack([[path, *(2.0 * center - path for center in centers.values())]
                         for path in rows.reshape(-1, 375, 64)]).reshape(-1, 64)
    np.testing.assert_array_equal(np.concatenate(seen)[:len(expected)], expected)
    for name in ic.ARMS:
        own = cr.arm_codes(name, codes["JEPA"], cohort.endpoints)
        for column in (0, 1):
            np.testing.assert_array_equal(
                own[:, column], ic.arm_codes(name, codes["JEPA"][:, column]))
        gap = np.abs(own[:, 0] + own[:, 1]).max()
        assert gap < 1e-9 if name == "ODD_KNOWN" else gap > 1e-3


def test_the_dev_path_draws_no_calibration_or_final_role(monkeypatch):
    """The toy stage reads FIT, NORM and DEV, and reports sign gaps instead of assuming none."""
    tables, drawn = [], record(monkeypatch)
    monkeypatch.setattr(cr, "report", tables.append)
    assert cr.main(["synthetic"]) == 0
    assert drawn == coordinates(SMOKE, *OPEN, (cr.SHARED, cr.DEV))
    table = tables[0]
    assert len(table) == 2 * 4 * (6 + 6 + 5) and set(table["status"]) == {"PASS"}
    assert set(table.loc[table["depends_on_truth"], "arm"]) == {"ODD_KNOWN"}
    skewed = table["condition"] == cr.SKEWED
    assert "ODD_KNOWN" not in set(table.loc[skewed, "arm"])
    assert set(table.loc[skewed, "n_signs"]) == {1}
    assert table.loc[skewed, "sign_score_gap"].isna().all()
    other = table[~skewed & (table["arm"] != "ODD_KNOWN")]
    assert (other["sign_score_gap"] > 1e-6).all()


def test_a_view_that_reads_other_rows_fails_the_witness(sealed):
    """A batch mean leaks later rows into the scores of earlier ticks."""
    views = cr.toy_views()
    curved = views["JEPA"]
    views["JEPA"] = lambda rows: curved(rows) + rows.mean()
    with pytest.raises(ValueError, match="RAW failed causal_prefix"):
        cr.dev_table(sealed.study, views)


@pytest.mark.parametrize("name", ("RAW", "ODD_KNOWN", "ODD_FIT128"))
def test_each_endpoint_has_its_own_strict_cutoff(sealed, name):
    """One of 40 bases lies strictly above each cutoff of rank two, at its own endpoint."""
    fit = cr.sealed_fits(sealed.root, sealed.study, sealed.seal)["A"]["JEPA", name]
    cuts, place = sealed.seal.cuts, ("A", "JEPA", name)
    for stratum, tag in cr.TAGS.items():
        codes = cr.load(sealed.root, f"a-cal-{tag}", sealed.study).arrays["JEPA"]
        levels = [cuts[(*place, endpoint, KNOWN, stratum)] for endpoint in pc.ENDPOINTS]
        hits = cr.first_hits(name, fit, codes, ic.CENTERS, levels)
        scores = np.concatenate(list(cr.path_scores(name, fit, codes, ic.CENTERS)))
        for column, (endpoint, cut) in enumerate(zip(pc.ENDPOINTS, levels)):
            crossed = scores > cut.boundary
            expected = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
            np.testing.assert_array_equal(hits[:, :, column], expected)
            assert (pr.read_signs(endpoint, hits[:, :, column]) > 0).any(axis=1).sum() == 1
        assert levels[0].boundary >= levels[1].boundary and levels[0].n_base == 40
    for endpoint in pc.ENDPOINTS:
        known = [cuts[(*place, endpoint, KNOWN, stratum)].boundary for stratum in cr.TAGS]
        assert cuts[(*place, endpoint, b06.COMPOSITE, None)].boundary == max(known)


def test_skew_cutoffs_are_bounded_and_separate(sealed):
    """Five arms at sign +1, two unchanged cutoffs and one matched one, on one shared draw."""
    seal, study = sealed.seal, sealed.study
    assert len(seal.cuts) == 2 * 4 * 6 * 2 * 3 and len(seal.skew) == 2 * 4 * 5 * 3
    assert {row["endpoint"] for row in seal.body["skew_cuts"]} == {pc.PLUS}
    for panel, view, name in dict.fromkeys(key[:3] for key in seal.skew):
        assert name != "ODD_KNOWN"
        own = panel, view, name, pc.PLUS
        assert seal.skew[panel, view, name, cr.TRANSPORTED] == seal.cuts[(*own, KNOWN, CLEAN)]
        assert seal.skew[panel, view, name, cr.TRANSPORTED_COMPOSITE] == seal.cuts[
            (*own, b06.COMPOSITE, None)]
    cache, other = (cr.load(sealed.root, f"{panel}-skew-cal", study) for panel in "ab")
    assert cache.manifest["shape"] == [40, 1, 3, 375, 8]
    assert cache.manifest["endpoints"] == ["FIT128", "FIT1024"]
    assert cache.manifest["input_sha256"] == other.manifest["input_sha256"]
    assert cache.manifest["center_sha256"] != other.manifest["center_sha256"]
    fit = cr.sealed_fits(sealed.root, study, seal)["A"]["JEPA", "ODD_FIT1024"]
    peaks = cr.maxima("ODD_FIT1024", fit, cache.arrays["JEPA"], tuple(ic.SIZES))
    matched = seal.skew["A", "JEPA", "ODD_FIT1024", cr.MATCHED]
    assert peaks.shape == (40, 1) and matched.boundary == np.sort(peaks[:, 0])[-2]
    with pytest.raises(ValueError):
        cr.arm_codes("ODD_KNOWN", cache.arrays["JEPA"], tuple(ic.SIZES))
    assert study.body["skew"]["skewness"] == pytest.approx(1.625 / 1.125 ** 1.5)
    assert sealed.drawn == coordinates(
        SMOKE, *OPEN, ("A", CAL), ("B", CAL), (cr.SKEWED, CAL))


def test_final_roles_stay_closed(sealed, tmp_path):
    """ALT never opens here, HOLD needs the published seal, and nothing is sealed after HOLD."""
    root, study = tmp_path / "cache", sealed.study
    shutil.copytree(sealed.root, root, ignore=shutil.ignore_patterns("*.npy"))
    names = {role: [name for name, cohort in cr.COHORTS[SMOKE].items() if cohort.role == role]
             for role in (HOLD, ALT)}
    assert [len(names[role]) for role in (HOLD, ALT)] == [6, 4]
    for name in names[ALT]:
        with pytest.raises(ValueError, match="ALT is closed"):
            cr.authorize(name, root, study, sealed.path, sealed.digest)
    for name in names[HOLD]:
        cr.authorize(name, root, study, sealed.path, sealed.digest)
        with pytest.raises(ValueError, match="HOLD needs the CAL seal"):
            cr.authorize(name, root, study)
        with pytest.raises(ValueError, match="published seal sha256 is"):
            cr.authorize(name, root, study, sealed.path, "f" * 64)
    with pytest.raises(ValueError, match="must precede the seal"):
        cr.authorize("a-norm", root, study, sealed.path, sealed.digest)
    (root / "b-skew-hold").mkdir()
    for call in (lambda: cr.authorize("a-norm", root, study), lambda: cr.make_seal(root, study)):
        with pytest.raises(ValueError, match="final cohorts before the seal"):
            call()
    path = root / "a-cal-x2" / b01.READY_FILE
    manifest = json.loads(path.read_text())
    path.write_text(json.dumps({**manifest, "input_sha256": "other"}))
    with pytest.raises(ValueError, match="^sealed cohorts is"):
        cr.authorize("a-hold-clean", root, study, sealed.path, sealed.digest)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_is_refused(sealed, tmp_path, message):
    """A renewed digest does not repair another lock, a missing arm or a moved cutoff."""
    body, path = json.loads(sealed.path.read_text()), tmp_path / "seal.json"
    SEALS[message](body)
    digest = renew(body, path)
    with pytest.raises(ValueError, match=f"^{message}"):
        cr.read_seal(path, digest, sealed.study)


def test_verification_scores_the_caches_again(sealed, tmp_path, monkeypatch):
    """The caches give the seal again, which a consistent but doubled cutoff does not survive."""
    assert cr.verify_seal(sealed.path, sealed.digest, sealed.root, sealed.study) == sealed.seal
    body, path = json.loads(sealed.path.read_text()), tmp_path / "seal.json"
    cut = body["skew_cuts"][2]["cut"]
    cut["boundary"] *= 2.0
    cut["stratum_boundaries"][cr.SKEWED] *= 2.0
    digest = renew(body, path)
    monkeypatch.setattr(cr, "measure", lambda root, study: sealed.seal.body)
    with pytest.raises(ValueError, match="^sealed skew_cuts is"):
        cr.verify_seal(path, digest, sealed.root, sealed.study)

"""Focused B11 checks on small synthetic codes; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from types import MappingProxyType

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b05 as b05
from experiments import dec27_l4_b11 as b11
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0

PAGE, BANK, JOINT = b11.ARMS
SCALES, ONSET = {PAGE: 2.0, BANK: 0.5}, 125
SIZES, OPENED = {d0.NORM: 4, b01.DEV: 3}, ["norm", "dev-null"]
WORLD, LOAD = d0.make_world(e0.SEED, 101), b01.load_arrays


def doubled(body):
    """Another first scale that is still the mean of its maxima."""
    row = body["scales"][0]
    row.update(base_maxima=[2.0 * value for value in row["base_maxima"]],
               scale=2.0 * row["scale"])


# Change, whether its digest is renewed, and the arrays opened before the refusal.
TAMPERED = {
    "artifact sha256": (doubled, False, []),
    "artifact sources": (lambda body: body["design"]["sources"].update(
        {"dec27_l4_b11.py": "other"}), True, []),
    "artifact members": (lambda body: body["design"]["members"].update({BANK: [16]}), True, []),
    "artifact places": (lambda body: body["scales"].pop(), True, []),
    f"JEPA {PAGE} fields": (lambda body: body["scales"][0].pop("windows"), True, []),
    f"JEPA {PAGE} scale": (lambda body: body["scales"][0].update(scale=1.0), True, []),
    "artifact dev": (lambda body: body["dev"].update(input_sha256="other"), True, []),
    "artifact transforms": (lambda body: body["transforms"]["JEPA"].update(
        transform_sha256="other"), True, OPENED),
    "artifact scales": (doubled, True, OPENED)}


@pytest.fixture(scope="module")
def fit():
    """NORM map of independent rows with another center and scale in every column."""
    rows = np.random.default_rng(20261227).standard_normal((4000, 8))
    return b02.fit_geometry(3.0 + np.arange(1.0, 9.0) * rows, role=d0.NORM)


@pytest.fixture(scope="module")
def codes():
    """Two bases with two signs, the first with a mean change after the onset tick."""
    z = np.random.default_rng(11).standard_normal((2, 2, 375, 8))
    z[0, :, ONSET:] += 0.8
    return 3.0 + np.arange(1.0, 9.0) * z


def constant(values):
    """Scored (base, sign, 70) paths at fixed values from tick 65 on, and at 99 before."""
    values = np.asarray(values, dtype=float)
    path = np.repeat(values[..., None], 70, axis=-1)
    path[..., :64] = 99.0
    return b11.Scored(path, np.full(values.shape, monitor.OK))


def test_members_are_the_accepted_scores(fit, codes):
    """Both single arms keep their accepted bits, windows and signed order at any scale."""
    assert b11.MEMBERS == {PAGE: (16, 32, 64, 128), BANK: (16, 32, 64)}
    expected = {PAGE: b03.score(PAGE, fit, b03.map_paths(fit, codes)),
                BANK: b05.score(BANK, b05.Lifted(fit, {}), codes)}
    for scales in (SCALES, {PAGE: 7.0, BANK: 3.0}):
        found = b11.score(fit, codes, scales)
        for member, scores in expected.items():
            np.testing.assert_array_equal(found[member].path, scores.reshape(2, 2, 375))
            assert (found[member].status == monitor.OK).all()
    second = b11.score(fit, codes[1:], scales)
    for arm, scored in found.items():
        np.testing.assert_array_equal(second[arm].path[0], scored.path[1])


def test_joint_is_the_causal_maximum_at_shared_scales(fit, codes):
    """Each member wins where its scaled score is larger, from tick 65 and from past rows only."""
    members = {PAGE: constant([[4.0, 8.0]]), BANK: constant([[3.0, 0.5]])}
    path = b11.joint(members, SCALES).path
    assert path[0, :, 64:].tolist() == [[6.0] * 6, [4.0] * 6] and (path[..., :64] == -np.inf).all()
    found, changed = b11.score(fit, codes, SCALES), codes.copy()
    path = found[JOINT].path
    expected = np.maximum(found[PAGE].path / 2.0, found[BANK].path / 0.5)
    np.testing.assert_array_equal(path[..., 64:], expected[..., 64:])
    assert np.isfinite(path[..., 64:]).all()
    changed[:, :, ONSET:] *= -3.0
    again = b11.score(fit, changed, SCALES)[JOINT].path
    np.testing.assert_array_equal(again[..., :ONSET], path[..., :ONSET])
    assert (again[..., ONSET:] != path[..., ONSET:]).any()


def test_clock_and_later_rank_are_the_accepted_ones():
    """Both members and the protocol start at tick 65, and 512 CAL bases give rank 25."""
    clocks = kernels.FIRST_TICK, monitor.FIRST_TICK, l12.HORIZON["first_score_tick"]
    assert clocks == (65, 65, 65) and b11.START == 64
    assert int(0.05 * (b01.KEYS[d0.CAL].n_base + 1)) == b11.CAL_RANK == 25


def test_a_scale_is_the_mean_of_the_base_maxima():
    """Signs and scored ticks are reduced within a base, and no invalid or zero scale passes."""
    row = b11.scale_row("JEPA", PAGE, constant([[2.0, 6.0], [4.0, 1.0]]))
    assert (row["base_maxima"], row["scale"]) == ([6.0, 4.0], 5.0)
    with pytest.raises(ValueError, match="finite and positive"):
        b11.scale_row("JEPA", PAGE, constant([[0.0, 0.0]]))
    dead = constant([[1.0, 1.0]])._replace(status=np.array([[monitor.OK, monitor.DEAD]]))
    with pytest.raises(ValueError, match="failed dev-null paths is 1"):
        b11.scale_row("JEPA", BANK, dead)


@pytest.mark.parametrize("value", [0.0, -1.0, np.nan, np.inf, None, True, "1"])
def test_the_joint_rule_refuses_a_bad_or_missing_scale(value):
    """No score is formed without one finite positive scale per member."""
    members = dict.fromkeys((PAGE, BANK), constant([[1.0, 1.0]]))
    with pytest.raises(ValueError, match="finite and positive"):
        b11.joint(members, {**SCALES, BANK: value})
    with pytest.raises(ValueError, match="joint scales is"):
        b11.joint(members, {PAGE: 1.0})


def test_a_failed_member_fails_the_joint_path(fit, codes):
    """A bad code or a stale stretch that only the bank rejects ends that signed path alone."""
    broken = codes.copy()
    broken[0, 0, 200, 3] = np.nan
    broken[0, 1, 150:] = codes[0, 1, 150]
    clean, found = (b11.score(fit, block, SCALES) for block in (codes, broken))
    path, expected = found[JOINT].path, clean[JOINT].path
    for sign, first in ((0, 200), (1, 181)):
        assert np.isnan(path[0, sign, first:]).all()
        assert np.isfinite(path[0, sign, 64:first]).all()
    np.testing.assert_array_equal(path[0, 0, :200], expected[0, 0, :200])
    np.testing.assert_array_equal(path[1], expected[1])
    assert np.isfinite(found[PAGE].path[0, 1]).all()
    assert found[JOINT].status.tolist() == [
        [monitor.NONFINITE, monitor.SATURATED], [monitor.OK, monitor.OK]]
    cut = monitor.Threshold(np.nanmax(path[0, 1]), 0.05, 0.05, (), {}, 2, 375)
    assert monitor.first_alarms(path[0], cut)[1] == monitor.INVALID
    members = {PAGE: constant([[1.0, 1.0]]), BANK: constant([[0.0, 0.0]])}
    tiny = b11.joint(members, {PAGE: 5e-324, BANK: 1.0})
    assert np.isnan(tiny.path[..., 64:]).all() and (tiny.status == monitor.NONFINITE).all()


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(changed=None):
    """Four distinct toy views with the fields that B01 checks, one with doubled codes."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": WORLD.world_id,
              "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        project = partial(np.multiply, 2.0) if arm == changed else np.asarray
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), project)
    return views


def write(root, name, views):
    """One toy B01 cohort directory under root."""
    b01.write_cohort(views, b03.COHORTS[name], root / name, world=WORLD,
                     code_commit="0123456789" * 4)


def record(patch):
    """List that receives the name of every cache directory whose arrays are opened."""
    names = []
    patch.setattr(b01, "load_arrays", lambda path: names.append(path.name) or LOAD(path))
    return names


def freeze(root, output):
    """Exit status of stage freeze."""
    return b11.main(["freeze", "--cache-root", str(root), "--output", str(output)])


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(caches, artifact) of one freeze on four NORM and three DEV_NULL bases of toy views."""
    caches = tmp_path_factory.mktemp("caches")
    output = tmp_path_factory.mktemp("out") / "scales.json"
    with pytest.MonkeyPatch.context() as patch:
        for name, count in SIZES.items():
            patch.setitem(b01.KEYS, name, b01.KEYS[name]._replace(n_base=count))
        for name in OPENED:
            write(caches, name, toy_views())
        assert freeze(caches, output) == 0
        yield caches, output


def test_freeze_repeats_and_reads_norm_and_dev_null_only(study, tmp_path, monkeypatch):
    """Unreadable other roles change no byte, and each scale is the directly computed mean."""
    (caches, output), root = study, tmp_path / "root"
    shutil.copytree(caches, root)
    for name in ("dev-mean", "cal-clean", "hold-clean", "alt-mean-clean"):
        (root / name).mkdir()
        (root / name / b01.READY_FILE).write_text("not JSON")
    opened, again = record(monkeypatch), tmp_path / "again.json"
    assert freeze(root, again) == 0 and opened == OPENED
    assert again.read_bytes() == output.read_bytes()
    with pytest.raises(FileExistsError):
        freeze(root, again)
    assert b11.main(["verify", "--cache-root", str(root), "--scales", str(output)]) == 0
    locked, dev = b11.load_scales(root, output), LOAD(root / "dev-null")
    for view, fit in locked.fits.items():
        for member, scored in b11.member_scores(fit, dev[view]).items():
            expected = np.mean([base[:, 64:].max() for base in scored.path])
            assert locked.scales[view][member] == expected
    found = [locked.body["dev"][name] for name in ("role", "target", "base_range")]
    assert found == [b01.DEV, b01.NO_TARGET, [3270000, 3270003]]
    checks = locked.body["checks"]
    assert len(checks) == 12 and {row["status"] for row in checks} == {l24.PASS}
    assert all(sorted(row) == sorted(b11.CHECK_ROW) for row in checks)


def test_a_scale_depends_on_its_own_view_only(study, tmp_path, monkeypatch):
    """Other DEV codes of one view move its two scales, and the old artifact refuses them."""
    caches, output = study
    shutil.copytree(caches / "norm", tmp_path / "norm")
    write(tmp_path, "dev-null", toy_views(changed=risk.PCA))
    rows = b11.freeze(tmp_path)["scales"], json.loads(output.read_text())["scales"]
    moved = [new["view"] for new, old in zip(*rows) if new["scale"] != old["scale"]]
    assert moved == [risk.PCA, risk.PCA]
    opened = record(monkeypatch)
    with pytest.raises(ValueError, match="artifact dev is"):
        b11.load_scales(tmp_path, output)
    assert not opened


@pytest.mark.parametrize("message", TAMPERED)
def test_a_changed_artifact_is_refused(study, tmp_path, monkeypatch, message):
    """Another digest, choice, row or identity is refused, and no other role is opened."""
    (caches, output), (change, renewed, expected) = study, TAMPERED[message]
    body = json.loads(output.read_text())
    change(body)
    if renewed:
        del body["scales_sha256"]
        body["scales_sha256"] = risk._json_sha256(body)
    (tmp_path / "scales.json").write_text(json.dumps(body))
    opened = record(monkeypatch)
    with pytest.raises(ValueError, match=f"{message} is"):
        b11.load_scales(caches, tmp_path / "scales.json")
    assert opened == expected


def test_changed_dev_codes_are_refused(study, tmp_path):
    """A code array that no longer has its manifest digest gives no scales."""
    caches, output = study
    shutil.copytree(caches, tmp_path / "root")
    array = np.load(tmp_path / "root" / "dev-null" / "JEPA.npy", mmap_mode="r+")
    array[0, 0, 0, 0] += 1.0
    array.flush()
    with pytest.raises(ValueError, match="dev-null JEPA codes_sha256 is"):
        b11.load_scales(tmp_path / "root", output)

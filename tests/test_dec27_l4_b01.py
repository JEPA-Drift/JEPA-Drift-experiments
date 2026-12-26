"""Focused B01 checks on toy views and the smoke world; run `python -m pytest` from the root."""
import json
from dataclasses import replace
from itertools import combinations, product
from types import MappingProxyType

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import JEPA, array_sha256

KEYS, COMMIT, N_BASE = dict(b01.KEYS), "0123456789" * 4, 3
ARMS = tuple(arm for _, arm, _ in risk.VIEWS)
WORLD = d0.make_world(e0.SEED, e0.SMOKE.world_id)
NULL, POSITIVE = (b01.Cohort(b01.DEV, d0.CLEAN, target) for target in (b01.NO_TARGET, d0.MEAN))
CHANGED = tuple(b01.Cohort(d0.ALT, stratum, target)
                for stratum, target in product(b01.STRATA, d0.TARGET_KINDS))
UNDECLARED = (
    (d0.HOLD, d0.CLEAN, d0.MEAN), (d0.ALT, d0.CLEAN, b01.NO_TARGET),
    (b01.DEV, d0.PRIVATE_SCALE_X2, b01.NO_TARGET), (b01.DEV, d0.CLEAN, d0.COVARIANCE),
    (b01.DETECTOR_FIT, d0.CLEAN, d0.MEAN), (d0.NORM, d0.PRIVATE_SCALE_X2, b01.NO_TARGET),
    (d0.CAL, "clean", b01.NO_TARGET), (d0.DIAG, d0.CLEAN, b01.NO_TARGET))
# The nonfinite view fails on the padded last batch only, after every array has some codes.
BAD_CODES = {
    "codes must be finite": lambda rows: np.where(rows[-1:].any(), rows[:, :8], np.nan),
    "codes must have shape": lambda rows: rows[:, :7],
    "codes must be a plain float64": lambda rows: rows[:, :8].astype(np.float32),
    "number of codes": lambda rows: rows[1:, :8]}
BAD_LINEAGE = {
    "JEPA missing digests": lambda views: {**views, JEPA: edit(views[JEPA], state_sha256=None)},
    "PCA source": lambda views: {**views, PCA: edit(views[PCA], manifest_sha256="other")},
    "missing source lineage": lambda views: {
        arm: edit(view, manifest_sha256=None) for arm, view in views.items()},
    "source world": lambda views: {arm: edit(view, world_id=1) for arm, view in views.items()},
    "views is": lambda views: {arm: views[arm] for arm in ARMS[:3]},
    "must be a FrozenView": lambda views: {**views, JEPA: lambda rows: rows[:, :8]}}


@pytest.fixture(autouse=True)
def small(monkeypatch):
    """Three bases per cohort at the reserved keys."""
    for name, key in KEYS.items():
        monkeypatch.setitem(b01.KEYS, name, key._replace(n_base=N_BASE))


def edit(view, **fields):
    """The view with some changed fields."""
    return replace(view, fields=MappingProxyType({**view.fields, **fields}))


def codes(index, rows):
    """Toy codes that differ between views and read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(world=WORLD):
    """Four distinct toy views, and the list of batches that each of them received."""
    calls = {arm: [] for arm in ARMS}
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": world.seed,
              "world_id": world.world_id, "init_id": 0, "cell": world.kind}

    def build(index, key):
        """One view with the fields that L24 checks."""
        readout, arm, width = key
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}

        def encode(rows):
            """Record the batch and return its codes."""
            calls[arm].append(rows)
            return codes(index, rows)

        return l24.FrozenView(MappingProxyType(fields), encode, lambda features: features)

    return {key[1]: build(index, key) for index, key in enumerate(risk.VIEWS)}, calls


def write(output, cohort, views=None):
    """Manifest and arrays of one toy cohort, both read back from disk."""
    views = toy_views()[0] if views is None else views
    b01.write_cohort(views, cohort, output, world=WORLD, code_commit=COMMIT)
    return json.loads((output / b01.READY_FILE).read_text()), b01.load_arrays(output)


def expected_paths(cohort, twin=1):
    """Independent (base, sign, tick, column) rows; twin 0 is the null twin of a changed path."""
    paths = []
    for base in range(cohort.key.first, cohort.key.first + N_BASE):
        if cohort.target == b01.NO_TARGET:
            path = d0.sample_rows(WORLD, cohort.key.role, 375, replicate=base)
        else:
            target = d0.make_target(WORLD, cohort.target, d0.KL_LEVELS[1])
            path = d0.sample_pair(WORLD, target, replicate=base)[twin]
        if cohort.stratum == d0.PRIVATE_SCALE_X2:
            path[125:, 48:] *= 2.0
        paths.append([path, -path])
    return np.array(paths)


def argv(tmp_path, cohort, device="cuda:0"):
    """Command line of one cohort."""
    return ["--source-csv", str(tmp_path / "l05.csv"), "--checkpoint-dir", str(tmp_path / "l13"),
            "--output", str(tmp_path / "cohort"), "--role", cohort[0], "--stratum", cohort[1],
            "--target", cohort[2], "--device", device, "--code-commit", COMMIT]


def test_reserved_keys_and_clock_are_fixed():
    """Declared counts, disjoint and unused keys, the locked unit, batch and clock."""
    assert KEYS == {
        "DEV": ("DIAG", 3270000, 4), "DEV_POSITIVE": ("ALT", 3275000, 4),
        "DETECTOR_FIT": ("DIAG", 3280000, 32), "NORM": ("NORM", 3290000, 32),
        "CAL": ("CAL", 3300000, 512), "HOLD": ("HOLD", 3310000, 1024),
        "ALT": ("ALT", 3320000, 128)}
    spans = [set(range(key.first, key.first + key.n_base)) for key in KEYS.values()]
    assert not any(left & right for left, right in combinations(spans, 2))
    earlier = set(l24.PROBE_REPLICATES)
    for plan in (risk.FINAL, risk.SMOKE):
        for role, first in plan.first.items():
            earlier |= set(range(first, first + plan.n[role]))
    assert not earlier & set().union(*spans)
    assert (b01.UNIT.world_id, b01.UNIT.init_id, b01.ENCODE_ROWS) == (101, 0, 1024)
    assert b01.KL == d0.KL_LEVELS[1]
    clock = ("ticks", "first_score_tick", "onset_tick", "useful_last_tick")
    assert [l12.HORIZON[name] for name in clock] == [375, 65, 126, 250]


@pytest.mark.parametrize("cohort", (NULL, POSITIVE, CHANGED[-1]))
def test_views_share_one_padded_row_stream(tmp_path, cohort):
    """Every view reads the same ordered batches, and no code of a padding row is stored."""
    views, calls = toy_views()
    manifest, arrays = write(tmp_path / "cohort", cohort, views)
    paths = expected_paths(cohort)
    rows = paths.reshape(-1, 64)
    assert tuple(arrays) == tuple(manifest["views"]) == ARMS
    for index, arm in enumerate(ARMS):
        assert [batch.shape for batch in calls[arm]] == [(1024, 64)] * 3
        stream = np.concatenate(calls[arm])
        np.testing.assert_array_equal(stream[:len(rows)], rows)
        assert not stream[len(rows):].any()
        assert arrays[arm].dtype == np.float64 and not arrays[arm].flags.writeable
        np.testing.assert_array_equal(arrays[arm], codes(index, rows).reshape(N_BASE, 2, 375, 8))
        np.testing.assert_array_equal(arrays[arm][:, 1], -arrays[arm][:, 0])
        assert manifest["views"][arm]["codes_sha256"] == array_sha256(np.array(arrays[arm]))
    assert manifest["input_sha256"] == array_sha256(paths)
    assert manifest["shape"] == [N_BASE, 2, 375, 8] and manifest["signs"] == [1, -1]
    generator, first = manifest["generator"], cohort.key.first
    assert (generator["role"], generator["first"]) == (cohort.key.role, first)
    assert manifest["base_range"] == [first, first + N_BASE]
    found = tuple(manifest[name] for name in ("role", "stratum", "target", "kl_alt_null"))
    level = None if cohort.target == b01.NO_TARGET else d0.KL_LEVELS[1]
    assert found == (cohort.role, cohort.stratum, cohort.target, level)


def test_alt_cohorts_share_the_exact_null_prefix(tmp_path):
    """Targets and strata change no code before the onset tick, and every one changes it after."""
    found = [write(tmp_path / str(number), cohort) for number, cohort in enumerate(CHANGED)]
    manifests = [manifest for manifest, _ in found]
    assert len({manifest["prefix_sha256"] for manifest in manifests}) == 1
    assert len({manifest["input_sha256"] for manifest in manifests}) == len(CHANGED)
    null = expected_paths(CHANGED[0], twin=0)[:, :, :125]
    assert manifests[0]["prefix_sha256"] == array_sha256(np.ascontiguousarray(null))
    for index, arm in enumerate(ARMS):
        prefix = codes(index, null.reshape(-1, 64)).reshape(N_BASE, 2, 125, 8)
        for _, arrays in found:
            np.testing.assert_array_equal(arrays[arm][:, :, :125], prefix)
        digests = {manifest["views"][arm]["prefix_codes_sha256"] for manifest in manifests}
        assert len(digests) == 1
        for (_, left), (_, right) in combinations(found, 2):
            assert (left[arm][:, :, 125] != right[arm][:, :, 125]).any()


@pytest.mark.parametrize("fields", UNDECLARED)
def test_undeclared_cohorts_are_rejected(fields):
    """A wrong role, stratum or target raises before anything is loaded or drawn."""
    with pytest.raises(ValueError, match="undeclared cohort"):
        b01.Cohort(*fields)


@pytest.mark.parametrize("message", BAD_CODES)
def test_bad_codes_leave_no_ready_cohort(tmp_path, message):
    """A view that fails during the write leaves an unavailable directory that is not reused."""
    output, (views, _) = tmp_path / "cohort", toy_views()
    views[PCA] = replace(views[PCA], _encode=BAD_CODES[message])
    with pytest.raises(ValueError, match=message):
        write(output, NULL, views)
    assert output.is_dir() and not (output / b01.READY_FILE).exists()
    with pytest.raises(FileNotFoundError):
        b01.load_arrays(output)
    with pytest.raises(FileExistsError):
        write(output, NULL)


@pytest.mark.parametrize("message", BAD_LINEAGE)
def test_bad_lineage_writes_nothing(tmp_path, message):
    """Missing, foreign or incomplete views raise before the directory exists."""
    with pytest.raises(ValueError, match=message):
        write(tmp_path / "cohort", NULL, BAD_LINEAGE[message](toy_views()[0]))
    assert not (tmp_path / "cohort").exists()


@pytest.mark.parametrize("commit", (None, "", "main", COMMIT[:12]))
def test_code_commit_is_required(tmp_path, commit):
    """A missing or short code identity writes nothing."""
    with pytest.raises(ValueError, match="code commit"):
        b01.write_cohort(toy_views()[0], NULL, tmp_path / "x", world=WORLD, code_commit=commit)
    assert not (tmp_path / "x").exists()


def test_cli_uses_the_verified_loader_once(tmp_path, monkeypatch, capsys):
    """The device check is real, and a toy loader then gives one private, final cohort."""
    dev = (b01.DEV, d0.CLEAN, b01.NO_TARGET)
    with pytest.raises(ValueError, match="device is 'cpu'"):
        b01.main(argv(tmp_path, dev, device="cpu"))
    views, loads = toy_views(d0.make_world(e0.SEED, 101))[0], []
    monkeypatch.setattr(
        l24, "load_views", lambda *args, device: loads.append((*args, device)) or views)
    with pytest.raises(ValueError, match="undeclared cohort"):
        b01.main(argv(tmp_path, UNDECLARED[0]))
    assert not loads and not (tmp_path / "cohort").exists()
    assert b01.main(argv(tmp_path, dev)) == 0
    assert loads == [(tmp_path / "l05.csv", tmp_path / "l13", "cuda:0")]
    text = (tmp_path / "cohort" / b01.READY_FILE).read_text()
    assert str(tmp_path) not in text + capsys.readouterr().out and ".pt" not in text
    assert (tmp_path / "cohort" / ".gitignore").read_text() == "*\n"
    with pytest.raises(FileExistsError):
        b01.main(argv(tmp_path, dev))
    assert len(loads) == 1 and (tmp_path / "cohort" / b01.READY_FILE).read_text() == text

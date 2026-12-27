"""Focused tests of the C04 reservoir cache: toy views, the smoke world and two bases per role."""
import json
from dataclasses import replace
from functools import partial
from itertools import combinations, product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_c04_reference as ref
from experiments import dec27_l4_c04_scores as c04
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import JEPA, array_sha256

WORLD, COMMIT, N_BASE = d0.make_world(e0.SEED, e0.SMOKE.world_id), "0123456789" * 4, 2
SEAL = {"cal_seal_sha256": "a" * 64}
GATES = {d0.HOLD: SEAL, d0.ALT: {**SEAL, "hold_table_sha256": "b" * 64}}
NAMES = ("norm", *(name for names in ref.COHORTS.values() for name in names))


def codes(index, rows):
    """Toy codes that are not odd, so a reflected code is not the code of a reflected row."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * np.abs(rows[:, 56:])


def encode(index, rows):
    """Toy codes of one batch, which must have the shape of the B01 batches."""
    assert rows.shape == (1024, 64)
    return codes(index, rows)


def toy_views():
    """Four distinct toy views with the fields that B01 and L24 check."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed,
              "world_id": WORLD.world_id, "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(encode, index), lambda features: features)
    return views


@pytest.fixture
def root(tmp_path, monkeypatch):
    """B03 cache root of toy cohorts in the smoke world, so no W101 row of any role is drawn."""
    for name, key in list(b01.KEYS.items()):
        monkeypatch.setitem(b01.KEYS, name, key._replace(n_base=N_BASE))
    monkeypatch.setattr(b01, "UNIT", SimpleNamespace(world_id=WORLD.world_id, init_id=0))
    found = tmp_path / "b03"
    found.mkdir()
    for name in NAMES:
        b01.write_cohort(toy_views(), b03.COHORTS[name], found / name, world=WORLD,
                         code_commit=COMMIT)
    return found


def write(root, output, role=b01.DEV, views=None):
    """Manifest of one toy reservoir, with the gates that its role needs."""
    return ref.write_reservoir(views or toy_views(), role, output, cache_root=root,
                               code_commit=COMMIT, gates=GATES.get(role))


def edit(directory, change):
    """Change the manifest of one directory in place."""
    path = directory / b01.READY_FILE
    manifest = json.loads(path.read_text())
    change(manifest)
    path.write_text(json.dumps(manifest))


def test_reserved_keys_are_fixed_and_unused():
    """Declared starts, the B01 base counts and no replicate shared with B01 or the L24 probes."""
    keys = {role: tuple(ref.reservoir_key(role)) for role in ref.FIRST}
    assert keys == {
        "DEV": ("DIAG", 4100000, 4), "CAL": ("DIAG", 4110000, 512),
        "HOLD": ("DIAG", 4120000, 1024), "ALT": ("DIAG", 4130000, 128)}
    spans = [set(range(first, first + n_base)) for _, first, n_base in keys.values()]
    assert not any(left & right for left, right in combinations(spans, 2))
    used = set(l24.PROBE_REPLICATES).union(
        *(range(key.first, key.first + key.n_base) for key in b01.KEYS.values()))
    assert not used & set().union(*spans)
    assert dict(ref.COHORTS) == {
        "DEV": ("dev-null",), "CAL": ("cal-clean", "cal-x2"), "HOLD": ("hold-clean", "hold-x2"),
        "ALT": ("alt-mean-clean", "alt-mean-x2")}


@pytest.mark.parametrize("role", tuple(ref.FIRST))
def test_one_draw_per_base_is_encoded_in_both_orientations(root, tmp_path, role):
    """The stored rows are the reserved DIAG draws, and each orientation has its own codes."""
    output, first = tmp_path / "reservoir", ref.FIRST[role]
    manifest = write(root, output, role)
    cache = ref.load_reservoir(output, role, cache_root=root)
    draws = [d0.sample_rows(WORLD, d0.DIAG, 64, replicate=first + base) for base in (0, 1)]
    raw = np.array([[rows, -rows] for rows in draws])
    np.testing.assert_array_equal(np.load(output / "RAW_ROWS.npy"), raw)
    assert manifest == cache.manifest and manifest["raw_sha256"] == array_sha256(raw)
    assert manifest["base_range"] == [first, first + 2]
    assert manifest["generator"] == {
        "seed": WORLD.seed, "world_id": WORLD.world_id, "role": "DIAG", "first": first,
        "n_base": 2}
    assert tuple(manifest["monitors"]) == ref.COHORTS[role]
    assert manifest["gates"] == GATES.get(role, {})
    for index, found in enumerate(cache.arrays.values()):
        expected = codes(index, raw.reshape(-1, 64)).reshape(2, 2, 64, 8)
        np.testing.assert_array_equal(found, expected)
        assert not found.flags.writeable and (found[:, 1] != -found[:, 0]).any()


def test_adapter_takes_one_reservoir_for_both_conditions(root, tmp_path):
    """Raw codes go to the accepted arm, which maps them by the toy NORM fit and nests them."""
    write(root, tmp_path / "reservoir", d0.CAL)
    reference = ref.load_reservoir(tmp_path / "reservoir", d0.CAL, cache_root=root).arrays
    fits = b03.load_norm(root)[0]
    for name, (arm, fit) in product(ref.COHORTS[d0.CAL], fits.items()):
        monitored = b01.load_arrays(root / name)[arm]
        found = c04.score_arm(c04.INDEPENDENT, fit, monitored, reference[arm])
        rows, pool = (b02.diagonal(fit, part) for part in (monitored, reference[arm]))
        gaps = {w: rows[:, :, 128 - w:128].mean(axis=2) - pool[:, :, :w].mean(axis=2)
                for w in (16, 32, 64)}
        expected = np.max([w / 2 * np.sum(gap ** 2, axis=-1) for w, gap in gaps.items()], axis=0)
        np.testing.assert_allclose(found.path[..., 127], expected, rtol=1e-10)
        assert (c04.attained_clock(found) == 128).all()


def test_gates_come_before_any_read(tmp_path):
    """A final role without its exact gate digests raises before the cache root is read."""
    bad = ((d0.HOLD, None), (d0.HOLD, GATES[d0.ALT]), (d0.ALT, SEAL), (d0.CAL, SEAL),
           (d0.HOLD, {"cal_seal_sha256": "a" * 63}), ("NORM", None))
    for role, gates in bad:
        with pytest.raises(ValueError, match="gates|hex digits|role must be"):
            ref.write_reservoir({}, role, tmp_path / "reservoir", cache_root=tmp_path / "none",
                                code_commit=COMMIT, gates=gates)
    assert not (tmp_path / "reservoir").exists()


def test_foreign_inputs_write_nothing(root, tmp_path):
    """Another state, another monitored prefix or a place in the B03 root is refused."""
    output, views = tmp_path / "reservoir", toy_views()
    fields = MappingProxyType({**views[JEPA].fields, "state_sha256": "other"})
    with pytest.raises(ValueError, match="loaded views"):
        write(root, output, views={**views, JEPA: replace(views[JEPA], fields=fields)})
    with pytest.raises(ValueError, match="outside the B03 cache root"):
        write(root, root / "reservoir")
    edit(root / "cal-x2", lambda manifest: manifest.update(prefix_sha256="other"))
    with pytest.raises(ValueError, match="CAL pair prefix_sha256"):
        write(root, output, d0.CAL)
    assert not output.exists() and not (root / "reservoir").exists()


def test_failed_view_leaves_no_marker(root, tmp_path):
    """An interrupted directory is not READY and is not reused."""
    output, views = tmp_path / "reservoir", toy_views()
    views[PCA] = replace(views[PCA], _encode=lambda rows: np.full((len(rows), 8), np.nan))
    with pytest.raises(ValueError, match="codes must be finite"):
        write(root, output, views=views)
    assert output.is_dir() and not (output / b01.READY_FILE).exists()
    with pytest.raises(FileNotFoundError):
        ref.load_reservoir(output, b01.DEV, cache_root=root)
    with pytest.raises(FileExistsError):
        write(root, output)


@pytest.mark.parametrize("message, change", (
    ("reservoir role", lambda manifest: manifest.update(role="CAL")),
    ("reservoir base_range", lambda manifest: manifest.update(base_range=[4100001, 4100003])),
    ("reservoir sources", lambda manifest: manifest["sources"].popitem()),
    ("reservoir fields", lambda manifest: manifest.pop("versions")),
    ("reservoir views", lambda manifest: manifest["views"][JEPA].update(readout_sha256="x")),
    ("RAW_ROWS sha256", lambda manifest: manifest.update(raw_sha256="x")),
    ("PCA sha256", lambda manifest: manifest["views"][PCA].update(codes_sha256="x"))))
def test_changed_manifests_are_refused(root, tmp_path, message, change):
    """Role, keys, sources, state, basis and digests must be the declared ones."""
    write(root, tmp_path / "reservoir")
    edit(tmp_path / "reservoir", change)
    with pytest.raises(ValueError, match=message):
        ref.load_reservoir(tmp_path / "reservoir", b01.DEV, cache_root=root)


def test_role_and_monitor_identity_are_checked(root, tmp_path):
    """A DEV reservoir is no CAL reservoir, and it belongs to one exact monitored cohort."""
    write(root, tmp_path / "reservoir")
    with pytest.raises(ValueError, match="reservoir role"):
        ref.load_reservoir(tmp_path / "reservoir", d0.CAL, cache_root=root)
    edit(root / "dev-null", lambda manifest: manifest.update(input_sha256="other"))
    with pytest.raises(ValueError, match="reservoir monitors"):
        ref.load_reservoir(tmp_path / "reservoir", b01.DEV, cache_root=root)


@pytest.mark.parametrize("change", (
    lambda raw: raw[::-1], lambda raw: raw[:, :1].repeat(2, axis=1), lambda raw: 2.0 * raw))
def test_rows_must_replay_even_with_a_matching_digest(root, tmp_path, change):
    """Swapped bases, a missing reflection and scaled rows fail the replay of the draws."""
    output = tmp_path / "reservoir"
    write(root, output)
    raw = np.ascontiguousarray(change(np.load(output / "RAW_ROWS.npy")))
    np.save(output / "RAW_ROWS.npy", raw)
    edit(output, lambda manifest: manifest.update(raw_sha256=array_sha256(raw)))
    with pytest.raises(ValueError, match="reflected pair of its own draw"):
        ref.load_reservoir(output, b01.DEV, cache_root=root)


def test_cli_opens_dev_and_cal_only(root, tmp_path, monkeypatch, capsys):
    """HOLD and ALT stop at the parser, and verify repeats the report without loading a view."""
    output, loads = tmp_path / "reservoir", []
    monkeypatch.setattr(
        l24, "load_views", lambda *args, device: loads.append((*args, device)) or toy_views())
    shared = ["--cache-root", str(root), "--reservoir", str(output)]
    inputs = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
              "--code-commit", COMMIT]
    for role in (d0.HOLD, d0.ALT):
        for argv in (["encode", *inputs], ["verify"]):
            with pytest.raises(SystemExit):
                ref.main([*argv, "--role", role, *shared])
    assert not loads and not output.exists()
    capsys.readouterr()
    assert ref.main(["encode", *inputs, "--role", "CAL", *shared]) == 0
    encoded = capsys.readouterr().out
    assert ref.main(["verify", "--role", "CAL", *shared]) == 0
    assert capsys.readouterr().out == encoded and len(loads) == 1
    assert str(tmp_path) not in encoded + (output / b01.READY_FILE).read_text()
    with pytest.raises(FileExistsError):
        ref.main(["encode", *inputs, "--role", "CAL", *shared])
    assert len(loads) == 1

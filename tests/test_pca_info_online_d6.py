import copy
import functools
import hashlib
import importlib
import io
import itertools
import json
import math
import os
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

from jepadrift.data_loader import sp500

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "configs" / "pca_info_online_d6_draft.yaml"
REL = "data/derived/d3_239"
T_FIX = 5100
N_FIX = 239
CUT = 5031
ROLES = ("REF", "FIT", "DEV_NULL", "DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE")
FIXED_ANCHORS = ((0, "2000-01-04"), (1255, "2004-12-31"), (4024, "2015-12-31"), (4025, "2016-01-04"),
                 (5030, "2019-12-31"), (5031, "2020-01-02"), (T_FIX - 1, "2020-04-30"))


@pytest.fixture
def d6():
    return importlib.import_module("experiments.pca_info_online_d6")


@functools.lru_cache(maxsize=1)
def _config_text():
    return CONFIG.read_text()


def _cfg():
    return yaml.safe_load(_config_text())


def _rows():
    return {role: tuple(blk["rows"]) for role, blk in _cfg()["source"]["blocks"].items()}


@functools.lru_cache(maxsize=1)
def _base():
    anchors = list(FIXED_ANCHORS)
    for blk in _cfg()["source"]["blocks"].values():
        anchors += [(blk["rows"][0], blk["dates"][0]), (blk["rows"][1] - 1, blk["dates"][1])]
    anchors.sort()
    days = np.empty(T_FIX, dtype="datetime64[D]")
    for (r0, d0), (r1, d1) in zip(anchors, anchors[1:]):
        x0, x1 = (np.datetime64(d, "D").astype(np.int64) for d in (d0, d1))
        assert x1 - x0 >= r1 - r0 > 0
        k = np.arange(r1 - r0 + 1, dtype=np.int64)
        days[r0:r1 + 1] = (x0 + k * (x1 - x0) // (r1 - r0)).astype("datetime64[D]")
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(320601)))
    ret = 0.01 * rng.standard_normal((T_FIX, N_FIX))
    ret[0] = np.nan
    ret[5:40, 3] = np.nan
    assets = [f"S{j:03d}" for j in rng.permutation(N_FIX)]
    ret.flags.writeable = False
    days.flags.writeable = False
    return ret, days, tuple(assets)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _days_sha(days):
    return _sha("".join(f"{day}\n" for day in days).encode("ascii"))


def _calendar_sha(blocks):
    rows = []
    for role in ROLES:
        block = blocks[role]
        rows.append([role, block["segment"], *block["rows"], *block["dates"], block["n"],
                     block["n_starts"], block["dates_sha256"]])
    return _sha(json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode("ascii"))


def _block_sha(block):
    return _sha(np.ascontiguousarray(block, dtype="<f8").tobytes())


def _assets_sha(assets):
    return _sha(json.dumps(list(assets), separators=(",", ":"), ensure_ascii=True).encode("ascii"))


def _fixture(root, ret=None, days=None, assets=None, edit_splits=None, edit_manifest=None):
    base_ret, base_days, base_assets = _base()
    ret = base_ret if ret is None else ret
    days = base_days if days is None else days
    assets = list(base_assets if assets is None else assets)
    out = root / REL
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "ret_wide.npy", np.asfortranarray(ret))
    np.save(out / "dates.npy", days)
    (out / "assets.json").write_text(json.dumps(assets) + "\n")
    splits = {"dataset": "d3_239", "embargo_trading_days": sp500.EMBARGO, "convention": "synthetic fixture",
              "segments": sp500._realize_segments(days)}
    if edit_splits is not None:
        edit_splits(splits, days)
    (out / "splits.yaml").write_text(yaml.safe_dump(splits, sort_keys=False))
    span = {"first_date": str(days[0]), "last_date": str(days[-1])}
    outputs = [
        {"path": f"{REL}/ret_wide.npy", "sha256": sp500._sha256(out / "ret_wide.npy"), "rows": int(ret.shape[0]),
         **span},
        {"path": f"{REL}/dates.npy", "sha256": sp500._sha256(out / "dates.npy"), "rows": int(days.shape[0]), **span},
        {"path": f"{REL}/assets.json", "sha256": sp500._sha256(out / "assets.json"), "assets": len(assets)},
        {"path": f"{REL}/splits.yaml", "sha256": sp500._sha256(out / "splits.yaml")},
    ]
    manifest = {"datasets": {"d3_239": {"inputs": [], "outputs": outputs}}}
    if edit_manifest is not None:
        edit_manifest(manifest)
    (root / "data" / "derived" / "MANIFEST.json").write_text(json.dumps(manifest))
    cfg = _cfg()
    source = cfg["source"]
    source["assets_order_sha256"] = _assets_sha(assets)
    source["splits_sha256"] = sp500._sha256(out / "splits.yaml")
    for blk in source["blocks"].values():
        blk["dates_sha256"] = _days_sha(days[blk["rows"][0]:blk["rows"][1]])
    source["calendar_sha256"] = _calendar_sha(source["blocks"])
    return cfg


def _flip(digest):
    return ("1" if digest[0] == "0" else "0") + digest[1:]


def _deny(*args, **kwargs):
    raise AssertionError("forbidden call")


def _npy_offset(path):
    with open(path, "rb") as handle:
        assert np.lib.format.read_magic(handle) == (1, 0)
        np.lib.format.read_array_header_1_0(handle)
        return handle.tell()


def _payload_reads(offset, roles):
    rows = _rows()
    return [(8 * (rows[role][1] - rows[role][0]), offset + 8 * (j * T_FIX + rows[role][0]))
            for role in roles for j in range(N_FIX)]


class _Spy:

    def __init__(self, d6, monkeypatch):
        self.opened, self.reads, self._names = [], [], {}
        real_open, real_pread = d6._open_ro, d6._pread

        def open_ro(path):
            fd = real_open(path)
            self._names[fd] = Path(path).name
            self.opened.append(Path(path).name)
            return fd

        def pread(fd, size, offset):
            self.reads.append((self._names.get(fd), size, offset))
            return real_pread(fd, size, offset)

        monkeypatch.setattr(d6, "_open_ro", open_ro)
        monkeypatch.setattr(d6, "_pread", pread)

    def of(self, name):
        return [(size, offset) for fname, size, offset in self.reads if fname == name]


def _forbid_whole_file(d6, monkeypatch):
    for name in ("load", "memmap", "fromfile"):
        monkeypatch.setattr(d6.np, name, _deny)
    real_open = io.open

    def guarded(file, *args, **kwargs):
        if str(file).endswith(".npy"):
            raise AssertionError("buffered NPY open")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(io, "open", guarded)
    monkeypatch.setattr("builtins.open", guarded)


def test_d6_r1_signed_config_validates_without_file_access(d6, monkeypatch):
    spy = _Spy(d6, monkeypatch)
    cfg = _cfg()
    spec = d6.validate_spec(cfg)
    assert _calendar_sha(cfg["source"]["blocks"]) == "99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581"
    assert d6.dates_sha256(np.array(["2019-12-31"], dtype="datetime64[D]")) == _sha(b"2019-12-31\n")
    assert spy.opened == []
    assert list(spec["blocks"]) == list(ROLES)
    assert {role: (blk["a"], blk["b"]) for role, blk in spec["blocks"].items()} == _rows()
    signed_starts = {role: blk["n_starts"] for role, blk in _cfg()["source"]["blocks"].items()}
    assert {role: blk["n_starts"] for role, blk in spec["blocks"].items()} == signed_starts
    assert (spec["first_disallowed_row"], spec["embargo"], spec["horizon"]) == (CUT, sp500.EMBARGO, 250)


SPEC_MUTATIONS = [
    pytest.param(("schema_version",), "pca_info_online/d6/2", "schema_version", id="schema"),
    pytest.param(("scope", "dataset"), "d3_500", "variant", id="dataset_variant"),
    pytest.param(("source", "directory"), "data/derived/d3_500", "variant", id="directory_variant"),
    pytest.param(("source", "directory"), "data/copied/d3_239", "variant", id="directory_alternate"),
    pytest.param(("source", "directory"), "../derived/d3_239", "unsafe path", id="traversal"),
    pytest.param(("source", "directory"), "/srv/data/derived/d3_239", "unsafe path", id="absolute"),
    pytest.param(("source", "manifest"), "data/derived/../MANIFEST.json", "unsafe path", id="manifest_traversal"),
    pytest.param(("source", "returns_file"), "ret_wide.npz", "file name", id="returns_name"),
    pytest.param(("source", "extra"), 1, "unexpected keys", id="extra_source_key"),
    pytest.param(("source", "blocks", "MONITOR"), {}, "unexpected keys", id="extra_role"),
    pytest.param(("source", "blocks", "REF", "rows"), [1256.0, 1756.0], "rows type", id="float_rows"),
    pytest.param(("source", "blocks", "REF", "rows"), [True, 1756], "rows type", id="bool_rows"),
    pytest.param(("source", "blocks", "FIT", "n"), "750", "n type", id="string_n"),
    pytest.param(("source", "blocks", "DEV_ALT", "dates"), ["2011-12-6", "2013-02-15"], "ISO", id="iso"),
    pytest.param(("source", "embargo_sessions"), 64, "embargo", id="embargo_value"),
    pytest.param(("source", "blocks", "FIT", "rows"), [1700, 2450], "overlapping", id="overlap"),
    pytest.param(("source", "blocks", "FIT", "rows"), [1820, 2570], "embargo gap", id="short_gap"),
    pytest.param(("source", "blocks", "CAL", "rows"), [3376, 3776], "signed", id="unsigned_rows"),
    pytest.param(("source", "blocks", "ALT_BUNDLE", "rows"), [4955, 5355], "post-2019", id="post2019_rows"),
    pytest.param(("source", "blocks", "HOLD", "segment"), "pretrain", "segment", id="segment"),
    pytest.param(("monitor", "H"), 401, "horizon", id="horizon_value"),
    pytest.param(("monitor", "H"), 250.0, "horizon", id="horizon_type"),
    pytest.param(("source", "blocks", "CAL", "n_starts"), 150, "n_starts", id="path_starts"),
    pytest.param(("source", "blocks", "REF", "n_starts"), 1, "n_starts", id="fit_starts"),
    pytest.param(("source", "calendar_sha256"), "Z" * 64, "sha256 format", id="sealed_format"),
]


@pytest.mark.parametrize("path, value, match", SPEC_MUTATIONS)
def test_d6_r1_rejects_spec_mutations(d6, path, value, match):
    cfg = _cfg()
    node = cfg
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(d6.D6SourceError, match=match):
        d6.validate_spec(cfg)


def test_d6_r1_role_blocks_match_canonical_loader_on_pre2020_fixture(d6, tmp_path):
    cfg = _fixture(tmp_path)
    ret, dates, assets = sp500._load_wide(tmp_path / REL)
    src = d6.inspect_sources(cfg, tmp_path)
    assert src["assets"] == assets
    assert src["days"].tobytes() == np.ascontiguousarray(dates[:CUT]).tobytes()
    hashes = d6.hash_blocks(cfg, tmp_path)
    for role, (a, b) in _rows().items():
        expected = np.ascontiguousarray(ret[a:b])
        assert hashes[role] == _block_sha(expected)
        block, prov = d6.load_role(cfg, tmp_path, role, sealed_block_sha256=hashes[role])
        assert block.dtype.str == "<f8" and block.flags.c_contiguous and block.shape == (b - a, N_FIX)
        assert block.tobytes() == expected.tobytes()
        assert prov["rows"] == [a, b] and prov["dates_sha256"] == _days_sha(dates[a:b])
        assert all(isinstance(value, (str, int, list)) for value in prov.values())


def test_d6_r1_reads_exact_column_spans_with_positioned_io(d6, tmp_path, monkeypatch):
    cfg = _fixture(tmp_path)
    off_r = _npy_offset(tmp_path / REL / "ret_wide.npy")
    off_d = _npy_offset(tmp_path / REL / "dates.npy")
    a, b = _rows()["CAL"]
    sealed = _block_sha(_base()[0][a:b])
    _forbid_whole_file(d6, monkeypatch)
    spy = _Spy(d6, monkeypatch)
    block, _ = d6.load_role(cfg, tmp_path, "CAL", sealed_block_sha256=sealed)
    assert block.shape == (b - a, N_FIX)
    assert spy.of("dates.npy") == [(10, 0), (off_d - 10, 10), (8 * CUT, off_d)]
    assert spy.of("ret_wide.npy") == [(10, 0), (off_r - 10, 10)] + _payload_reads(off_r, ("CAL",))
    assert spy.opened.index("dates.npy") < spy.opened.index("ret_wide.npy")
    assert spy.opened.count("ret_wide.npy") == 2


def test_d6_r1_hash_route_covers_every_role_without_numeric_checks(d6, tmp_path, monkeypatch):
    ret = _base()[0].copy()
    rows = _rows()
    ret.view("<u8")[rows["CAL"][0] + 3, 5] = 0x7FF0000000000001
    ret[rows["HOLD"][0]:rows["HOLD"][1], 9] = 0.0
    cfg = _fixture(tmp_path, ret=ret)
    off_r = _npy_offset(tmp_path / REL / "ret_wide.npy")
    monkeypatch.setattr(d6, "_check_numeric", _deny)
    monkeypatch.setattr(d6.np, "isfinite", _deny)
    spy = _Spy(d6, monkeypatch)
    hashes = d6.hash_blocks(cfg, tmp_path)
    assert list(hashes) == list(ROLES)
    assert hashes == {role: _block_sha(ret[a:b]) for role, (a, b) in rows.items()}
    assert spy.of("ret_wide.npy") == [(10, 0), (off_r - 10, 10)] + _payload_reads(off_r, ROLES)
    monkeypatch.undo()
    with pytest.raises(d6.D6SourceError, match="non-finite"):
        d6.load_role(cfg, tmp_path, "CAL", sealed_block_sha256=hashes["CAL"])
    with pytest.raises(d6.D6SourceError, match="constant column"):
        d6.load_role(cfg, tmp_path, "HOLD", sealed_block_sha256=hashes["HOLD"])


def test_d6_r1_poisoned_unused_and_post2019_rows_never_reach_role_blocks(d6, tmp_path):
    rows = _rows()
    clean_root, poison_root = tmp_path / "clean", tmp_path / "poison"
    clean = _fixture(clean_root)
    ret, days = _base()[0].copy(), _base()[1].copy()
    used = np.zeros(T_FIX, dtype=bool)
    for a, b in rows.values():
        used[a:b] = True
    ret[~used] = np.inf
    ret[CUT::2] = np.nan
    days[CUT:] = days[CUT:][::-1].copy()
    poisoned = _fixture(poison_root, ret=ret, days=days)
    assert poisoned["source"]["calendar_sha256"] == clean["source"]["calendar_sha256"]
    hashes = d6.hash_blocks(clean, clean_root)
    assert d6.hash_blocks(poisoned, poison_root) == hashes
    for role in ROLES:
        x_clean, _ = d6.load_role(clean, clean_root, role, sealed_block_sha256=hashes[role])
        x_poison, _ = d6.load_role(poisoned, poison_root, role, sealed_block_sha256=hashes[role])
        assert x_poison.tobytes() == x_clean.tobytes()
    with pytest.raises(d6.D6SourceError, match="unapproved role"):
        d6.load_role(poisoned, poison_root, "MONITOR", sealed_block_sha256=hashes["HOLD"])
    routed = copy.deepcopy(poisoned)
    routed["source"]["blocks"]["ALT_BUNDLE"]["rows"] = [CUT, CUT + 400]
    with pytest.raises(d6.D6SourceError, match="post-2019"):
        d6.hash_blocks(routed, poison_root)


def _swapped_assets(root):
    assets = list(_base()[2])
    assets[0], assets[1] = assets[1], assets[0]
    cfg = _fixture(root, assets=assets)
    cfg["source"]["assets_order_sha256"] = _assets_sha(_base()[2])
    return cfg


def _duplicate_asset(root):
    assets = list(_base()[2])
    assets[1] = assets[0]
    return _fixture(root, assets=assets)


def _non_monotone(root):
    days = _base()[1].copy()
    days[[1790, 1791]] = days[[1791, 1790]]
    return _fixture(root, days=days)


def _shifted_block_date(root):
    days = _base()[1].copy()
    a, b = _rows()["CAL"]
    k = next(i for i in range(a + 1, b - 2) if days[i + 1] - days[i] >= np.timedelta64(2, "D"))
    days[k] += np.timedelta64(1, "D")
    cfg = _fixture(root, days=days)
    cfg["source"]["blocks"]["CAL"]["dates_sha256"] = _days_sha(_base()[1][a:b])
    return cfg


def _moved_endpoint(root):
    days = _base()[1].copy()
    b = _rows()["REF"][1]
    days[b - 1] -= np.timedelta64(1, "D")
    assert days[b - 2] < days[b - 1]
    return _fixture(root, days=days)


def _double_embargo(root):
    def edit(splits, days):
        splits["segments"]["calib"]["first_day"] = sp500._as_date(days[_rows()["HOLD"][0] + 65])
    return _fixture(root, edit_splits=edit)


def _late_pretrain(root):
    def edit(splits, days):
        splits["segments"]["pretrain"]["first_day"] = sp500._as_date(days[_rows()["REF"][0] + 1])
    return _fixture(root, edit_splits=edit)


def _manifest_edit(change):
    return lambda root: _fixture(root, edit_manifest=change)


def _sealed_flip(*path):
    def build(root):
        cfg = _fixture(root)
        node = cfg["source"]
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = _flip(node[path[-1]])
        return cfg
    return build


def _rewritten_dates(transform):
    def build(root):
        cfg = _fixture(root)
        np.save(root / REL / "dates.npy", transform(_base()[1]))
        return cfg
    return build


def _bump_dates_rows(manifest):
    manifest["datasets"]["d3_239"]["outputs"][1]["rows"] += 1


def _drop_returns_entry(manifest):
    del manifest["datasets"]["d3_239"]["outputs"][0]


def _rename_variant(manifest):
    manifest["datasets"] = {"d3_500": manifest["datasets"].pop("d3_239")}


TAMPER = [
    pytest.param(_sealed_flip("calendar_sha256"), "calendar_sha256 mismatch", id="calendar_seal"),
    pytest.param(_sealed_flip("blocks", "REF", "dates_sha256"), "REF: dates_sha256 mismatch", id="ref_dates_seal"),
    pytest.param(_sealed_flip("splits_sha256"), "splits_sha256 mismatch", id="splits_seal"),
    pytest.param(_sealed_flip("assets_order_sha256"), "noncanonical asset order", id="assets_seal"),
    pytest.param(_swapped_assets, "noncanonical asset order", id="assets_swapped"),
    pytest.param(_duplicate_asset, "duplicate asset", id="assets_duplicate"),
    pytest.param(_non_monotone, "strictly increasing", id="non_monotone"),
    pytest.param(_shifted_block_date, "CAL: dates_sha256 mismatch", id="cal_date_shift"),
    pytest.param(_moved_endpoint, "REF: ISO endpoint", id="ref_endpoint"),
    pytest.param(_double_embargo, "single embargo", id="double_embargo"),
    pytest.param(_late_pretrain, "pretrain start", id="late_pretrain"),
    pytest.param(_manifest_edit(_bump_dates_rows), "manifest rows", id="manifest_rows"),
    pytest.param(_manifest_edit(_drop_returns_entry), "manifest entry", id="manifest_missing"),
    pytest.param(_manifest_edit(_rename_variant), "manifest dataset", id="manifest_variant"),
    pytest.param(_rewritten_dates(lambda days: days.astype(np.int64)), "calendar header", id="dates_dtype"),
    pytest.param(_rewritten_dates(lambda days: days[:CUT - 31]), "calendar header", id="dates_short"),
]


@pytest.mark.parametrize("build, match", TAMPER)
def test_d6_r1_rejects_tampered_metadata_before_opening_returns(d6, tmp_path, monkeypatch, build, match):
    cfg = build(tmp_path)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6SourceError, match=match):
        d6.hash_blocks(cfg, tmp_path)
    assert "ret_wide.npy" not in spy.opened


HEADER_CASES = [
    pytest.param(lambda r: np.ascontiguousarray(r), None, "returns header", id="c_order"),
    pytest.param(lambda r: np.asfortranarray(r.astype("<f4")), None, "returns header", id="float32"),
    pytest.param(lambda r: np.asfortranarray(r.astype(">f8")), None, "returns header", id="big_endian"),
    pytest.param(lambda r: np.asfortranarray(np.hstack([r, r[:, :1]])), None, "returns header", id="extra_column"),
    pytest.param(lambda r: np.asfortranarray(r[:-1]), None, "returns header", id="missing_row"),
    pytest.param(lambda r: np.asfortranarray(r), (2, 0), "returns header", id="npy_v2"),
]


@pytest.mark.parametrize("make, version, match", HEADER_CASES)
def test_d6_r1_rejects_returns_header_before_payload(d6, tmp_path, monkeypatch, make, version, match):
    cfg = _fixture(tmp_path)
    with open(tmp_path / REL / "ret_wide.npy", "wb") as handle:
        np.lib.format.write_array(handle, make(_base()[0]), version=version)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6SourceError, match=match):
        d6.hash_blocks(cfg, tmp_path)
    assert {offset for _, offset in spy.of("ret_wide.npy")} <= {0, 10}


def test_d6_r1_rejects_truncated_returns_before_payload(d6, tmp_path, monkeypatch):
    cfg = _fixture(tmp_path)
    path = tmp_path / REL / "ret_wide.npy"
    os.truncate(path, path.stat().st_size - 8)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6SourceError, match="returns size"):
        d6.hash_blocks(cfg, tmp_path)
    assert {offset for _, offset in spy.of("ret_wide.npy")} <= {0, 10}


def test_d6_r1_detects_modified_block_bytes_and_replaced_returns(d6, tmp_path):
    rows = _rows()
    clean_root, mod_root = tmp_path / "clean", tmp_path / "mod"
    clean = _fixture(clean_root)
    sealed = d6.hash_blocks(clean, clean_root)
    ret = _base()[0].copy()
    a = rows["CAL"][0]
    ret[a + 7, 11] = np.nextafter(ret[a + 7, 11], np.inf)
    modified = _fixture(mod_root, ret=ret)
    with pytest.raises(d6.D6SourceError, match="sealed block hash mismatch"):
        d6.load_role(modified, mod_root, "CAL", sealed_block_sha256=sealed["CAL"])
    block, _ = d6.load_role(modified, mod_root, "HOLD", sealed_block_sha256=sealed["HOLD"])
    assert block.shape == (rows["HOLD"][1] - rows["HOLD"][0], N_FIX)
    src = d6.inspect_sources(clean, clean_root)
    staged = clean_root / REL / "staged.npy"
    np.save(staged, np.asfortranarray(_base()[0]))
    os.replace(staged, clean_root / REL / "ret_wide.npy")
    with pytest.raises(d6.D6SourceError, match="changed after inspection"):
        d6.block_hashes(src)


@pytest.mark.parametrize("inside_root", [True, False])
def test_d6_r1_rejects_links_on_canonical_source_paths(d6, tmp_path, inside_root):
    root = tmp_path / "root"
    store = (root if inside_root else tmp_path) / "store"
    cfg = _fixture(root)
    store.mkdir()
    os.replace(root / REL / "assets.json", store / "assets.json")
    (root / REL / "assets.json").symlink_to(store / "assets.json")
    with pytest.raises(d6.D6SourceError, match="unsafe path"):
        d6.hash_blocks(cfg, root)


@pytest.mark.parametrize("role, sealed, match", [
    ("MONITOR", "0" * 64, "unapproved role"),
    ("ref", "0" * 64, "unapproved role"),
    ("REF", "0" * 63, "sealed block hash format"),
    ("REF", "A" * 64, "sealed block hash format"),
])
def test_d6_r1_rejects_unapproved_requests_before_file_access(d6, tmp_path, monkeypatch, role, sealed, match):
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6SourceError, match=match):
        d6.load_role(_cfg(), tmp_path, role, sealed_block_sha256=sealed)
    assert spy.opened == []


@pytest.mark.parametrize(("name", "count"), [
    ("D6_PRIMARY_DESCRIPTIVE", 111_200),
    ("D6_REDUCED_DESCRIPTIVE", 71_200),
])
def test_d6_r1_core_seed_plan_seals(d6, name, count, monkeypatch):
    cfg = _cfg()
    with monkeypatch.context() as guard:
        guard.setattr(d6.np.random, "SeedSequence", _deny)
        plan = d6.seed_plan(cfg, name)
    assert len(plan["keys"]) == len(set(plan["keys"])) == count
    assert plan["keys"] == sorted(plan["keys"])
    assert plan["sha256"] == cfg["profiles"][name]["seed_plan_sha256"]


def _core_cfg():
    cfg = _cfg()
    cfg["seed"].update(root=323602, domain=0x44360002)
    cfg["profiles"]["SYNTHETIC"] = {
        "seed_variant": 3,
        "sizes": {role: 24 for role in cfg["profiles"]["D6_PRIMARY_DESCRIPTIVE"]["sizes"]},
    }
    cfg["profiles"]["SYNTHETIC"]["sizes"]["ALT_PER_FAMILY"] = 8
    cfg["inference"]["bootstrap_replicates"] = 8
    return cfg


def _core_rng(*words):
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(words)))


def _core_provenance(role, rows):
    record = _cfg()["source"]["blocks"][role]
    return {"role": role, "rows": record["rows"], "dates": record["dates"],
            "dates_sha256": record["dates_sha256"], "block_sha256": _block_sha(rows)}


def test_d6_r1_core_seed_pairing_contiguous_rows_and_global_signs(d6):
    from jepadrift.injection import symmetrize

    cfg, role = _core_cfg(), "ALT_BUNDLE"
    a, b = _rows()[role]
    X = _base()[0][a:b]
    prov = _core_provenance(role, X)
    starts, signs, windows = d6.draw_paths(X, prov, cfg, "SYNTHETIC", role, [0, 5, 23])
    assert d6.seed_words(cfg, "SYNTHETIC", role, "START", None, 0) == (32, 323602, 0x44360002, 3, 5, 1, 0, 0)
    assert starts[0] == _core_rng(32, 323602, 0x44360002, 3, 5, 1, 0, 0).integers(0, 151, dtype=np.int64)
    signed, eps = symmetrize(X[starts[0]:starts[0] + 250], _core_rng(32, 323602, 0x44360002, 3, 5, 2, 0, 0))
    np.testing.assert_array_equal(signs[0], eps)
    np.testing.assert_array_equal(signed, signs[0, :, None] * windows[0])
    np.testing.assert_array_equal(np.outer(signed[0], signed[0]), np.outer(windows[0, 0], windows[0, 0]))
    for data, single in zip((starts, signs, windows), d6.draw_paths(X, prov, cfg, "SYNTHETIC", role, [5])):
        np.testing.assert_array_equal(data[1:2], single)
    with pytest.raises(ValueError, match="outside"):
        d6.seed_words(cfg, "SYNTHETIC", role, "DIRECTION", "F_HEAD_RESIDUAL", 8)
    with pytest.raises(ValueError, match="outside"):
        d6.seed_words(cfg, "SYNTHETIC", role, "SIGN", "F_HEAD_RESIDUAL", 0)
    with pytest.raises(ValueError, match="outside"):
        d6.seed_words(cfg, "SYNTHETIC", role, "START", None, True)
    for indices in ([1, 1], [2, 1], [-1]):
        with pytest.raises(ValueError, match="replicate"):
            d6.draw_paths(X, prov, cfg, "SYNTHETIC", role, indices)


@pytest.fixture(scope="module")
def core_panel():
    X = _core_rng(32, 6, 11).standard_normal((250, 239))
    return X * np.linspace(0.002, 0.2, 239) + np.linspace(0.0001, 0.01, 239)


def test_d6_r1_core_fit_provenance_zero_center_and_legacy_equivalence(d6, core_panel):
    from experiments import pca_info_online as historical

    ref_x, fit_x = np.tile(core_panel, (2, 1)), np.tile(core_panel, (3, 1))
    ref = d6.fit_frame(ref_x, _core_provenance("REF", ref_x), "REF")
    fit = d6.fit_frame(fit_x, _core_provenance("FIT", fit_x), "FIT")
    assert ref["rows"] != fit["rows"] and ref["block_sha256"] != fit["block_sha256"]
    expected = historical.fit_record(fit_x, 20)
    np.testing.assert_allclose(fit["lam"], expected["lam"], rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(fit["V"][:, :22], expected["V"][:, :22], rtol=1e-10, atol=1e-12)
    np.testing.assert_array_equal(fit["mean"], expected["mean"])
    assert np.any(fit["mean"] != 0)
    np.testing.assert_array_equal(fit["center"], np.zeros(239))
    np.testing.assert_allclose(fit["W"].T @ fit["sigma"] @ fit["W"], np.eye(20), rtol=1e-10, atol=1e-12)


def test_d6_r1_core_does_not_fit_wrong_role_or_forged_row_count(d6, core_panel, monkeypatch):
    monkeypatch.setattr(d6, "ledoit_wolf", _deny)
    with pytest.raises(ValueError, match="role"):
        d6.fit_frame(core_panel, _core_provenance("HOLD", core_panel), "HOLD")
    with pytest.raises(ValueError, match="shape"):
        d6.fit_frame(core_panel, _core_provenance("REF", core_panel), "REF")


@pytest.mark.parametrize(("sign", "error"), [(1, "eigengap"), (-1, "SPD")])
def test_d6_r1_core_refuses_invalid_spectra(d6, core_panel, monkeypatch, sign, error):
    X = np.tile(core_panel, (2, 1))
    monkeypatch.setattr(d6, "ledoit_wolf", lambda _: (sign * np.eye(239), 0.0))
    with pytest.raises(ValueError, match=error):
        d6.fit_frame(X, _core_provenance("REF", X), "REF")


def test_d6_r1_core_ref_direction_support_and_mahalanobis(d6, core_panel):
    cfg = _core_cfg()
    X = np.tile(core_panel, (2, 1))
    ref = d6.fit_frame(X, _core_provenance("REF", X), "REF")
    for family, axes in cfg["drift"]["families"].items():
        delta = d6.draw_directions(ref, cfg, "SYNTHETIC", "ALT_BUNDLE", family, [0, 4])
        coefficients = (delta @ ref["V"]) / np.sqrt(ref["lam"])
        support = np.arange(2, 22) if axes is None else np.array(axes)
        excluded = np.setdiff1d(np.arange(1, 240), support) - 1
        np.testing.assert_allclose(coefficients[:, excluded], 0.0, atol=1e-12)
        proxy = 0.5 * np.sum(delta * np.linalg.solve(ref["sigma"], delta.T).T, axis=1)
        np.testing.assert_allclose(proxy, 0.25, rtol=1e-10, atol=1e-12)
        if axes is not None:
            np.testing.assert_allclose(np.abs(coefficients[:, support - 1]), np.sqrt(0.5 / 4))


def test_d6_r2_projection_witness_uses_zero_center_and_signs_the_noise(d6, core_panel):
    X = np.tile(core_panel, (3, 1))
    fit = d6.fit_frame(X, _core_provenance("FIT", X), "FIT")
    windows = X[:250][None, :, :]
    signs = np.full((1, 250), -1.0)
    delta = np.linspace(0.001, 0.02, 239)[None, :]
    y_minus = d6.path_scores(windows, signs, fit, delta, witness=True)
    y_plus = d6.path_scores(windows, -signs, fit, delta, witness=True)
    np.testing.assert_allclose(y_minus, (-windows + delta[:, None, :]) @ fit["W"])
    np.testing.assert_allclose(y_minus + y_plus, np.broadcast_to(2 * (delta @ fit["W"]), y_minus.shape))
    with pytest.raises(ValueError, match="windows"):
        d6.path_scores(windows[..., :-1], signs, fit, delta)


def test_d6_r2_predictable_masks_window_ties_and_historical_witness(d6):
    from experiments import pca_info_online as historical

    Y = _core_rng(32, 6, 12).standard_normal((2, 250, 20))
    masks = d6.policy_masks(Y)
    cost = historical.cost_vectors(504, 20)["MIX"]
    assert masks["FULL_K"].all()
    for policy, order in zip(tuple(masks)[:2], ("INFO", "PREFIX")):
        assert masks[policy][:, 0, 0].all() and not masks[policy][:, 0, 1:].any()
        for t in (127, 128, 129, 249):
            past = Y[:, max(0, t - 128):t]
            q = 0.5 * np.maximum(0, past.mean(axis=1) ** 2 - 1 / past.shape[1])
            np.testing.assert_array_equal(masks[policy][:, t], historical.best_sets(q, cost, order)[1])
        changed = Y.copy()
        changed[:, 129:] += 1e3
        np.testing.assert_array_equal(masks[policy][:, :130], d6.policy_masks(changed)[policy][:, :130])
        tied = d6.policy_masks(np.zeros_like(Y))[policy]
        assert tied[:, :, 0].all() and not tied[:, :, 1:].any()
        expected_bits = (masks[policy] << np.arange(20)).sum(axis=-1)
        for s2 in (0.01, 0.04):
            bundle = {"label": policy, "application": "RESIDUAL", "status": "RUNNABLE", "s2": s2,
                      "policy": {"kind": "ONLINE", "window": 128, "cost": cost, "order": order}}
            prior_scan = historical.nonoracle_scan(Y, bundle, 0.45)
            W, first = d6.scan_policies(Y, masks, s2, dict.fromkeys(masks, 0.45))[policy]
            np.testing.assert_array_equal(prior_scan["mask_bits"], expected_bits)
            np.testing.assert_array_equal(W, prior_scan["W"])
            np.testing.assert_array_equal(first, prior_scan["first"])


def test_d6_r2_no_backfill_and_ge_hit_at_h(d6):
    Y = np.zeros((1, 250, 20))
    Y[0, -1, 0] = 12
    masks = d6.policy_masks(Y)
    W, _ = d6.scan_policies(Y, masks, 0.01)["FULL_K"]
    threshold = W[0, -1]
    assert threshold > W[0, :-1].max()
    for h, day in ((threshold, 250), (np.nextafter(threshold, np.inf), -1)):
        assert d6.scan_policies(Y, masks, 0.01, dict.fromkeys(masks, h))["FULL_K"][1].item() == day
    changed = Y.copy()
    changed[0, 0, 1] = 1e4
    policy = "ONLINE_INFO_MIX_W128"
    np.testing.assert_array_equal(d6.scan_policies(Y, masks, 0.01)[policy][0],
                                  d6.scan_policies(changed, masks, 0.01)[policy][0])
    with pytest.raises(ValueError, match="bool"):
        d6.scan_policies(Y, {**masks, policy: masks[policy].astype(np.uint8)}, 0.01)
    with pytest.raises(ValueError, match="threshold"):
        d6.scan_policies(Y, masks, 0.01, dict.fromkeys(masks, np.inf))


POLICIES = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
FAMILIES = ("F0_ISOTROPIC_RESIDUAL", "F1_TAIL_RESIDUAL", "F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL")
SEAL = "ab" * 32


def _small_cfg():
    cfg = _core_cfg()
    cfg["profiles"]["SMALL"] = {"seed_variant": 4, "sizes": {"DEV_NULL": 20, "DEV_ALT_PER_FAMILY": 3, "CAL": 20,
                                                             "HOLD": 6, "ALT_NULL": 6, "ALT_PER_FAMILY": 3}}
    return cfg


def _crafted(d6, phase, plan, indices, maxima, calibration=None, family=None, first=None):
    h = None if calibration is None else tuple(row["h"] for row in calibration["calibrations"])
    scan = {"cells": d6._cell_keys(plan), "h": h, "maxima": np.array(maxima, dtype=np.float64),
            "first": None if first is None else np.array(first, dtype=np.int16), "mask_bits": None}
    return d6._record(phase, family, plan, calibration, tuple(indices), scan, None)


def _dev_null(d6, seed=1):
    maxima = _core_rng(32, 6, 30 + seed).uniform(1.0, 2.0, (20, 12))
    return d6.dev_thresholds([_crafted(d6, "DEV_NULL", d6.dev_plan(), range(20), maxima)], _small_cfg(), "SMALL")


def _dev_alt(d6, thresholds, delays):
    plan = d6.dev_plan()
    first = np.array([[delays[prior] for prior, _ in d6._cell_keys(plan)]] * 3, dtype=np.int16)
    h = np.array([row["h"] for row in thresholds["calibrations"]])
    maxima = np.where(first > 0, h, np.nextafter(h, -np.inf))
    return {family: [_crafted(d6, "DEV_ALT", plan, range(3), maxima, thresholds, family, first)]
            for family in FAMILIES}


def _arrays(value):
    if isinstance(value, np.ndarray):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _arrays(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _arrays(item)


def _assert_no_scores(record):
    for array in _arrays(record):
        assert array.shape[-2:] != (250, 20) and (array.ndim <= 2 or array.dtype == np.uint32)


@pytest.fixture(scope="module")
def dev_null_scan():
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    plan, Y = d6.dev_plan(), _core_rng(32, 6, 14).standard_normal((20, 250, 20))
    whole = d6.score_record("DEV_NULL", range(20), Y, plan)
    parts = [d6.score_record("DEV_NULL", range(0, 8), Y[:8], plan),
             d6.score_record("DEV_NULL", range(8, 20), Y[8:], plan)]
    return Y, whole, parts


def test_d6_r3_rank_calibration_exact_alpha_ranks_and_ge_nextafter(d6):
    for n, r in ((19, 0), (20, 0), (39, 1), (1000, 49), (4000, 199), (10000, 499)):
        cal = d6.rank_calibration(np.arange(n, dtype=np.float64)[::-1].copy())
        assert (cal["n"], cal["r"], cal["alpha"], cal["rule"]) == (n, r, 0.05, "GE_NEXTAFTER")
        assert r == d6.pdb.predictive_rank(n, 0.05)
        assert cal["b"] == n - r - 1 and cal["h"] == np.nextafter(cal["b"], np.inf) and cal["exceedances"] == r
    tied = d6.rank_calibration(np.full(19, 1.5))
    assert (tied["b"], tied["exceedances"]) == (1.5, 0)
    top_tie = d6.rank_calibration(np.r_[np.zeros(36), 2.0, 2.0, 2.0])
    assert (top_tie["r"], top_tie["b"], top_tie["exceedances"]) == (1, 2.0, 0)
    edge = np.r_[np.arange(37) / 100, 1.0, np.nextafter(1.0, np.inf)]
    cal = d6.rank_calibration(edge)
    assert (cal["r"], cal["b"], cal["h"], cal["exceedances"]) == (1, 1.0, edge[-1], 1)


def test_d6_r3_rank_calibration_fails_closed_on_small_nonfinite_or_overflowing_maxima(d6):
    with pytest.raises(d6.InsufficientCalibration, match="predictive rank"):
        d6.rank_calibration(np.ones(18))
    for bad in (np.r_[np.ones(18), np.nan], np.r_[np.ones(18), np.inf], np.empty(0)):
        with pytest.raises(ValueError, match="finite"):
            d6.rank_calibration(bad)
    with pytest.raises(d6.CalibrationFailed, match="not finite"):
        d6.rank_calibration(np.full(19, np.finfo(np.float64).max))
    for bad in (np.arange(19), list(np.ones(19)), np.ones((19, 1)), np.ones(19, dtype=np.float32)):
        with pytest.raises(ValueError, match="float64"):
            d6.rank_calibration(bad)


def test_d6_r3_common_prior_candidate_plan_and_contract_fields(d6):
    s2 = d6.common_s2()
    assert s2 == 2 * math.log(250 / 0.05) / (250 * 20)
    plan = d6.dev_plan()
    assert plan == d6.dev_plan() and plan["upstream_sha256"] is None and plan["aliases"] == []
    assert plan["priors"] == {f"M{m}": m * s2 for m in (1, 4, 16, 64)} and plan["priors"]["M1"] == s2
    assert d6._cell_keys(plan) == tuple((f"M{m}", policy) for m in (1, 4, 16, 64) for policy in POLICIES)
    assert [cell["cell_id"] for cell in plan["cells"]] == [d6.cell_id(c["policy"], c["s2"]) for c in plan["cells"]]
    assert len({cell["cell_id"] for cell in plan["cells"]}) == 12
    assert not any(family in json.dumps(d6._jsonable(plan)) for family in FAMILIES)
    assert d6.phase_size(_small_cfg(), "SMALL", "DEV_ALT") == 3
    for key, value in (("alpha", 0.1), ("alpha", "0.05"), ("dev_multipliers", [1, 4, 16]), ("alarm_rule", "GT")):
        bad = _small_cfg()
        bad["monitor"][key] = value
        with pytest.raises(ValueError, match="D6 contract"):
            d6.phase_size(bad, "SMALL", "CAL")
    for policy, bad_s2 in (("ORACLE", s2), ("FULL_K", 0.0), ("FULL_K", np.float32(s2)), ("FULL_K", math.inf)):
        with pytest.raises(ValueError, match="cell needs"):
            d6.cell_id(policy, bad_s2)
    forged = d6._plan("EFFECTIVE", {"COMMON": s2, "DEV": 2 * s2}, SEAL)
    with pytest.raises(ValueError, match="candidate multiplier"):
        d6.scan_cells(np.zeros((1, 250, 20)), forged)
    stale = copy.deepcopy(plan)
    stale["priors"]["M4"] = 5 * s2
    with pytest.raises(ValueError, match="sealed digest"):
        d6.scan_cells(np.zeros((1, 250, 20)), stale)


def test_d6_r3_masks_once_per_policy_and_path_shared_across_priors(d6, monkeypatch):
    Y, plan = _core_rng(32, 6, 13).standard_normal((2, 250, 20)), d6.dev_plan()
    calls = dict.fromkeys(("online_masks", "masked_scan"), 0)
    real = {name: getattr(d6.pio, name) for name in calls}

    def counted(name):
        def call(*args, **kwargs):
            calls[name] += 1
            return real[name](*args, **kwargs)
        return call

    for name in calls:
        monkeypatch.setattr(d6.pio, name, counted(name))
    out = d6.scan_cells(Y, plan)
    assert calls == {"online_masks": 2, "masked_scan": 12}
    monkeypatch.undo()
    masks = d6.policy_masks(Y)
    assert out["first"] is None and out["cells"] == d6._cell_keys(plan)
    for j, (prior, policy) in enumerate(out["cells"]):
        W, _ = d6.scan_policies(Y, masks, plan["priors"][prior])[policy]
        np.testing.assert_array_equal(out["maxima"][:, j], W.max(axis=1))
    for k, policy in enumerate(POLICIES):
        np.testing.assert_array_equal(out["mask_bits"][..., k], (masks[policy] << np.arange(20)).sum(axis=-1))


def test_d6_r3_dev_null_thresholds_are_global_distinct_and_order_checked(d6, dev_null_scan):
    cfg, plan = _small_cfg(), d6.dev_plan()
    Y, whole, parts = dev_null_scan
    th = d6.dev_thresholds([whole], cfg, "SMALL")
    assert d6.dev_thresholds(parts, cfg, "SMALL") == th
    np.testing.assert_array_equal(np.concatenate([part["maxima"] for part in parts]), whole["maxima"])
    assert whole["first"] is None and whole["mask_bits"] is None and whole["lineage"] is None
    assert (th["n"], th["source_block_sha256"], th["reading"]) == (20, None, "DEV_SELECTION_ONLY")
    for j, cal in enumerate(th["calibrations"]):
        h, r, alarms = d6.pdb.rank_threshold(whole["maxima"][:, j], 0.05, "GE")
        assert (cal["h"], cal["r"], cal["exceedances"], cal["n"]) == (h, r, alarms, 20)
        assert cal["b"] == np.sort(whole["maxima"][:, j])[19 - r]
    for policy in POLICIES:
        assert len({cal["h"] for cal in th["calibrations"] if cal["policy"] == policy}) == 4
    assert len({cal["calibration_id"] for cal in th["calibrations"]}) == 12
    faults = (([parts[1], parts[0]], "ordered"), ([parts[0], parts[0]], "ordered"), ([parts[0]], "planned"),
              ([dict(whole, phase="HOLD")], "cannot enter"), ([], "nonempty"))
    for records, match in faults:
        with pytest.raises(ValueError, match=match):
            d6.dev_thresholds(records, cfg, "SMALL")
    with pytest.raises(ValueError, match="drawn"):
        d6.score_record("HOLD", range(3), Y[:3], plan)
    with pytest.raises(ValueError, match="scan batch limit"):
        d6.score_record("DEV_NULL", range(129), np.zeros((129, 250, 20)), plan)
    short = _small_cfg()
    short["profiles"]["SMALL"]["sizes"]["DEV_NULL"] = 18
    with pytest.raises(d6.InsufficientCalibration):
        d6.dev_thresholds([_crafted(d6, "DEV_NULL", plan, range(18), whole["maxima"][:18])], short, "SMALL")


def test_d6_r3_dev_choice_on_scanned_scores_matches_direct_scan(d6, dev_null_scan):
    cfg, plan = _small_cfg(), d6.dev_plan()
    th = d6.dev_thresholds([dev_null_scan[1]], cfg, "SMALL")
    base = _core_rng(32, 6, 15).standard_normal((3, 250, 20))
    supports = dict(zip(FAMILIES, (list(range(20)), [16, 17, 18, 19], [1, 7, 15, 19], [0, 1, 2, 3])))
    shifted = {family: base + 0.5 * np.isin(np.arange(20), axes) for family, axes in supports.items()}
    alt = {family: [d6.score_record("DEV_ALT", range(3), Y, plan, th, family)] for family, Y in shifted.items()}
    dev = d6.dev_choice(th, alt, cfg, "SMALL")
    h = {(row["prior"], row["policy"]): row["h"] for row in th["calibrations"]}
    for cand in dev["candidates"]:
        total = 0
        for Y in shifted.values():
            masks = d6.policy_masks(Y)
            for policy in POLICIES:
                thresholds = dict.fromkeys(POLICIES, h[cand["prior"], policy])
                _, first = d6.scan_policies(Y, masks, cand["s2"], thresholds)[policy]
                total += int(np.where(first < 0, 250, first).sum())
        assert cand["numerator"] == total and cand["J"] == total / 36
    best = min(dev["candidates"], key=lambda cand: (cand["numerator"], cand["multiplier"]))
    assert (dev["multiplier"], dev["alias"]) == (best["multiplier"], best["multiplier"] == 1)
    assert dev["thresholds_sha256"] == th["sha256"] and dev["pairing_sha256"] is None


@pytest.mark.parametrize(("delays", "patch", "winner", "numerators"), [
    pytest.param({"M1": 10, "M4": 10, "M16": 20, "M64": -1}, None, 1, [360, 360, 720, 9000], id="tie_smallest"),
    pytest.param({"M1": 250, "M4": -1, "M16": -1, "M64": 250}, None, 1, [9000] * 4, id="hit_at_h_equals_censor"),
    pytest.param({"M1": 10, "M4": 10, "M16": 5, "M64": 10}, None, 16, [360, 360, 180, 360], id="distinct"),
    pytest.param({"M1": 10, "M4": 10, "M16": 10, "M64": 10}, ("F2_STRUCTURED_RESIDUAL", "M4", "FULL_K", 2, 9), 4,
                 [360, 359, 360, 360], id="one_day_apart"),
])
def test_d6_r3_dev_choice_exact_integer_sum_and_smallest_tie(d6, delays, patch, winner, numerators):
    cfg, th = _small_cfg(), _dev_null(d6)
    alt = _dev_alt(d6, th, delays)
    if patch is not None:
        family, prior, policy, row, day = patch
        alt[family][0]["first"][row, d6._cell_keys(d6.dev_plan()).index((prior, policy))] = day
    dev = d6.dev_choice(th, alt, cfg, "SMALL")
    assert [cand["multiplier"] for cand in dev["candidates"]] == [1, 4, 16, 64]
    assert [cand["numerator"] for cand in dev["candidates"]] == numerators
    assert (dev["multiplier"], dev["alias"], dev["s2_dev"]) == (winner, winner == 1, winner * d6.common_s2())
    for cand in dev["candidates"]:
        assert len(cand["contributions"]) == 12 and sum(row[2] for row in cand["contributions"]) == cand["numerator"]
        assert cand["J"] == cand["numerator"] / 36 and len(set(cand["calibration_ids"])) == 3
    assert d6.dev_choice(th, _dev_alt(d6, th, delays) if patch is None else alt, cfg, "SMALL") == dev


def test_d6_r3_dev_choice_refuses_tampered_foreign_or_unplanned_inputs(d6):
    cfg, th = _small_cfg(), _dev_null(d6)
    delays = {"M1": 10, "M4": 10, "M16": 20, "M64": -1}
    reordered = dict(reversed(list(_dev_alt(d6, th, delays).items())))
    missing = _dev_alt(d6, th, delays)
    del missing["F_HEAD_RESIDUAL"]
    for alt in (reordered, missing):
        with pytest.raises(ValueError, match="map exactly"):
            d6.dev_choice(th, alt, cfg, "SMALL")
    shifted = _dev_alt(d6, th, delays)
    record = shifted["F1_TAIL_RESIDUAL"][0]
    record["h"] = tuple(float(np.nextafter(v, np.inf)) for v in record["h"])
    with pytest.raises(ValueError, match="thresholds differ"):
        d6.dev_choice(th, shifted, cfg, "SMALL")
    for day in (0, 251):
        bad = _dev_alt(d6, th, delays)
        bad["F2_STRUCTURED_RESIDUAL"][0]["first"][0, 0] = day
        with pytest.raises(ValueError, match="1..H"):
            d6.dev_choice(th, bad, cfg, "SMALL")
    impossible = _dev_alt(d6, th, delays)
    impossible[FAMILIES[0]][0]["maxima"][0, 0] = th["calibrations"][0]["b"]
    with pytest.raises(ValueError, match="maxima"):
        d6.dev_choice(th, impossible, cfg, "SMALL")
    leaked = _dev_alt(d6, th, delays)
    leaked["F0_ISOTROPIC_RESIDUAL"] = [dict(leaked["F0_ISOTROPIC_RESIDUAL"][0], phase="ALT")]
    with pytest.raises(ValueError, match="cannot enter"):
        d6.dev_choice(th, leaked, cfg, "SMALL")
    forged = copy.deepcopy(th)
    forged["calibrations"][3]["h"] = 9.0
    with pytest.raises(ValueError, match="sealed digest"):
        d6.dev_choice(forged, _dev_alt(d6, th, delays), cfg, "SMALL")
    for size_key, value in (("DEV_ALT_PER_FAMILY", 4), ("DEV_NULL", 21)):
        other = _small_cfg()
        other["profiles"]["SMALL"]["sizes"][size_key] = value
        with pytest.raises(ValueError, match="planned"):
            d6.dev_choice(th, _dev_alt(d6, th, delays), other, "SMALL")


def test_d6_r3_alias_dedupes_cells_and_cal_is_global_once_and_family_free(d6):
    cfg, th = _small_cfg(), _dev_null(d6)
    dev1 = d6.dev_choice(th, _dev_alt(d6, th, {"M1": 10, "M4": 10, "M16": 20, "M64": -1}), cfg, "SMALL")
    dev16 = d6.dev_choice(th, _dev_alt(d6, th, {"M1": 10, "M4": 10, "M16": 5, "M64": -1}), cfg, "SMALL")
    p1, p16 = d6.effective_plan(dev1), d6.effective_plan(dev16)
    assert d6.effective_plan(dev1) == p1 and p1["upstream_sha256"] == dev1["sha256"]
    assert (tuple(p1["priors"]), len(p1["cells"]), len(p1["aliases"])) == (("COMMON",), 3, 3)
    assert (tuple(p16["priors"]), len(p16["cells"]), p16["aliases"]) == (("COMMON", "DEV"), 6, [])
    m1 = {cell["policy"]: cell["cell_id"] for cell in d6.dev_plan()["cells"] if cell["prior"] == "M1"}
    for policy in POLICIES:
        assert d6.resolve_cell(p1, "DEV", policy) == d6.resolve_cell(p1, "COMMON", policy) == m1[policy]
        assert d6.resolve_cell(p16, "COMMON", policy) == m1[policy] != d6.resolve_cell(p16, "DEV", policy)
    with pytest.raises(ValueError, match="after the DEV choice"):
        d6.calibrate_cal([], d6.dev_plan(), cfg, "SMALL")
    maxima = _core_rng(32, 6, 16).uniform(1.0, 2.0, (20, 3))
    maxima[[3, 11], 2] = 3.0
    split = [_crafted(d6, "CAL", p1, range(0, 8), maxima[:8]), _crafted(d6, "CAL", p1, range(8, 20), maxima[8:])]
    cal = d6.calibrate_cal(split, p1, cfg, "SMALL")
    assert cal == d6.calibrate_cal([_crafted(d6, "CAL", p1, range(20), maxima)], p1, cfg, "SMALL")
    for j, row in enumerate(cal["calibrations"]):
        h, r, alarms = d6.pdb.rank_threshold(maxima[:, j], 0.05, "GE")
        expected = (h, r, alarms, 20, p1["cells"][j]["cell_id"])
        assert (row["h"], row["r"], row["exceedances"], row["n"], row["cell_id"]) == expected
    assert (cal["calibrations"][2]["b"], cal["calibrations"][2]["exceedances"]) == (3.0, 0)
    for policy in POLICIES:
        assert d6.cell_calibration(cal, p1, "DEV", policy) is d6.cell_calibration(cal, p1, "COMMON", policy)
    assert not any(name in json.dumps(d6._jsonable([p1, p16, cal])) for name in (*FAMILIES, "family"))
    faults = ((split[:1], p1, "planned"), (split[::-1], p1, "ordered"), (split, p16, "another scan plan"))
    for records, plan, match in faults:
        with pytest.raises(ValueError, match=match):
            d6.calibrate_cal(records, plan, cfg, "SMALL")
    forged = copy.deepcopy(dev16)
    forged["multiplier"] = 4
    with pytest.raises(ValueError, match="sealed digest"):
        d6.effective_plan(forged)
    with pytest.raises(ValueError, match="inconsistent"):
        d6.effective_plan(d6._seal(forged))


@pytest.fixture(scope="module")
def r4(core_panel):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    cfg = _small_cfg()
    ref_x, fit_x = np.tile(core_panel, (2, 1)), np.tile(core_panel, (3, 1))
    ref = d6.fit_frame(ref_x, _core_provenance("REF", ref_x), "REF")
    fit = d6.fit_frame(fit_x, _core_provenance("FIT", fit_x), "FIT")
    blocks = {}
    for role in ("DEV_ALT", "CAL", "HOLD", "ALT_BUNDLE"):
        a, b = _rows()[role]
        blocks[role] = (_base()[0][a:b], _core_provenance(role, _base()[0][a:b]))
    dev_null = _dev_null(d6)
    dev = d6.dev_choice(dev_null, _dev_alt(d6, dev_null, {"M1": 10, "M4": 10, "M16": 5, "M64": -1}), cfg, "SMALL")
    plan = d6.effective_plan(dev)

    def batch(phase, indices, **kwargs):
        role = {"ALT_NULL": "ALT_BUNDLE", "ALT": "ALT_BUNDLE"}.get(phase, phase)
        return d6.cohort_batch(*blocks[role], fit, cfg, "SMALL", phase, tuple(indices), kwargs.pop("plan", plan),
                               **kwargs)

    cal_records = [batch("CAL", range(0, 10)), batch("CAL", range(10, 20))]
    cal = d6.calibrate_cal(cal_records, plan, cfg, "SMALL")
    alt_null = [batch("ALT_NULL", range(0, 3), calibration=cal), batch("ALT_NULL", range(3, 6), calibration=cal)]
    return SimpleNamespace(cfg=cfg, ref=ref, fit=fit, blocks=blocks, dev_null=dev_null, plan=plan, batch=batch,
                           cal_records=cal_records, cal=cal, alt_null=alt_null)


def test_d6_r4_start_strata_are_four_near_equal_contiguous_blocks(d6):
    assert d6.start_strata(151) == ((0, 38), (38, 76), (76, 114), (114, 151))
    assert d6.start_strata(51) == ((0, 13), (13, 26), (26, 39), (39, 51))
    for n in (4, 7, 51, 151):
        strata = d6.start_strata(n)
        sizes = [hi - lo for lo, hi in strata]
        assert strata[0][0] == 0 and strata[-1][1] == n and max(sizes) - min(sizes) <= 1
        assert all(prev[1] == nxt[0] for prev, nxt in zip(strata, strata[1:]))
        rel = np.arange(n)
        expected = np.concatenate([np.full(hi - lo, k) for k, (lo, hi) in enumerate(strata)])
        np.testing.assert_array_equal(d6.start_stratum(rel, n), expected)
        np.testing.assert_array_equal(d6.start_stratum(rel, n), 4 * rel // n)
    for bad in (np.array([-1]), np.array([151]), np.array([0.5])):
        with pytest.raises(ValueError, match="relative starts"):
            d6.start_stratum(bad, 151)
    with pytest.raises(ValueError, match="at least four"):
        d6.start_strata(3)


def test_d6_r4_null_batch_keeps_lineage_hits_and_mask_bits_without_scores(d6, r4):
    X, prov = r4.blocks["HOLD"]
    record = r4.batch("HOLD", [0, 2, 5], calibration=r4.cal)
    starts, signs, windows = d6.draw_paths(X, prov, r4.cfg, "SMALL", "HOLD", [0, 2, 5])
    lineage = record["lineage"]
    assert record["indices"] == (0, 2, 5) and record["family"] is None and lineage["seed_role"] == "HOLD"
    assert lineage["source_block_id"] == "HOLD"
    assert (lineage["source_block_sha256"], lineage["fit_sha256"]) == (prov["block_sha256"], d6.canonical_sha256(r4.fit))
    np.testing.assert_array_equal(lineage["start_abs"], _rows()["HOLD"][0] + starts)
    np.testing.assert_array_equal(lineage["start_stratum"], 4 * starts // 151)
    assert lineage["sign_sha256"] == tuple(_sha(s.astype("<f8").tobytes()) for s in signs)
    assert lineage["noise_sha256"] == tuple(_sha(np.ascontiguousarray(s[:, None] * w).tobytes())
                                            for s, w in zip(signs, windows))
    Y = d6.path_scores(windows, signs, r4.fit)
    masks = d6.policy_masks(Y)
    for j, (prior, policy) in enumerate(record["cells"]):
        h = d6.cell_calibration(r4.cal, r4.plan, prior, policy)["h"]
        assert record["h"][j] == h
        W, first = d6.scan_policies(Y, masks, r4.plan["priors"][prior], dict.fromkeys(POLICIES, h))[policy]
        np.testing.assert_array_equal(record["maxima"][:, j], W.max(axis=1))
        np.testing.assert_array_equal(record["first"][:, j], first)
    assert record["first"].dtype == np.int16 and record["mask_bits"].dtype == np.uint32
    for k, policy in enumerate(POLICIES):
        np.testing.assert_array_equal(record["mask_bits"][..., k], (masks[policy] << np.arange(20)).sum(axis=-1))
    _assert_no_scores(record)


def test_d6_r4_cal_hold_and_alt_null_identities_stay_distinct(d6, r4):
    hold = r4.batch("HOLD", [0, 1, 2], calibration=r4.cal)
    records = {"CAL": r4.cal_records[0], "HOLD": hold, "ALT_NULL": r4.alt_null[0]}
    lineages = {phase: record["lineage"] for phase, record in records.items()}
    assert {phase: lin["seed_role"] for phase, lin in lineages.items()} == {
        "CAL": "CAL", "HOLD": "HOLD", "ALT_NULL": "ALT_BUNDLE"}
    assert len({lin["source_block_sha256"] for lin in lineages.values()}) == 3
    noise = [set(lin["noise_sha256"][:3]) for lin in lineages.values()]
    assert all(a.isdisjoint(b) for a, b in itertools.combinations(noise, 2))
    words = {d6.seed_words(r4.cfg, "SMALL", role, sub, None, 0) for role in ("CAL", "HOLD", "ALT_BUNDLE")
             for sub in ("START", "SIGN")}
    assert len(words) == 6
    assert records["CAL"]["first"] is None and records["CAL"]["mask_bits"] is None
    assert hold["first"].shape == (3, 6) and hold["mask_bits"].shape == (3, 250, 3)


def test_d6_r4_batches_are_split_invariant_and_digest_their_arrays(d6, r4):
    whole = r4.batch("HOLD", range(6), calibration=r4.cal)
    parts = [r4.batch("HOLD", range(0, 2), calibration=r4.cal), r4.batch("HOLD", range(2, 6), calibration=r4.cal)]
    for key in ("maxima", "first", "mask_bits"):
        np.testing.assert_array_equal(whole[key], np.concatenate([part[key] for part in parts]))
    for key in ("start_abs", "start_stratum"):
        np.testing.assert_array_equal(whole["lineage"][key], np.concatenate([p["lineage"][key] for p in parts]))
    for key in ("sign_sha256", "noise_sha256"):
        assert whole["lineage"][key] == parts[0]["lineage"][key] + parts[1]["lineage"][key]
    rel = whole["lineage"]["start_abs"] - _rows()["HOLD"][0]
    assert ((rel >= 0) & (rel < 151)).all()
    np.testing.assert_array_equal(whole["lineage"]["start_stratum"], 4 * rel // 151)
    digest = d6.record_digest(whole)
    assert len(digest) == 64 and d6.record_digest(copy.deepcopy(whole)) == digest
    flipped = copy.deepcopy(whole)
    flipped["mask_bits"][0, 0, 0] ^= np.uint32(1)
    assert d6.record_digest(flipped) != digest
    _assert_no_scores(whole)


def test_d6_r4_cohort_batch_refuses_wrong_phase_role_size_family_or_thresholds(d6, r4):
    tampered = copy.deepcopy(r4.cal)
    tampered["calibrations"][0]["h"] += 1.0
    f0 = FAMILIES[0]
    cases = [
        (d6.D6SourceError, "role", "HOLD", "CAL", {"calibration": r4.cal}),
        (d6.D6SourceError, "role", "ALT_NULL", "HOLD", {"calibration": r4.cal}),
        (ValueError, "unapproved phase", "MONITOR", "HOLD", {}),
        (ValueError, "outside", "HOLD", "HOLD", {"calibration": r4.cal, "indices": [5, 6]}),
        (ValueError, "scan batch limit", "HOLD", "HOLD", {"calibration": r4.cal, "indices": [2, 1]}),
        (ValueError, "family", "HOLD", "HOLD", {"calibration": r4.cal, "family": f0, "ref": r4.ref}),
        (ValueError, "needs sealed", "HOLD", "HOLD", {}),
        (ValueError, "cannot use", "CAL", "CAL", {"calibration": r4.cal}),
        (ValueError, "DEV_CANDIDATES", "DEV_NULL", "HOLD", {}),
        (ValueError, "EFFECTIVE", "HOLD", "HOLD", {"calibration": r4.cal, "plan": d6.dev_plan()}),
        (ValueError, "cal_thresholds", "HOLD", "HOLD", {"calibration": r4.dev_null}),
        (ValueError, "sealed digest", "HOLD", "HOLD", {"calibration": tampered}),
        (ValueError, "prefix", "ALT", "ALT_BUNDLE", {"calibration": r4.cal, "family": f0, "ref": r4.ref}),
    ]
    for error, match, phase, role, kwargs in cases:
        indices, plan = kwargs.pop("indices", [0, 1]), kwargs.pop("plan", r4.plan)
        with pytest.raises(error, match=match):
            d6.cohort_batch(*r4.blocks[role], r4.fit, r4.cfg, "SMALL", phase, indices, plan, **kwargs)


def test_d6_r4_cohorts_refuse_swapped_repeated_missing_or_foreign_batches(d6, r4):
    head, tail = r4.alt_null
    hold = r4.batch("HOLD", [0, 1], calibration=r4.cal)
    gap = r4.batch("ALT_NULL", [4, 5], calibration=r4.cal)
    faults = (([tail, head], "ordered"), ([head, head], "ordered"), ([head, gap], "ordered"),
              ([head], "planned"), ([head, hold], "cannot enter"))
    for records, match in faults:
        with pytest.raises(ValueError, match=match):
            d6.alt_prefix(records, r4.plan, r4.cal, r4.cfg, "SMALL", seal_sha256=SEAL)
    for records in ([hold], r4.alt_null):
        with pytest.raises(ValueError, match="cannot enter"):
            d6.calibrate_cal(records, r4.plan, r4.cfg, "SMALL")
    with pytest.raises(ValueError, match="cannot enter"):
        d6.dev_thresholds([hold], r4.cfg, "SMALL")
    with pytest.raises(ValueError, match="needs sealed"):
        d6.alt_prefix(r4.alt_null, r4.plan, None, r4.cfg, "SMALL", seal_sha256=SEAL)


def test_d6_r4_alt_indexes_the_sealed_alt_null_prefix_before_directions(d6, r4, monkeypatch):
    prefix = d6.alt_prefix(r4.alt_null, r4.plan, r4.cal, r4.cfg, "SMALL", seal_sha256=SEAL)
    null = r4.alt_null[0]["lineage"]
    assert (prefix["n_null"], prefix["n_alt"], len(prefix["pairing"]), prefix["seal_sha256"]) == (6, 3, 3, SEAL)
    direction_keys = set()
    for family in FAMILIES:
        record = r4.batch("ALT", [0, 1, 2], calibration=r4.cal, ref=r4.ref, family=family, prefix=prefix)
        lineage = record["lineage"]
        np.testing.assert_array_equal(lineage["start_abs"], null["start_abs"])
        assert (lineage["sign_sha256"], lineage["noise_sha256"]) == (null["sign_sha256"], null["noise_sha256"])
        assert (lineage["prefix_sha256"], lineage["seal_sha256"]) == (prefix["prefix_sha256"], SEAL)
        assert lineage["direction_words"] == tuple(
            d6.seed_words(r4.cfg, "SMALL", "ALT_BUNDLE", "DIRECTION", family, i) for i in range(3))
        expected = d6.draw_directions(r4.ref, r4.cfg, "SMALL", "ALT_BUNDLE", family, [0, 1, 2])
        np.testing.assert_array_equal(lineage["delta"], expected)
        assert lineage["delta_sha256"] == tuple(_sha(np.ascontiguousarray(row).tobytes()) for row in expected)
        direction_keys.update(lineage["direction_words"])
        if family in ("F2_STRUCTURED_RESIDUAL", "F_HEAD_RESIDUAL"):
            assert len(set(lineage["delta_sha256"])) == 2
        _assert_no_scores(record)
    assert len(direction_keys) == 12
    with pytest.raises(ValueError, match="outside"):
        r4.batch("ALT", [3], calibration=r4.cal, ref=r4.ref, family=FAMILIES[0], prefix=prefix)
    with pytest.raises(ValueError, match="seal"):
        d6.alt_prefix(r4.alt_null, r4.plan, r4.cal, r4.cfg, "SMALL", seal_sha256="Z" * 64)
    wrong_dates = d6._seal(dict(prefix, source_dates_sha256="0" * 64))
    with pytest.raises(ValueError, match="block"):
        r4.batch("ALT", [0], calibration=r4.cal, ref=r4.ref, family=FAMILIES[0], prefix=wrong_dates)
    altered = copy.deepcopy(prefix)
    rows = list(altered["pairing"])
    rows[1] = (*rows[1][:3], "0" * 64)
    altered["pairing"] = tuple(rows)
    monkeypatch.setattr(d6, "draw_directions", _deny)
    for step, match in ((lambda p: p, "sealed digest"), (d6._seal, "prefix digest"),
                        (lambda p: d6._seal(dict(p, prefix_sha256=d6._prefix_digest(p))), "pairing")):
        with pytest.raises(ValueError, match=match):
            r4.batch("ALT", [0, 1, 2], calibration=r4.cal, ref=r4.ref, family=FAMILIES[0], prefix=step(altered))


def test_d6_r4_dev_alt_families_share_noise_and_feed_the_dev_choice(d6, r4):
    plan = d6.dev_plan()
    records = {family: [r4.batch("DEV_ALT", range(3), plan=plan, calibration=r4.dev_null, ref=r4.ref, family=family)]
               for family in FAMILIES}
    lineages = [records[family][0]["lineage"] for family in FAMILIES]
    for lineage in lineages[1:]:
        np.testing.assert_array_equal(lineage["start_abs"], lineages[0]["start_abs"])
        for key in ("sign_sha256", "noise_sha256"):
            assert lineage[key] == lineages[0][key]
    assert len({lineage["delta_sha256"] for lineage in lineages}) == 4
    dev = d6.dev_choice(r4.dev_null, records, r4.cfg, "SMALL")
    for cand in dev["candidates"]:
        total = sum(int(np.where(rec[0]["first"][:, j] < 0, 250, rec[0]["first"][:, j]).sum())
                    for rec in records.values() for j, cell in enumerate(rec[0]["cells"]) if cell[0] == cand["prior"])
        assert cand["numerator"] == total
    assert dev["pairing_sha256"] is not None
    head = records[FAMILIES[0]][0]
    noise = ("0" * 64,) + head["lineage"]["noise_sha256"][1:]
    records[FAMILIES[0]] = [dict(head, lineage=dict(head["lineage"], noise_sha256=noise))]
    with pytest.raises(ValueError, match="share the same"):
        d6.dev_choice(r4.dev_null, records, r4.cfg, "SMALL")


def test_d6_r4_hit_at_horizon_is_kept_and_minus_one_only_censors(d6, r4):
    Y = np.zeros((1, 250, 20))
    Y[0, -1, 0] = 12
    cells = d6._cell_keys(r4.plan)
    W, _ = d6.scan_policies(Y, d6.policy_masks(Y), r4.plan["priors"]["COMMON"])["FULL_K"]
    threshold = float(W[0, -1])
    assert threshold > W[0, :-1].max()
    j = cells.index(("COMMON", "FULL_K"))
    for h, day in ((threshold, 250), (float(np.nextafter(threshold, np.inf)), -1)):
        out = d6.scan_cells(Y, r4.plan, (h,) * len(cells))
        assert out["first"].dtype == np.int16 and out["first"][0, j] == day
        assert ((out["first"] == -1) | ((out["first"] >= 1) & (out["first"] <= 250))).all()


def test_d6_r4_rank_bound_stays_in_the_cal_block_and_nulls_read_as_transport(d6, r4):
    cal_prov, hold_prov = r4.blocks["CAL"][1], r4.blocks["HOLD"][1]
    assert (r4.cal["source_block_sha256"], r4.cal["reading"], r4.cal["n"]) == (
        cal_prov["block_sha256"], "MARGINAL_RANK_BOUND_SAME_CAL_BLOCK", 20)
    assert all(row["exceedances"] <= row["r"] == 0 for row in r4.cal["calibrations"])
    hold = r4.batch("HOLD", [0, 1], calibration=r4.cal)
    for record in (hold, r4.alt_null[0]):
        assert d6.null_reading(record, r4.cal) == "CALENDAR_TRANSPORT_DESCRIPTIVE"
    with pytest.raises(ValueError, match="only HOLD and ALT_NULL"):
        d6.null_reading(r4.cal_records[0], r4.cal)
    forged = dict(hold, lineage=dict(hold["lineage"], source_dates_sha256=cal_prov["dates_sha256"]))
    with pytest.raises(ValueError, match="disjoint"):
        d6.null_reading(forged, r4.cal)
    tail = r4.cal_records[1]
    moved = dict(tail, lineage=dict(tail["lineage"], source_block_sha256=hold_prov["block_sha256"]))
    with pytest.raises(ValueError, match="source block"):
        d6.calibrate_cal([r4.cal_records[0], moved], r4.plan, r4.cfg, "SMALL")


def test_d6_r4_record_digest_refuses_object_and_nonfinite_arrays(d6):
    for array in (np.array([object()]), np.array([np.nan]), np.array([np.inf])):
        with pytest.raises(ValueError, match="array"):
            d6.canonical_sha256({"payload": array})


F2, HEAD = FAMILIES[2], FAMILIES[3]
DESIGN, REALIZATION = "cd" * 32, "ef" * 32
LINEAGE_COLUMNS = ("schema_version", "design_id", "realization_id")


def _forced(record, first):
    first = np.asarray(first, dtype=np.int16)
    h = np.asarray(record["h"])
    return dict(record, first=first, maxima=np.where(first > 0, h, np.nextafter(h, -np.inf)))


def _split_forced(records, first):
    out, start = [], 0
    for record in records:
        stop = start + len(record["indices"])
        out.append(_forced(record, np.asarray(first)[start:stop]))
        start = stop
    return out


def _draws(d6, cfg, family, n, count):
    words = [d6.seed_words(cfg, "SMALL", "BOOTSTRAP", "RESAMPLE", family, b) for b in range(count)]
    return [_core_rng(*w).integers(0, n, size=n, dtype=np.int64) for w in words]


def _gate_rows(d6, failing=(), structural=()):
    return [{"null_role": role, "pair": d6.pair_label(pair), "structural_zero": d6.pair_label(pair) in structural,
             "tost_90": (role, d6.pair_label(pair)) not in failing}
            for role in ("HOLD", "ALT_NULL") for pair in d6.PAIRS]


@pytest.fixture(scope="module")
def r5(r4):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    hold = [r4.batch("HOLD", range(0, 3), calibration=r4.cal), r4.batch("HOLD", range(3, 6), calibration=r4.cal)]
    prefix = d6.alt_prefix(r4.alt_null, r4.plan, r4.cal, r4.cfg, "SMALL", seal_sha256=SEAL)
    alt = {family: [r4.batch("ALT", range(3), calibration=r4.cal, ref=r4.ref, family=family, prefix=prefix)]
           for family in FAMILIES}
    blocks = (d6.null_block(hold, r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD"),
              d6.null_block(r4.alt_null, r4.plan, r4.cal, r4.cfg, "SMALL", "ALT_NULL"))
    checks = [row for block in blocks for row in d6.null_checks(block, r4.plan, r4.cal)]
    return SimpleNamespace(hold=hold, prefix=prefix, alt=alt, blocks=blocks, statuses=d6.null_statuses(checks),
                           pairs=d6.fpr_pairs(*blocks, r4.plan, r4.cal, r4.cfg))


@pytest.fixture(scope="module")
def alias5(r4):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    delays = {"M1": 10, "M4": 10, "M16": 20, "M64": -1}
    plan = d6.effective_plan(d6.dev_choice(r4.dev_null, _dev_alt(d6, r4.dev_null, delays), r4.cfg, "SMALL"))
    cal = d6.calibrate_cal([r4.batch("CAL", range(20), plan=plan)], plan, r4.cfg, "SMALL")
    hold = [r4.batch("HOLD", range(6), plan=plan, calibration=cal)]
    alt_null = [r4.batch("ALT_NULL", range(6), plan=plan, calibration=cal)]
    prefix = d6.alt_prefix(alt_null, plan, cal, r4.cfg, "SMALL", seal_sha256=SEAL)
    alt = [r4.batch("ALT", range(3), plan=plan, calibration=cal, ref=r4.ref, family=F2, prefix=prefix)]
    blocks = (d6.null_block(hold, plan, cal, r4.cfg, "SMALL", "HOLD"),
              d6.null_block(alt_null, plan, cal, r4.cfg, "SMALL", "ALT_NULL"))
    return SimpleNamespace(plan=plan, cal=cal, hold=hold, blocks=blocks,
                           alt=d6.alt_family(alt, plan, cal, prefix, r4.cfg, "SMALL", F2))


def test_d6_r5_cp_status_counts_zero_or_all_alarms_and_literal_limits(d6, r4, r5, monkeypatch):
    for day, k, status in ((-1, 0, "NULL_INCONCLUSIVE"), (250, 6, "NULL_FAILED")):
        block = d6.null_block(_split_forced(r5.hold, np.full((6, 6), day)), r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD")
        rows = d6.null_checks(block, r4.plan, r4.cal)
        assert len(rows) == 30 and [row["scope"] for row in rows[:5]] == ["BLOCK"] + ["START_STRATUM"] * 4
        for whole in rows[::5]:
            assert (whole["n"], whole["k"], whole["fpr"], whole["status"]) == (6, k, k / 6, status)
            assert (whole["cp_lower"], whole["cp_upper"]) == d6.pio.cp_bounds(k, 6, 0.05)
            assert (whole["reading"], whole["source_block_id"]) == ("CALENDAR_TRANSPORT_DESCRIPTIVE", "HOLD")
        assert sum(row["n"] for row in rows[1:5]) == 6 and all(row["status"] is None for row in rows[1:5])
        assert [(row["start_row_first"], row["start_row_last"]) for row in rows[1:5]] == [
            (4090 + lo, 4090 + hi - 1) for lo, hi in d6.start_strata(151)]
    cal = d6.cal_block(r4.cal_records, r4.plan, r4.cal, r4.cfg, "SMALL")
    assert all(row["cp_lower"] is row["cp_upper"] is row["cp_tail"] is row["null_limit"] is None
               for row in d6.null_checks(cal, r4.plan, r4.cal))
    assert d6.pio.cp_bounds(0, 6, 0.05)[0] == 0.0 and d6.pio.cp_bounds(6, 6, 0.05)[1] == 1.0
    up, down = np.nextafter(0.06, 1.0), np.nextafter(0.06, 0.0)
    cases = (((0.0, 0.06), "NULL_VALIDATED"), ((0.0, up), "NULL_INCONCLUSIVE"), ((0.06, 0.5), "NULL_INCONCLUSIVE"),
             ((up, 0.5), "NULL_FAILED"), ((0.0, down), "NULL_VALIDATED"))
    for bounds, status in cases:
        monkeypatch.setattr(d6.pio, "cp_bounds", lambda k, n, tail, b=bounds: b)
        rows = d6.null_checks(r5.blocks[0], r4.plan, r4.cal)
        assert {row["status"] for row in rows if row["scope"] == "BLOCK"} == {status}


def test_d6_r5_paired_fpr_orientation_tango_tost_and_inclusive_parity(d6, r4, r5, monkeypatch):
    first = np.full((6, 6), -1)
    first[[0, 1, 2], 0] = 5
    first[[2, 3], 1] = 250
    hold = d6.null_block(_split_forced(r5.hold, first), r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD")
    quiet = _split_forced(r4.alt_null, np.full((6, 6), -1))
    alt_null = d6.null_block(quiet, r4.plan, r4.cal, r4.cfg, "SMALL", "ALT_NULL")
    rows = d6.fpr_pairs(hold, alt_null, r4.plan, r4.cal, r4.cfg)
    assert [row["null_role"] for row in rows] == ["HOLD"] * 9 + ["ALT_NULL"] * 9
    assert [row["pair"] for row in rows[:9]] == [
        "COMMON/INFO-COMMON/PREFIX", "DEV/INFO-DEV/PREFIX", "COMMON/INFO-COMMON/FULL_K", "DEV/INFO-DEV/FULL_K",
        "DEV/INFO-COMMON/INFO", "DEV/PREFIX-COMMON/PREFIX", "DEV/FULL_K-COMMON/FULL_K", "COMMON/PREFIX-COMMON/FULL_K",
        "DEV/PREFIX-DEV/FULL_K"]
    assert [row["secondary"] for row in rows[:9]] == [False] * 7 + [True] * 2
    for i, (b, c) in {0: (2, 1), 2: (3, 0), 4: (0, 3), 5: (0, 2), 7: (2, 0), 9: (0, 0)}.items():
        assert (rows[i]["b"], rows[i]["c"], rows[i]["delta"], rows[i]["n"]) == (b, c, (b - c) / 6, 6)
        for suffix, tail in (("0_025", 0.025), ("0_05", 0.05), ("0_05_3", 0.05 / 3)):
            assert (rows[i][f"tango_lo_{suffix}"], rows[i][f"tango_hi_{suffix}"]) == d6.pio.tango_interval(b, c, 6, tail)
    assert d6.pio.tango_interval(2, 1, 6, 0.05) != d6.pio.tango_interval(1, 2, 6, 0.05)
    assert not any(row["structural_zero"] for row in rows) and not rows[9]["tost_90"]
    m = 0.01
    inward = (np.nextafter(-m, 0.0), np.nextafter(m, 0.0))
    cases = (((-m, m), (-m, m), (False, True)), (inward, (np.nextafter(-m, -1.0), m), (True, False)),
             ((-m, inward[1]), (-m, np.nextafter(m, 1.0)), (False, False)))
    for tost, parity, flags in cases:
        table = {0.025: (-0.5, 0.5), 0.05: tost, 0.05 / 3: parity}
        monkeypatch.setattr(d6.pio, "tango_interval", lambda b, c, n, tail, t=table: t[tail])
        row = d6.fpr_pairs(hold, alt_null, r4.plan, r4.cal, r4.cfg)[0]
        assert (row["tost_90"], row["parity_0_05_3"]) == flags


def test_d6_r5_fpr_gate_failed_blocks_claims_and_inconclusive_stays_visible(d6):
    info, full = POLICIES[0], POLICIES[2]
    comparable, attained = "DESCRIPTIVE_AT_OBSERVED_COMPARABLE_FPR_IN_BOTH_BLOCKS", "DESCRIPTIVE_AT_ATTAINED_FPR_ONLY"
    valid = {(role, prior, policy): "NULL_VALIDATED" for role in ("HOLD", "ALT_NULL") for prior in ("COMMON", "DEV")
             for policy in POLICIES}
    rows = _gate_rows(d6)
    expected = {"fpr_reading": comparable, "fpr_reason": None, "inconclusive_cells": None}
    assert d6.fpr_gate(rows, valid, d6.INTERACTION_PAIRS) == expected
    unsure = {**valid, ("HOLD", "COMMON", info): "NULL_INCONCLUSIVE"}
    assert d6.fpr_gate(rows, unsure, d6.INTERACTION_PAIRS) == {**expected, "inconclusive_cells": "HOLD:COMMON/INFO"}
    failed = {**unsure, ("ALT_NULL", "DEV", full): "NULL_FAILED"}
    assert d6.fpr_gate(rows, failed, d6.INTERACTION_PAIRS) == {
        "fpr_reading": "NULL_FAILED_NO_GAIN_CLAIM", "fpr_reason": "NULL_FAILED:ALT_NULL:DEV/FULL_K",
        "inconclusive_cells": "HOLD:COMMON/INFO"}
    assert d6.fpr_gate(rows, failed, d6.PAIRS[:1])["fpr_reading"] == comparable
    opened = _gate_rows(d6, failing={("ALT_NULL", "DEV/INFO-DEV/FULL_K")})
    assert d6.fpr_gate(opened, valid, d6.INTERACTION_PAIRS) == {
        "fpr_reading": attained, "fpr_reason": "TOST_NOT_PASSED:ALT_NULL:DEV/INFO-DEV/FULL_K", "inconclusive_cells": None}
    cross = ("DEV/INFO-COMMON/INFO", "DEV/FULL_K-COMMON/FULL_K")
    alias = _gate_rows(d6, failing={(role, label) for role in ("HOLD", "ALT_NULL") for label in cross}, structural=cross)
    alias_gate = d6.fpr_gate(alias, valid, d6.INTERACTION_PAIRS)
    assert alias_gate["fpr_reading"] == attained and alias_gate["inconclusive_cells"] is None
    assert all(label in alias_gate["fpr_reason"] for label in cross)
    interaction_gap = [row for row in rows if (row["null_role"], row["pair"]) != ("ALT_NULL", cross[1])]
    for broken, pairs, match in ((rows[:-1], d6.PAIRS, "exactly"), (rows + rows[:1], d6.PAIRS, "repeats"),
                                 (interaction_gap, d6.INTERACTION_PAIRS, "exactly")):
        with pytest.raises(ValueError, match=match):
            d6.fpr_gate(broken, valid, pairs)
    with pytest.raises(ValueError, match="status"):
        d6.fpr_gate(rows, {**valid, ("HOLD", "DEV", info): "VALIDATED"}, d6.INTERACTION_PAIRS)


def test_d6_r5_transport_blocks_refuse_swaps_forged_validity_and_membership(d6, r4, r5):
    hold, alt_null = r5.blocks
    assert (hold["null_role"], hold["source_block_id"]) == ("HOLD", "HOLD")
    assert (alt_null["null_role"], alt_null["source_block_id"]) == ("ALT_NULL", "ALT_BUNDLE")
    assert hold["reading"] == alt_null["reading"] == "CALENDAR_TRANSPORT_DESCRIPTIVE"
    signed = r4.cfg["source"]["blocks"]
    faults = (
        ((alt_null, hold), "HOLD block, then"),
        ((d6._seal(dict(hold, reading="MARGINAL_RANK_BOUND_SAME_CAL_BLOCK")), alt_null), "transport reading"),
        ((d6._seal(dict(hold, source_block_id="ALT_BUNDLE")), alt_null), "transport reading"),
        ((d6._seal(dict(hold, null_role="ALT_NULL", source_block_id="ALT_BUNDLE")), alt_null), "HOLD block, then"),
        ((d6._seal(dict(hold, source_dates_sha256=signed["ALT_BUNDLE"]["dates_sha256"])), alt_null), "signed"),
        ((hold, d6._seal(dict(alt_null, source_dates_sha256=signed["CAL"]["dates_sha256"]))), "signed"),
        ((d6._seal(dict(hold, hit=hold["hit"][:, :5])), alt_null), "shape"),
        ((d6._seal(dict(hold, n=5, hit=hold["hit"][:5])), alt_null), "shape"),
        ((dict(hold, n=7), alt_null), "sealed digest"),
    )
    for (first, second), match in faults:
        with pytest.raises(ValueError, match=match):
            d6.fpr_pairs(first, second, r4.plan, r4.cal, r4.cfg)
    with pytest.raises(ValueError, match="cannot enter"):
        d6.null_block(r4.alt_null, r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD")
    with pytest.raises(ValueError, match="transported"):
        d6.null_block(r4.cal_records, r4.plan, r4.cal, r4.cfg, "SMALL", "CAL")
    for dates, match in ((signed["ALT_BUNDLE"]["dates_sha256"], "signed"), (r4.cal["source_dates_sha256"], "disjoint")):
        moved = [dict(rec, lineage=dict(rec["lineage"], source_dates_sha256=dates)) for rec in r5.hold]
        with pytest.raises(ValueError, match=match):
            d6.null_block(moved, r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD")
    with pytest.raises(ValueError, match="must cover"):
        d6.null_statuses(d6.null_checks(hold, r4.plan, r4.cal))


def test_d6_r5_alt_censoring_hit_at_h_curves_and_common_bootstrap_interaction(d6, r4, r5):
    first = np.array([[-1, 250, 1, 2, -1, 5], [-1, 250, 3, -1, -1, 5], [-1, 250, 250, 4, 250, 5]])
    block = d6.alt_family(_split_forced(r5.alt[F2], first), r4.plan, r4.cal, r5.prefix, r4.cfg, "SMALL", F2)
    out = d6.alt_inference(block, r4.plan, r4.cfg, "SMALL", r5.pairs, r5.statuses)
    metrics = out["alt_metrics.csv"]
    assert [(row["prior"], row["policy"]) for row in metrics] == [(p, q) for p in ("COMMON", "DEV") for q in POLICIES]
    assert [(row["hits"], row["hits_at_horizon"], row["censored"], row["restricted_time_sum"],
             row["median_given_detection"]) for row in metrics] == [
        (0, 0, 3, 750, None), (3, 3, 0, 750, 250.0), (3, 1, 0, 254, 3.0), (2, 0, 1, 256, 3.0), (1, 1, 2, 750, 250.0),
        (3, 0, 0, 15, 5.0)]
    assert [metrics[0][key] for key in ("rmst", "detected_fraction")] == [250.0, 0.0]
    assert [metrics[1][key] for key in ("rmst", "detected_fraction")] == [250.0, 1.0]
    counts = {(row["prior_a"], row["policy_a"], row["day"]): row["count"]
              for row in out["detection_curves.csv"] if row["kind"] == "CELL"}
    assert len(counts) == 6 * 250 and not any(counts["COMMON", POLICIES[0], day] for day in range(1, 251))
    assert (counts["COMMON", POLICIES[1], 249], counts["COMMON", POLICIES[1], 250]) == (0, 3)
    assert [counts["COMMON", POLICIES[2], day] for day in (1, 2, 3, 249, 250)] == [1, 1, 2, 2, 3]
    last = [row for row in out["detection_curves.csv"] if row["kind"] == "PAIR" and row["day"] == 250]
    assert len(last) == 9 and (last[0]["count"], last[0]["value"]) == (-3, -1.0)
    T = np.where(first < 0, 250, first).astype(np.int64)
    interaction = (T[:, 3] - T[:, 5]) - (T[:, 0] - T[:, 2])
    draws = _draws(d6, r4.cfg, F2, 3, 8)
    contrasts = {row["contrast"]: row for row in out["alt_contrasts.csv"]}
    assert [row["kind"] for row in out["alt_contrasts.csv"]] == ["PAIR"] * 9 + ["INTERACTION"]
    for label, values in (("COMMON/INFO-COMMON/FULL_K", T[:, 0] - T[:, 2]), ("DEV/INFO-DEV/FULL_K", T[:, 3] - T[:, 5]),
                          (d6.INTERACTION, interaction)):
        row, sums = contrasts[label], np.array([values[rows].sum() for rows in draws])
        assert (row["numerator"], row["estimate"], row["B"], row["n"]) == (values.sum(), values.sum() / 3, 8, 3)
        np.testing.assert_allclose([row["ci_lo"], row["ci_hi"]], np.quantile(sums / 3, [0.025, 0.975]), rtol=1e-12)
        assert row["priority"] and not row["structural_zero"]
    assert not contrasts["COMMON/INFO-COMMON/PREFIX"]["priority"]
    gate = d6.fpr_gate(r5.pairs, r5.statuses, d6.INTERACTION_PAIRS)
    assert {key: contrasts[d6.INTERACTION][key] for key in gate} == gate


def test_d6_r5_bootstrap_one_key_per_family_index_shared_by_all_columns(d6, r4):
    x, y = np.array([3, 7, 250]), np.array([1, 250, 9])
    values = np.stack([x, x, y, x - y], axis=1).astype(np.int64)
    sums = d6.bootstrap_sums(values, r4.cfg, "SMALL", F2)
    assert sums.shape == (8, 4) and sums.dtype == np.int64
    np.testing.assert_array_equal(sums[:, 0], sums[:, 1])
    np.testing.assert_array_equal(sums[:, 3], sums[:, 0] - sums[:, 2])
    for rows, total in zip(_draws(d6, r4.cfg, F2, 3, 8), sums):
        np.testing.assert_array_equal(total, values[rows].sum(axis=0))
    assert not np.array_equal(sums, d6.bootstrap_sums(values, r4.cfg, "SMALL", FAMILIES[0]))
    assert d6._percentile(np.array([30, 0, 20, 10]), d6.CI_PROBS[0], 1) == 0.75
    assert d6._percentile(np.array([0, 10, 20, 30]), d6.CI_PROBS[1], 10) == 2.925
    assert d6._percentile(np.array([9, 3, 9]), 1 - d6.HEAD_TAIL, 3) == 3.0
    for bad in (values.astype(np.int32), values[:2], values[:, 0]):
        with pytest.raises(ValueError, match="int64"):
            d6.bootstrap_sums(bad, r4.cfg, "SMALL", F2)
    with pytest.raises(ValueError, match="outside"):
        d6.seed_words(r4.cfg, "SMALL", "BOOTSTRAP", "RESAMPLE", F2, 8)


def test_d6_r5_exact_alias_identity_structural_zero_and_retained_tango(d6, r4, alias5):
    plan, cal = alias5.plan, alias5.cal
    assert tuple(plan["priors"]) == ("COMMON",) and len(plan["aliases"]) == 3
    assert alias5.hold[0]["first"].shape == (6, 3) and alias5.hold[0]["mask_bits"].shape == (6, 250, 3)
    pairs = d6.fpr_pairs(*alias5.blocks, plan, cal, r4.cfg)
    cross = [row for row in pairs if row["prior_a"] != row["prior_b"]]
    assert len(cross) == 6 and len(pairs) == 18
    for row in cross:
        assert row["structural_zero"] and row["cell_id_a"] == row["cell_id_b"] and (row["b"], row["c"]) == (0, 0)
        assert (row["tango_lo_0_05"], row["tango_hi_0_05"]) == d6.pio.tango_interval(0, 0, 6, 0.05)
        assert (row["tost_90"], row["parity_0_05_3"]) == (False, False)
    checks = [row for block in alias5.blocks for row in d6.null_checks(block, plan, cal)]
    by = {(row["null_role"], row["prior"], row["policy"]): row for row in checks if row["scope"] == "BLOCK"}
    keys = ("cell_id", "calibration_id", "n", "k", "cp_lower", "cp_upper", "status")
    for role, policy in itertools.product(("HOLD", "ALT_NULL"), POLICIES):
        dev, common = by[role, "DEV", policy], by[role, "COMMON", policy]
        assert (dev["alias_of"], common["alias_of"]) == ("COMMON", None)
        assert [dev[key] for key in keys] == [common[key] for key in keys]
    out = d6.alt_inference(alias5.alt, plan, r4.cfg, "SMALL", pairs, d6.null_statuses(checks))
    contrasts = {row["contrast"]: row for row in out["alt_contrasts.csv"]}
    for label in ("DEV/INFO-COMMON/INFO", "DEV/PREFIX-COMMON/PREFIX", "DEV/FULL_K-COMMON/FULL_K", d6.INTERACTION):
        row = contrasts[label]
        assert row["structural_zero"] and row["numerator"] == 0
        assert (row["estimate"], row["ci_lo"], row["ci_hi"]) == (0.0, 0.0, 0.0)
    row = contrasts[d6.INTERACTION]
    assert row["priority"] and row["fpr_reading"] != d6.COMPARABLE
    if row["fpr_reading"] == d6.ATTAINED:
        assert "DEV/INFO-COMMON/INFO" in row["fpr_reason"] and "DEV/FULL_K-COMMON/FULL_K" in row["fpr_reason"]
    metrics = {(row["prior"], row["policy"]): row for row in out["alt_metrics.csv"]}
    for policy in POLICIES:
        assert {**metrics["DEV", policy], "prior": "COMMON", "alias_of": None} == metrics["COMMON", policy]
    calibration = d6.calibration_rows(r4.dev_null, plan, cal)
    assert len(calibration) == 18 and [row["alias_of"] for row in calibration[-3:]] == ["COMMON"] * 3
    assert [row["calibration_id"] for row in calibration[-3:]] == [row["calibration_id"] for row in calibration[12:15]]


def test_d6_r5_head_geometry_sixteen_profiles_gate_boundary_and_nonalignment(d6, r4, monkeypatch):
    geometry = d6.head_geometry(r4.ref, r4.fit)
    assert {tuple(s) for s in geometry["signs"]} == set(itertools.product((-1, 1), repeat=4))
    assert len(geometry["signs"]) == 16
    signs, W = np.array(geometry["signs"], dtype=np.float64), r4.fit["W"]
    delta = d6.pio.population_drift(r4.ref["V"], r4.ref["lam"], "RESIDUAL", list(range(2, 22)), HEAD, 0.25,
                                    signs)["delta"]
    beta, C = delta @ W, W.T @ r4.ref["sigma"] @ W
    for p in range(16):
        i_e = 0.5 * beta[p] @ np.linalg.solve(C, beta[p])
        i_p4 = 0.5 * beta[p, :4] @ np.linalg.solve(C[:4, :4], beta[p, :4])
        got = [geometry[key][p] for key in ("I_E", "I_P4", "f_E", "f_REF")]
        np.testing.assert_allclose(got, [i_e, i_p4, i_p4 / i_e, i_p4 / 0.25], rtol=1e-10, atol=1e-12)
    assert geometry["all_I_E_positive"] and geometry["f_E_min"] == min(geometry["f_E"]) >= 0.8
    assert geometry["status"] == "GEOMETRY_ALIGNED"
    rows = d6.geometry_rows(geometry)
    assert len(rows) == 65 and (rows[-1]["metric"], rows[-1]["value"]) == ("head_f_E_min", geometry["f_E_min"])
    flipped = d6.head_geometry(r4.ref, dict(r4.fit, W=np.ascontiguousarray(W[:, ::-1])))
    assert flipped["all_I_E_positive"] and flipped["f_E_min"] < 0.8
    assert flipped["status"] == "HEAD_DESCRIPTIVE_NOT_ALIGNED"
    np.testing.assert_allclose(flipped["I_E"], geometry["I_E"], rtol=1e-10)
    for value, status in ((0.8, "GEOMETRY_ALIGNED"), (np.nextafter(0.8, 0.0), "HEAD_DESCRIPTIVE_NOT_ALIGNED")):
        ones = {"I_E": np.ones(16), "I_P4": np.full(16, value)}
        monkeypatch.setattr(d6, "projection", lambda ref, fit, delta, out=ones: out)
        fake = d6.head_geometry(r4.ref, r4.fit)
        assert (fake["f_E_min"], fake["status"]) == (value, status)
    zeroed = {"I_E": np.r_[0.0, np.ones(15)], "I_P4": np.ones(16)}
    monkeypatch.setattr(d6, "projection", lambda ref, fit, delta: zeroed)
    zero = d6.head_geometry(r4.ref, r4.fit)
    assert (zero["f_E"][0], zero["f_E_min"], zero["all_I_E_positive"]) == (None, None, False)
    assert zero["status"] == "HEAD_DESCRIPTIVE_NOT_ALIGNED"


def test_d6_r5_head_ni_integer_bound_and_prefix_detectability(d6, r4, r5):
    geometry = d6.head_geometry(r4.ref, r4.fit)
    for day, status in ((200, "PREFIX_DETECTABLE"), (201, "PREFIX_DETECTABILITY_NOT_ESTABLISHED"),
                        (-1, "PREFIX_DETECTABILITY_NOT_ESTABLISHED")):
        first = np.full((3, 6), 100)
        first[:, [1, 4]] = day
        block = d6.alt_family(_split_forced(r5.alt[HEAD], first), r4.plan, r4.cal, r5.prefix, r4.cfg, "SMALL", HEAD)
        out = d6.alt_inference(block, r4.plan, r4.cfg, "SMALL", r5.pairs, r5.statuses, geometry)
        ni = [row for row in out["alt_contrasts.csv"] if row["kind"] == "NON_INFERIORITY"]
        prefix = 250 if day < 0 else day
        assert [(row["prior_a"], row["policy_a"], row["policy_b"]) for row in ni] == [
            (prior, POLICIES[0], POLICIES[1]) for prior in ("COMMON", "DEV")]
        for row, pair in zip(ni, d6.PAIRS[:2]):
            assert (row["numerator"], row["scale"]) == (3 * (1000 - 11 * prefix), 30)
            assert row["estimate"] == row["upper"] == (1000 - 11 * prefix) / 10
            assert (row["prefix_upper"], row["prefix_status"]) == (float(prefix), status)
            assert (row["ci_lo"], row["ci_hi"], row["upper_tail"]) == (None, None, "0.05/3")
            assert row["geometry_status"] == geometry["status"] and not row["priority"]
            assert row["fpr_reading"] == d6.fpr_gate(r5.pairs, r5.statuses, (pair,))["fpr_reading"]
    with pytest.raises(ValueError, match="HEAD"):
        d6.alt_inference(block, r4.plan, r4.cfg, "SMALL", r5.pairs, r5.statuses)
    f0 = d6.alt_family(r5.alt[FAMILIES[0]], r4.plan, r4.cal, r5.prefix, r4.cfg, "SMALL", FAMILIES[0])
    with pytest.raises(ValueError, match="HEAD"):
        d6.alt_inference(f0, r4.plan, r4.cfg, "SMALL", r5.pairs, r5.statuses, geometry)
    foreign = d6.head_geometry(r4.ref, dict(r4.fit, W=np.ascontiguousarray(r4.fit["W"][:, ::-1])))
    with pytest.raises(ValueError, match="another REF or FIT"):
        d6.alt_inference(block, r4.plan, r4.cfg, "SMALL", r5.pairs, r5.statuses, foreign)


def test_d6_r5_pooled_acf_contiguous_variance_zero_and_tail_quantiles(d6):
    rng = _core_rng(32, 6, 40)
    e = rng.standard_normal((3, 250)) ** 2
    acf, mu, joined = d6.pooled_acf(d6.series_stats(e)), e.mean(), e.ravel()
    for i, lag in enumerate((1, 5, 20)):
        within = np.concatenate([(row[:-lag] - mu) * (row[lag:] - mu) for row in e]).mean()
        np.testing.assert_allclose(acf[i], within / ((e - mu) ** 2).mean(), rtol=1e-10, atol=1e-12)
        across = ((joined[:-lag] - mu) * (joined[lag:] - mu)).mean()
        assert not np.isclose(within, across, rtol=1e-9, atol=0.0)
    both = d6.pooled_acf(d6.series_stats(np.stack([np.full((3, 250), 2.5), e], axis=-1)))
    assert both.shape == (2, 3) and np.isnan(both[0]).all()
    np.testing.assert_allclose(both[1], acf, rtol=1e-12)
    assert np.isnan(d6.pooled_acf(d6.series_stats(np.full((2, 250), -1.0)))).all()
    with pytest.raises(ValueError, match="contiguous"):
        d6.series_stats(e[:, :-1])
    values = np.abs(rng.standard_normal(1000))
    keep = d6._tail_keep(1000)
    merged = d6.abs_tail(np.concatenate([d6.abs_tail(values[:300], keep), d6.abs_tail(values[300:], keep)]), keep)
    assert keep == 51 and merged.size == 51
    np.testing.assert_array_equal(merged, d6.abs_tail(values, keep))
    quantiles = d6.abs_quantiles(merged, 1000)
    np.testing.assert_allclose(quantiles, np.quantile(values, [0.95, 0.99, 0.999, 1.0]), rtol=1e-12)
    assert quantiles[-1] == values.max()
    with pytest.raises(ValueError, match="tail"):
        d6.abs_quantiles(merged[:-1], 1000)


def test_d6_r5_background_batches_bind_lineage_split_invariant_first_32_witness(d6, r4, r5):
    X, prov = r4.blocks["HOLD"]
    whole = r4.batch("HOLD", range(6), calibration=r4.cal)

    def batch(record, cfg=r4.cfg):
        return d6.background_batch(record, r4.plan, r4.cal, X, prov, r4.fit, cfg, "SMALL")

    one, two = [batch(whole)], [batch(record) for record in r5.hold]
    rows = d6.background_summary(one, r4.cfg, "SMALL", "HOLD")
    assert rows == d6.background_summary(two, r4.cfg, "SMALL", "HOLD")
    _, signs, windows = d6.draw_paths(X, prov, r4.cfg, "SMALL", "HOLD", range(6))
    Y = d6.path_scores(windows, signs, r4.fit)
    witness = one[0]["witness"]
    assert witness["signed"].shape == (6, 20, 13) and not witness["outer_mismatch"].any()
    y = Y[0, :, 3]
    gap = sum((y[t - min(128, t):t] ** 2).sum() / min(128, t) ** 2 - 1 / min(128, t) for t in range(1, 250))
    np.testing.assert_allclose(witness["qhat_gap"][0, 3], gap, rtol=1e-10)
    assert {"score_variance", "score_correlation", "acf_raw_energy", "acf_residual_energy", "abs_score_quantile",
            "acf_score_signed", "acf_score_unsigned", "outer_product_mismatch", "qhat_variance_gap_mean",
            "qhat_preclip_mean"} <= {row["metric"] for row in rows}
    assert {row["stratum"] for row in rows} == {None, 0, 1, 2, 3} and {row["role"] for row in rows} == {"HOLD"}
    signed = [row["value"] for row in rows if row["metric"] == "acf_score_signed"]
    unsigned = [row["value"] for row in rows if row["metric"] == "acf_score_unsigned"]
    assert len(signed) == len(unsigned) == 60 and signed != unsigned
    second = {row["axis_a"]: row["value"] for row in rows
              if row["metric"] == "score_second_moment" and row["stratum"] is None}
    np.testing.assert_allclose([second[k] for k in range(2, 22)], (Y ** 2).mean(axis=(0, 1)), rtol=1e-10)
    top = [row["value"] for row in rows if row["metric"] == "abs_score_quantile"]
    np.testing.assert_allclose(top, np.quantile(np.abs(Y), [0.95, 0.99, 0.999, 1.0]), rtol=1e-12)
    noise = ("0" * 64,) + whole["lineage"]["noise_sha256"][1:]
    with pytest.raises(ValueError, match="lineage"):
        batch(dict(whole, lineage=dict(whole["lineage"], noise_sha256=noise)))
    with pytest.raises(ValueError, match="null batches"):
        batch(r5.alt[F2][0])
    for batches, match in ((two[::-1], "ordered"), (two[:1], "planned")):
        with pytest.raises(ValueError, match=match):
            d6.background_summary(batches, r4.cfg, "SMALL", "HOLD")
    wide = copy.deepcopy(r4.cfg)
    wide["profiles"]["SMALL"]["sizes"]["HOLD"] = 40
    late = d6.cohort_batch(X, prov, r4.fit, wide, "SMALL", "HOLD", (30, 31, 32, 33), r4.plan, calibration=r4.cal)
    assert batch(late, wide)["witness"]["signed"].shape[0] == 2


def test_d6_r5_fair_tables_closed_ordered_round_trip_and_private(d6, r4, r5):
    delays = {"M1": 10, "M4": 10, "M16": 5, "M64": -1}
    dev = d6.dev_choice(r4.dev_null, _dev_alt(d6, r4.dev_null, delays), r4.cfg, "SMALL")
    alt = {family: d6.alt_family(r5.alt[family], r4.plan, r4.cal, r5.prefix, r4.cfg, "SMALL", family)
           for family in FAMILIES}
    X, prov = r4.blocks["HOLD"]
    batches = [d6.background_batch(record, r4.plan, r4.cal, X, prov, r4.fit, r4.cfg, "SMALL") for record in r5.hold]
    background = [d6.background_summary(batches, r4.cfg, "SMALL", "HOLD")]

    def render(hold_records):
        nulls = (d6.cal_block(r4.cal_records, r4.plan, r4.cal, r4.cfg, "SMALL"),
                 d6.null_block(hold_records, r4.plan, r4.cal, r4.cfg, "SMALL", "HOLD"), r5.blocks[1])
        tables = d6.inference_tables(dev_thresholds=r4.dev_null, dev=dev, plan=r4.plan, cal=r4.cal, null_blocks=nulls,
                                     alt_blocks=alt, ref=r4.ref, fit=r4.fit, cfg=r4.cfg, profile="SMALL",
                                     background=background)
        assert tuple(tables) == tuple(d6.TABLES)
        return {name: d6.fair_bytes(name, rows, design_id=DESIGN, realization_id=REALIZATION)
                for name, rows in tables.items()}

    data = render(r5.hold)
    assert render([r4.batch("HOLD", range(6), calibration=r4.cal)]) == data
    for name, payload in data.items():
        rows = d6.read_fair(name, payload)
        assert {tuple(row[key] for key in LINEAGE_COLUMNS) for row in rows} <= {
            ("pca_info_online/d6/1", DESIGN, REALIZATION)}
        body = [{key: value for key, value in row.items() if key not in LINEAGE_COLUMNS} for row in rows]
        assert d6.fair_bytes(name, body, design_id=DESIGN, realization_id=REALIZATION) == payload
    manifest = d6.export_manifest(data)
    assert [entry["name"] for entry in manifest["tables"]] == list(d6.TABLES)
    assert set(manifest) == {"schema_version", "object", "design_id", "realization_id", "tables", "sha256"}
    assert (manifest["design_id"], manifest["realization_id"]) == (DESIGN, REALIZATION)
    assert manifest == d6.export_manifest(dict(data)) and b",NA," in data["null_checks.csv"]
    with pytest.raises(ValueError, match="missing|optional|NA"):
        d6.read_fair("null_checks.csv", data["null_checks.csv"].replace(b",NA,", b",NaN,", 1))
    with pytest.raises(ValueError, match="row width"):
        payload = data["calibration.csv"].replace(b"\n", b"\nprivate,", 1)
        d6.read_fair("calibration.csv", payload)
    forbidden = ("start_abs", "signs", "noise", "score", "asset", "replicate", "date", "seed", "cpu", "wall",
                 "telemetry")
    assert not any(word in column for schema in d6.TABLES.values() for column, _, _ in schema for word in forbidden)
    lines = data["calibration.csv"].decode("ascii").splitlines()
    cells = lines[1].split(",")
    cells[lines[0].split(",").index("h")] = "NaN"
    with pytest.raises(ValueError):
        d6.read_fair("calibration.csv", "\n".join([lines[0], ",".join(cells), *lines[2:], ""]).encode("ascii"))
    with pytest.raises(ValueError, match="columns differ"):
        d6.read_fair("calibration.csv", data["calibration.csv"].replace(b"exceedances", b"crossings", 1))
    row = {key: value for key, value in d6.read_fair("alt_metrics.csv", data["alt_metrics.csv"])[0].items()
           if key not in LINEAGE_COLUMNS}
    for bad in (dict(row, start_abs=4100), dict(row, rmst=np.array([250.0])), dict(row, rmst=math.nan),
                dict(row, family="NaN"), dict(row, family="NA"), dict(row, family="F2 STRUCTURED"), dict(row, cell_id="X" * 64),
                dict(row, hits=True), dict(row, hits=None)):
        with pytest.raises(ValueError, match="closed"):
            d6.fair_bytes("alt_metrics.csv", [bad], design_id=DESIGN, realization_id=REALIZATION)
    with pytest.raises(ValueError, match="hex"):
        d6.fair_bytes("alt_metrics.csv", [row], design_id=DESIGN, realization_id=None)
    with pytest.raises(ValueError, match="unknown FAIR"):
        d6.fair_bytes("telemetry.json", [], design_id=DESIGN, realization_id=REALIZATION)


QUAL_CONFIG = REPO / "configs" / "pca_info_online_d6_qual_synthetic.yaml"
DRAFT_SHA = "425fbd19a8e9893dd97737acbf29f17bb662206116214343afc583dbccaea101"
BASE = "519eaf5f3e229e0ca02e951955e58c804571f10d"
ENV = {"OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_CBWR": "COMPATIBLE",
       "PYTHONHASHSEED": "42", "MPLBACKEND": "Agg"}
TOKENS = tuple(str(uuid.UUID(int=i, version=4)) for i in range(1, 6))
DESCRIPTOR_KEYS = {"schema_version", "profile", "base_git", "source_hashes", "environment", "calendar_sha256",
                   "assets_sha256", "splits_sha256", "input_block_sha256", "seed_plan_sha256", "science", "envelope"}
SIZES_TINY = {"DEV_NULL": 20, "DEV_ALT_PER_FAMILY": 3, "CAL": 20, "HOLD": 6, "ALT_NULL": 6, "ALT_PER_FAMILY": 3}


def _real_capsule(d6, **over):
    source = _cfg()["source"]
    provenance = {name: source[name] for name in ("calendar_sha256", "assets_order_sha256", "splits_sha256")}
    provenance.update(manifest_sha256="0" * 64, calendar_manifest_sha256="1" * 64, returns_manifest_sha256="2" * 64)
    body = {"schema_version": "pca_info_online/d6/source-freeze/1", "base_git": BASE,
            "scope": "HASH_ONLY_SEVEN_PRE2020_D3_239_BLOCKS_AFTER_READER_FIXTURE",
            "canonical_bytes": "<f8 C-order", "config_sha256": DRAFT_SHA, "technical_go_sha256": "3" * 64,
            "reader_fixture_log_sha256": "4" * 64, "reader_source_sha256": "5" * 64,
            "input_block_sha256": {role: _sha(role.encode("ascii")) for role in ROLES}, "source": provenance}
    body.update(over)
    return json.dumps(body, indent=1).encode("ascii")


def _qual_bytes(last_phase="FINAL"):
    cfg = yaml.safe_load(QUAL_CONFIG.read_text())
    cfg["profiles"] = {"qual-tiny": {"seed_variant": 3, "seed_plan_sha256": None, "last_phase": last_phase,
                                     "sizes": dict(SIZES_TINY)}}
    cfg["inference"]["bootstrap_replicates"] = 8
    cfg["runtime"]["partition_rows_max"] = 8
    return yaml.safe_dump(cfg, sort_keys=False).encode("ascii")


def _deny_numerics(d6, guard):
    for owner, name in ((d6.np.random, "SeedSequence"), (d6.np.random, "Generator"), (d6.np.random, "PCG64"),
                        (d6.np, "load"), (d6, "_open_ro"), (d6, "_read_block"), (d6, "inspect_sources"),
                        (d6, "fit_frame"), (d6, "ledoit_wolf"), (d6, "cohort_batch")):
        guard.setattr(owner, name, _deny)


def _go(d6, descriptor, stage_name, allowed_phases, invocation_token, **over):
    synthetic = descriptor["source_hashes"]["panel"] == "SYNTHETIC_FIXTURE"
    body = {"schema_version": "pca_info_online/d6/authority/1", "stage": stage_name, "decision": "GRANTED",
            "state": "SIGNED", "stream": "32-d6", "worktree": str(REPO), "base_git": BASE,
            "scope": "SYNTHETIC_QUALIFICATION" if synthetic else "D6_CAMPAIGN", "profile": descriptor["profile"],
            "design_id": d6.canonical_sha256(descriptor),
            "envelope_sha256": d6.canonical_sha256(descriptor["envelope"]),
            "input_sha256": d6.canonical_sha256(descriptor["input_block_sha256"]),
            "seed_plan_sha256": descriptor["seed_plan_sha256"], "phases": list(allowed_phases), "resume": None,
            "token": invocation_token, "researcher_signature": "JEPA-Drift Lead Researcher", "signed_at_utc": "2026-11-29T20:00Z"}
    body.update(over)
    return json.dumps(body, indent=2, sort_keys=True).encode("ascii")


def _authorize(d6, descriptor, stage_name, allowed_phases, invocation_token, environ=ENV, **over):
    data = _go(d6, descriptor, stage_name, allowed_phases, invocation_token, **over)
    return d6.verify_authority(data, go_sha256=_sha(data), descriptor=descriptor, token=invocation_token, environ=environ)


def _savez(save, arrays):
    buffer = io.BytesIO()
    save(buffer, **arrays)
    return buffer.getvalue()


def test_d6_r6_identity_signed_draft_stays_byte_exact_and_configs_stay_unauthorized(d6):
    assert _sha(CONFIG.read_bytes()) == DRAFT_SHA
    real, qual = _cfg(), yaml.safe_load(QUAL_CONFIG.read_text())
    for cfg in (real, qual):
        assert cfg["authorization"] is None and cfg["design_id"] is None
    assert "source" not in qual and "qualification" not in real
    assert qual["qualification"]["panel"] == "SYNTHETIC_FIXTURE" and set(qual["profiles"]) == {"qual-smoke", "qual-cal10k"}
    smoke, cal10k = qual["profiles"]["qual-smoke"], qual["profiles"]["qual-cal10k"]
    assert smoke["sizes"] == {"DEV_NULL": 200, "DEV_ALT_PER_FAMILY": 40, "CAL": 200, "HOLD": 200, "ALT_NULL": 200,
                              "ALT_PER_FAMILY": 40}
    assert (smoke["last_phase"], cal10k["last_phase"], cal10k["sizes"]["CAL"]) == ("FINAL", "CAL", 10000)
    assert qual["inference"]["bootstrap_replicates"] == 200
    assert (qual["seed"]["root"], qual["seed"]["domain"]) != (real["seed"]["root"], real["seed"]["domain"])
    assert qual["qualification"]["fixture"]["entropy"][2] not in (qual["seed"]["domain"], real["seed"]["domain"])
    for key in ("monitor", "drift", "diagnostics", "runtime"):
        assert qual[key] == real[key]
    assert dict(qual["inference"], bootstrap_replicates=0) == dict(real["inference"], bootstrap_replicates=0)


def test_d6_r6_identity_describe_is_pure_and_binds_every_frozen_input(d6, monkeypatch):
    raw, capsule = CONFIG.read_bytes(), _real_capsule(d6)
    blocks = {role: _sha(role.encode("ascii")) for role in ROLES}
    with monkeypatch.context() as guard:
        _deny_numerics(d6, guard)
        primary, pid = d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", capsule)
        reduced, rid = d6.describe(raw, "D6_REDUCED_DESCRIPTIVE", capsule)
        assert d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", capsule) == (primary, pid)
    assert set(primary) == DESCRIPTOR_KEYS and pid == _sha(d6.canonical_json(primary)) != rid
    assert (primary["base_git"], primary["profile"]) == (BASE, "D6_PRIMARY_DESCRIPTIVE")
    assert primary["seed_plan_sha256"] == _cfg()["profiles"]["D6_PRIMARY_DESCRIPTIVE"]["seed_plan_sha256"]
    assert reduced["seed_plan_sha256"] == _cfg()["profiles"]["D6_REDUCED_DESCRIPTIVE"]["seed_plan_sha256"]
    assert primary["calendar_sha256"] == "99117b3ff427865ed21abba659db35141c5d9cb3db1588f6c208d60297400581"
    assert primary["input_block_sha256"] == blocks and primary["environment"]["variables"] == ENV
    hashes = primary["source_hashes"]
    assert (hashes["config_sha256"], hashes["source_freeze_sha256"]) == (DRAFT_SHA, _sha(capsule))
    assert (hashes["panel"], hashes["fixture_recipe_sha256"]) == ("D3_239", None)
    assert {"experiments/pca_info_online_d6.py", "experiments/pca_info_online.py", "experiments/pca_drift_benchmark.py",
            "jepadrift/pipelines.py", "jepadrift/data_loader/sp500.py"} <= set(hashes["code"])
    assert not any(path.startswith(("prompts/", "tests/", "data/", "logs/")) for path in hashes["code"])
    assert primary["envelope"]["partition_rows_max"] == 1000 and "environment" not in primary["envelope"]
    assert b"authorization" not in d6.canonical_json(primary) and b"token" not in d6.canonical_json(primary)
    variants = {d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, input_block_sha256=dict(
                    blocks, HOLD="0" * 64)))[1],
                d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, reader_fixture_log_sha256="2" * 64))[1]}
    assert len(variants | {pid}) == 3
    refusals = [
        ((raw + b"\n", "D6_PRIMARY_DESCRIPTIVE", capsule), "config|draft"),
        ((raw.replace(b"authorization: null", b"authorization: GO"), "D6_PRIMARY_DESCRIPTIVE", capsule), "authorization"),
        ((raw.replace(b"root: 323601", b"root: 323602"), "D6_PRIMARY_DESCRIPTIVE", capsule), "seed"),
        ((raw, "qual-smoke", capsule), "profile"), ((raw, "proposed", capsule), "profile"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, base_git="0" * 40)), "base_git"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, schema_version="x")), "source-freeze"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, input_block_sha256={r: blocks[r] for r in ROLES[:-1]})),
         "input_block_sha256"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, panel="SYNTHETIC_FIXTURE")), "synthetic"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, timing=1.5)), "source-freeze|keys"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6, source={"calendar_sha256": "0" * 64})), "calendar_sha256"),
        ((raw, "D6_PRIMARY_DESCRIPTIVE", capsule.replace(b'"<f8 C-order"', b"NaN")), "JSON"),
    ]
    for args, match in refusals:
        with pytest.raises(d6.D6StagingError, match=match):
            d6.describe(*args)


def test_d6_r6_identity_cli_describe_prints_one_canonical_identity(d6, tmp_path, capsys):
    capsule = tmp_path / "freeze.json"
    capsule.write_bytes(_real_capsule(d6))
    argv = ["--describe", "--config", str(CONFIG), "--profile", "D6_REDUCED_DESCRIPTIVE", "--source-freeze"]
    assert d6.main([*argv, str(capsule)]) == 0
    descriptor, design = d6.describe(CONFIG.read_bytes(), "D6_REDUCED_DESCRIPTIVE", capsule.read_bytes())
    assert capsys.readouterr().out == d6.canonical_json({"design_id": design, "descriptor": descriptor}).decode() + "\n"
    link = tmp_path / "link.json"
    link.symlink_to(capsule)
    assert d6.main([*argv, str(link)]) == 2 and "symlink" in capsys.readouterr().err
    for bad in (["--run", "--config", str(CONFIG)], ["--describe", "--config", str(CONFIG)]):
        with pytest.raises(SystemExit) as exc:
            d6.main(bad)
        assert exc.value.code == 2


def test_d6_r6_identity_authority_binding_and_stage_are_checked(d6):
    raw = CONFIG.read_bytes()
    descriptor, design = d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6))
    reduced, _ = d6.describe(raw, "D6_REDUCED_DESCRIPTIVE", _real_capsule(d6))
    full = list(d6.STAGES)
    auth = _authorize(d6, descriptor, "D6_RUN_GO", full, TOKENS[0])
    assert (auth.stage, auth.design_id, auth.phases, auth.token) == ("D6_RUN_GO", design, d6.STAGES, TOKENS[0])
    cases = [({"stage": "TECHNICAL_GO"}, "TECHNICAL_GO"), ({"stage": "RECEPTION_GO"}, "unsupported"),
             ({"stage": "RUNTIME_GO"}, "scope"), ({"scope": "SYNTHETIC_QUALIFICATION"}, "scope"),
             ({"state": "DRAFT_UNSIGNED"}, "signed"), ({"decision": None}, "signed"),
             ({"researcher_signature": ""}, "signed"), ({"signed_at_utc": "yesterday"}, "signed"),
             ({"design_id": _flip(design)}, "design_id"), ({"profile": "D6_REDUCED_DESCRIPTIVE"}, "profile"),
             ({"envelope_sha256": "0" * 64}, "envelope"), ({"input_sha256": "0" * 64}, "input"),
             ({"seed_plan_sha256": reduced["seed_plan_sha256"]}, "seed_plan"), ({"worktree": "/tmp/other"}, "worktree"),
             ({"base_git": "0" * 40}, "base_git"), ({"stream": "32-t7"}, "stream"),
             ({"phases": ["DEV", "SETUP"]}, "phases"), ({"phases": ["SETUP", "CAL"]}, "phases"),
             ({"phases": ["HOLD"]}, "phases"), ({"phases": ["SETUP", "MONITOR"]}, "phases"), ({"phases": []}, "phases"),
             ({"token": TOKENS[1]}, "token"), ({"resume": {"journal_sha256": "0" * 64, "journal_entries": 1}}, "resume"),
             ({"stage": "RESUME_GO"}, "resume"), ({"extra": 1}, "keys")]
    for over, match in cases:
        with pytest.raises(d6.D6StagingError, match=match):
            _authorize(d6, descriptor, "D6_RUN_GO", full, TOKENS[0], **over)
    data = _go(d6, descriptor, "D6_RUN_GO", full, TOKENS[0])
    for env in (dict(ENV, OMP_NUM_THREADS="4"), {}):
        with pytest.raises(d6.D6StagingError, match="environment"):
            d6.verify_authority(data, go_sha256=_sha(data), descriptor=descriptor, token=TOKENS[0], environ=env)
    duplicate = data.replace(b"{", b'{"stage": "RUNTIME_GO",', 1)
    for blob, digest, match in ((data.replace(b'"FINAL"', b'"FINAL" ', 1), _sha(data), "sha256"),
                                (None, _sha(data), "authority"), (duplicate, _sha(duplicate), "duplicate")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.verify_authority(blob, go_sha256=digest, descriptor=descriptor, token=TOKENS[0], environ=ENV)


def test_d6_r6_identity_npz_partitions_are_closed_finite_and_bounded(d6):
    rows, cells = 1000, 12
    worst = {"maxima": np.zeros((rows, cells)), "first": np.full((rows, cells), -1, dtype=np.int16),
             "mask_bits": np.ones((rows, 250, 3), dtype=np.uint32), "start_abs": np.arange(rows, dtype=np.int64),
             "start_stratum": np.zeros(rows, dtype=np.int8), "sign_sha256": np.zeros((rows, 32), dtype=np.uint8),
             "noise_sha256": np.zeros((rows, 32), dtype=np.uint8), "delta": np.zeros((rows, 239)),
             "delta_sha256": np.zeros((rows, 32), dtype=np.uint8)}
    spec = {name: (array.dtype.str, array.shape) for name, array in worst.items()}
    data = d6.npz_bytes(worst)
    bound = d6.partition_bytes_bound(rows, cells, directed=True, masked=True)
    assert len(data) <= bound < d6.FILE_MAX == 52_428_800 and data == d6.npz_bytes(worst)
    back = d6.npz_arrays(data, spec)
    assert list(back) == list(worst)
    for name, array in worst.items():
        np.testing.assert_array_equal(back[name], array)
        assert back[name].dtype == array.dtype and not back[name].flags.writeable
    small = {"maxima": np.zeros((2, 3)), "first": np.ones((2, 3), dtype=np.int16)}
    small_spec = {"maxima": ("<f8", (2, 3)), "first": ("<i2", (2, 3))}
    blob = d6.npz_bytes(small)
    faults = [(d6.npz_bytes({**small, "extra": np.zeros(1)}), small_spec, "members"),
              (d6.npz_bytes({"maxima": small["maxima"]}), small_spec, "members"),
              (d6.npz_bytes({"first": small["first"], "maxima": small["maxima"]}), small_spec, "members"),
              (blob, {"maxima": ("<f8", (3, 2)), "first": ("<i2", (2, 3))}, "shape"),
              (blob, {"maxima": ("<f4", (2, 3)), "first": ("<i2", (2, 3))}, "dtype"),
              (_savez(np.savez_compressed, small), small_spec, "stored"),
              (_savez(np.savez, dict(small, maxima=np.full((2, 3), np.nan))), small_spec, "finite"),
              (_savez(np.savez, dict(small, maxima=np.asfortranarray(np.zeros((2, 3))))), small_spec, "order"),
              (_savez(np.savez, dict(small, maxima=np.full((2, 3), None, dtype=object))), small_spec, "pickle"),
              (blob[:-10], small_spec, "archive")]
    for payload, expected, match in faults:
        with pytest.raises(d6.D6StagingError, match=match):
            d6.npz_arrays(payload, expected)
    for arrays, match in (({"maxima": np.full(2, np.inf)}, "finite"), ({"maxima": np.array([None])}, "dtype")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.npz_bytes(arrays)
    with pytest.raises(d6.D6StagingError, match="1000"):
        d6.partition_bytes_bound(1001, cells, directed=True, masked=True)


def test_d6_r6_identity_qualification_fixture_and_profiles_have_their_own_identity(d6, tmp_path, monkeypatch):
    raw = _qual_bytes()
    capsule = d6.write_fixture(raw, tmp_path / "fixture")
    body = json.loads(capsule)
    assert (body["schema_version"], body["panel"], body["base_git"]) == (
        "pca_info_online/d6/source-freeze/1", "SYNTHETIC_FIXTURE", BASE)
    assert set(body["input_block_sha256"]) == set(ROLES) and capsule == d6.canonical_json(body)
    assert d6.write_fixture(raw, tmp_path / "again") == capsule
    with pytest.raises(d6.D6StagingError, match="exists"):
        d6.write_fixture(raw, tmp_path / "again")
    with pytest.raises(d6.D6StagingError, match="synthetic"):
        d6.write_fixture(CONFIG.read_bytes(), tmp_path / "real")
    assert not (tmp_path / "real").exists()
    qual = QUAL_CONFIG.read_bytes()
    with monkeypatch.context() as guard:
        _deny_numerics(d6, guard)
        smoke, sid = d6.describe(qual, "qual-smoke", capsule)
        cal10k, cid = d6.describe(qual, "qual-cal10k", capsule)
    real, _ = d6.describe(CONFIG.read_bytes(), "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6))
    assert sid != cid and smoke["envelope"] == cal10k["envelope"] == real["envelope"]
    assert smoke["seed_plan_sha256"] != cal10k["seed_plan_sha256"]
    assert smoke["calendar_sha256"] != real["calendar_sha256"]
    assert smoke["source_hashes"]["panel"] == "SYNTHETIC_FIXTURE"
    assert smoke["input_block_sha256"] == body["input_block_sha256"]
    for args in ((qual, "D6_PRIMARY_DESCRIPTIVE", capsule),
                 (CONFIG.read_bytes(), "D6_PRIMARY_DESCRIPTIVE", capsule),
                 (qual, "qual-smoke", _real_capsule(d6))):
        with pytest.raises(d6.D6StagingError, match="profile|synthetic"):
            d6.describe(*args)
    tiny, _ = d6.describe(_qual_bytes("CAL"), "qual-tiny", capsule)
    with pytest.raises(d6.D6StagingError, match="last_phase"):
        _authorize(d6, tiny, "RUNTIME_GO", d6.STAGES, TOKENS[4])
    _authorize(d6, tiny, "RUNTIME_GO", d6.STAGES[:3], TOKENS[4])


PHASE_KEYS = {"schema_version", "design_id", "phase", "upstream_sha256", "partitions", "derived_sha256"}
SIDECAR_KEYS = {"schema_version", "design_id", "phase", "source_block_id", "source_dates_sha256", "seed_role",
                "family_code", "first_replicate", "count", "fit_sha256", "ref_sha256", "upstream_sha256",
                "effective_cell_ids", "calibration_ids", "npz_sha256", "arrays", "pairing_sha256"}


def _resume(d6, runs, descriptor):
    head = d6.inspect_staging(runs, descriptor)
    return {"journal_sha256": head["journal_sha256"], "journal_entries": head["journal_entries"]}


def _seal(d6, path, auditor, **over):
    data = (path / "PRE_ALT" / "request.json").read_bytes()
    request = json.loads(data)
    body = {"schema_version": d6.SCHEMA_VERSION, "object": "pre_alt_seal", "design_id": request["design_id"],
            "request_sha256": _sha(data), "phases": request["phases"], "journal_sha256": request["journal_sha256"],
            "alt_null_prefix_sha256": request["alt_null_prefix_sha256"], "verdict": "PASS",
            "auditor_sha256": auditor, "checks": list(d6.PRE_ALT_CHECKS)}
    body.update(over)
    return d6.canonical_json(body)


def _receipt(d6, path, auditor, **over):
    data = (path / "FINAL" / "candidate.json").read_bytes()
    candidate = json.loads(data)
    body = {"schema_version": d6.SCHEMA_VERSION, "object": "alt_audit_receipt", "design_id": candidate["design_id"],
            "realization_id": candidate["realization_id"], "candidate_sha256": _sha(data),
            "pre_alt_seal_sha256": _sha((path / "PRE_ALT" / "seal.json").read_bytes()),
            "manifest_sha256": candidate["manifest_sha256"], "files": candidate["files"], "verdict": "PASS",
            "auditor_sha256": auditor, "checks": list(d6.ALT_CHECKS)}
    body.update(over)
    return d6.canonical_json(body)


def _scenario(base):
    (base / "runs").mkdir(parents=True)
    (base / "results").mkdir()
    return base / "runs"


def _copy(snapshot, target):
    shutil.copytree(snapshot, target, symlinks=True)
    return target / "runs"


@pytest.fixture(scope="module")
def r6(tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    top = tmp_path_factory.mktemp("r6")
    stub = top / "audit_stub.py"
    stub.write_text("PASS = True\n")
    raw = _qual_bytes()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "AUDITOR", str(stub))
        capsule = d6.write_fixture(raw, top / "fixture")
        descriptor, design = d6.describe(raw, "qual-tiny", capsule)
    ns = SimpleNamespace(raw=raw, capsule=capsule, descriptor=descriptor, design=design, root=top / "fixture",
                         tag=d6.design_tag(descriptor), auditor=_sha(stub.read_bytes()), snap={})
    a = _scenario(top / "a")
    st = d6.open_staging(a, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[0]), raw)
    for phase in d6.STAGES[:5]:
        d6.run_phase(st, phase, ns.root)
    ns.snap["pre_alt"] = shutil.copytree(a.parent, top / "pre_alt")
    d6.accept_pre_alt_seal(st, _seal(d6, a / ns.tag, ns.auditor))
    d6.run_phase(st, "ALT", ns.root)
    ns.snap["pre_final"] = shutil.copytree(a.parent, top / "pre_final")
    d6.write_candidate(st, ns.root)
    ns.final_a = d6.publish(st, a.parent / "results", _receipt(d6, a / ns.tag, ns.auditor))
    b, calls, real_batch, real_marker = _scenario(top / "b"), [], d6.cohort_batch, d6._write_marker

    def flaky(*args, **kwargs):
        calls.append(args[5])
        if calls.count("CAL") == 2:
            raise RuntimeError("synthetic crash inside CAL")
        return real_batch(*args, **kwargs)

    def torn(staging, marker):
        if (marker["stage"], marker["kind"]) == ("HOLD", "partition"):
            raise RuntimeError("synthetic crash before the commit marker")
        return real_marker(staging, marker)

    st = d6.open_staging(b, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[1]), raw)
    d6.run_phase(st, "SETUP", ns.root)
    d6.run_phase(st, "DEV", ns.root)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "cohort_batch", flaky)
        with pytest.raises(RuntimeError, match="inside CAL"):
            d6.run_phase(st, "CAL", ns.root)
    ns.partial = d6.inspect_staging(b, descriptor)
    resume = _resume(d6, b, descriptor)
    st = d6.open_staging(b, _authorize(d6, descriptor, "RESUME_GO", d6.STAGES[2:], TOKENS[2], resume=resume), raw)
    d6.run_phase(st, "CAL", ns.root)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "_write_marker", torn)
        with pytest.raises(RuntimeError, match="commit marker"):
            d6.run_phase(st, "HOLD", ns.root)
    ns.orphaned = d6.inspect_staging(b, descriptor)
    ns.snap["orphan"] = shutil.copytree(b.parent, top / "orphan")
    resume = _resume(d6, b, descriptor)
    st = d6.open_staging(b, _authorize(d6, descriptor, "RESUME_GO", d6.STAGES[3:], TOKENS[3], resume=resume), raw)
    for phase in ("HOLD", "ALT_NULL"):
        d6.run_phase(st, phase, ns.root)
    d6.accept_pre_alt_seal(st, _seal(d6, b / ns.tag, ns.auditor))
    d6.run_phase(st, "ALT", ns.root)
    d6.write_candidate(st, ns.root)
    ns.final_b = d6.publish(st, b.parent / "results", _receipt(d6, b / ns.tag, ns.auditor))
    ns.a, ns.b = a, b
    return ns


def test_d6_r6_stage_refuses_unauthorized_or_out_of_order_phases(d6, tmp_path, monkeypatch):
    raw = CONFIG.read_bytes()
    descriptor, _ = d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6))
    auth = _authorize(d6, descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[0])
    data = _go(d6, descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[0])
    runs = tmp_path / "runs"
    runs.mkdir()
    spy = _Spy(d6, monkeypatch)
    monkeypatch.setattr(d6.np.random, "SeedSequence", _deny)
    for bad in (None, {"stage": "D6_RUN_GO"}, data):
        with pytest.raises(d6.D6StagingError, match="authority"):
            d6.open_staging(runs, bad, raw)
    with pytest.raises(d6.D6StagingError, match="config"):
        d6.open_staging(runs, auth, raw + b"\n")
    assert list(runs.iterdir()) == []
    st = d6.open_staging(runs, _authorize(d6, descriptor, "D6_RUN_GO", ("SETUP",), TOKENS[0]), raw)
    for phase, match in (("MONITOR", "unsupported"), ("DEV", "authority")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.run_phase(st, phase, tmp_path)
    with pytest.raises(d6.D6StagingError, match="exists"):
        d6.open_staging(runs, auth, raw)
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(d6.D6StagingError, match="order"):
        d6.run_phase(d6.open_staging(other, auth, raw), "CAL", tmp_path)
    assert spy.opened == [] and sorted(p.name for p in (runs / d6.design_tag(descriptor)).iterdir()) == [
        "descriptor.json", "journal"]


def test_d6_r6_stage_phase_records_bind_ordered_lineage_partitions_and_realization(d6, r6):
    path, prev = r6.a / r6.tag, r6.design
    for stage in d6.STAGES:
        data = (path / stage / "PHASE.json").read_bytes()
        record = json.loads(data)
        assert set(record) == PHASE_KEYS and data == d6.canonical_json(record)
        assert (record["design_id"], record["phase"]) == (r6.design, stage)
        assert record["upstream_sha256"] == prev
        for part in record["partitions"]:
            npz, side = ((path / stage / f"{part['name']}.{ext}").read_bytes() for ext in ("npz", "json"))
            assert (part["npz_sha256"], part["json_sha256"]) == (_sha(npz), _sha(side))
            assert max(len(npz), len(side)) < d6.FILE_MAX
            if stage != "SETUP":
                meta = json.loads(side)
                assert set(meta) == SIDECAR_KEYS and meta["npz_sha256"] == _sha(npz) and meta["count"] <= 8
                assert (meta["design_id"], meta["first_replicate"], meta["count"]) == (
                    r6.design, part["first"], part["count"])
        prev = _sha(data)
    phase = {stage: json.loads((path / stage / "PHASE.json").read_bytes()) for stage in d6.STAGES}
    assert [(p["first"], p["count"]) for p in phase["CAL"]["partitions"]] == [(0, 8), (8, 8), (16, 4)]
    assert [p["phase"] for p in phase["DEV"]["partitions"]] == ["DEV_NULL"] * 3 + ["DEV_ALT"] * 4
    assert [p["family"] for p in phase["ALT"]["partitions"]] == list(FAMILIES)
    final = json.loads((r6.final_a / "FINAL.json").read_bytes())
    realization = (r6.final_a / "realization.json").read_bytes()
    assert (final["realization_id"], final["design_id"]) == (_sha(realization), r6.design)
    body = json.loads(realization)
    assert [item["phase"] for item in body["phases"]] == list(d6.STAGES[:-1])
    for item in body["phases"]:
        assert item["payload_sha256"] == [p["npz_sha256"] for p in phase[item["phase"]]["partitions"]]
        assert item["derived_sha256"] == phase[item["phase"]]["derived_sha256"]
    assert not any(word in realization for word in (b"seal", b"token", b"authority", b"receipt", b"utc"))
    assert _sha((r6.final_a / "manifest.json").read_bytes()) == final["manifest_sha256"]
    for name in d6.TABLES:
        assert {row["realization_id"] for row in d6.read_fair(name, (r6.final_a / name).read_bytes())} <= {
            final["realization_id"]}
    assert sorted(p.name for p in r6.final_a.iterdir()) == sorted([*d6.TABLES, "manifest.json", "realization.json",
                                                                   "FINAL.json"])


def test_d6_r6_stage_resume_keeps_the_committed_prefix_and_reproduces_every_output(d6, r6, tmp_path):
    assert r6.partial["stages"] == ["SETUP", "DEV"] and r6.partial["orphans"] == []
    assert r6.orphaned["orphans"] == [f"HOLD/HOLD-0-00000-0006.{ext}" for ext in ("json", "npz")]
    for stage in d6.STAGES:
        assert (r6.a / r6.tag / stage / "PHASE.json").read_bytes() == (r6.b / r6.tag / stage / "PHASE.json").read_bytes()
    for name in (*d6.TABLES, "manifest.json", "realization.json", "FINAL.json"):
        assert (r6.final_a / name).read_bytes() == (r6.final_b / name).read_bytes()
    markers = [json.loads(p.read_bytes()) for p in sorted((r6.b / r6.tag / "journal").glob("*.json"))]
    assert len({m["authority_sha256"] for m in markers}) == 3
    cal = [m["authority_sha256"] for m in markers if (m["stage"], m["kind"]) == ("CAL", "partition")]
    assert len(cal) == 3 and cal[0] != cal[1] == cal[2]
    runs = _copy(r6.snap["pre_alt"], tmp_path / "s")
    resume = _resume(d6, runs, r6.descriptor)
    stale = dict(resume, journal_entries=resume["journal_entries"] - 1)
    for phases, over, match in ((("ALT", "FINAL"), {"resume": stale}, "journal"),
                                (("HOLD", "ALT_NULL", "ALT"), {"resume": resume}, "resume")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.open_staging(runs, _authorize(d6, r6.descriptor, "RESUME_GO", phases, TOKENS[4], **over), r6.raw)
    with pytest.raises(d6.D6StagingError, match="exists"):
        d6.open_staging(runs, _authorize(d6, r6.descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[4]), r6.raw)
    st = d6.open_staging(runs, _authorize(d6, r6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[4],
                                          resume=resume), r6.raw)
    with pytest.raises(d6.D6StagingError, match="authority"):
        d6.run_phase(st, "HOLD", r6.root)


def test_d6_r6_stage_tampered_linked_orphaned_or_foreign_staging_is_refused(d6, r6, tmp_path):
    runs = _copy(r6.snap["pre_alt"], tmp_path / "t")
    path, resume = runs / r6.tag, _resume(d6, runs, r6.descriptor)
    cal = path / "CAL" / "CAL-0-00008-0008.npz"
    data = cal.read_bytes()
    cal.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    with pytest.raises(d6.D6StagingError, match="sha256"):
        d6.inspect_staging(runs, r6.descriptor)
    cal.write_bytes(data)
    side = path / "HOLD" / "HOLD-0-00000-0006.json"
    keep = side.read_bytes()
    side.unlink()
    side.symlink_to(path / "descriptor.json")
    with pytest.raises(d6.D6StagingError, match="symlink"):
        d6.inspect_staging(runs, r6.descriptor)
    side.unlink()
    side.write_bytes(keep)
    (path / "DEV" / "stray.bin").write_bytes(b"x")
    with pytest.raises(d6.D6StagingError, match="unexpected"):
        d6.inspect_staging(runs, r6.descriptor)
    (path / "DEV" / "stray.bin").unlink()
    assert d6.inspect_staging(runs, r6.descriptor)["journal_sha256"] == resume["journal_sha256"]
    auth = _authorize(d6, r6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[4], resume=resume)
    link, other = tmp_path / "runs-link", tmp_path / "other-runs"
    link.symlink_to(runs)
    other.mkdir()
    (other / r6.tag).symlink_to(path)
    for target in (link, other):
        with pytest.raises(d6.D6StagingError, match="symlink"):
            d6.open_staging(target, auth, r6.raw)
    foreign, _ = d6.describe(CONFIG.read_bytes(), "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6))
    with pytest.raises(d6.D6StagingError, match="descriptor"):
        d6.inspect_staging(runs.parent / "missing", foreign)
    orphan_runs = _copy(r6.snap["orphan"], tmp_path / "o")
    npz = orphan_runs / r6.tag / "HOLD" / "HOLD-0-00000-0006.npz"
    blob = npz.read_bytes()
    npz.write_bytes(blob[:-1] + bytes([blob[-1] ^ 1]))
    st = d6.open_staging(orphan_runs, _authorize(d6, r6.descriptor, "RESUME_GO", d6.STAGES[3:], TOKENS[4],
                                                 resume=_resume(d6, orphan_runs, r6.descriptor)), r6.raw)
    with pytest.raises(d6.D6StagingError, match="orphan"):
        d6.run_phase(st, "HOLD", r6.root)


def test_d6_r6_stage_alt_requires_the_verified_pre_alt_seal_of_five_phases_and_prefix(d6, r6, tmp_path, monkeypatch):
    runs = _copy(r6.snap["pre_alt"], tmp_path / "s")
    path = runs / r6.tag
    request = json.loads((path / "PRE_ALT" / "request.json").read_bytes())
    assert set(request) == {"schema_version", "object", "design_id", "profile", "phases", "journal_sha256",
                            "journal_entries", "alt_null_prefix_sha256", "n_alt"}
    assert request["phases"] == {s: _sha((path / s / "PHASE.json").read_bytes()) for s in d6.STAGES[:5]}
    st = d6.open_staging(runs, _authorize(d6, r6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[4],
                                          resume=_resume(d6, runs, r6.descriptor)), r6.raw)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6StagingError, match="seal"):
        d6.run_phase(st, "ALT", r6.root)
    assert spy.opened == []
    producer = _sha(Path(d6.__file__).read_bytes())
    for over, match in (({"extra": True}, "keys"), ({"design_id": "0" * 64}, "design"), ({"verdict": "FAIL"}, "verdict"),
                        ({"request_sha256": "0" * 64}, "request"), ({"phases": dict(request["phases"], HOLD="0" * 64)},
                                                                   "phases"),
                        ({"journal_sha256": "0" * 64}, "journal"), ({"alt_null_prefix_sha256": "0" * 64}, "prefix"),
                        ({"auditor_sha256": producer}, "independent"), ({"auditor_sha256": "0" * 64}, "auditor"),
                        ({"checks": list(d6.PRE_ALT_CHECKS[1:])}, "checks")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.accept_pre_alt_seal(st, _seal(d6, path, r6.auditor, **over))
    with pytest.raises(d6.D6StagingError, match="canonical"):
        d6.accept_pre_alt_seal(st, json.dumps(json.loads(_seal(d6, path, r6.auditor)), indent=1).encode("ascii"))
    assert not (path / "PRE_ALT" / "seal.json").exists()
    d6.accept_pre_alt_seal(st, _seal(d6, path, r6.auditor))
    with pytest.raises(d6.D6StagingError, match="committed"):
        d6.accept_pre_alt_seal(st, _seal(d6, path, r6.auditor))
    d6.run_phase(st, "ALT", r6.root)
    assert (path / "ALT" / "PHASE.json").read_bytes() == (r6.a / r6.tag / "ALT" / "PHASE.json").read_bytes()


def _alt_files(path):
    return {item.name: item.read_bytes() for item in sorted((path / "ALT").iterdir())}


@pytest.fixture(scope="module")
def alt6(tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    top = tmp_path_factory.mktemp("alt6")
    stub = top / "audit_stub.py"
    stub.write_text("PASS = True\n")
    raw = _qual_bytes()
    capsule = d6.write_fixture(raw, top / "fixture")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "AUDITOR", str(stub))
        descriptor, _ = d6.describe(raw, "qual-tiny", capsule)
    ns = SimpleNamespace(raw=raw, capsule=capsule, descriptor=descriptor, root=top / "fixture",
                         tag=d6.design_tag(descriptor), auditor=_sha(stub.read_bytes()), snap={}, seals={}, calls=[],
                         a=_scenario(top / "a"), b=_scenario(top / "b"))
    st = d6.open_staging(ns.a, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[0]), raw)
    for phase in d6.STAGES[:5]:
        d6.run_phase(st, phase, ns.root)
    ns.snap["pre_alt"] = shutil.copytree(ns.a.parent, top / "pre_alt", symlinks=True)
    ns.seals["a"] = _seal(d6, ns.a / ns.tag, ns.auditor)
    ns.accepted = d6.accept_pre_alt_seal(st, ns.seals["a"])
    ns.snap["sealed"] = shutil.copytree(ns.a.parent, top / "sealed", symlinks=True)
    ns.status_a = d6.run_phase(st, "ALT", ns.root)
    ns.loaded_a = d6.load_phase(st, "ALT", ns.root)
    ns.snap["closed_a"] = shutil.copytree(ns.a.parent, top / "closed_a", symlinks=True)
    st = d6.open_staging(ns.b, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[1]), raw)
    for phase in d6.STAGES[:5]:
        d6.run_phase(st, phase, ns.root)
    ns.seals["b"] = _seal(d6, ns.b / ns.tag, ns.auditor)
    d6.accept_pre_alt_seal(st, ns.seals["b"])
    admitted = []
    ns.held = d6.run_phase(st, "ALT", ns.root, admit=lambda stage, name: admitted.append(name) or len(admitted) == 1)
    st = d6.open_staging(ns.b, _authorize(d6, descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[2],
                                          resume=_resume(d6, ns.b, descriptor)), raw)
    real = d6.cohort_batch

    def counted(*args, **kwargs):
        ns.calls.append((args[5], kwargs.get("family")))
        return real(*args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "cohort_batch", counted)
        ns.status_b = d6.run_phase(st, "ALT", ns.root)
    ns.loaded_b = d6.load_phase(st, "ALT", ns.root)
    ns.snap["closed_b"] = shutil.copytree(ns.b.parent, top / "closed_b", symlinks=True)
    return ns


def test_d6_r6_alt_seal_gates_returns_access_and_commits_once(d6, alt6, tmp_path, monkeypatch):
    runs = _copy(alt6.snap["pre_alt"], tmp_path / "s")
    path = runs / alt6.tag
    st = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[3],
                                          resume=_resume(d6, runs, alt6.descriptor)), alt6.raw)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6StagingError, match="seal"):
        d6.run_phase(st, "ALT", alt6.root)
    with pytest.raises(d6.D6StagingError, match="seal"):
        d6.verify_pre_alt_seal(st)
    producer = _sha(Path(d6.__file__).read_bytes())
    for over, match in (({"verdict": "FAIL"}, "verdict"), ({"object": "pre_alt_request"}, "object"),
                        ({"request_sha256": "0" * 64}, "request"), ({"auditor_sha256": producer}, "independent"),
                        ({"auditor_sha256": "0" * 64}, "auditor"),
                        ({"checks": list(reversed(d6.PRE_ALT_CHECKS))}, "checks")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.accept_pre_alt_seal(st, _seal(d6, path, alt6.auditor, **over))
    with pytest.raises(d6.D6StagingError, match="raw bytes"):
        d6.accept_pre_alt_seal(st, json.loads(alt6.seals["a"]))
    assert sorted(item.name for item in (path / "PRE_ALT").iterdir()) == ["request.json"]
    seal = _seal(d6, path, alt6.auditor)
    assert seal == alt6.seals["a"] and d6.accept_pre_alt_seal(st, seal) == _sha(seal)
    assert sorted(item.name for item in (path / "PRE_ALT").iterdir()) == ["request.json", "seal.json"]
    assert (path / "PRE_ALT" / "seal.json").read_bytes() == seal and not list(runs.glob(".*pre_alt_seal"))
    with pytest.raises(d6.D6StagingError, match="committed"):
        d6.accept_pre_alt_seal(st, seal)
    assert d6.verify_pre_alt_seal(st)["seal_sha256"] == _sha(seal)
    assert spy.opened == []
    d6.run_phase(st, "ALT", alt6.root)
    assert _alt_files(path) == _alt_files(alt6.a / alt6.tag)


@pytest.mark.parametrize("kind, match", [("verdict", "verdict"), ("indent", "canonical"), ("foreign", "request"),
                                         ("missing", "seal"), ("stray", "unexpected path")])
def test_d6_r6_alt_stored_seal_is_reverified_on_use_before_returns_access(d6, alt6, tmp_path, monkeypatch, kind,
                                                                          match):
    runs = _copy(alt6.snap["sealed"], tmp_path / "s")
    path = runs / alt6.tag
    st = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[4],
                                          resume=_resume(d6, runs, alt6.descriptor)), alt6.raw)
    good = (path / "PRE_ALT" / "seal.json").read_bytes()
    assert good == alt6.seals["a"] != alt6.seals["b"]
    tampered = {"verdict": _seal(d6, path, alt6.auditor, verdict="FAIL"),
                "indent": json.dumps(json.loads(good), indent=1).encode("ascii"), "foreign": alt6.seals["b"]}
    if kind in tampered:
        _replace(path / "PRE_ALT" / "seal.json", tampered[kind])
    elif kind == "missing":
        (path / "PRE_ALT" / "seal.json").unlink()
    else:
        _replace(path / "PRE_ALT" / "seal.json.tmp", good)
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6StagingError, match=match):
        d6.run_phase(st, "ALT", alt6.root)
    assert spy.opened == [] and not list(path.glob("ALT/*"))


def test_d6_r6_alt_families_index_the_exact_prefix_and_bind_translated_pairings(d6, alt6):
    path = alt6.a / alt6.tag
    request_bytes, seal = ((path / "PRE_ALT" / name).read_bytes() for name in ("request.json", "seal.json"))
    request, loaded = json.loads(request_bytes), alt6.loaded_a
    prefix = loaded["prefix"]
    assert alt6.status_a["closed"] and alt6.accepted == _sha(seal) == loaded["seal_sha256"] == prefix["seal_sha256"]
    assert prefix["prefix_sha256"] == request["alt_null_prefix_sha256"]
    assert prefix["n_alt"] == request["n_alt"] == len(prefix["pairing"])
    assert tuple(loaded["families"]) == tuple(loaded["records"]) == FAMILIES
    nulls = {part["first"]: part for part in json.loads((path / "ALT_NULL" / "PHASE.json").read_bytes())["partitions"]}
    for part in nulls.values():
        assert part["json_sha256"] == _sha((path / "ALT_NULL" / f"{part['name']}.json").read_bytes())
        assert part["npz_sha256"] == _sha((path / "ALT_NULL" / f"{part['name']}.npz").read_bytes())
    phase = json.loads((path / "ALT" / "PHASE.json").read_bytes())
    assert phase["upstream_sha256"] == _sha((path / "ALT_NULL" / "PHASE.json").read_bytes())
    assert phase["derived_sha256"] is None
    order = [FAMILIES.index(part["family"]) for part in phase["partitions"]]
    assert order == sorted(order) and set(order) == set(range(len(FAMILIES)))
    translations = set()
    for family in FAMILIES:
        block, records = loaded["families"][family], loaded["records"][family]
        parts = [part for part in phase["partitions"] if part["family"] == family]
        assert block["prefix_sha256"] == prefix["prefix_sha256"] and block["n"] == request["n_alt"]
        assert [r["indices"] for r in records] == [tuple(range(p["first"], p["first"] + p["count"])) for p in parts]
        rows = tuple(row for r in records for row in d6._pairing_rows(r["indices"], r["lineage"]))
        assert rows == tuple(map(tuple, prefix["pairing"]))
        assert {(r["lineage"]["prefix_sha256"], r["lineage"]["seal_sha256"]) for r in records} == {
            (prefix["prefix_sha256"], _sha(seal))}
        translations.add(_sha(np.ascontiguousarray(block["delta"]).tobytes()))
        for part, record in zip(parts, records):
            null, lineage = nulls[part["first"]], record["lineage"]
            assert part["count"] == null["count"] or (
                part["count"] < null["count"] and part["first"] + part["count"] == request["n_alt"])
            side = json.loads((path / "ALT" / f"{part['name']}.json").read_bytes())
            assert set(side) == SIDECAR_KEYS and (side["seed_role"], side["family_code"]) == (
                "ALT_BUNDLE", d6.FAMILY_CODES[family])
            assert lineage["delta_sha256"] == tuple(
                _sha(np.ascontiguousarray(row, dtype="<f8").tobytes()) for row in lineage["delta"])
            assert side["pairing_sha256"] == d6.canonical_sha256({
                "alt_null_partition": {key: null[key] for key in d6.ALT_NULL_PARTITION_KEYS},
                "prefix_sha256": request["alt_null_prefix_sha256"],
                "delta_sha256": d6.canonical_sha256(lineage["delta_sha256"]),
                "pairing_sha256": d6.canonical_sha256(d6._pairing_rows(record["indices"], lineage))})
    assert len(translations) == len(FAMILIES)
    private = (_sha(seal), _sha(request_bytes), request["journal_sha256"], TOKENS[0])
    for data in _alt_files(path).values():
        assert not any(value.encode("ascii") in data for value in private)


def test_d6_r6_alt_resume_draws_only_missing_batches_and_matches_clean_bytes_under_another_seal(d6, alt6):
    a, b = alt6.a / alt6.tag, alt6.b / alt6.tag
    seal_a, seal_b = ((path / "PRE_ALT" / "seal.json").read_bytes() for path in (a, b))
    assert (seal_a, seal_b) == (alt6.seals["a"], alt6.seals["b"]) and _sha(seal_a) != _sha(seal_b)
    assert json.loads(seal_a)["journal_sha256"] != json.loads(seal_b)["journal_sha256"]
    parts = json.loads((a / "ALT" / "PHASE.json").read_bytes())["partitions"]
    assert alt6.held["closed"] is False and alt6.held["next"] == parts[1]["name"]
    assert alt6.calls == [("ALT", part["family"]) for part in parts[1:]]
    assert alt6.status_b["closed"] and alt6.status_b["phase_sha256"] == alt6.status_a["phase_sha256"]
    for stage in (*d6.STAGES[:5], "ALT"):
        assert {item.name: item.read_bytes() for item in sorted((a / stage).iterdir())} == {
            item.name: item.read_bytes() for item in sorted((b / stage).iterdir())}
    pa, pb = alt6.loaded_a["prefix"], alt6.loaded_b["prefix"]
    assert pa["prefix_sha256"] == pb["prefix_sha256"] and pa["sha256"] != pb["sha256"]
    assert (pa["seal_sha256"], pb["seal_sha256"]) == (_sha(seal_a), _sha(seal_b))
    for family in FAMILIES:
        fa, fb = alt6.loaded_a["families"][family], alt6.loaded_b["families"][family]
        assert fa["sha256"] == fb["sha256"] and np.array_equal(fa["first"], fb["first"])
        assert np.array_equal(fa["delta"], fb["delta"])


def test_d6_r6_alt_seal_needs_the_independent_auditor_pinned_at_describe_time(d6, alt6, null6, tmp_path,
                                                                              monkeypatch):
    code = alt6.descriptor["source_hashes"]["code"]
    assert code[d6.AUDITOR_REL] == alt6.auditor and set(code) == {*d6.CODE_DEPENDENCIES, d6.AUDITOR_REL}
    path = alt6.a / alt6.tag
    request, seal = ((path / "PRE_ALT" / name).read_bytes() for name in ("request.json", "seal.json"))
    head = json.loads(request)
    committed = {f"{stage}/PHASE.json": (head["phases"][stage],) for stage in d6.STAGES[:5]}
    completion = (head["journal_sha256"], head["journal_entries"])
    binding = d6._pre_alt_binding(alt6.descriptor, head["design_id"], committed, completion)
    assert d6.check_pre_alt_seal(seal, request, binding) == json.loads(seal)
    unpinned = copy.deepcopy(alt6.descriptor)
    del unpinned["source_hashes"]["code"][d6.AUDITOR_REL]
    with pytest.raises(d6.D6StagingError, match="pinned"):
        d6.check_pre_alt_seal(seal, request, d6._pre_alt_binding(unpinned, head["design_id"], committed, completion))
    if d6.AUDITOR_REL not in null6.descriptor["source_hashes"]["code"]:
        runs = _copy(null6.snap["pre_alt"], tmp_path / "n")
        st = d6.open_staging(runs, _authorize(d6, null6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[3],
                                              resume=_resume(d6, runs, null6.descriptor)), null6.raw)
        with pytest.raises(d6.D6StagingError, match="pinned"):
            d6.accept_pre_alt_seal(st, _seal(d6, runs / null6.tag, alt6.auditor))
        assert not (runs / null6.tag / "PRE_ALT" / "seal.json").exists()
    monkeypatch.setattr(d6, "AUDITOR", str(tmp_path / "absent_auditor.py"))
    with pytest.raises(d6.D6StagingError, match="auditor"):
        d6.describe(alt6.raw, "qual-tiny", alt6.capsule)
    monkeypatch.setattr(d6, "AUDITOR", d6.__file__)
    with pytest.raises(d6.D6StagingError, match="independent"):
        d6.describe(alt6.raw, "qual-tiny", alt6.capsule)


def test_d6_r6_alt_refuses_to_accept_a_seal_after_the_first_alt_partition(d6, alt6, tmp_path):
    runs = _copy(alt6.snap["pre_alt"], tmp_path / "late")
    path = runs / alt6.tag
    st = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT",), TOKENS[3],
                                          resume=_resume(d6, runs, alt6.descriptor)), alt6.raw)
    files = _put(path, _pair("ALT", "ALT-1-00000-0003"))
    _mark(d6, st, "ALT", "partition", files)
    with pytest.raises(d6.D6StagingError, match="precedes any ALT partition"):
        d6.accept_pre_alt_seal(st, _seal(d6, path, alt6.auditor))
    assert not (path / "PRE_ALT" / "seal.json").exists()


def test_d6_r6_alt_rejects_matching_seal_and_request_with_forged_prefix_before_reads(d6, alt6, tmp_path, monkeypatch):
    runs = _copy(alt6.snap["sealed"], tmp_path / "prefix")
    path = runs / alt6.tag
    st = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT",), TOKENS[3],
                                          resume=_resume(d6, runs, alt6.descriptor)), alt6.raw)
    request = path / "PRE_ALT" / "request.json"
    data = json.loads(request.read_bytes())
    data["alt_null_prefix_sha256"] = _flip(data["alt_null_prefix_sha256"])
    _replace(request, d6.canonical_json(data))
    _replace(path / "PRE_ALT" / "seal.json", _seal(d6, path, alt6.auditor))
    spy = _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6StagingError, match="never overwritten|prefix"):
        d6.run_phase(st, "ALT", alt6.root)
    assert spy.opened == [] and not (path / "ALT").exists()


CANDIDATE_NAMES = ("candidate", "candidate.json")
CANDIDATE_KEYS = {"schema_version", "object", "design_id", "realization_id", "manifest_sha256", "files"}
CANDIDATE_ROWS = {"calibration.csv": 18, "dev_summary.csv": 48, "null_checks.csv": 90, "null_pairs.csv": 18,
                  "alt_metrics.csv": 24, "alt_contrasts.csv": 42, "detection_curves.csv": 4 * 15 * 250}
CANDIDATE_TAMPER = {
    "flip": (lambda d6, final, side: _flip_last(final / "candidate" / "calibration.csv"), "sha256"),
    "stray": (lambda d6, final, side: (final / "candidate" / "notes.csv").write_bytes(b"x"), "unexpected path"),
    "final_stray": (lambda d6, final, side: (final / "notes.txt").write_bytes(b"x"), "unexpected"),
    "missing": (lambda d6, final, side: (final / "candidate" / "diagnostics.csv").unlink(), "missing"),
    "missing_seal": (lambda d6, final, side: (final.parent / "PRE_ALT" / "seal.json").unlink(), "seal"),
    "symlink": (lambda d6, final, side: _relink(final / "candidate" / "manifest.json",
                                                shutil.copy(final / "candidate" / "manifest.json", side)), "symlink"),
    "hardlink": (lambda d6, final, side: os.link(final / "candidate" / "realization.json", side / "alias.json"),
                 "link"),
    "tree_link": (lambda d6, final, side: (final / "candidate").symlink_to(
        (final / "candidate").rename(side / "moved"), target_is_directory=True), "symlink"),
    "pretty": (lambda d6, final, side: _pretty(final / "candidate.json"), "canonical"),
    "foreign": (lambda d6, final, side: _rebind(d6, final / "candidate.json", realization_id="0" * 64),
                "realization"),
    "unbound": (lambda d6, final, side: shutil.rmtree(final / "candidate"), "without"),
}


def _final_staging(d6, ns, runs, token):
    return d6.open_staging(runs, _authorize(d6, ns.descriptor, "RESUME_GO", ("FINAL",), token,
                                            resume=_resume(d6, runs, ns.descriptor)), ns.raw)


def _pretty(path):
    _replace(path, json.dumps(json.loads(path.read_bytes()), indent=1).encode("ascii"))


def _rebind(d6, path, **over):
    _replace(path, d6.canonical_json(dict(json.loads(path.read_bytes()), **over)))


@pytest.fixture(scope="module")
def cand6(alt6, tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    top = tmp_path_factory.mktemp("cand6")
    ns = SimpleNamespace(runs={}, st={}, body={}, final={})
    for key in ("a", "b"):
        runs = _copy(alt6.snap[f"closed_{key}"], top / key)
        ns.st[key] = _final_staging(d6, alt6, runs, TOKENS[3])
        ns.body[key] = d6.write_candidate(ns.st[key], alt6.root)
        ns.runs[key], ns.final[key] = runs, _tree(runs / alt6.tag / "FINAL")
    ns.snap = shutil.copytree(ns.runs["a"].parent, top / "snap", symlinks=True)
    return ns


def test_d6_r6_candidate_binds_closed_fair_tables_manifest_and_seal_free_realization(d6, alt6, cand6):
    runs, design, st = cand6.runs["a"], d6.canonical_sha256(alt6.descriptor), cand6.st["a"]
    path, names = runs / alt6.tag, sorted([*d6.TABLES, "manifest.json", "realization.json"])
    final = path / "FINAL"
    assert d6.CANDIDATE_FILES == (*d6.TABLES, "manifest.json", "realization.json")
    assert sorted(p.name for p in final.iterdir()) == list(CANDIDATE_NAMES)
    assert sorted(p.name for p in (final / "candidate").iterdir()) == names
    data = (final / "candidate.json").read_bytes()
    body, files = json.loads(data), {name: (final / "candidate" / name).read_bytes() for name in names}
    assert body == cand6.body["a"] and data == d6.canonical_json(body) and set(body) == CANDIDATE_KEYS
    assert (body["schema_version"], body["object"], body["design_id"]) == (d6.SCHEMA_VERSION, "fair_candidate", design)
    assert body["files"] == {name: {"sha256": _sha(blob), "bytes": len(blob)} for name, blob in files.items()}
    realization = files["realization.json"]
    assert body["realization_id"] == _sha(realization) and realization == d6.canonical_json(json.loads(realization))
    items = json.loads(realization)["phases"]
    assert [item["phase"] for item in items] == list(d6.STAGES[:-1])
    for item in items:
        record = (path / item["phase"] / "PHASE.json").read_bytes()
        phase = json.loads(record)
        assert item == {"phase": phase["phase"], "phase_sha256": _sha(record),
                        "payload_sha256": [part["npz_sha256"] for part in phase["partitions"]],
                        "derived_sha256": phase["derived_sha256"]}
    assert body["manifest_sha256"] == _sha(files["manifest.json"])
    assert files["manifest.json"] == d6.canonical_json(d6.export_manifest({name: files[name] for name in d6.TABLES}))
    rows = {name: d6.read_fair(name, files[name]) for name in d6.TABLES}
    for name, table in rows.items():
        assert {tuple(row[key] for key in LINEAGE_COLUMNS) for row in table} == {
            (d6.SCHEMA_VERSION, design, body["realization_id"])}
        rest = [{key: value for key, value in row.items() if key not in LINEAGE_COLUMNS} for row in table]
        assert d6.fair_bytes(name, rest, design_id=design, realization_id=body["realization_id"]) == files[name]
        assert len(table) == CANDIDATE_ROWS.get(name, len(table)) > 0
    assert [row["null_role"] for row in rows["null_pairs.csv"]] == ["HOLD"] * 9 + ["ALT_NULL"] * 9
    assert {(row["null_role"], row["scope"]) for row in rows["null_checks.csv"]} == {
        (role, scope) for role in ("CAL", "HOLD", "ALT_NULL") for scope in ("BLOCK", "START_STRATUM")}
    kinds = [(row["family"], row["kind"]) for row in rows["alt_contrasts.csv"]]
    assert [family for family, kind in kinds if kind == "INTERACTION"] == list(FAMILIES)
    assert [family for family, kind in kinds if kind == "NON_INFERIORITY"] == ["F_HEAD_RESIDUAL"] * 2
    diag = rows["diagnostics.csv"]
    assert {row["role"] for row in diag} == {"REF_FIT", "ALT", "DEV_NULL", "CAL", "HOLD", "ALT_NULL"}
    assert {"C_R", "head_f_E_min", "I_joint_E_over_I_star", "pc1_leakage", "selection_axis", "mask_switches",
            "score_correlation", "acf_residual_energy", "abs_score_quantile", "acf_score_signed",
            "outer_product_mismatch"} <= {row["metric"] for row in diag}
    assert {row["role"]: row["count"] for row in diag if row["metric"] == "paths" and row["stratum"] is None} == {
        phase: SIZES_TINY[phase] for phase in d6.BACKGROUND_PHASES}
    assert {(row["role"], row["family"]) for row in diag if row["metric"] == "mask_switches"} == {
        ("HOLD", None), ("ALT_NULL", None), *(("ALT", family) for family in FAMILIES)}
    run = d6._run_context(st, alt6.root)
    setup, dev, cal = (d6.load_phase(st, stage, alt6.root) for stage in ("SETUP", "DEV", "CAL"))
    X, prov = d6._role_block(run, "CAL")
    batches = [d6.background_batch(record, dev["plan"], None, X, prov, setup["fit"], run.src_cfg, run.profile)
               for record in cal["records"]]
    merged = d6.fair_bytes("diagnostics.csv", d6.background_summary(batches, run.src_cfg, run.profile, "CAL"),
                           design_id=design, realization_id=body["realization_id"])
    assert len(batches) == 3 and merged.split(b"\n", 1)[1] in files["diagnostics.csv"]
    seal, request = ((path / "PRE_ALT" / name).read_bytes() for name in ("seal.json", "request.json"))
    grants = {json.loads(entry.read_bytes())["authority_sha256"] for entry in (path / "journal").glob("*.json")}
    private = {_sha(seal), _sha(request), json.loads(request)["journal_sha256"], st.authority.go_sha256,
               d6.inspect_staging(runs, alt6.descriptor)["journal_sha256"], *grants, *TOKENS}
    for blob in (data, *files.values()):
        assert not any(value.encode("ascii") in blob for value in private)
    assert not any(word in realization for word in (b"seal", b"token", b"authority", b"receipt", b"utc", b"journal"))
    assert d6.inspect_candidate(runs, alt6.descriptor) == {"candidate_sha256": _sha(data), "candidate": body,
                                                           "files": files}
    phases = {stage: (path / stage / "PHASE.json").read_bytes() for stage in d6.STAGES[:-1]}
    assert d6.check_candidate(data, files, design_id=design, phases=phases) == body
    with pytest.raises(d6.D6StagingError, match="upstream"):
        d6.check_candidate(data, files, design_id=design, phases=dict(phases, ALT=phases["HOLD"]))
    with pytest.raises(d6.D6StagingError, match="design"):
        d6.check_candidate(data, files, design_id=_flip(design), phases=phases)


def test_d6_r6_candidate_identity_is_stable_under_distinct_seals_and_journals(d6, alt6, cand6):
    paths = [cand6.runs[key] / alt6.tag for key in ("a", "b")]
    seals = [(path / "PRE_ALT" / "seal.json").read_bytes() for path in paths]
    heads = [d6.inspect_staging(cand6.runs[key], alt6.descriptor)["journal_sha256"] for key in ("a", "b")]
    assert seals == [alt6.seals["a"], alt6.seals["b"]] and seals[0] != seals[1] and heads[0] != heads[1]
    assert cand6.body["a"] == cand6.body["b"] and cand6.final["a"] == cand6.final["b"]
    assert set(cand6.final["a"]) == {*CANDIDATE_NAMES, *(f"candidate/{name}" for name in d6.CANDIDATE_FILES)}
    for key in ("a", "b"):
        got = d6.inspect_candidate(cand6.runs[key], alt6.descriptor)
        assert got["candidate"] == cand6.body["a"]
        assert got["candidate_sha256"] == _sha(cand6.final["a"]["candidate.json"])
        assert not [p.name for p in cand6.runs[key].iterdir() if p.name.startswith(".")]


def test_d6_r6_candidate_refuses_wrong_authority_or_unsealed_phases_before_any_effect(d6, alt6, tmp_path, monkeypatch):
    runs = _copy(alt6.snap["sealed"], tmp_path / "w")
    head = _resume(d6, runs, alt6.descriptor)
    alt_only = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT",), TOKENS[3], resume=head),
                               alt6.raw)
    early = d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[4],
                                             resume=head), alt6.raw)

    def refused(staging, match):
        before = _tree(runs.parent)
        with monkeypatch.context() as guard:
            spy = _Spy(d6, guard)
            for name in ("_refresh", "_run_context", "_StageIO", "background_batch"):
                guard.setattr(d6, name, _deny)
            with pytest.raises(d6.D6StagingError, match=match):
                d6.write_candidate(staging, alt6.root)
        assert spy.opened == [] and _tree(runs.parent) == before and not (runs / alt6.tag / "FINAL").exists()

    for staging, match in ((None, "Staging"), (alt_only, "authority"), (early, "six closed")):
        refused(staging, match)
    d6.run_phase(alt_only, "ALT", alt6.root)
    for staging, match in ((alt_only, "authority"), (early, "six closed")):
        refused(staging, match)
    unsealed = _copy(alt6.snap["closed_a"], tmp_path / "unsealed")
    (unsealed / alt6.tag / "PRE_ALT" / "seal.json").unlink()
    st = _final_staging(d6, alt6, unsealed, TOKENS[4])
    before, spy = _tree(unsealed.parent), _Spy(d6, monkeypatch)
    with pytest.raises(d6.D6StagingError, match="seal"):
        d6.write_candidate(st, alt6.root)
    assert spy.opened == [] and _tree(unsealed.parent) == before


def test_d6_r6_candidate_reopen_matches_bytes_never_rewrites_and_binds_an_unbound_tree(d6, alt6, cand6, tmp_path):
    runs = _copy(cand6.snap, tmp_path / "re")
    final = runs / alt6.tag / "FINAL"

    def stamps():
        return {p.relative_to(final).as_posix(): (p.stat().st_ino, p.stat().st_mtime_ns)
                for p in sorted(final.rglob("*")) if p.name != "candidate.json"}

    before, binding = stamps(), (final / "candidate.json").stat()
    st = _final_staging(d6, alt6, runs, TOKENS[4])
    assert d6.write_candidate(st, alt6.root) == cand6.body["a"]
    assert _tree(final) == cand6.final["a"] and stamps() == before
    assert ((final / "candidate.json").stat().st_ino, (final / "candidate.json").stat().st_mtime_ns) == (
        binding.st_ino, binding.st_mtime_ns)
    (final / "candidate.json").unlink()
    assert d6.inspect_staging(runs, alt6.descriptor)["orphans"] == []
    with pytest.raises(d6.D6StagingError, match="candidate"):
        d6.inspect_candidate(runs, alt6.descriptor)
    assert d6.write_candidate(st, alt6.root) == cand6.body["a"]
    assert _tree(final) == cand6.final["a"] and stamps() == before
    _flip_last(final / "candidate" / "calibration.csv")
    tampered = _tree(final)
    with pytest.raises(d6.D6StagingError, match="sha256"):
        d6.write_candidate(st, alt6.root)
    assert _tree(final) == tampered
    (final / "candidate.json").unlink()
    st = _final_staging(d6, alt6, runs, TOKENS[3])
    with pytest.raises(d6.D6StagingError, match="never overwritten"):
        d6.write_candidate(st, alt6.root)
    assert _tree(final) == {rel: blob for rel, blob in tampered.items() if rel != "candidate.json"}
    assert not [p.name for p in runs.iterdir() if p.name.startswith(".")]


@pytest.mark.parametrize("kind", list(CANDIDATE_TAMPER))
def test_d6_r6_candidate_inspection_refuses_unknown_names_links_and_corruption(d6, alt6, cand6, tmp_path, kind):
    edit, match = CANDIDATE_TAMPER[kind]
    runs, side = _copy(cand6.snap, tmp_path / "t"), tmp_path / "side"
    side.mkdir()
    head = _resume(d6, runs, alt6.descriptor)
    edit(d6, runs / alt6.tag / "FINAL", side)
    after = _tree(runs.parent)
    for probe in (d6.inspect_staging, d6.inspect_candidate):
        with pytest.raises(d6.D6StagingError, match=match):
            probe(runs, alt6.descriptor)
    with pytest.raises(d6.D6StagingError, match=match):
        d6.open_staging(runs, _authorize(d6, alt6.descriptor, "RESUME_GO", ("FINAL",), TOKENS[4], resume=head),
                        alt6.raw)
    assert _tree(runs.parent) == after


NULL_STAGES = ("SETUP", "DEV", "CAL", "HOLD", "ALT_NULL")
PRE_ALT_KEYS = {"schema_version", "object", "design_id", "profile", "phases", "journal_sha256", "journal_entries",
                "alt_null_prefix_sha256", "n_alt"}


def _head(obj):
    return obj["journal_sha256"], obj["journal_entries"]


def _without_journal(request):
    return {key: value for key, value in request.items() if not key.startswith("journal_")}


def _replace(path, data):
    path.unlink(missing_ok=True)
    path.write_bytes(data)


@pytest.fixture(scope="module")
def null6(tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    top = tmp_path_factory.mktemp("null6")
    raw = _qual_bytes()
    capsule = d6.write_fixture(raw, top / "fixture")
    descriptor, design = d6.describe(raw, "qual-tiny", capsule)
    ns = SimpleNamespace(raw=raw, descriptor=descriptor, design=design, root=top / "fixture",
                         tag=d6.design_tag(descriptor), snap={}, a=_scenario(top / "a"), b=_scenario(top / "b"))
    st = d6.open_staging(ns.a, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[0]), raw)
    ns.status = [d6.run_phase(st, phase, ns.root) for phase in NULL_STAGES]
    ns.loaded = {phase: d6.load_phase(st, phase, ns.root) for phase in NULL_STAGES}
    ns.snap["pre_alt"] = shutil.copytree(ns.a.parent, top / "pre_alt", symlinks=True)
    ns.st_b = d6.open_staging(ns.b, _authorize(d6, descriptor, "RUNTIME_GO", d6.STAGES, TOKENS[1]), raw)
    for phase in NULL_STAGES[:3]:
        d6.run_phase(ns.st_b, phase, ns.root)
    ns.held = d6.run_phase(ns.st_b, "HOLD", ns.root, admit=lambda stage, name: False)
    d6.run_phase(ns.st_b, "HOLD", ns.root)
    ns.snap["hold"] = shutil.copytree(ns.b.parent, top / "hold", symlinks=True)
    real = d6._write_new

    def torn(path, data, dir_fd=None):
        if path == d6.PRE_ALT_REQUEST:
            raise RuntimeError("synthetic crash between the ALT_NULL marker and the pre-ALT request")
        return real(path, data, dir_fd=dir_fd)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "_write_new", torn)
        with pytest.raises(RuntimeError, match="pre-ALT request"):
            d6.run_phase(ns.st_b, "ALT_NULL", ns.root)
    ns.gap = d6.inspect_staging(ns.b, descriptor)
    ns.snap["gap"] = shutil.copytree(ns.b.parent, top / "gap", symlinks=True)
    return ns


def test_d6_r6_null_phases_close_on_the_closed_fit_plan_and_cal_thresholds(d6, null6):
    assert [(s["stage"], s["closed"], s["next"]) for s in null6.status] == [(p, True, None) for p in NULL_STAGES]
    plan, cal = null6.loaded["DEV"]["plan"], null6.loaded["CAL"]["calibration"]
    for phase in d6.NULL_PHASES:
        path, loaded, block = null6.a / null6.tag / phase, null6.loaded[phase], null6.loaded[phase]["block"]
        body = (path / "PHASE.json").read_bytes()
        doc = json.loads(body)
        assert set(doc) == PHASE_KEYS and (doc["phase"], doc["derived_sha256"]) == (phase, None)
        assert loaded["phase_sha256"] == _sha(body) == null6.status[NULL_STAGES.index(phase)]["phase_sha256"]
        assert body == (null6.b / null6.tag / phase / "PHASE.json").read_bytes()
        cursor, parts = 0, doc["partitions"]
        for entry in parts:
            assert (entry["phase"], entry["family"], entry["first"]) == (phase, None, cursor)
            cursor += entry["count"]
            npz = path / f"{entry['name']}.npz"
            assert entry["npz_sha256"] == _sha(npz.read_bytes())
            assert entry["json_sha256"] == _sha((path / f"{entry['name']}.json").read_bytes())
            with np.load(npz, allow_pickle=False) as arrays:
                dtypes = {arrays[key].dtype.name for key in arrays.files}
            assert {"int16", "uint32"} <= dtypes and "object" not in dtypes
        assert cursor == SIZES_TINY[phase]
        files = {f"{entry['name']}.{ext}" for entry in parts for ext in ("json", "npz")}
        assert {p.name for p in path.iterdir()} == files | {"PHASE.json"}
        assert len(loaded["records"]) == len(parts)
        for record in loaded["records"]:
            lineage = (record["phase"], record["plan_sha256"], record["calibration_sha256"])
            assert lineage == (phase, plan["sha256"], cal["sha256"])
            d6.record_digest(record)
        assert (block["null_role"], block["source_block_id"]) == (phase, d6.PHASES[phase][0])
        assert d6.null_checks(block, plan, cal)
    first = json.loads((null6.b / null6.tag / "HOLD" / "PHASE.json").read_bytes())["partitions"][0]["name"]
    assert (null6.held["closed"], null6.held["next"], null6.held["phase_sha256"]) == (False, first, None)


def test_d6_r6_null_phases_keep_distinct_hold_and_alt_bundle_lineage(d6, null6):
    path = null6.a / null6.tag
    sides = {phase: [json.loads((path / phase / f"{entry['name']}.json").read_bytes())
                     for entry in json.loads((path / phase / "PHASE.json").read_bytes())["partitions"]]
             for phase in ("CAL", *d6.NULL_PHASES)}
    for phase, source in (("HOLD", "HOLD"), ("ALT_NULL", "ALT_BUNDLE")):
        assert d6.PHASES[phase][0] == null6.loaded[phase]["block"]["source_block_id"] == source
        for side in sides[phase]:
            assert set(side) == SIDECAR_KEYS
            assert (side["phase"], side["source_block_id"], side["seed_role"]) == (phase, source, source)
    hold, alt = sides["HOLD"][0], sides["ALT_NULL"][0]
    assert hold["source_dates_sha256"] != alt["source_dates_sha256"]
    for key in ("fit_sha256", "effective_cell_ids", "calibration_ids"):
        assert hold[key] is not None and hold[key] == alt[key]
    cal = null6.loaded["CAL"]["calibration"]
    assert hold["fit_sha256"] == sides["CAL"][0]["fit_sha256"] == cal["fit_sha256"]


def test_d6_r6_null_request_binds_five_phases_completion_head_and_seal_free_prefix(d6, null6):
    path = null6.a / null6.tag
    assert d6.PRE_ALT_REQUEST_KEYS == PRE_ALT_KEYS and d6.PRE_ALT_STAGES == NULL_STAGES == d6.STAGES[:5]
    assert [p.name for p in (path / "PRE_ALT").iterdir()] == ["request.json"]
    data = (path / "PRE_ALT" / "request.json").read_bytes()
    request = json.loads(data)
    assert set(request) == PRE_ALT_KEYS and d6.canonical_json(request) == data
    design_id = json.loads((path / "ALT_NULL" / "PHASE.json").read_bytes())["design_id"]
    ident = (request["schema_version"], request["object"], request["profile"], request["design_id"])
    assert ident == (d6.SCHEMA_VERSION, "pre_alt_request", "qual-tiny", design_id)
    assert request["phases"] == {s: _sha((path / s / "PHASE.json").read_bytes()) for s in NULL_STAGES}
    assert request["phases"] == {status["stage"]: status["phase_sha256"] for status in null6.status}
    assert _head(request) == _head(null6.status[-1]) == _head(d6.inspect_staging(null6.a, null6.descriptor))
    cfg, plan, cal = yaml.safe_load(null6.raw), null6.loaded["DEV"]["plan"], null6.loaded["CAL"]["calibration"]
    alt_null = null6.loaded["ALT_NULL"]
    records = list(alt_null["records"])
    digest = d6.alt_null_prefix_sha256(records, plan, cal, cfg, "qual-tiny")
    assert request["alt_null_prefix_sha256"] == alt_null["alt_null_prefix_sha256"] == digest
    assert request["n_alt"] == alt_null["n_alt"] == SIZES_TINY["ALT_PER_FAMILY"]
    for seal in ("ab" * 32, "cd" * 32):
        prefix = d6.alt_prefix(records, plan, cal, cfg, "qual-tiny", seal_sha256=seal)
        assert prefix["prefix_sha256"] == digest and prefix["n_alt"] == len(prefix["pairing"]) == request["n_alt"]
    with pytest.raises(ValueError):
        d6.alt_null_prefix_sha256(list(null6.loaded["HOLD"]["records"]), plan, cal, cfg, "qual-tiny")


def test_d6_r6_null_request_gap_recovers_under_alt_null_or_alt_authority(d6, null6, tmp_path):
    gap, path = null6.gap, null6.b / null6.tag
    assert tuple(gap["stages"]) == NULL_STAGES and tuple(gap["orphans"]) == ()
    assert not (path / "PRE_ALT").exists() and not any(p.name.endswith(".pre_alt") for p in null6.b.iterdir())
    status = d6.run_phase(null6.st_b, "ALT_NULL", null6.root)
    assert (status["closed"], status["next"]) == (True, None) and _head(status) == _head(gap)
    data = (path / "PRE_ALT" / "request.json").read_bytes()
    request = json.loads(data)
    reference = json.loads((null6.a / null6.tag / "PRE_ALT" / "request.json").read_bytes())
    assert _head(request) == _head(gap)
    assert request["phases"] == {s: _sha((path / s / "PHASE.json").read_bytes()) for s in NULL_STAGES}
    assert _without_journal(request) == _without_journal(reference)
    assert d6.run_phase(null6.st_b, "ALT_NULL", null6.root)["closed"]
    assert (path / "PRE_ALT" / "request.json").read_bytes() == data
    runs = _copy(null6.snap["gap"], tmp_path / "alt")
    go = _authorize(d6, null6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[2],
                    resume=_resume(d6, runs, null6.descriptor))
    st = d6.open_staging(runs, go, null6.raw)
    for _ in range(2):
        with pytest.raises(d6.D6StagingError, match="seal"):
            d6.run_phase(st, "ALT", null6.root)
        assert (runs / null6.tag / "PRE_ALT" / "request.json").read_bytes() == data
    assert not (runs / null6.tag / "ALT").exists()
    assert _head(d6.inspect_staging(runs, null6.descriptor)) == _head(gap)


def test_d6_r6_null_pre_alt_inspection_is_bounded_and_the_request_is_never_overwritten(d6, null6, tmp_path):
    data = (null6.a / null6.tag / "PRE_ALT" / "request.json").read_bytes()
    request = json.loads(data)
    intact = _copy(null6.snap["pre_alt"], tmp_path / "intact")
    assert _head(d6.inspect_staging(intact, null6.descriptor)) == _head(request)
    blobs = {"pretty": json.dumps(request, indent=1).encode("ascii"),
             "extra": d6.canonical_json({**request, "extra": True}),
             "design": d6.canonical_json({**request, "design_id": "0" * 64}),
             "head": d6.canonical_json({**request, "journal_entries": request["journal_entries"] - 1}),
             "phase": d6.canonical_json({**request, "phases": {**request["phases"], "HOLD": "0" * 64}}),
             "n_alt": d6.canonical_json({**request, "n_alt": request["n_alt"] + 1})}

    def refused(name, snapshot, edit, match):
        runs = _copy(null6.snap[snapshot], tmp_path / name)
        edit(runs / null6.tag / "PRE_ALT")
        with pytest.raises(d6.D6StagingError, match=match):
            d6.inspect_staging(runs, null6.descriptor)

    for name, match in (("pretty", "canonical"), ("extra", "keys"), ("design", "design"),
                        ("head", "completion head"), ("phase", "phase hashes"), ("n_alt", "n_alt")):
        refused(name, "pre_alt", lambda pre, blob=blobs[name]: _replace(pre / "request.json", blob), match)
    refused("stray", "pre_alt", lambda pre: _replace(pre / "seal.json.tmp", b"{}"), "unexpected path")
    refused("link", "pre_alt", lambda pre: pre.symlink_to(pre.rename(tmp_path / "moved"), target_is_directory=True),
            "PRE_ALT")
    refused("empty", "gap", lambda pre: pre.mkdir(), "unexpected empty")
    refused("early", "hold", lambda pre: pre.mkdir(), "before the five")
    runs = _copy(null6.snap["pre_alt"], tmp_path / "forged")
    forged = d6.canonical_json({**request, "alt_null_prefix_sha256": _flip(request["alt_null_prefix_sha256"])})
    _replace(runs / null6.tag / "PRE_ALT" / "request.json", forged)
    go = _authorize(d6, null6.descriptor, "RESUME_GO", ("ALT", "FINAL"), TOKENS[2],
                    resume=_resume(d6, runs, null6.descriptor))
    with pytest.raises(d6.D6StagingError, match="never overwritten"):
        d6.run_phase(d6.open_staging(runs, go, null6.raw), "ALT", null6.root)
    assert (runs / null6.tag / "PRE_ALT" / "request.json").read_bytes() == forged


def test_d6_r6_null_request_keeps_its_completion_head_after_later_journal_entries(d6, null6, tmp_path):
    runs = _copy(null6.snap["pre_alt"], tmp_path / "later")
    tree = runs / null6.tag
    request = tree / "PRE_ALT" / "request.json"
    original = request.read_bytes()
    go = _authorize(d6, null6.descriptor, "RESUME_GO", ("ALT",), TOKENS[2],
                    resume=_resume(d6, runs, null6.descriptor))
    st = d6.open_staging(runs, go, null6.raw)
    placeholder = _put(tree, _pair("ALT", "ALT-1-00000-0003"))
    _mark(d6, st, "ALT", "partition", placeholder)
    assert d6.inspect_staging(runs, null6.descriptor)["journal_entries"] == json.loads(original)["journal_entries"] + 1
    with pytest.raises(d6.D6StagingError, match="seal"):
        d6.run_phase(st, "ALT", null6.root)
    assert request.read_bytes() == original


def test_d6_r6_stage_candidate_publication_is_audited_atomic_and_gap_reconciled(d6, r6, tmp_path, monkeypatch):
    runs = _copy(r6.snap["pre_final"], tmp_path / "p")
    path, results = runs / r6.tag, runs.parent / "results"
    st = d6.open_staging(runs, _authorize(d6, r6.descriptor, "RESUME_GO", ("FINAL",), TOKENS[4],
                                          resume=_resume(d6, runs, r6.descriptor)), r6.raw)
    candidate = d6.write_candidate(st, r6.root)
    assert sorted(p.name for p in (path / "FINAL" / "candidate").iterdir()) == sorted(
        [*d6.TABLES, "manifest.json", "realization.json"])
    assert candidate == json.loads((path / "FINAL" / "candidate.json").read_bytes())
    final = results / f"d6-{r6.tag}"
    wrong = dict(candidate["files"], **{"calibration.csv": {"sha256": "0" * 64, "bytes": 1}})
    for over, match in (({"files": wrong}, "files"), ({"realization_id": "0" * 64}, "realization"),
                        ({"verdict": "FAIL"}, "verdict"), ({"checks": []}, "checks"),
                        ({"candidate_sha256": "0" * 64}, "candidate")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.publish(st, results, _receipt(d6, path, r6.auditor, **over))
    csv = path / "FINAL" / "candidate" / "calibration.csv"
    keep = csv.read_bytes()
    csv.write_bytes(keep + b"\n")
    with pytest.raises(d6.D6StagingError, match="candidate"):
        d6.publish(st, results, _receipt(d6, path, r6.auditor))
    csv.write_bytes(keep)
    final.mkdir()
    (final / "squatter").write_bytes(b"x")
    with pytest.raises(d6.D6StagingError, match="exists"):
        d6.publish(st, results, _receipt(d6, path, r6.auditor))
    (final / "squatter").unlink()
    final.rmdir()
    assert not final.exists()
    with monkeypatch.context() as guard:
        guard.setattr(d6, "_write_final", _deny)
        with pytest.raises(AssertionError, match="forbidden"):
            d6.publish(st, results, _receipt(d6, path, r6.auditor))
    assert final.is_dir() and not (final / "FINAL.json").exists() and not (path / "FINAL" / "candidate").exists()
    assert "FINAL" not in d6.inspect_staging(runs, r6.descriptor)["stages"]
    with pytest.raises(d6.D6StagingError, match="recovery"):
        d6.reconcile_publication(st, results)
    published = final / "calibration.csv"
    keep = published.read_bytes()
    published.write_bytes(keep + b"\n")
    st = d6.open_staging(runs, _authorize(d6, r6.descriptor, "RESUME_GO", ("FINAL",), TOKENS[3],
                                          resume=_resume(d6, runs, r6.descriptor)), r6.raw)
    with pytest.raises(d6.D6StagingError, match="published"):
        d6.reconcile_publication(st, results)
    published.write_bytes(keep)
    d6.reconcile_publication(st, results)
    for name in (*d6.TABLES, "manifest.json", "realization.json", "FINAL.json"):
        assert (final / name).read_bytes() == (r6.final_a / name).read_bytes()
    assert d6.inspect_staging(runs, r6.descriptor)["stages"] == list(d6.STAGES)


def test_d6_r6_stage_publication_recovers_torn_rename_and_final_marker_without_rewrites(d6, r6, tmp_path,
                                                                                      monkeypatch):
    base = _copy(r6.snap["pre_final"], tmp_path / "base")
    d6.write_candidate(_final_staging(d6, r6, base, TOKENS[4]), r6.root)
    receipt, golden = _receipt(d6, base / r6.tag, r6.auditor), _tree(r6.final_a)
    phase = (r6.a / r6.tag / "FINAL" / "PHASE.json").read_bytes()
    bound = shutil.copytree(base.parent, tmp_path / "bound", symlinks=True)

    def guarded(guard):
        for name in ("_run_context", "_compose_candidate", "inspect_sources"):
            guard.setattr(d6, name, _deny)
        return _Spy(d6, guard)

    runs = _copy(bound, tmp_path / "torn")
    final, results = runs / r6.tag / "FINAL", runs.parent / "results"
    st = _final_staging(d6, r6, runs, TOKENS[4])
    (tmp_path / "results-link").symlink_to(results, target_is_directory=True)
    before = _tree(runs.parent)
    destinations = ((tmp_path / "results-link", "symlink"), (runs, "staging tree"),
                    (final / "candidate", "staging tree"))
    for target, match in destinations:
        with pytest.raises(d6.D6StagingError, match=match):
            d6.publish(st, target, receipt)
    assert _tree(runs.parent) == before
    with monkeypatch.context() as guard:
        guard.setattr(d6, "_rename_noreplace", _deny)
        with pytest.raises(AssertionError, match="forbidden"):
            d6.publish(st, results, receipt)
    assert sorted(p.name for p in final.iterdir()) == ["candidate", "candidate.json", "publication.json"]
    assert list(results.iterdir()) == []
    keep = (final / "publication.json").read_bytes()
    intent = json.loads(keep)
    assert (d6.canonical_json(intent["audit"]), intent["token"], intent["authority_sha256"]) == (
        receipt, TOKENS[4], st.authority.go_sha256)
    assert d6.inspect_candidate(runs, r6.descriptor)["candidate_sha256"] == intent["candidate_sha256"]
    forged = dict(intent, audit=dict(intent["audit"], verdict="FAIL"))
    forged["audit_sha256"] = _sha(d6.canonical_json(forged["audit"]))
    _replace(final / "publication.json", d6.canonical_json(forged))
    with pytest.raises(d6.D6StagingError, match="verdict"):
        d6.inspect_staging(runs, r6.descriptor)
    _replace(final / "publication.json", keep)
    with pytest.raises(d6.D6StagingError, match="intent"):
        d6.publish(st, results, receipt)
    with pytest.raises(d6.D6StagingError, match="recovery"):
        d6.reconcile_publication(st, results)
    later = _final_staging(d6, r6, runs, TOKENS[3])
    with monkeypatch.context() as guard:
        spy = guarded(guard)
        assert d6.reconcile_publication(later, results) == results / f"d6-{r6.tag}"
    assert spy.opened == [] and _tree(results / f"d6-{r6.tag}") == golden
    assert (final / "PHASE.json").read_bytes() == phase
    assert d6.inspect_staging(runs, r6.descriptor)["stages"] == list(d6.STAGES)

    runs = _copy(bound, tmp_path / "late")
    final, results = runs / r6.tag / "FINAL", runs.parent / "results"
    out, real = results / f"d6-{r6.tag}", d6._write_marker

    def torn(staging, marker):
        if marker["stage"] == "FINAL":
            raise RuntimeError("synthetic crash before the FINAL marker")
        return real(staging, marker)

    with monkeypatch.context() as guard:
        spy = guarded(guard)
        guard.setattr(d6, "_write_marker", torn)
        with pytest.raises(RuntimeError, match="FINAL marker"):
            d6.publish(_final_staging(d6, r6, runs, TOKENS[4]), results, receipt)
    head = d6.inspect_staging(runs, r6.descriptor)
    assert spy.opened == [] and _tree(out) == golden
    assert "FINAL" not in head["stages"] and head["orphans"] == ["FINAL/PHASE.json"]

    def stamps():
        return {p.name: (p.stat().st_ino, p.stat().st_mtime_ns) for p in (*out.iterdir(), final / "PHASE.json")}

    held = stamps()
    d6.reconcile_publication(_final_staging(d6, r6, runs, TOKENS[3]), results)
    assert stamps() == held and _tree(out) == golden and (final / "PHASE.json").read_bytes() == phase
    assert d6.inspect_staging(runs, r6.descriptor)["stages"] == list(d6.STAGES)


def test_d6_r6_stage_publication_binds_the_actual_renamer_and_results_root(d6, alt6, cand6, tmp_path, monkeypatch):
    runs = _copy(cand6.snap, tmp_path / "rename")
    path, results = runs / alt6.tag, runs.parent / "results"
    first = _final_staging(d6, alt6, runs, TOKENS[4])
    receipt = _receipt(d6, path, alt6.auditor)
    with monkeypatch.context() as guard:
        guard.setattr(d6, "_rename_noreplace", _deny)
        with pytest.raises(AssertionError, match="forbidden"):
            d6.publish(first, results, receipt)
    renamer = _final_staging(d6, alt6, runs, TOKENS[3])
    with monkeypatch.context() as guard:
        guard.setattr(d6, "_write_final", _deny)
        with pytest.raises(AssertionError, match="forbidden"):
            d6.reconcile_publication(renamer, results)
    final = results / f"d6-{alt6.tag}"
    assert final.is_dir() and not (final / "FINAL.json").exists()
    intent = json.loads((path / "FINAL" / "publication.json").read_bytes())
    assert (intent["authority_sha256"], intent["token"], d6.canonical_json(intent["audit"])) == (
        renamer.authority.go_sha256, TOKENS[3], receipt)
    with pytest.raises(d6.D6StagingError, match="recovery"):
        d6.reconcile_publication(renamer, results)
    wrong = shutil.copytree(results, tmp_path / "other-results")
    recovery = _final_staging(d6, alt6, runs, TOKENS[2])
    with pytest.raises(d6.D6StagingError, match="results root"):
        d6.reconcile_publication(recovery, wrong)
    assert not (wrong / final.name / "FINAL.json").exists()
    assert d6.reconcile_publication(recovery, results) == final
    assert d6.inspect_staging(runs, alt6.descriptor)["stages"] == list(d6.STAGES)


JOURNAL_KEYS = {"schema_version", "object", "design_id", "index", "previous_sha256", "stage", "kind", "files",
                "authority_sha256"}


def _pair(stage, stem):
    return {f"{stage}/{stem}.{ext}": f"{ext}:{stem}".encode("ascii") for ext in ("json", "npz")}


def _digests(blobs):
    return {rel: {"sha256": _sha(data), "bytes": len(data)} for rel, data in blobs.items()}


def _put(path, blobs):
    for rel, data in blobs.items():
        (path / rel).parent.mkdir(exist_ok=True)
        (path / rel).write_bytes(data)
    return _digests(blobs)


def _mark(d6, st, stage, kind, files):
    return d6._write_marker(st, {"stage": stage, "kind": kind, "files": files})


def _tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() if p.is_file() else None for p in sorted(root.rglob("*"))}


def _relink(path, target):
    path.unlink()
    path.symlink_to(target)


def _flip_last(path):
    data = path.read_bytes()
    path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))


def _entry(path, n):
    return path / "journal" / f"{n:06d}.json"


def _reformat(path, n, transform):
    _entry(path, n).write_bytes(transform(_entry(path, n).read_bytes()))


def _rewrite(path, n, **over):
    body = dict(json.loads(_entry(path, n).read_bytes()), **over)
    _entry(path, n).write_bytes(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii"))


@pytest.fixture
def journal(d6, tmp_path):
    raw = CONFIG.read_bytes()
    descriptor, design = d6.describe(raw, "D6_PRIMARY_DESCRIPTIVE", _real_capsule(d6))
    runs = tmp_path / "runs"
    runs.mkdir()
    st = d6.open_staging(runs, _authorize(d6, descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[0]), raw)
    path = runs / d6.design_tag(descriptor)
    for stem in ("REF", "FIT"):
        _mark(d6, st, "SETUP", "partition", _put(path, _pair("SETUP", stem)))
    _mark(d6, st, "SETUP", "phase", _put(path, {"SETUP/PHASE.json": b'{"phase":"SETUP"}'}))
    _mark(d6, st, "DEV", "partition", _put(path, _pair("DEV", "DEV_NULL-0-00000-0008")))
    return SimpleNamespace(raw=raw, descriptor=descriptor, design=design, runs=runs, path=path, st=st)


def test_d6_r6_journal_fresh_tree_chains_canonical_entries_and_never_overwrites(d6, journal, tmp_path):
    j, fresh = journal, tmp_path / "fresh"
    fresh.mkdir()
    st = d6.open_staging(fresh, _authorize(d6, j.descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[1]), j.raw)
    tag = d6.design_tag(j.descriptor)
    assert tag == j.path.name == f"D6_PRIMARY_DESCRIPTIVE-{j.design[:16]}"
    assert [p.name for p in fresh.iterdir()] == [tag]
    assert sorted(p.name for p in (fresh / tag).iterdir()) == ["descriptor.json", "journal"]
    assert list((fresh / tag / "journal").iterdir()) == [] and (fresh / tag).stat().st_mode & 0o777 == 0o700
    assert (fresh / tag / "descriptor.json").read_bytes() == d6.canonical_json(j.descriptor) == st.authority.descriptor
    assert d6.inspect_staging(fresh, j.descriptor) == {"journal_sha256": j.design, "journal_entries": 0, "stages": [],
                                                       "orphans": []}
    entries, previous = sorted((j.path / "journal").iterdir()), j.design
    assert [p.name for p in entries] == [f"{i:06d}.json" for i in range(4)]
    for index, item in enumerate(entries):
        data = item.read_bytes()
        entry = json.loads(data)
        assert set(entry) == JOURNAL_KEYS and data == d6.canonical_json(entry) and entry["object"] == "journal_entry"
        assert (entry["index"], entry["previous_sha256"], entry["design_id"]) == (index, previous, j.design)
        assert entry["authority_sha256"] == j.st.authority.go_sha256
        assert entry["files"] == _digests({rel: (j.path / rel).read_bytes() for rel in entry["files"]})
        previous = _sha(data)
    assert [json.loads(p.read_bytes())["kind"] for p in entries] == ["partition", "partition", "phase", "partition"]
    head = {"journal_sha256": previous, "journal_entries": 4, "stages": ["SETUP"], "orphans": []}
    assert d6.inspect_staging(j.runs, j.descriptor) == head
    assert (j.st.journal_sha256, j.st.journal_entries, j.st.stages) == (previous, 4, ["SETUP"])
    blobs, before = _pair("DEV", "DEV_NULL-0-00008-0008"), _tree(j.runs)
    nxt, rel = _digests(blobs), "DEV/DEV_NULL-0-00008-0008.json"
    refusals = [({"stage": "SETUP", "kind": "partition", "files": nxt}, "order"),
                ({"stage": "CAL", "kind": "partition", "files": nxt}, "order"),
                ({"stage": "DEV", "kind": "audit", "files": nxt}, "kind"),
                ({"stage": "DEV", "kind": "phase", "files": nxt}, "files"),
                ({"stage": "DEV", "kind": "partition", "files": {rel: nxt[rel]}}, "files"),
                ({"stage": "DEV", "kind": "partition", "files": {}}, "files"),
                ({"stage": "DEV", "kind": "partition", "files": _digests(_pair("DEV", "DEV_NULL-0-00000-0008"))},
                 "duplicate"),
                ({"stage": "DEV", "kind": "partition", "files": {"DEV/../SETUP/REF.npz": nxt[rel]}}, "unexpected"),
                ({"stage": "DEV", "kind": "partition", "files": {k: dict(v, bytes=True) for k, v in nxt.items()}},
                 "byte count"),
                ({"stage": "DEV", "kind": "partition", "files": nxt, "token": TOKENS[0]}, "keys"),
                ({"stage": "DEV", "kind": "partition", "files": nxt}, r"DEV_NULL-0-00008-0008\.json")]
    for marker, match in refusals:
        with pytest.raises(d6.D6StagingError, match=match):
            d6._write_marker(j.st, marker)
    assert _tree(j.runs) == before and j.st.journal_entries == 4
    files = _put(j.path, blobs)
    with pytest.raises(d6.D6StagingError, match="sha256"):
        _mark(d6, j.st, "DEV", "partition", {k: dict(v, sha256=_flip(v["sha256"])) for k, v in files.items()})
    assert d6.inspect_staging(j.runs, j.descriptor) == dict(head, orphans=sorted(blobs))
    with pytest.raises(d6.D6StagingError, match="orphan"):
        _mark(d6, j.st, "DEV", "partition", _digests(_pair("DEV", "DEV_ALT-1-00000-0003")))
    squatter = j.path / "journal" / "000004.json"
    squatter.write_bytes(b"squatter")
    with pytest.raises(d6.D6StagingError, match="exists"):
        _mark(d6, j.st, "DEV", "partition", files)
    assert squatter.read_bytes() == b"squatter" and [p.name for p in j.runs.iterdir()] == [tag]
    squatter.unlink()
    predecessor = _entry(j.path, 3)
    previous_bytes = predecessor.read_bytes()
    _flip_last(predecessor)
    with pytest.raises(d6.D6StagingError, match="predecessor"):
        _mark(d6, j.st, "DEV", "partition", files)
    assert not squatter.exists()
    predecessor.write_bytes(previous_bytes)
    assert _mark(d6, j.st, "DEV", "partition", files) == _sha(squatter.read_bytes())
    head = dict(head, journal_sha256=j.st.journal_sha256, journal_entries=5)
    assert d6.inspect_staging(j.runs, j.descriptor) == head and [p.name for p in j.runs.iterdir()] == [tag]


def test_d6_r6_journal_resume_binds_the_exact_head_and_open_phase_without_mutation(d6, journal):
    j = journal
    head = _resume(d6, j.runs, j.descriptor)
    sha = head["journal_sha256"]
    assert head == {"journal_sha256": j.st.journal_sha256, "journal_entries": 4}
    for bad in (None, {"journal_sha256": sha}, dict(head, extra=0), dict(head, journal_entries=-1),
                dict(head, journal_entries=True), dict(head, journal_entries=4.0),
                dict(head, journal_sha256=sha[:-1])):
        with pytest.raises(d6.D6StagingError, match="resume"):
            _authorize(d6, j.descriptor, "RESUME_GO", d6.STAGES[1:], TOKENS[1], resume=bad)
    for over, match in (({"stage": "D6_RUN_GO"}, "resume"), ({"scope": "SYNTHETIC_QUALIFICATION"}, "scope"),
                        ({"phases": ["DEV", "HOLD"]}, "phases"), ({"phases": ["CAL", "DEV"]}, "phases"),
                        ({"phases": []}, "phases"), ({"profile": "D6_REDUCED_DESCRIPTIVE"}, "profile")):
        with pytest.raises(d6.D6StagingError, match=match):
            _authorize(d6, j.descriptor, "RESUME_GO", d6.STAGES[1:], TOKENS[1], resume=head, **over)
    before = _tree(j.runs)
    for phases, resume, match in ((d6.STAGES, head, "resume"), (d6.STAGES[2:], head, "resume"),
                                  (d6.STAGES[1:], dict(head, journal_entries=3), "journal"),
                                  (d6.STAGES[1:], dict(head, journal_sha256=j.design), "journal")):
        auth = _authorize(d6, j.descriptor, "RESUME_GO", phases, TOKENS[1], resume=resume)
        with pytest.raises(d6.D6StagingError, match=match):
            d6.open_staging(j.runs, auth, j.raw)
    auth = _authorize(d6, j.descriptor, "RESUME_GO", d6.STAGES[1:3], TOKENS[1], resume=head)
    forged = d6.dataclasses.replace
    for bad, raw, match in ((auth, j.raw + b"\n", "config"),
                            (_authorize(d6, j.descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[1]), j.raw, "exists"),
                            (forged(auth, profile="D6_REDUCED_DESCRIPTIVE"), j.raw, "authority"),
                            (forged(auth, descriptor=auth.descriptor + b" "), j.raw, "authority"),
                            (forged(auth, token="../foreign"), j.raw, "authority"),
                            (forged(auth, stage="TECHNICAL_GO", resume=None), j.raw, "authority"),
                            (forged(auth, resume=None), j.raw, "authority")):
        with pytest.raises(d6.D6StagingError, match=match):
            d6.open_staging(j.runs, bad, raw)
    st = d6.open_staging(j.runs, auth, j.raw)
    assert _tree(j.runs) == before and [p.name for p in j.runs.iterdir()] == [j.path.name]
    assert (st.journal_sha256, st.journal_entries, st.stages, st.orphans) == (sha, 4, ["SETUP"], ())
    with pytest.raises(d6.D6StagingError, match="authority"):
        _mark(d6, st, "HOLD", "partition", _digests(_pair("HOLD", "HOLD-0-00000-0006")))
    _mark(d6, st, "DEV", "partition", _put(j.path, _pair("DEV", "DEV_ALT-1-00000-0003")))
    signers = [json.loads(p.read_bytes())["authority_sha256"] for p in sorted((j.path / "journal").iterdir())]
    assert signers[:4] == [j.st.authority.go_sha256] * 4 and signers[4:] == [st.authority.go_sha256] != signers[:1]


def test_d6_r6_journal_inspection_refuses_tamper_links_strays_and_misplaced_orphans(d6, journal, tmp_path):
    j, tag, unit = journal, journal.path.name, _pair("DEV", "DEV_NULL-0-00008-0008")
    orphan_npz = "DEV/DEV_NULL-0-00008-0008.npz"
    cases = [(lambda p: _flip_last(p / "SETUP" / "REF.npz"), "sha256"),
             (lambda p: (p / "SETUP" / "FIT.json").write_bytes(b"json:FIT\n"), "sha256"),
             (lambda p: _relink(p / "SETUP" / "REF.json", p / "SETUP" / "FIT.json"), "symlink"),
             (lambda p: (p / "SETUP" / "PHASE.json").unlink(), "missing"),
             (lambda p: (p / "SETUP" / "stray.bin").write_bytes(b"x"), "unexpected"),
             (lambda p: (p / "PRE_ALT").mkdir(), "unexpected"),
             (lambda p: _put(p, _pair("CAL", "CAL-0-00000-0008")), "unexpected"),
             (lambda p: _put(p, _pair("DEV", "DEV_NULL-1-00008-0008")), "unexpected"),
             (lambda p: _put(p, _pair("DEV", "DEV_ALT-0-00000-0003")), "unexpected"),
             (lambda p: _put(p, _pair("DEV", "DEV_NULL-0-00008-1001")), "unexpected"),
             (lambda p: _put(p, {**unit, "DEV/PHASE.json": b"{}"}), "orphan"),
             (lambda p: (_put(p, unit), _relink(p / orphan_npz, p / "descriptor.json")), "symlink"),
             (lambda p: _reformat(p, 1, lambda d: json.dumps(json.loads(d), indent=1).encode("ascii")), "canonical"),
             (lambda p: _reformat(p, 1, lambda d: d.replace(b"{", b'{"kind":"phase",', 1)), "duplicate"),
             (lambda p: _rewrite(p, 1, previous_sha256="0" * 64), "predecessor"),
             (lambda p: _rewrite(p, 1, index=True), "index"),
             (lambda p: _rewrite(p, 1, authority_sha256=None), "envelope"),
             (lambda p: _rewrite(p, 1, token=TOKENS[0]), "keys"),
             (lambda p: _rewrite(p, 3, files=json.loads(_entry(p, 0).read_bytes())["files"]), "duplicate"),
             (lambda p: _rewrite(p, 3, stage="CAL"), "order"),
             (lambda p: _entry(p, 1).unlink(), "contiguous"),
             (lambda p: (p / "journal" / "notes.txt").write_bytes(b"x"), "contiguous"),
             (lambda p: _relink(_entry(p, 3), _entry(p, 2)), "symlink"),
             (lambda p: (p / "descriptor.json").write_bytes(b"{}"), "descriptor"),
             (lambda p: shutil.rmtree(p / "journal"), "journal")]
    for number, (tamper, match) in enumerate(cases):
        runs = tmp_path / f"t{number}"
        shutil.copytree(j.runs, runs, symlinks=True)
        tamper(runs / tag)
        with pytest.raises(d6.D6StagingError, match=match):
            d6.inspect_staging(runs, j.descriptor)
    reduced, _ = d6.describe(j.raw, "D6_REDUCED_DESCRIPTIVE", _real_capsule(d6))
    with pytest.raises(d6.D6StagingError, match="descriptor"):
        d6.inspect_staging(j.runs, reduced)
    shutil.copytree(j.path, tmp_path / "foreign" / d6.design_tag(reduced), symlinks=True)
    with pytest.raises(d6.D6StagingError, match="descriptor.json differs"):
        d6.inspect_staging(tmp_path / "foreign", reduced)
    link, other = tmp_path / "runs-link", tmp_path / "other"
    link.symlink_to(j.runs)
    other.mkdir()
    (other / tag).symlink_to(j.path)
    head = _resume(d6, j.runs, j.descriptor)
    auth = _authorize(d6, j.descriptor, "RESUME_GO", d6.STAGES[1:], TOKENS[1], resume=head)
    for runs in (link, other):
        with pytest.raises(d6.D6StagingError, match="symlink"):
            d6.inspect_staging(runs, j.descriptor)
        with pytest.raises(d6.D6StagingError, match="symlink"):
            d6.open_staging(runs, auth, j.raw)
    with pytest.raises(d6.D6StagingError, match="symlink"):
        d6.open_staging(link, _authorize(d6, j.descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[2]), j.raw)
    files = _put(j.path, unit)
    assert d6.inspect_staging(j.runs, j.descriptor)["orphans"] == sorted(unit)
    st = d6.open_staging(j.runs, auth, j.raw)
    before = _tree(j.runs)
    assert st.orphans == tuple(sorted(unit)) and st.journal_entries == 4
    for marker, match in ((_digests({rel: data + b"!" for rel, data in unit.items()}), "orphan"),
                          (_digests(_pair("DEV", "DEV_ALT-1-00000-0003")), "orphan")):
        with pytest.raises(d6.D6StagingError, match=match):
            _mark(d6, st, "DEV", "partition", marker)
    assert _tree(j.runs) == before and st.journal_entries == 4
    _mark(d6, st, "DEV", "partition", files)
    assert st.orphans == () and d6.inspect_staging(j.runs, j.descriptor)["orphans"] == []
    assert [p.name for p in j.runs.iterdir()] == [tag]


def test_d6_r6_journal_initialization_failure_never_exposes_a_partial_tree(d6, journal, tmp_path, monkeypatch):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    auth = _authorize(d6, journal.descriptor, "D6_RUN_GO", d6.STAGES, TOKENS[1])
    mkdir = d6.os.mkdir

    def interrupt(path, *args, **kwargs):
        if path == "journal":
            raise OSError("synthetic interruption before journal creation")
        return mkdir(path, *args, **kwargs)

    with monkeypatch.context() as mp:
        mp.setattr(d6.os, "mkdir", interrupt)
        with pytest.raises(OSError, match="interruption"):
            d6.open_staging(fresh, auth, journal.raw)
    assert list(fresh.iterdir()) == []
    d6.open_staging(fresh, auth, journal.raw)
    assert d6.inspect_staging(fresh, journal.descriptor)["journal_entries"] == 0


PREFIX_STAGES = ("SETUP", "DEV", "CAL")


@pytest.fixture(scope="module")
def prefix6(tmp_path_factory):
    d6 = importlib.import_module("experiments.pca_info_online_d6")
    top = tmp_path_factory.mktemp("prefix6")
    raw = _qual_bytes("CAL")
    capsule = d6.write_fixture(raw, top / "fixture")
    descriptor, design = d6.describe(raw, "qual-tiny", capsule)
    ns = SimpleNamespace(raw=raw, descriptor=descriptor, design=design, root=top / "fixture",
                         tag=d6.design_tag(descriptor), snap={}, go={}, replay=[])
    a = _scenario(top / "a")
    ns.st_a = d6.open_staging(a, _authorize(d6, descriptor, "RUNTIME_GO", PREFIX_STAGES, TOKENS[0]), raw)
    ns.status = [d6.run_phase(ns.st_a, phase, ns.root) for phase in PREFIX_STAGES]
    ns.loaded = {phase: d6.load_phase(ns.st_a, phase, ns.root) for phase in PREFIX_STAGES}
    ns.go["a"], real, calls = ns.st_a.authority.go_sha256, d6.cohort_batch, []

    def flaky(*args, **kwargs):
        calls.append(args[5])
        if calls.count("CAL") == 2:
            raise RuntimeError("synthetic crash inside CAL")
        return real(*args, **kwargs)

    def spy(*args, **kwargs):
        ns.replay.append((args[5], tuple(args[6])))
        return real(*args, **kwargs)

    b = _scenario(top / "b")
    st = d6.open_staging(b, _authorize(d6, descriptor, "RUNTIME_GO", PREFIX_STAGES, TOKENS[1]), raw)
    ns.go["b"] = st.authority.go_sha256
    d6.run_phase(st, "SETUP", ns.root)
    d6.run_phase(st, "DEV", ns.root)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "cohort_batch", flaky)
        with pytest.raises(RuntimeError, match="inside CAL"):
            d6.run_phase(st, "CAL", ns.root)
    ns.partial = d6.inspect_staging(b, descriptor)
    ns.snap["partial"] = shutil.copytree(b.parent, top / "partial", symlinks=True)
    resume = _resume(d6, b, descriptor)
    st = d6.open_staging(b, _authorize(d6, descriptor, "RESUME_GO", ("CAL",), TOKENS[2], resume=resume), raw)
    ns.go["resume"] = st.authority.go_sha256
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(d6, "cohort_batch", spy)
        ns.resumed = d6.run_phase(st, "CAL", ns.root)
    ns.a, ns.b, ns.st_b = a, b, st
    return ns


def test_d6_r6_prefix_phases_bind_typed_partitions_derived_objects_and_journal(d6, prefix6):
    p, path, prev, sides, phase = prefix6, prefix6.a / prefix6.tag, prefix6.design, {}, {}
    assert [(s["stage"], s["closed"], s["next"]) for s in p.status] == [(s, True, None) for s in PREFIX_STAGES]
    assert d6.inspect_staging(p.a, p.descriptor) == {"journal_sha256": p.status[-1]["journal_sha256"],
                                                      "journal_entries": 15, "stages": list(PREFIX_STAGES),
                                                      "orphans": []}
    for number, stage in enumerate(PREFIX_STAGES):
        data, derived = (path / stage / "PHASE.json").read_bytes(), path / stage / "DERIVED.json"
        record = phase[stage] = json.loads(data)
        assert set(record) == PHASE_KEYS and data == d6.canonical_json(record)
        assert (record["design_id"], record["phase"], record["upstream_sha256"]) == (p.design, stage, prev)
        assert p.status[number]["phase_sha256"] == _sha(data) and derived.exists() == (stage != "SETUP")
        assert record["derived_sha256"] == (_sha(derived.read_bytes()) if derived.exists() else None)
        chain = prev
        for part in record["partitions"]:
            npz, side = ((path / stage / f"{part['name']}.{ext}").read_bytes() for ext in ("npz", "json"))
            meta = sides[part["name"]] = json.loads(side)
            assert set(part) == {"name", "phase", "family", "first", "count", "npz_sha256", "json_sha256"}
            assert (part["npz_sha256"], part["json_sha256"]) == (_sha(npz), _sha(side))
            assert set(meta) == SIDECAR_KEYS and side == d6.canonical_json(meta) and meta["npz_sha256"] == _sha(npz)
            assert (meta["design_id"], meta["phase"], meta["upstream_sha256"]) == (p.design, part["phase"], chain)
            assert (meta["first_replicate"], meta["count"]) == (part["first"], part["count"])
            with np.load(io.BytesIO(npz), allow_pickle=False) as archive:
                assert {k for k, v in meta["arrays"].items() if v is not None} == set(archive.files)
            chain = _sha(side)
        prev = _sha(data)
    assert [(q["name"], q["family"]) for q in phase["SETUP"]["partitions"]] == [("REF", None), ("FIT", None)]
    assert [(q["first"], q["count"]) for q in phase["CAL"]["partitions"]] == [(0, 8), (8, 8), (16, 4)]
    dev = phase["DEV"]["partitions"]
    assert [(q["phase"], q["family"]) for q in dev] == [("DEV_NULL", None)] * 3 + [("DEV_ALT", f) for f in FAMILIES]
    assert [q["name"] for q in dev] == [f"DEV_NULL-0-{f:05d}-{c:04d}" for f, c in ((0, 8), (8, 8), (16, 4))] + [
        f"DEV_ALT-{code}-00000-0003" for code in (1, 2, 3, 4)]
    ref, fit = sides["REF"], sides["FIT"]
    assert (ref["ref_sha256"], ref["fit_sha256"]) == (d6.canonical_sha256(p.loaded["SETUP"]["ref"]), None)
    assert (fit["fit_sha256"], fit["ref_sha256"]) == (d6.canonical_sha256(p.loaded["SETUP"]["fit"]), None)
    assert (fit["arrays"]["whitening"], ref["arrays"]["whitening"]) == (["<f8", [239, 20]], None)
    dev_derived, cal_derived = (json.loads((path / s / "DERIVED.json").read_bytes()) for s in ("DEV", "CAL"))
    assert dev_derived["plan"] == cal_derived["plan"]
    assert dev_derived["plan"]["sha256"] == p.loaded["DEV"]["plan"]["sha256"] == p.loaded["CAL"]["plan"]["sha256"]
    cal = p.loaded["CAL"]["calibration"]
    assert (cal["sha256"], cal["n"], cal["fit_sha256"]) == (cal_derived["calibration"]["sha256"], 20, fit["fit_sha256"])
    ids = [row["calibration_id"] for row in dev_derived["thresholds"]["calibrations"]]
    cells = {"DEV": [c["cell_id"] for c in d6.dev_plan()["cells"]],
             "CAL": [c["cell_id"] for c in p.loaded["CAL"]["plan"]["cells"]]}
    for name, meta in sides.items():
        if name in ("REF", "FIT"):
            assert meta["seed_role"] is meta["count"] is meta["effective_cell_ids"] is meta["pairing_sha256"] is None
            continue
        alt = meta["phase"] == "DEV_ALT"
        assert meta["seed_role"] == meta["source_block_id"] == meta["phase"] == name.split("-")[0]
        assert (meta["family_code"], meta["fit_sha256"]) == (int(name.split("-")[1]), fit["fit_sha256"])
        assert meta["ref_sha256"] == (ref["ref_sha256"] if alt else None)
        assert meta["effective_cell_ids"] == cells["CAL" if meta["phase"] == "CAL" else "DEV"]
        assert meta["calibration_ids"] == (ids if alt else None) and meta["arrays"]["mask_bits"] is None
        assert (meta["arrays"]["first"] is None, meta["arrays"]["delta"] is None) == (not alt, not alt)
        assert (meta["pairing_sha256"] is None) == (not alt)
    assert sides["DEV_ALT-1-00000-0003"]["arrays"]["first"] == ["<i2", [3, 12]]
    assert len({sides[q["name"]]["pairing_sha256"] for q in dev[3:]}) == 1
    markers = [json.loads(q.read_bytes()) for q in sorted((path / "journal").iterdir())]
    assert [(m["stage"], m["kind"]) for m in markers] == (
        [("SETUP", "partition")] * 2 + [("SETUP", "phase")] + [("DEV", "partition")] * 7 + [("DEV", "phase")]
        + [("CAL", "partition")] * 3 + [("CAL", "phase")])
    assert sorted(markers[10]["files"]) == ["DEV/DERIVED.json", "DEV/PHASE.json"]
    assert sorted(markers[14]["files"]) == ["CAL/DERIVED.json", "CAL/PHASE.json"]
    assert {m["authority_sha256"] for m in markers} == {p.go["a"]}
    private = (p.go["a"].encode("ascii"), TOKENS[0].encode("ascii"), b"authority", b"token", b"journal")
    for item in (path / stage / name for stage in PREFIX_STAGES for name in os.listdir(path / stage)):
        assert not any(word in item.read_bytes() for word in private)
    with pytest.raises(d6.D6StagingError, match="order"):
        d6.run_phase(p.st_a, "SETUP", p.root)


def test_d6_r6_prefix_cal_interruption_resumes_without_replay_and_reproduces_clean_phases(d6, prefix6):
    p = prefix6
    assert (p.partial["stages"], p.partial["orphans"]) == (["SETUP", "DEV"], [])
    assert sorted(os.listdir(p.snap["partial"] / "runs" / p.tag / "CAL")) == [
        "CAL-0-00000-0008.json", "CAL-0-00000-0008.npz"]
    assert p.replay == [("CAL", tuple(range(8, 16))), ("CAL", tuple(range(16, 20)))]
    assert (p.resumed["closed"], p.resumed["phase_sha256"]) == (True, p.status[-1]["phase_sha256"])
    for stage in PREFIX_STAGES:
        assert _tree(p.b / p.tag / stage) == _tree(p.a / p.tag / stage)
    markers = [json.loads(q.read_bytes()) for q in sorted((p.b / p.tag / "journal").iterdir())]
    assert [m["authority_sha256"] for m in markers if m["stage"] == "CAL"] == [p.go["b"]] + [p.go["resume"]] * 3
    assert p.go["b"] != p.go["resume"] and d6.inspect_staging(p.b, p.descriptor)["orphans"] == []
    again = d6.load_phase(p.st_b, "CAL", p.root)
    assert (again["plan"], again["calibration"]) == (p.loaded["CAL"]["plan"], p.loaded["CAL"]["calibration"])
    assert [d6.record_digest(r) for r in again["records"]] == [d6.record_digest(r) for r in p.loaded["CAL"]["records"]]


def test_d6_r6_prefix_admission_and_in_flight_orphans_write_only_missing_files(d6, prefix6, tmp_path, monkeypatch):
    p, asked, calls = prefix6, [], []
    runs = _copy(p.snap["partial"], tmp_path / "o")
    path, unit = runs / p.tag, [f"CAL/CAL-0-00008-0008.{ext}" for ext in ("json", "npz")]
    resume = _resume(d6, runs, p.descriptor)
    st = d6.open_staging(runs, _authorize(d6, p.descriptor, "RESUME_GO", ("CAL",), TOKENS[3], resume=resume), p.raw)
    with pytest.raises(d6.D6StagingError, match="admit"):
        d6.run_phase(st, "CAL", p.root, admit=True)
    before = _tree(runs)
    with monkeypatch.context() as guard:
        spy = _Spy(d6, guard)
        guard.setattr(d6, "cohort_batch", _deny)
        status = d6.run_phase(st, "CAL", p.root, admit=lambda stage, name: asked.append((stage, name)))
    assert (status["closed"], status["next"], asked) == (False, "CAL-0-00008-0008", [("CAL", "CAL-0-00008-0008")])
    assert spy.opened == [] and _tree(runs) == before
    real_batch, real_marker = d6.cohort_batch, d6._write_marker

    def torn(staging, marker):
        if marker["kind"] == "partition":
            raise RuntimeError("synthetic crash before the commit marker")
        return real_marker(staging, marker)

    def counted(*args, **kwargs):
        calls.append(tuple(args[6]))
        return real_batch(*args, **kwargs)

    with monkeypatch.context() as guard:
        guard.setattr(d6, "_write_marker", torn)
        with pytest.raises(RuntimeError, match="commit marker"):
            d6.run_phase(st, "CAL", p.root)
    assert d6.inspect_staging(runs, p.descriptor)["orphans"] == unit
    clean = {rel: (p.a / p.tag / rel).read_bytes() for rel in unit}
    assert {rel: (path / rel).read_bytes() for rel in unit} == clean
    side, npz = (path / rel for rel in unit)
    _flip_last(npz)
    held = _tree(runs)
    with pytest.raises(d6.D6StagingError, match="orphan"):
        d6.run_phase(st, "CAL", p.root)
    assert _tree(runs) == held
    npz.unlink()
    inode = side.stat().st_ino
    with monkeypatch.context() as guard:
        guard.setattr(d6, "cohort_batch", counted)
        status = d6.run_phase(st, "CAL", p.root)
    assert status["closed"] and calls == [tuple(range(8, 16)), tuple(range(16, 20))]
    assert side.stat().st_ino == inode and _tree(path / "CAL") == _tree(p.a / p.tag / "CAL")
    assert d6.inspect_staging(runs, p.descriptor) == {
        "journal_sha256": status["journal_sha256"], "journal_entries": 15, "stages": list(PREFIX_STAGES), "orphans": []}


def test_d6_r6_prefix_rejects_reordered_committed_partitions(d6):
    names = ("CAL-0-00000-0008", "CAL-0-00008-0008")
    units = [{"name": name} for name in names]
    committed = {f"CAL/{name}.{ext}": ("0" * 64, 1) for name in reversed(names) for ext in ("json", "npz")}
    staging = SimpleNamespace(committed=committed, stages=["SETUP", "DEV"], orphans=())
    with pytest.raises(d6.D6StagingError, match="prefix"):
        d6._resume_point(staging, "CAL", units)

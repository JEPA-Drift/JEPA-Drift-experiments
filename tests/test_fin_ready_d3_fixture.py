from contextlib import contextmanager
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pytest

from tools.ops import fin_ready_d3_fixture as reader
from tools.ops.stream32_native_production_source import bounded_pread


SCRIPT = Path(__file__).resolve().parents[1] / "tools/ops/fin_ready_d3_fixture.py"
PANEL, CALENDAR = "synthetic-panel.npy", "synthetic-calendar.npy"
ROLES = (
    ("TRAIN", 1822, 2571), ("DEV", 3276, 3525), ("NORM", 3591, 4025), ("CAL_1", 4091, 4271),
    ("CAL_2", 4337, 4517), ("HOLD", 4594, 4774), ("SENSITIVITY", 4840, 5020),
)
EXPECTED = [
    (CALENDAR, 0, 128), (CALENDAR, 128, 40248), (PANEL, 0, 128),
    *((PANEL, 128 + 8 * (column * 6738 + start), 8 * (stop - start))
      for _, start, stop in ROLES for column in range(239)),
]
RECORD = {"columns": 239, "roles": 7, "rows": 2152, "value_bytes": 4114624, "value_requests": 1673}
NAT = np.iinfo(np.int64).min


@contextmanager
def intercepted(shortened=None):
    calls, kernel = [], os.pread

    def pread(fd, size, offset):
        request = (Path(os.readlink(f"/proc/self/fd/{fd}")).name, offset, size)
        calls.append(request)
        payload = kernel(fd, size, offset)
        return payload[:-1] if request == shortened else payload

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "pread", pread)
        yield calls


@pytest.fixture
def synthetic(tmp_path):
    directory = tmp_path / "fixture"
    directory.mkdir()
    yield reader.build_fixture(directory)
    shutil.rmtree(directory)


def rejected(fixture, match, reads, error=ValueError, **request):
    assert reads <= 3, reads
    with intercepted() as calls, pytest.raises(error, match=match):
        reader.read_fixture(fixture, **request)
    assert calls == EXPECTED[:reads], calls


def rewrite(fixture, name, offset, data, pin):
    with (fixture.directory / name).open("r+b") as stream:
        stream.seek(offset)
        stream.write(data)
    return replace(fixture, **{pin: hashlib.sha256(data).hexdigest()})


def header(text, version=b"\x01\x00"):
    return b"\x93NUMPY" + version + b"\x76\x00" + text.encode("ascii").ljust(117) + b"\n"


def numpy_header(descr, fortran_order, shape):
    stream = io.BytesIO()
    np.lib.format.write_array_header_1_0(
        stream, {"descr": descr, "fortran_order": fortran_order, "shape": shape})
    return stream.getvalue()


def prefix_days(fixture):
    return np.fromfile(fixture.directory / CALENDAR, dtype="<i8", count=5031, offset=128)


def test_fixture_is_valid_npy_and_poisoned_outside_roles(synthetic):
    panel, calendar = (np.load(synthetic.directory / name) for name in (PANEL, CALENDAR))
    cells = np.arange(6738.0)[:, None] + 6738.0 * np.arange(239)
    approved = np.zeros(6738, dtype=bool)
    for _, start, stop in ROLES:
        approved[start:stop] = True
    assert (panel.shape, panel.dtype.str, panel.flags.f_contiguous) == ((6738, 239), "<f8", True), panel.shape
    assert np.isnan(panel[~approved]).all() and np.array_equal(panel[approved], cells[approved]), "panel cells"
    sessions = np.busday_offset("2019-12-31", np.arange(-5030, 1))
    assert (calendar.shape, calendar.dtype.str) == ((6738,), "<M8[D]"), calendar.dtype
    assert np.array_equal(calendar[:5031], sessions) and np.isnat(calendar[5031:]).all(), calendar[5029:5033]
    days = sessions.astype(np.int64).tolist()
    assert synthetic.role_days == tuple(
        (role, days[start - 1], days[start], days[stop - 1]) for role, start, stop in ROLES), synthetic.role_days
    for name, layout in ((PANEL, ("<f8", True, (6738, 239))), (CALENDAR, ("<M8[D]", False, (6738,)))):
        with (synthetic.directory / name).open("rb") as stream:
            assert stream.read(128) == numpy_header(*layout), name


def test_literal_trace_and_role_values(synthetic):
    with intercepted() as calls:
        blocks, record = reader.read_fixture(synthetic)
    assert calls == EXPECTED, len(calls)
    payload = calls[3:]
    assert (len(payload), sum(size for _, _, size in payload)) == (1673, 4114624), len(payload)
    touched, approved = (np.zeros((239, 6738), dtype=np.int64) for _ in range(2))
    for _, offset, size in payload:
        touched.reshape(-1)[(offset - 128) // 8:(offset - 128 + size) // 8] += 1
    for _, start, stop in ROLES:
        approved[:, start:stop] = 1
    assert np.array_equal(touched, approved) and not touched[:, 5031:].any(), "payload leaves the approved cells"
    assert record == RECORD and tuple(blocks) == tuple(role for role, _, _ in ROLES), record
    for role, start, stop in ROLES:
        block = np.frombuffer(blocks[role], dtype="<f8").reshape((stop - start, 239), order="F")
        assert np.isfinite(block).all(), role
        assert np.array_equal(block, np.arange(start, stop)[:, None] + 6738 * np.arange(239)), role
        assert (block[0, 0], block[-1, -1]) == (start, 238 * 6738 + stop - 1), role


@pytest.mark.parametrize("raw", [
    header("{'descr': '<f4', 'fortran_order': True, 'shape': (6738, 239), }"),
    header("{'descr': '>f8', 'fortran_order': True, 'shape': (6738, 239), }"),
    header("{'descr': '<f8', 'fortran_order': False, 'shape': (6738, 239), }"),
    header("{'descr': '<f8', 'fortran_order': True, 'shape': (239, 6738), }"),
    header("{'descr': '<f8', 'fortran_order': True, 'shape': (6737, 239), }"),
    header("{'descr': '<f8', 'fortran_order': True, 'shape': (6738, 240), }"),
    header("{'descr': '<f8', 'fortran_order': True, }"),
    header("{'descr': '<f8', 'fortran_order': True, 'shape': (6738, 239), }", version=b"\x02\x00"),
    bytes(128),
])
def test_malformed_panel_header_stops_before_values(synthetic, raw):
    rejected(rewrite(synthetic, PANEL, 0, raw, "panel_header_sha256"), "header layout differs", 3)


@pytest.mark.parametrize("raw", [
    header("{'descr': '<M8[ns]', 'fortran_order': False, 'shape': (6738,), }"),
    header("{'descr': '<i8', 'fortran_order': False, 'shape': (6738,), }"),
    header("{'descr': '<M8[D]', 'fortran_order': True, 'shape': (6738,), }"),
    header("{'descr': '<M8[D]', 'fortran_order': False, 'shape': (6738, 1), }"),
    header("{'descr': '<M8[D]', 'fortran_order': False, 'shape': (5031,), }"),
])
def test_malformed_calendar_header_stops_before_panel(synthetic, raw):
    rejected(rewrite(synthetic, CALENDAR, 0, raw, "calendar_header_sha256"), "header layout differs", 1)


@pytest.mark.parametrize("pin,reads", [
    ("calendar_header_sha256", 1), ("calendar_prefix_sha256", 2), ("panel_header_sha256", 3),
])
def test_wrong_pin_stops_before_values(synthetic, pin, reads):
    rejected(replace(synthetic, **{pin: "0" * 64}), "fingerprint differs", reads)


@pytest.mark.parametrize("delta", [-8, -1, 1, 8])
@pytest.mark.parametrize("name,size,reads", [(CALENDAR, 54032, 0), (PANEL, 12883184, 2)])
def test_wrong_length_is_refused_before_any_read_of_that_file(synthetic, name, size, reads, delta):
    path = synthetic.directory / name
    assert path.stat().st_size == size, name
    os.truncate(path, size + delta)
    rejected(synthetic, "invalid source file layout", reads)


@pytest.mark.parametrize("name,reads", [(CALENDAR, 0), (PANEL, 2)])
def test_links_are_refused(synthetic, name, reads):
    path, other = synthetic.directory / name, synthetic.directory / "other.npy"
    os.link(path, other)
    rejected(synthetic, "invalid source file layout", reads)
    path.unlink()
    path.symlink_to(other)
    rejected(synthetic, "symbolic links", reads, error=OSError)


def test_symlinked_directory_is_refused(synthetic, tmp_path):
    alias = tmp_path / "alias"
    alias.symlink_to(synthetic.directory, target_is_directory=True)
    rejected(replace(synthetic, directory=alias), "directory is not canonical", 0)


@pytest.mark.parametrize("fault", [
    lambda days: np.r_[days[:2000], days[1999], days[2001:]],
    lambda days: np.r_[days[:3300], days[3301], days[3300], days[3302:]],
    lambda days: np.r_[NAT, days[1:]],
    lambda days: np.r_[days[:4100], NAT, days[4101:]],
    lambda days: np.r_[days[:-1], 18262],
    lambda days: days + 1,
    lambda days: days - 1,
], ids=["duplicate", "swapped", "leading_nat", "interior_nat", "first_2020_day", "late_cut", "early_cut"])
def test_invalid_dates_stop_before_panel(synthetic, fault):
    prefix = fault(prefix_days(synthetic)).astype("<i8").tobytes()
    assert len(prefix) == 40248, len(prefix)
    rejected(rewrite(synthetic, CALENDAR, 128, prefix, "calendar_prefix_sha256"), "ordering or cut differs", 2)


def test_each_role_date_is_checked_independently(synthetic):
    for index, (role, _, _) in enumerate(ROLES):
        for position in (1, 2, 3):
            pins = [list(row) for row in synthetic.role_days]
            pins[index][position] += 1
            rejected(replace(synthetic, role_days=tuple(map(tuple, pins))), f"{role} dates differ", 2)


def span_faults():
    for index, (role, start, stop) in enumerate(ROLES):
        before, after = ROLES[:index], ROLES[index + 1:]
        for span in ((start - 1, stop), (start + 1, stop), (start, stop - 1), (start, stop + 1),
                     (start, 5032), (float(start), stop)):
            yield (*before, (role, *span), *after)
        yield (*before, ("OTHER", start, stop), *after)
        yield (*before, *after)
    yield from (ROLES[::-1], (*ROLES, ROLES[-1]), list(ROLES), (("ALL", 0, 6738),), ())


def test_disallowed_spans_never_open_the_panel(synthetic):
    for roles in span_faults():
        rejected(synthetic, "unapproved role, order or span", 2, roles=roles)


def test_fences_hold_when_the_allowlist_drifts(synthetic, monkeypatch):
    days = tuple(prefix_days(synthetic).tolist())
    late = (*days[:5019], 18262, *days[5020:])
    with pytest.raises(ValueError, match="SENSITIVITY crosses the date fence"):
        reader.check_roles(ROLES, late, synthetic.role_days)
    widened = (*ROLES[:-1], ("SENSITIVITY", 4840, 5032))
    monkeypatch.setattr(reader, "ROLES", widened)
    with pytest.raises(ValueError, match="SENSITIVITY differs from its nominal support"):
        reader.check_roles(widened, days, synthetic.role_days)
    monkeypatch.setattr(reader, "SUPPORT", (*reader.SUPPORT[:-1], ("SENSITIVITY", 4839, 5032)))
    with pytest.raises(ValueError, match="SENSITIVITY crosses the row fence"):
        reader.check_roles(widened, days, synthetic.role_days)


@pytest.mark.parametrize("start,stop", [(1821, 2571), (1823, 2571), (1822, 2570), (1822, 2572), (3276, 3525)])
def test_value_primitive_refuses_a_shifted_first_request(start, stop):
    pread, trace = bounded_pread(17, [(a, b) for _, a, b in ROLES])
    with intercepted() as calls, pytest.raises(ValueError, match="outside the signed positioned reads"):
        pread(17, 8 * (stop - start), 128 + 8 * start)
    assert calls == trace == [], (calls, trace)


@pytest.mark.parametrize("index", [0, 1, 2, 3, 900, 1675])
def test_short_positioned_read_raises_at_once(synthetic, index):
    with intercepted(EXPECTED[index]) as calls, pytest.raises(ValueError, match="short positioned read"):
        reader.read_fixture(synthetic)
    assert len(EXPECTED) == 1676 and calls == EXPECTED[:index + 1], len(calls)


def run_cli(directory, *arguments):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *arguments], cwd=directory, check=False,
                          env={**os.environ, "TMPDIR": str(directory)}, capture_output=True, timeout=60)


def test_cli_emits_only_synthetic_counters(tmp_path):
    result = run_cli(tmp_path)
    assert result.returncode == 0 and result.stderr == b"", result.stderr
    assert json.loads(result.stdout) == {
        **RECORD, "fixture_result": "SYNTHETIC_READER_TESTS_PASSED", "scope": "SYNTHETIC_ONLY"}, result.stdout
    assert not list(tmp_path.iterdir()), tmp_path


@pytest.mark.parametrize("arguments", [("panel.npy",), ("--panel", "panel.npy"), ("--directory", ".")])
def test_cli_accepts_no_input(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments)
    assert (result.returncode, result.stdout) == (2, b""), result


def test_cli_trace_and_silence_on_late_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with intercepted() as calls:
        assert reader.main([]) == 0, calls
    assert calls == EXPECTED and capsys.readouterr().out.count("\n") == 1, len(calls)
    with intercepted(EXPECTED[-1]) as calls, pytest.raises(ValueError, match="short positioned read"):
        reader.main([])
    assert calls == EXPECTED and capsys.readouterr().out == "", len(calls)
    assert not list(tmp_path.iterdir()), tmp_path

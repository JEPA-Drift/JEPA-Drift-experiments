import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
import tempfile


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ops.run_stream32_native_production import canonical, check, sha
from tools.ops.stream32_native_production_source import (
    COLUMNS, DAY_CUT, HEADER, ROW_CUT, ROWS, bounded_pread, exact, opened,
)


PANEL, CALENDAR = "synthetic-panel.npy", "synthetic-calendar.npy"
ROLES = (
    ("TRAIN", 1822, 2571), ("DEV", 3276, 3525), ("NORM", 3591, 4025), ("CAL_1", 4091, 4271),
    ("CAL_2", 4337, 4517), ("HOLD", 4594, 4774), ("SENSITIVITY", 4840, 5020),
)
SUPPORT = (
    ("TRAIN", 1821, 2571), ("DEV", 3275, 3525), ("NORM", 3590, 4025), ("CAL_1", 4090, 4271),
    ("CAL_2", 4336, 4517), ("HOLD", 4593, 4774), ("SENSITIVITY", 4839, 5020),
)
REQUESTS, VALUE_BYTES = 1673, 4114624
POISON = struct.pack("<Q", 0x7FF8DEADDEADDEAD)
NAT = struct.pack("<q", -2 ** 63)


@dataclass(frozen=True)
class Fixture:
    """Carry one synthetic directory and the pins issued by its builder."""

    directory: Path
    panel_header_sha256: str
    calendar_header_sha256: str
    calendar_prefix_sha256: str
    role_days: tuple


def npy_header(descr, fortran_order, shape):
    """Return the canonical 128-byte NPY 1.0 header."""
    text = f"{{'descr': {descr!r}, 'fortran_order': {fortran_order}, 'shape': {shape}, }}"
    return b"\x93NUMPY\x01\x00\x76\x00" + text.encode("ascii").ljust(117) + b"\n"


PANEL_HEADER = npy_header("<f8", True, (ROWS, COLUMNS))
CALENDAR_HEADER = npy_header("<M8[D]", False, (ROWS,))


def values(column, start, stop):
    """Encode the distinguishable finite cells of one column range."""
    return struct.pack(f"<{stop - start}d", *range(column * ROWS + start, column * ROWS + stop))


def build_fixture(directory):
    """Create both synthetic files, poisoned outside the approved ranges, and issue their pins."""
    directory = directory.resolve(strict=True)
    with (directory / PANEL).open("xb") as stream:
        stream.write(PANEL_HEADER)
        for column in range(COLUMNS):
            cells = bytearray(POISON * ROWS)
            for _, start, stop in ROLES:
                cells[8 * start:8 * stop] = values(column, start, stop)
            stream.write(cells)
    days = [day for day in range(DAY_CUT - 7100, DAY_CUT) if (day + 3) % 7 < 5][-ROW_CUT:]
    prefix = struct.pack(f"<{ROW_CUT}q", *days)
    with (directory / CALENDAR).open("xb") as stream:
        stream.write(CALENDAR_HEADER + prefix + NAT * (ROWS - ROW_CUT))
    return Fixture(directory, sha(PANEL_HEADER), sha(CALENDAR_HEADER), sha(prefix),
                   tuple((role, days[start - 1], days[start], days[stop - 1]) for role, start, stop in ROLES))


def check_header(fd, layout, pin):
    """Verify the header fingerprint and then its exact schema."""
    raw = exact(fd, HEADER, 0)
    check(sha(raw) == pin, "FIN-D3: header fingerprint differs")
    check(raw == layout, "FIN-D3: header layout differs")


def check_roles(roles, days, role_days):
    """Cross-check order, spans, nominal support, fences and dates of every role before panel access."""
    check(roles == ROLES and all(type(bound) is int for _, *span in roles for bound in span),
          "FIN-D3: unapproved role, order or span")
    floor = 0
    for (role, start, stop), support, dated in zip(roles, SUPPORT, role_days, strict=True):
        check(support == (role, start - 1, stop), f"FIN-D3: {role} differs from its nominal support")
        check(floor < start and stop <= min(ROW_CUT, len(days)), f"FIN-D3: {role} crosses the row fence")
        check(all(day < DAY_CUT for day in days[start - 1:stop]), f"FIN-D3: {role} crosses the date fence")
        check(dated == (role, days[start - 1], days[start], days[stop - 1]), f"FIN-D3: {role} dates differ")
        floor = stop


def read_fixture(fixture, roles=ROLES):
    """Return the role blocks and measured counters, or raise without a partial record."""
    directory = fixture.directory
    check(directory.resolve(strict=True) == directory, "FIN-D3: fixture directory is not canonical")
    with opened(directory, CALENDAR, HEADER + 8 * ROWS) as fd:
        check_header(fd, CALENDAR_HEADER, fixture.calendar_header_sha256)
        prefix = exact(fd, 8 * ROW_CUT, HEADER)
    check(sha(prefix) == fixture.calendar_prefix_sha256, "FIN-D3: calendar prefix fingerprint differs")
    days = struct.unpack(f"<{ROW_CUT}q", prefix)
    check(days[0] >= 0 and days[-1] == DAY_CUT - 1 and all(a < b for a, b in zip(days, days[1:])),
          "FIN-D3: calendar ordering or cut differs")
    check_roles(roles, days, fixture.role_days)
    blocks = {}
    with opened(directory, PANEL, HEADER + 8 * ROWS * COLUMNS) as fd:
        check_header(fd, PANEL_HEADER, fixture.panel_header_sha256)
        pread, trace = bounded_pread(fd, [(start, stop) for _, start, stop in ROLES])
        for role, start, stop in ROLES:
            blocks[role] = b"".join(pread(fd, 8 * (stop - start), HEADER + 8 * (column * ROWS + start))
                                    for column in range(COLUMNS))
    record = {"columns": COLUMNS, "roles": len(blocks), "rows": sum(stop - start for _, start, stop in ROLES),
              "value_bytes": sum(size for _, size in trace), "value_requests": len(trace)}
    check((record["value_requests"], record["value_bytes"]) == (REQUESTS, VALUE_BYTES),
          "FIN-D3: value request total differs")
    return blocks, record


def main(argv=None):
    """Round-trip one private synthetic fixture and print its counters."""
    argparse.ArgumentParser(description=main.__doc__).parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="fin-ready-d3-") as directory:
        blocks, record = read_fixture(build_fixture(Path(directory)))
    check(all(blocks[role] == b"".join(values(column, start, stop) for column in range(COLUMNS))
              for role, start, stop in ROLES), "FIN-D3: synthetic values differ")
    sys.stdout.write(canonical({**record, "fixture_result": "SYNTHETIC_READER_TESTS_PASSED",
                                "scope": "SYNTHETIC_ONLY"}).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

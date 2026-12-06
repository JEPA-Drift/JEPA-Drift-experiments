import ast
from contextlib import contextmanager
from datetime import date
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ops import run_stream32_native_production as control


ROWS, COLUMNS, HEADER = 6738, 239, 128
ROW_CUT = 5031
DAY_CUT = (date(2020, 1, 1) - date(1970, 1, 1)).days
SPANS = {
    (1821, 2571): {"FIT_OLD": (1821, 2571)},
    (3275, 4025): {"FIT_NATIVE": (3275, 4025), "HISTORICAL_CAL": (3366, 3766)},
    (4090, 5031): {"REFERENCE_SPAN": (4090, 5031), "A_LONG": (4090, 5031), "HISTORICAL_HOLD": (4090, 4490),
                   "HISTORICAL_ALT_BUNDLE": (4555, 4955), "CAL_NATIVE": (4090, 4528),
                   "EMBARGO_2018": (4528, 4593), "EVAL_PRE2020": (4593, 5031)},
}
FILES = ("ret_wide.npy", "dates.npy", "assets.json", "splits.yaml")
PROTOCOL = "32-native-hash-only-v1"


def exact(fd, size, offset):
    payload = os.pread(fd, size, offset)
    control.check(len(payload) == size, "C9: short positioned read")
    return payload


def snapshot(info):
    return (info.st_ino, info.st_dev, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


@contextmanager
def opened(path, name, size):
    with os.fdopen(os.open(path / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        control.check(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size == size,
                      "C9: invalid source file layout")
        yield stream.fileno()
        control.check(snapshot(before) == snapshot(os.fstat(stream.fileno())) ==
                      snapshot((path / name).stat(follow_symlinks=False)), "C9: source file identity changed")


def check_span(span, dates):
    """Enforce the physical, row and date allowlists before value access."""
    start, stop = span
    control.check(type(start) is int and type(stop) is int and 0 <= start < stop <= min(ROW_CUT, len(dates)),
                  "C9: independent row fence")
    control.check(span in SPANS, "C9: unapproved physical span")
    control.check(all(day < DAY_CUT for day in dates[start:stop]), "C9: independent date fence")


def bounded_pread(fd, spans, pread=exact):
    permitted = iter((HEADER + 8 * (column * ROWS + start), 8 * (stop - start))
                     for start, stop in spans for column in range(COLUMNS))
    trace = []

    def read(requested_fd, size, offset):
        control.check(requested_fd == fd and (offset, size) == next(permitted, None),
                      "C9: value syscall outside the signed positioned reads")
        payload = pread(fd, size, offset)
        trace.append([offset, len(payload)])
        return payload

    return read, trace


def read_source(path, expected, *, require_readonly=True):
    """Read and attest exactly the three column-major blocks."""
    control.check(path.resolve(strict=True) == path and (not require_readonly or all(
        os.statvfs(path / name).f_flag & os.ST_RDONLY for name in FILES)), "C9: source mount is not sealed")
    panel, calendar, assets, splits = FILES
    with opened(path, calendar, HEADER + 8 * ROWS) as fd:
        header = exact(fd, HEADER, 0)
        control.check(header[:10] == b"\x93NUMPY\x01\x00\x76\x00" and
                      ast.literal_eval(header[10:].decode("ascii").strip()) ==
                      {"descr": "<M8[D]", "fortran_order": False, "shape": (ROWS,)}, "C9: calendar layout differs")
        prefix = exact(fd, ROW_CUT * 8, HEADER)
    dates = [day for day, in struct.iter_unpack("<q", prefix)]
    control.check(dates[-1] == DAY_CUT - 1 and all(a < b for a, b in zip(dates, dates[1:])), "C9: calendar cut")
    metadata = {"physical_spans": [list(span) for span in SPANS], "protocol": PROTOCOL,
                "calendar_prefix_sha256": control.sha(header + prefix),
                "assets_order_sha256": control.sha(control.read(path / assets, limit=65536)),
                "splits_sha256": control.sha(control.read(path / splits, limit=65536))}
    blocks, roles = {"dates.bin": prefix}, {}
    with opened(path, panel, HEADER + 8 * ROWS * COLUMNS) as fd:
        metadata["header_sha256"] = control.sha(exact(fd, HEADER, 0))
        control.check(all(expected[key] == value for key, value in metadata.items()), "C9: source metadata differs")
        pread, trace = bounded_pread(fd, SPANS)
        for index, (span, role_bounds) in enumerate(SPANS.items()):
            check_span(span, dates)
            start, stop = span
            payload = bytearray()
            digests = {role: hashlib.sha256(control.canonical({
                "a": a, "b": b, "protocol": PROTOCOL, "role": role, "header_sha256": metadata["header_sha256"],
                "calendar_sha256": metadata["calendar_prefix_sha256"],
                "assets_order_sha256": metadata["assets_order_sha256"]})[:-1] + b"\0")
                for role, (a, b) in role_bounds.items()}
            for column in range(COLUMNS):
                block = pread(fd, 8 * (stop - start), HEADER + 8 * (column * ROWS + start))
                payload.extend(block)
                for role, (a, b) in role_bounds.items():
                    digests[role].update(block[8 * (a - start):8 * (b - start)])
            blocks[f"block_{index}.bin"] = payload
            roles.update({role: digest.hexdigest() for role, digest in digests.items()})
    total = sum(size for _, size in trace)
    record = {**metadata, "role_sha256": roles, "pread_calls": len(trace), "bytes_read": total}
    control.check(record == expected and (len(trace), total, len(roles)) == (717, 4667192, 10),
                  "C9: bounded source evidence differs")
    return {**record, "trace": {"pread_calls": len(trace), "bytes": total, "extents": trace}}, blocks


if __name__ == "__main__":
    control.check(os.statvfs("/").f_flag & os.ST_RDONLY and not os.path.lexists("/proc/self/fd/9"),
                  "C9: source reader requires an isolated worker")
    out = Path("/vi2-output")
    expected = control.document(control.read(Path("/inputs/expected.json")))
    source, blocks = read_source(Path("/native-source"), expected)
    control.write(out / "source.json", source)
    for name, payload in blocks.items():
        with (out / name).open("xb") as stream:
            stream.write(payload)

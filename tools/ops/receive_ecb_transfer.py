"""Verify and extract the ECB transfer wrapper against an independently authenticated SHA-256.

Command:
  python -IB tools/ops/receive_ecb_transfer.py --incoming /in --expected-wrapper-sha256 SHA256 --output /out
SHA256 comes from the independently received IA metadata receipt, never from a file beside the wrapper.
Run it only in private user, mount, network and PID namespaces whose root exposes the pinned Python runtime, this file
and the three transferred files under /in read-only, and one empty caller-owned 0700 directory at /out writable.
TRANSFER_READY.json must be the exact ECB_FINAL_SOURCE_TRANSFER_V1 object; only created_utc and member order are free.
Every check passes in memory before anything is written; /out/received then appears by one rename, read-only. Any other
name in /out is an interrupted staging and is not usable.
This stage checks bytes only: the payload stays opaque, and role comparison and scientific admission run separately.
Exit codes: 0 transfer bytes verified and extracted, 2 usage, 4 refused.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import zlib
from datetime import datetime
from pathlib import Path

WRAPPER, READY, SUMS = "ECB_SOURCE.tar.gz", "TRANSFER_READY.json", "SHA256SUMS"
ARCHIVE, MANIFEST = "source/data/derived/exr_pre2020_long.csv.gz", "source/MANIFEST.json"
MEMBERS = (
    ARCHIVE, MANIFEST, "source/READY.json", "source/currencies_freeze.json", "source/SOURCE_TERMS.md",
    "source/DATA_DICTIONARY.md", "lineage/ADMISSION.json", "lineage/ADMISSION_VERIFIER_RECEIPT.json",
    "lineage/PROTOCOL.json", "lineage/PILOT_EXPOSURE.json", "lineage/PILOT_STATUS.json", "lineage/PILOT_CODE_PINS.json")
PINS = {
    ARCHIVE: "b5d17f9c2054527565b99161bd77c00f5b848cec08b141a6b0eaf73ad588607a",
    MANIFEST: "e008e2a353df0a3a98307941df056d956d7d21966f77e600099576112cc24795",
    "source/READY.json": "423fae3009cb83a78339d32ab627b95d62c50883565f8c5f1d613d82d440c591",
    "lineage/ADMISSION.json": "3090d7837a7a55ac0d0179e199bcd8ba3995868fc479e0fc975a6c50e8c8bb5b",
    "lineage/ADMISSION_VERIFIER_RECEIPT.json": "70ddb9e015bf265863e8be56f76627b3315d69ed3d95c88b917e3c5ec6021f08",
    "lineage/PROTOCOL.json": "0462dd6a2b52480d8dae8a155ebf92084065e0c377e63d4b1e17911d4ea9937a"}
CONTRACT = dict(
    schema="ECB_FINAL_SOURCE_TRANSFER_V1", status="EXPORT_VERIFIED_READY_FOR_PRIVATE_TRANSFER",
    origin_host="IA", destination_host="L4", destination_relative_to_home="JEPA-ecb-source-20261229/incoming/",
    attribution="Source: ECB statistics.", acquisition_vintage="December 2026",
    observation_window=["1999-01-01", "2019-12-31"],
    original_admission_commit="2c774b6bddbf2d67550cadaa091a3d3c53126d13",
    original_pilot_commit="2460645edcbeffe88505e42d8599b699a3d3725b",
    receiving_admission_required=True, finance_gate="FINANCE_TRANSFER_BLOCKED")
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
MAX_PAYLOAD = 2 * 1024 * 1024
MAX_STREAM = MAX_PAYLOAD + 64 * 1024
MAX_METADATA = 64 * 1024
VERIFIED, REFUSED = "TRANSFER_BYTES_VERIFIED", "REFUSED"


class Refusal(Exception):
    """Fail-closed stop carrying one fixed reason code and never any input content."""


def require(condition, reason):
    """Refuse with a fixed reason code unless the condition holds."""
    if not condition:
        raise Refusal(reason)


def digest(data):
    """Lowercase hexadecimal SHA-256 of one byte string."""
    return hashlib.sha256(data).hexdigest()


def read_regular(path, limit, label):
    """Bytes of one regular input file, refusing links, special files and content above the limit."""
    try:
        with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), f"{label}_NOT_REGULAR")
            data = stream.read(limit + 1)
    except OSError:
        raise Refusal(f"{label}_UNREADABLE") from None
    require(len(data) <= limit, f"{label}_TOO_LARGE")
    return data


def read_members(wrapper):
    """Bytes of the exact allowlisted members of one bounded gzip tar, held opaque in memory."""
    inflater = zlib.decompressobj(wbits=31)
    try:
        stream = inflater.decompress(wrapper, MAX_STREAM + 1)
        require(len(stream) <= MAX_STREAM, "WRAPPER_EXPANSION")
        require(inflater.eof and not inflater.unused_data, "WRAPPER_COMPRESSION")
        with tarfile.open(fileobj=io.BytesIO(stream), mode="r:") as archive:
            members = archive.getmembers()
    except zlib.error:
        raise Refusal("WRAPPER_COMPRESSION") from None
    except (tarfile.TarError, ValueError):
        raise Refusal("WRAPPER_TAR") from None
    plain = (tarfile.REGTYPE, tarfile.AREGTYPE)
    require(all(member.type in plain and not member.issparse() for member in members), "MEMBER_TYPE")
    require(sorted(member.name for member in members) == sorted(MEMBERS), "MEMBER_INVENTORY")
    payload = {member.name: stream[member.offset_data:member.offset_data + member.size] for member in members}
    require(all(len(payload[member.name]) == member.size for member in members), "MEMBER_SIZE")
    require(sum(map(len, payload.values())) <= MAX_PAYLOAD, "PAYLOAD_TOO_LARGE")
    end = members[-1].offset_data + (members[-1].size + 511) // 512 * 512
    require(len(stream) >= end + 1024 and not any(stream[end:]), "WRAPPER_TRAILING_DATA")
    return payload


def unique_object(pairs):
    """JSON object whose keys occur exactly once."""
    require(len(dict(pairs)) == len(pairs), "READY_MALFORMED")
    return dict(pairs)


def same_json(value, expected):
    """Whether two JSON values agree in content and type, so that 1, 1.0 and true stay distinct."""
    return json.dumps(value, sort_keys=True) == json.dumps(expected, sort_keys=True)


def is_utc_timestamp(value):
    """Whether a JSON value is one canonical YYYY-MM-DDTHH:MM:SSZ calendar instant."""
    try:
        return isinstance(value, str) and datetime.strptime(value, UTC_FORMAT).strftime(UTC_FORMAT) == value
    except ValueError:
        return False


def check_members(rows, payload):
    """Refuse unless the declared rows are exactly the authenticated members with their sizes and digests."""
    fields = {"path", "bytes", "sha256"}
    shaped = isinstance(rows, list) and all(isinstance(row, dict) and set(row) == fields for row in rows)
    require(shaped and all(isinstance(row["path"], str) for row in rows), "READY_MEMBERS_MALFORMED")
    require(sorted(row["path"] for row in rows) == sorted(payload), "READY_MEMBER_PATHS_MISMATCH")
    for row in rows:
        content = payload[row["path"]]
        actual = dict(path=row["path"], bytes=len(content), sha256=digest(content))
        require(same_json(row, actual), "READY_MEMBER_MISMATCH")


def check_ready(data, wrapper, payload):
    """Refuse transfer metadata that differs in any field from the contract and the authenticated bytes."""
    try:
        ready = json.loads(data, object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        raise Refusal("READY_MALFORMED") from None
    expected = dict(
        CONTRACT, wrapper_file=WRAPPER, wrapper_bytes=len(wrapper), wrapper_sha256=digest(wrapper),
        source_archive_member=ARCHIVE, source_archive_sha256=PINS[ARCHIVE],
        manifest_member=MANIFEST, manifest_sha256=PINS[MANIFEST],
        member_count=len(payload), expanded_regular_file_bytes=sum(map(len, payload.values())),
        max_expanded_regular_file_bytes=MAX_PAYLOAD)
    fields = {*expected, "created_utc", "members"}
    require(isinstance(ready, dict) and set(ready) == fields, "READY_FIELDS_MISMATCH")
    for field, value in expected.items():
        require(same_json(ready[field], value), f"READY_{field.upper()}_MISMATCH")
    require(is_utc_timestamp(ready["created_utc"]), "READY_CREATED_UTC_MALFORMED")
    check_members(ready["members"], payload)


def check_sums(data, files):
    """Refuse unless the checksum file lists exactly the two transferred files with their digests."""
    expected = sorted(f"{digest(content)}  {name}".encode() for name, content in files.items())
    require(sorted(data.splitlines()) == expected, "SUMS_MISMATCH")


def verify(incoming, expected):
    """(payload, report) once the wrapper and its untrusted neighbours pass every check."""
    require(re.fullmatch("[0-9a-f]{64}", expected), "EXPECTED_DIGEST_MALFORMED")
    wrapper = read_regular(incoming / WRAPPER, MAX_STREAM, "WRAPPER")
    require(digest(wrapper) == expected, "WRAPPER_DIGEST_MISMATCH")
    payload = read_members(wrapper)
    for name, pin in PINS.items():
        require(digest(payload[name]) == pin, "PINNED_MEMBER_MISMATCH")
    ready = read_regular(incoming / READY, MAX_METADATA, "READY")
    check_ready(ready, wrapper, payload)
    check_sums(read_regular(incoming / SUMS, MAX_METADATA, "SUMS"), {WRAPPER: wrapper, READY: ready})
    return payload, dict(
        status=VERIFIED, scientific_admission="NOT_ASSESSED", wrapper_bytes=len(wrapper), wrapper_sha256=expected,
        ready_sha256=digest(ready), payload_bytes=sum(map(len, payload.values())),
        member_sha256={name: digest(content) for name, content in payload.items()})


def check_output(output, incoming):
    """Refuse unless the output is an empty caller-owned 0700 directory outside the incoming one."""
    try:
        info, entries = os.lstat(output), os.listdir(output)
    except OSError:
        raise Refusal("OUTPUT_UNUSABLE") from None
    private = stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077
    outside = not output.resolve().is_relative_to(incoming.resolve())
    require(private and outside and not entries, "OUTPUT_UNUSABLE")


def seal(path, mode):
    """Set the final mode of one staged file or directory and flush it to disk."""
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fchmod(handle, mode)
        os.fsync(handle)
    finally:
        os.close(handle)


def publish(payload, output):
    """Stage the verified bytes read-only beside their final name, then expose them by one rename."""
    staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=output))
    try:
        for name, content in payload.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            seal(path, 0o400)
            require(path.read_bytes() == content, "STAGED_BYTES_MISMATCH")
        for folder, _, _ in os.walk(staging, topdown=False):
            seal(folder, 0o500)
        os.rename(staging, output / "received")
    except BaseException:
        for folder, _, _ in os.walk(staging):
            os.chmod(folder, 0o700)
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main(argv=None):
    """Command-line entry point; it reports fixed codes, counts and digests only."""
    parser = argparse.ArgumentParser(description="Receive the ECB transfer wrapper.", allow_abbrev=False)
    for name, kind, text in (
            ("--incoming", Path, "read-only directory holding the three transferred files"),
            ("--expected-wrapper-sha256", str, "wrapper digest from the independently received IA receipt"),
            ("--output", Path, "existing empty private directory")):
        parser.add_argument(name, type=kind, required=True, help=text)
    args = parser.parse_args(argv)
    try:
        check_output(args.output, args.incoming)
        payload, report = verify(args.incoming, args.expected_wrapper_sha256)
        publish(payload, args.output)
    except Refusal as stop:
        report = dict(status=REFUSED, reason=str(stop))
    except Exception:
        report = dict(status=REFUSED, reason="UNEXPECTED_FAILURE")
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == VERIFIED else 4


if __name__ == "__main__":
    raise SystemExit(main())

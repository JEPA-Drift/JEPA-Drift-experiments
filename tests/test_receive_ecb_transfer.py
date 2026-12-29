"""Synthetic witnesses of the ECB transfer receiver; every byte is generated here."""
import gzip
import hashlib
import importlib.util
import io
import json
import stat
import tarfile
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "tools/ops/receive_ecb_transfer.py"
SPEC = importlib.util.spec_from_file_location("receive_ecb_transfer", SOURCE)
receive = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(receive)

ITEMS = tuple((name, f"synthetic {index}\n".encode()) for index, name in enumerate(receive.MEMBERS))
ARCHIVE, REST = receive.ARCHIVE, ITEMS[1:]


def sha(data):
    """Hexadecimal SHA-256 of synthetic bytes."""
    return hashlib.sha256(data).hexdigest()


def pack(entries):
    """Gzip tar of (name, bytes) entries, where None stands for a symbolic link."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data or b"")
            if data is None:
                info.type, info.linkname = tarfile.SYMTYPE, "MANIFEST.json"
            archive.addfile(info, io.BytesIO(data or b""))
    return buffer.getvalue()


@pytest.fixture
def receiver(tmp_path, monkeypatch, capsys):
    """Run the receiver on one self-consistent synthetic transfer after optional tampering."""
    monkeypatch.setattr(receive, "PINS", {name: sha(dict(ITEMS)[name]) for name in receive.PINS})
    incoming, output = tmp_path / "incoming", tmp_path / "output"
    incoming.mkdir()
    output.mkdir(mode=0o700)

    def run(entries=ITEMS, repack=bytes, edit=dict, expected=None, files=()):
        wrapper = repack(pack(entries))
        rows = [dict(path=name, bytes=len(data or b""), sha256=sha(data or b"")) for name, data in entries]
        ready = dict(
            members=rows, member_count=len(rows), expanded_regular_file_bytes=sum(row["bytes"] for row in rows),
            max_expanded_regular_file_bytes=2097152, schema="ECB_FINAL_SOURCE_TRANSFER_V1",
            status="EXPORT_VERIFIED_READY_FOR_PRIVATE_TRANSFER", created_utc="2026-12-29T00:00:00Z",
            origin_host="IA", destination_host="L4",
            destination_relative_to_home="JEPA-ecb-source-20261229/incoming/", attribution="Source: ECB statistics.",
            wrapper_file="ECB_SOURCE.tar.gz", wrapper_sha256=sha(wrapper), wrapper_bytes=len(wrapper),
            source_archive_member="source/data/derived/exr_pre2020_long.csv.gz",
            source_archive_sha256=receive.PINS[ARCHIVE],
            manifest_member="source/MANIFEST.json", manifest_sha256=receive.PINS["source/MANIFEST.json"],
            acquisition_vintage="December 2026", observation_window=["1999-01-01", "2019-12-31"],
            original_admission_commit="2c774b6bddbf2d67550cadaa091a3d3c53126d13",
            original_pilot_commit="2460645edcbeffe88505e42d8599b699a3d3725b",
            receiving_admission_required=True, finance_gate="FINANCE_TRANSFER_BLOCKED")
        edit(ready)
        ready = json.dumps(ready).encode()
        sums = f"{sha(wrapper)}  {receive.WRAPPER}\n{sha(ready)}  {receive.READY}\n".encode()
        contents = {receive.WRAPPER: wrapper, receive.READY: ready, receive.SUMS: sums, **dict(files)}
        for name, data in contents.items():
            (incoming / name).write_bytes(data)
        code = receive.main([
            "--incoming", str(incoming), "--output", str(output),
            "--expected-wrapper-sha256", expected or sha(wrapper)])
        assert {path.name: path.read_bytes() for path in incoming.iterdir()} == contents
        return code, json.loads(capsys.readouterr().out), output

    return run


def assert_refused(result, reason):
    """Check the fixed refusal report, its exit code and the absence of any output."""
    code, report, output = result
    assert (code, report) == (4, dict(status="REFUSED", reason=reason))
    assert not list(output.iterdir())


def test_lineage_pins_are_the_authenticated_values():
    """The frozen pins, replaced by synthetic ones in every other test, keep their reviewed values."""
    assert receive.PINS == {
        "source/data/derived/exr_pre2020_long.csv.gz":
            "b5d17f9c2054527565b99161bd77c00f5b848cec08b141a6b0eaf73ad588607a",
        "source/MANIFEST.json": "e008e2a353df0a3a98307941df056d956d7d21966f77e600099576112cc24795",
        "source/READY.json": "423fae3009cb83a78339d32ab627b95d62c50883565f8c5f1d613d82d440c591",
        "lineage/ADMISSION.json": "3090d7837a7a55ac0d0179e199bcd8ba3995868fc479e0fc975a6c50e8c8bb5b",
        "lineage/ADMISSION_VERIFIER_RECEIPT.json": "70ddb9e015bf265863e8be56f76627b3315d69ed3d95c88b917e3c5ec6021f08",
        "lineage/PROTOCOL.json": "0462dd6a2b52480d8dae8a155ebf92084065e0c377e63d4b1e17911d4ea9937a"}


def test_verified_bytes_are_published_read_only(receiver):
    """One authenticated transfer yields exactly the twelve opaque members in a read-only tree."""
    code, report, output = receiver()
    received = output / "received"
    paths = [received, *received.rglob("*")]
    files = {str(path.relative_to(received)): path.read_bytes() for path in paths if path.is_file()}
    assert code == 0 and [path.name for path in output.iterdir()] == ["received"]
    assert files == dict(ITEMS)
    assert {stat.S_IMODE(path.stat().st_mode) for path in paths if path.is_dir()} == {0o500}
    assert {stat.S_IMODE(path.stat().st_mode) for path in paths if path.is_file()} == {0o400}
    assert report["status"] == "TRANSFER_BYTES_VERIFIED" and report["scientific_admission"] == "NOT_ASSESSED"
    assert report["member_sha256"] == {name: sha(data) for name, data in ITEMS}


def test_member_order_is_not_part_of_the_contract(receiver):
    """A reordered list of the same members describes the same transfer."""
    code, report, _ = receiver(edit=lambda ready: ready["members"].reverse())
    assert (code, report["status"]) == (0, "TRANSFER_BYTES_VERIFIED")


@pytest.mark.parametrize("expected, reason", [
    (sha(b"authenticated elsewhere"), "WRAPPER_DIGEST_MISMATCH"), ("0" * 63, "EXPECTED_DIGEST_MALFORMED")])
def test_neighbouring_metadata_cannot_authenticate_the_wrapper(receiver, expected, reason):
    """Self-consistent neighbours do not replace the independent digest."""
    assert_refused(receiver(expected=expected), reason)


@pytest.mark.parametrize("entries, reason", [
    (REST, "MEMBER_INVENTORY"),
    (ITEMS + ITEMS[:1], "MEMBER_INVENTORY"),
    (ITEMS + (("source/EXTRA.json", b"x"),), "MEMBER_INVENTORY"),
    ((("source/../" + ARCHIVE, b"x"), *REST), "MEMBER_INVENTORY"),
    ((("/" + ARCHIVE, b"x"), *REST), "MEMBER_INVENTORY"),
    (((ARCHIVE, None), *REST), "MEMBER_TYPE"),
    (((ARCHIVE, b"tampered"), *REST), "PINNED_MEMBER_MISMATCH"),
    (((ARCHIVE, bytes(receive.MAX_PAYLOAD)), *REST), "PAYLOAD_TOO_LARGE"),
    (((ARCHIVE, bytes(receive.MAX_STREAM)), *REST), "WRAPPER_EXPANSION")],
    ids=["missing", "duplicate", "extra", "traversal", "absolute", "link", "pin", "payload-bound", "stream-bound"])
def test_archive_outside_the_contract_is_refused(receiver, entries, reason):
    """Authenticated wrappers with consistent metadata still need the pinned inventory and bounds."""
    assert_refused(receiver(entries), reason)


@pytest.mark.parametrize("pinned", sorted(receive.PINS))
def test_every_pinned_member_is_authenticated(receiver, pinned):
    """Consistent metadata does not replace any frozen lineage pin."""
    entries = [(name, b"tampered" if name == pinned else data) for name, data in ITEMS]
    assert_refused(receiver(entries), "PINNED_MEMBER_MISMATCH")


@pytest.mark.parametrize("repack, reason", [
    (lambda data: gzip.compress(gzip.decompress(data) + gzip.decompress(pack(ITEMS[:1]))), "WRAPPER_TRAILING_DATA"),
    (lambda data: data + gzip.compress(b"x"), "WRAPPER_COMPRESSION"),
    (lambda data: data[:-9], "WRAPPER_COMPRESSION"),
    (lambda data: gzip.compress(b"x" * 1024), "WRAPPER_TAR")],
    ids=["hidden-archive", "second-gzip", "truncated", "not-tar"])
def test_malformed_wrapper_is_refused(receiver, repack, reason):
    """Hidden trailing content, concatenation, truncation and foreign bytes never reach the output."""
    assert_refused(receiver(repack=repack), reason)


@pytest.mark.parametrize("field, value", [
    ("schema", "ECB_FINAL_SOURCE_TRANSFER_V2"), ("status", "PENDING"), ("origin_host", "L4"),
    ("destination_host", "IA"), ("destination_relative_to_home", "elsewhere/"), ("attribution", "Source: ECB"),
    ("wrapper_file", "OTHER.tar.gz"), ("wrapper_sha256", sha(b"x")), ("wrapper_bytes", 1),
    ("source_archive_member", "source/MANIFEST.json"), ("source_archive_sha256", sha(b"x")),
    ("manifest_member", "source/READY.json"), ("manifest_sha256", sha(b"x")),
    ("member_count", 12.0), ("expanded_regular_file_bytes", 1), ("max_expanded_regular_file_bytes", 2 ** 40),
    ("acquisition_vintage", "January 2027"), ("observation_window", ["1999-01-01", "2020-12-31"]),
    ("original_admission_commit", "0" * 40), ("original_pilot_commit", "0" * 40),
    ("receiving_admission_required", 1), ("finance_gate", "FINANCE_TRANSFER_OPEN")])
def test_disagreeing_field_is_refused(receiver, field, value):
    """Every fixed or derived metadata field must agree in value and JSON type."""
    assert_refused(receiver(edit=lambda ready: ready.update({field: value})), f"READY_{field.upper()}_MISMATCH")


@pytest.mark.parametrize("edit, reason", [
    (lambda ready: ready.update(archive_sha256=sha(b"x")), "READY_FIELDS_MISMATCH"),
    (lambda ready: ready.pop("finance_gate"), "READY_FIELDS_MISMATCH"),
    (lambda ready: ready.update(members={}), "READY_MEMBERS_MALFORMED"),
    (lambda ready: ready["members"][0].update(size=1), "READY_MEMBERS_MALFORMED"),
    (lambda ready: ready["members"][0].update(path=1), "READY_MEMBERS_MALFORMED"),
    (lambda ready: ready["members"].pop(), "READY_MEMBER_PATHS_MISMATCH"),
    (lambda ready: ready["members"].append(ready["members"][0]), "READY_MEMBER_PATHS_MISMATCH"),
    (lambda ready: ready["members"][0].update(path="source/EXTRA.json"), "READY_MEMBER_PATHS_MISMATCH"),
    (lambda ready: ready["members"][0].update(bytes=1), "READY_MEMBER_MISMATCH"),
    (lambda ready: ready["members"][0].update(bytes=12.0), "READY_MEMBER_MISMATCH"),
    (lambda ready: ready["members"][0].update(sha256=sha(b"x")), "READY_MEMBER_MISMATCH")])
def test_disagreeing_structure_is_refused(receiver, edit, reason):
    """Unknown or missing fields and any inexact member list are refused without aliases."""
    assert_refused(receiver(edit=edit), reason)


@pytest.mark.parametrize("value", [
    1, "2026-12-29", "2026-12-29T00:00:00", "2026-12-29T00:00:00+01:00", "2026-12-9T00:00:00Z", "2026-02-30T00:00:00Z"])
def test_creation_time_must_be_a_utc_timestamp(receiver, value):
    """Other types, partial or local times and impossible dates are refused."""
    assert_refused(receiver(edit=lambda ready: ready.update(created_utc=value)), "READY_CREATED_UTC_MALFORMED")


def test_any_utc_creation_time_is_accepted(receiver):
    """The creation instant is validated, not pinned."""
    code, _, _ = receiver(edit=lambda ready: ready.update(created_utc="2026-12-29T01:20:44Z"))
    assert code == 0


@pytest.mark.parametrize("name, data, reason", [
    (receive.READY, b"private text", "READY_MALFORMED"),
    (receive.READY, b'{"status": 1, "status": 1}', "READY_MALFORMED"),
    (receive.READY, b'{"members": [{"path": "a", "path": "a"}]}', "READY_MALFORMED"),
    (receive.SUMS, b"", "SUMS_MISMATCH")])
def test_malformed_neighbours_are_refused(receiver, name, data, reason):
    """Malformed neighbours yield a fixed reason code and never their content."""
    assert_refused(receiver(files={name: data}), reason)


@pytest.mark.parametrize("mode, occupied", [(0o755, False), (0o700, True)])
def test_unusable_output_is_preserved(receiver, tmp_path, mode, occupied):
    """A shared or occupied output directory is refused without touching it."""
    output = tmp_path / "output"
    output.chmod(mode)
    if occupied:
        (output / "earlier").write_bytes(b"kept")
    code, report, _ = receiver()
    assert (code, report["reason"]) == (4, "OUTPUT_UNUSABLE")
    assert [path.name for path in output.iterdir()] == ["earlier"] * occupied


def test_interrupted_publication_leaves_no_output(receiver, monkeypatch):
    """A failure at the last step removes the read-only staging tree."""
    def refuse(*_):
        raise OSError("private path")

    monkeypatch.setattr(receive.os, "rename", refuse)
    assert_refused(receiver(), "UNEXPECTED_FAILURE")

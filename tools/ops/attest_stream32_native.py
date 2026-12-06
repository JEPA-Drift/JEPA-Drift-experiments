import argparse
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
if __package__ in {None, ""}:
    sys.path.insert(0, str(ROOT))

from experiments import pca_info_online_native as native
from tools.ops import audit_stream32_native as audit


AUTHORITY = ROOT / "prompts/ADDENDUM-stream-32-native-fit2-admission-20261205.md"
EVIDENCE = ROOT / "logs/stream-32-native/a2/b11-qualification.cAcrc8AQ"
FIT2 = tuple(ROOT / "logs/stream-32-native/a2" / name for name in (
    "b10-fit2-t15-93ffdf7d-5b10-432c-9717-decc01455df5", "b10-fit2-t10-305294ef-1de5-41e1-9552-69f13e050082",
))
PROBE_PINS = ("25a7e5881d6c6a6b7cb328dae7c31ae50c9800e5b78bbe16d3ec2fced2f2cd63",
              "b3bca4ad58464c02c3af4e59798afce43c5c836b41a127fb5fbc629e9da1e088")
B11_PIN = "e8899dba1a49ba5213cbd99cce44e4814ac231a2b1e913c7f3cbac89c704cf4d"


def _read(path):
    return audit._read_regular(path, limit=audit._MAX_AUDIT_RECORD)


def _verify_member(seal, path, *, relative=None):
    label = str(path if relative is None else relative)
    rows = [line.partition("  ")[0] for line in seal.decode("utf-8").splitlines() if line.endswith("  " + label)]
    audit._require(len(rows) == 1, "A2_SOURCE_GATE", f"expected exactly one sealed entry for {label}")
    payload = _read(path)
    audit._pin(payload, rows[0], "A2_SOURCE_GATE")
    return payload


def _verify_gate(guard_pin):
    audit._pin(_read(AUTHORITY), native._A2_SOURCE_AUTHORITY, "A2_SOURCE_AUTHORITY")
    fixture_seal = _read(EVIDENCE / "B11_FIXTURE_SEAL.sha256")
    audit._pin(fixture_seal, B11_PIN, "B11_FIXTURE_SEAL")
    final = audit._document(_verify_member(fixture_seal, EVIDENCE / "final_seal.json"), "A2_SOURCE_GATE")
    preparation = audit._document(_verify_member(fixture_seal, EVIDENCE / "pre_eval_input.json"), "A2_SOURCE_GATE")
    pre_eval = _verify_member(fixture_seal, EVIDENCE / "pre_eval_seal.json")
    audit._require(final["stage"] == "FINAL" and final["verdict"] == "PASS" and final["pre_eval_sha256"] == audit._sha(pre_eval)
                   and preparation["mode"] == "SYNTHETIC_QUALIFICATION" and preparation["bridge_status"] == "AVAILABLE_FIXTURE"
                   and preparation["source"]["calls"] == 717 and preparation["source"]["bytes"] == 4_667_192,
                   "A2_SOURCE_GATE", "B-11 and C2.1 fixture scope is not attested")
    for trim, path, pin in zip(("T15", "T10"), FIT2, PROBE_PINS, strict=True):
        seal = _read(path / "PROBE_SEAL_FIT2.sha256")
        audit._pin(seal, pin, "FIT2_SEAL")
        raw = _verify_member(seal, path / "qp-raw.json", relative="qp-raw.json")
        audit._pin(raw, preparation["probe_hashes"][trim], "FIT2_FIXTURE_REUSE")
    guard = _read(EVIDENCE / "SOURCE_GUARDS.sha256")
    audit._pin(guard, guard_pin, "A2_SOURCE_GUARDS")
    _verify_member(guard, ROOT / "experiments/pca_info_online_native.py")
    _verify_member(guard, Path(__file__).resolve())
    _verify_member(guard, ROOT / "tests/test_stream32_native_b11.py")
    audit._require(_verify_member(guard, EVIDENCE / "source-green-retry.exit") == b"0\n",
                   "A2_SOURCE_GATE", "source guard tests did not pass")
    return {"fixture_seal_sha256": B11_PIN, "source_guards_sha256": guard_pin,
            "fit2_seal_sha256": dict(zip(("T15", "T10"), PROBE_PINS, strict=True)),
            "source_authority_sha256": native._A2_SOURCE_AUTHORITY}


def _hash_only(source):
    spans = tuple(native._SPAN_ROLES)
    expected = tuple((128 + 8 * (column * 6738 + a), 8 * (b - a))
                     for a, b in spans for column in range(239))
    trace = []
    pread = os.pread

    def bounded_pread(fd, size, offset):
        number = len(trace)
        if fd != source._fd or number >= len(expected) or (offset, size) != expected[number]:
            raise native.NativeSourceError("value read refused before its positioned syscall")
        payload = pread(fd, size, offset)
        trace.append([offset, len(payload)])
        return payload

    os.pread = bounded_pread
    try:
        records = [native.read_span(source, span, "hash_only", native._A2_SOURCE_AUTHORITY) for span in spans]
    finally:
        os.pread = pread
    counters = {"pread_calls": len(trace), "bytes": sum(size for _, size in trace), "extents": trace}
    audit.audit_source_reads((6738, 239), 128, 5031, spans, counters)
    digests = {role: digest for item in records for role, digest in item.role_digests.items()}
    return {"physical_spans": spans, "role_sha256": digests, "pread_calls": counters["pread_calls"],
            "bytes_read": counters["bytes"], "protocol": records[0].protocol, "header_sha256": records[0].header_sha256,
            "calendar_prefix_sha256": source.calendar_sha256, "assets_order_sha256": source.assets_order_sha256,
            "splits_sha256": source.splits_sha256}, counters


def main(argv=None):
    """Attest only the authorized physical pre-2020 spans after the synthetic gates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guard-pin", required=True)
    args = parser.parse_args(argv)
    audit._require(sys.flags.isolated, "A2_SOURCE_GATE", "source attestation requires an isolated interpreter")
    gate = _verify_gate(args.guard_pin)
    output = EVIDENCE / "source-attestation"
    output.mkdir(mode=0o700)
    with native.inspect_a2_hash_source(native._A2_SOURCE_AUTHORITY) as source:
        native.build_calendar(source, {"horizon": 250})
        report, trace = _hash_only(source)
    audit._write_seal(output / "span-read-trace.json", trace)
    audit._write_seal(output / "span-attestation.json", {**report, **gate, "scope": "HASH_ONLY_PRE2020"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import hashlib
import json
import os
from pathlib import Path
import shutil

import pytest


def test_b11_pre_eval_seal_binds_exact_preparation_bytes(tmp_path):
    from tools.ops import qualify_stream32_native as qualification

    preparation = {"synthetic": True, "threshold": 0.125}
    (tmp_path / "pre_eval_input.json").write_text(json.dumps(preparation))
    with pytest.raises(ValueError, match="PRE_EVAL"):
        qualification.require_pre_eval(tmp_path)
    report = qualification.pre_eval_record(tmp_path)
    (tmp_path / "pre_eval_seal.json").write_text(json.dumps(report))
    assert qualification.require_pre_eval(tmp_path) == preparation
    (tmp_path / "pre_eval_input.json").write_text(json.dumps({**preparation, "threshold": 0.25}))
    with pytest.raises(ValueError, match="PRE_EVAL"):
        qualification.require_pre_eval(tmp_path)


def test_hash_only_source_requires_authority_and_keeps_fixture_and_source_tokens_distinct(tmp_path, monkeypatch):
    from experiments import pca_info_online_native as native
    from tools.ops import attest_stream32_native as attestation, qualify_stream32_native as qualification

    monkeypatch.setattr(native, "_A2_SOURCE_DIR", tmp_path)
    with pytest.raises(native.NativeSourceError, match="authority"):
        native.inspect_a2_hash_source("foreign")
    if os.environ.get("VI2_PHASE") == "b12":
        fixture = Path(__file__).resolve().parents[1] / "logs/stream-32-native/vi2-fixture-20261205"
        for name in qualification.SOURCE_FILES:
            shutil.copyfile(fixture / name, tmp_path / name)
    else:
        qualification._write_source(tmp_path)
    hashes = tuple(hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
                   for name in ("assets.json", "splits.yaml"))
    monkeypatch.setattr(native, "_A2_SOURCE_METADATA", hashes)
    with native.inspect_a2_hash_source(native._A2_SOURCE_AUTHORITY) as source:
        with pytest.raises(native.NativeSourceError, match="authority"):
            native.read_span(source, (1821, 2571), "hash_only", native._A2_AUTHORITY)
        with pytest.raises(native.NativeSourceError, match="authority"):
            native.read_span(source, (1821, 2571), "values", native._A2_SOURCE_AUTHORITY)
        report, trace = attestation._hash_only(source)
    assert report["pread_calls"] == 717
    assert report["bytes_read"] == 4_667_192
    assert trace["extents"] == [[128 + 8 * (column * 6738 + a), 8 * (b - a)]
                                for a, b in native._SPAN_ROLES for column in range(239)]

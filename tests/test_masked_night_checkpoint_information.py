"""Focused CK2 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io
import shutil

import pandas as pd
import pytest

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1

CELL = d0.LINEAR_SHARED


def _main(root, output="ck2.csv", cell=CELL):
    return ck2.main(["--cell", cell, "--device", "cpu", "--smoke",
                     "--ck1-csv", str(root / "ck1.csv"),
                     "--ck1-checkpoint-dir", str(root / "ck1"),
                     "--output", str(root / output)])


def _read(path):
    return pd.read_csv(path, float_precision="round_trip")


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root, printed = tmp_path_factory.mktemp("ck2"), io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        # ponytail: eight updates may leave a score under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        assert ck.main(["--cell", CELL, "--device", "cpu", "--smoke",
                        "--output", str(root / "ck1.csv"),
                        "--heldout", str(root / "heldout.csv"),
                        "--checkpoint-dir", str(root / "ck1")]) == 0
        table, results, manifest = e0.run_cell(CELL, e0.SMOKE, device="cpu")
    e0.publish(table, root / "e0.csv", checkpoint_dir=root / "e0", results=results,
               manifest=manifest)
    with contextlib.redirect_stdout(printed):
        assert _main(root) == 0
    return root, printed.getvalue()


def test_smoke_reports_every_encoder_and_pair(smoke):
    root, printed = smoke
    data = (root / "ck2.csv").read_bytes()
    result, source = _read(root / "ck2.csv"), _read(root / "ck1.csv")
    assert f"csv_sha256={hashlib.sha256(data).hexdigest()}" in printed
    assert tuple(result) == ck2.COLUMNS and set(result["status"]) == {e0.COMPLETE}
    assert result["record"].value_counts().to_dict() == {
        i0.CONTROL: 2, i0.ARM: 9, i0.CONTRAST: 6}
    key = ["checkpoint", "arm"]
    arms = result[result["record"] == i0.ARM].set_index(key)
    states = source.set_index(key)["state_sha256"]
    assert arms["state_sha256"].to_dict() == states.to_dict()
    contrasts = result[result["record"] == i0.CONTRAST]
    names = [*key, "reference_checkpoint", "reference_arm", "delta"]
    rows = list(contrasts[names].itertuples(index=False, name=None))
    assert [((a, b), (c, d)) for a, b, c, d, _ in rows] == list(ck.PAIRS)
    score = arms["explained_score"]
    for a, b, c, d, delta in rows:
        assert delta == pytest.approx(score[a, b] - score[c, d], abs=1e-12)
    assert result[["explained_score_se", "delta_se"]][2:].isna().all(axis=None)
    with pytest.raises(FileExistsError):
        _main(root)
    assert (root / "ck2.csv").read_bytes() == data


def test_identical_encoders_reproduce_the_i0_rows(smoke):
    root = smoke[0]
    assert i0.main(["--cell", CELL, "--device", "cpu", "--smoke",
                    "--e0-csv", str(root / "e0.csv"),
                    "--e0-checkpoint-dir", str(root / "e0"),
                    "--output", str(root / "i0.csv")]) == 0
    names = [name for name in i0.COLUMNS if name in ck2.COLUMNS and name != "setup_sha256"]
    expected, found = _read(root / "i0.csv"), _read(root / "ck2.csv")
    expected = expected[expected["record"] != i0.CONTRAST]
    found = found[(found["record"] != i0.CONTRAST) & (found["checkpoint"] != ck.FINAL_EPOCH)]
    assert len(found) == 2 + len(e0.ARMS)
    pd.testing.assert_frame_equal(
        found[names].reset_index(drop=True), expected[names].reset_index(drop=True),
        rtol=1e-9, atol=1e-12)


@pytest.mark.parametrize("name, message", [
    ("ck1.csv", "CK1 manifest"), ("ck1/FINAL_EPOCH/JEPA.pt", "manifest digest")])
def test_tampered_inputs_are_refused(smoke, name, message, tmp_path):
    root = tmp_path / "copy"
    shutil.copytree(smoke[0], root)
    with open(root / name, "ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match=message):
        _main(root, "refused.csv")
    assert not (root / "refused.csv").exists()


def test_another_cell_is_refused(smoke):
    with pytest.raises(ValueError, match="CK1 table cell"):
        _main(smoke[0], "refused.csv", d0.NONLINEAR_SHARED)
    assert not (smoke[0] / "refused.csv").exists()

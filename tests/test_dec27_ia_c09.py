"""Checks of the BRIDGE_V1 toy fixture as a peer reads it back, without assets."""
import hashlib
import json
import runpy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c09 as toy

DIRECT_SCORES = runpy.run_path(str(Path(__file__).with_name("test_bridge_scores.py")))["direct_scores"]
KEYS = ["source", "base", "sign", "tick"]
METRICS = ["identity", "diagonal", "full"]
FULL_LENGTH, FULL_GAIN = 2048 / 2017, 1 - 6 * 2017 / (64 * 2048)
EXPECTED = {
    0: dict.fromkeys(METRICS, 1015 / 2048),
    1: {"identity": 32 ** 0.5 - 0.5, "diagonal": (2048 / 253) ** 0.5 - 0.5,
        "full": FULL_LENGTH * FULL_GAIN * (1 - FULL_GAIN / 2)},
}


def read_files(out):
    """Return the bytes of every published file by name."""
    return {path.name: path.read_bytes() for path in out.iterdir()}


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    """Publish the fixture once through the CLI entry point."""
    path = tmp_path_factory.mktemp("c09") / "toy"
    toy.main(["--out", str(path)])
    return path


@pytest.fixture(scope="module")
def peer(out):
    """Return the manifest and both tables parsed with the declared dtypes."""
    manifest = json.loads((out / "manifest.json").read_text())
    inputs, scores = (pd.read_csv(out / name, dtype=manifest["files"][name]["dtypes"], float_precision="round_trip")
                      for name in ("inputs.csv", "scores.csv"))
    return manifest, inputs, scores


def test_artifacts_are_deterministic_small_and_hashed(out, peer, tmp_path, capsys):
    """A second run gives the same three files, whose sizes and digests match the manifest and the printout."""
    files, manifest = read_files(out), peer[0]
    toy.main(["--out", str(tmp_path / "again")])
    printed = dict(reversed(line.split()) for line in capsys.readouterr().out.splitlines())
    assert read_files(tmp_path / "again") == files
    assert set(files) == {"inputs.csv", "scores.csv", "manifest.json"}
    assert sum(map(len, files.values())) <= 65536
    assert printed == {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    assert set(manifest["files"]) == {"inputs.csv", "scores.csv"}
    for name, entry in manifest["files"].items():
        assert (entry["bytes"], entry["sha256"]) == (len(files[name]), printed[name])
    root = Path(__file__).resolve().parents[1]
    for source in (manifest["generator"], manifest["scorer_pin"]):
        assert hashlib.sha256((root / source["path"]).read_bytes()).hexdigest() == source["sha256"]


def test_existing_output_is_preserved(out):
    """Publishing into an existing directory fails and leaves its files unchanged."""
    before = read_files(out)
    with pytest.raises(FileExistsError):
        toy.main(["--out", str(out)])
    assert read_files(out) == before


@pytest.mark.parametrize("name, value, error", [("SIZE_CAP", 1024, ValueError), ("SCORER_SHA256", "0", RuntimeError)])
def test_refused_fixture_writes_nothing(monkeypatch, tmp_path, name, value, error):
    """An exceeded cap or an unpinned scorer fails before the output directory exists."""
    monkeypatch.setattr(toy, name, value)
    with pytest.raises(error):
        toy.main(["--out", str(tmp_path / "refused")])
    assert not (tmp_path / "refused").exists()


def test_rows_are_ordered_and_aligned(peer):
    """Inputs and scores share ordered source, base, sign and tick keys with the metrics nested in each tick."""
    manifest, inputs, scores = peer
    keys = [(manifest["source"], base, 1, tick) for base in (0, 1) for tick in range(1, 73)]
    assert manifest["codes"]["shape"] == [2, 72, 8]
    assert list(inputs.columns) == KEYS + [f"code_{axis}" for axis in range(8)]
    assert list(scores.columns) == KEYS + ["metric", "score", "valid"]
    assert list(inputs[KEYS].itertuples(index=False, name=None)) == keys
    expected = [(*key, metric) for key in keys for metric in METRICS]
    assert list(scores[KEYS + ["metric"]].itertuples(index=False, name=None)) == expected


def test_first_valid_tick_is_day_sixty_five(peer):
    """Days 1 to 64 keep zero scores with false validity and every later day is valid and positive."""
    manifest, _, scores = peer
    assert manifest["validity"]["first_valid_tick"] == 65
    assert scores["valid"].dtype == np.bool_
    np.testing.assert_array_equal(scores["valid"], scores["tick"] >= 65)
    np.testing.assert_array_equal(scores["score"] > 0.0, scores["valid"])


def test_day_sixty_five_matches_closed_forms(peer):
    """Metrics agree on the identity path and give three separated closed-form readings on the other."""
    manifest, _, scores = peer
    for witness in manifest["witnesses"]:
        rows = scores[(scores["base"] == witness["base"]) & (scores["tick"] == 65)]
        observed = dict(zip(rows["metric"], rows["score"]))
        assert observed == pytest.approx(EXPECTED[witness["base"]], rel=1e-10)
        assert witness["scores"] == pytest.approx(EXPECTED[witness["base"]], rel=1e-12)
    paths = scores["score"].to_numpy().reshape(2, 72, 3)
    np.testing.assert_allclose(paths[0], paths[0][:, [0, 0, 0]], rtol=1e-12, atol=1e-12)
    assert (np.diff(paths[1, 64]) < -1.0).all()


def test_published_codes_match_direct_reference(peer):
    """The C02 direct reference reproduces every published score from the published codes and normalizer."""
    manifest, inputs, scores = peer
    centre, scale = (np.array(manifest["normalizer"][name]) for name in ("centre", "scale"))
    codes = inputs.filter(like="code_").to_numpy().reshape(manifest["codes"]["shape"])
    with np.errstate(divide="ignore"):
        expected = np.stack([[DIRECT_SCORES(path, metric) for metric in METRICS] for path in (codes - centre) / scale])
    observed = scores["score"].to_numpy().reshape(2, 72, 3).transpose(0, 2, 1)
    np.testing.assert_allclose(observed, expected, **manifest["comparison"])

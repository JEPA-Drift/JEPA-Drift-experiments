"""Publish the deterministic BRIDGE_V1 toy fixture: raw synthetic codes, their LR-JS scores and a manifest."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.monitors import bridge_scores
from jepadrift.pipelines import save_fair_csv

SOURCE_ID = "IA_C09_SYNTHETIC_TOY"
ROLE_ID = "TOY_FIXTURE"
DIM, TICKS, SIGN = 8, 72, 1
CENTRE = np.arange(DIM) / 4.0 - 1.0
SCALE = np.tile([0.5, 1.0, 2.0, 4.0], 2)
SCORER_SHA256 = "7d475e2c2cb98171ff97802d94ba1afb29e6bd14180ed9a5ad8879599f1224f1"
SIZE_CAP = 64 * 1024
WITNESSES = (
    ("IDENTITY_COVARIANCE", {"identity": 1.0, "diagonal": 1.0, "full": 1.0}),
    ("NONIDENTITY_COVARIANCE", {"identity": 32.0, "diagonal": 2048.0 / 253.0, "full": 2048.0 / 2017.0}),
)
KEY_DTYPES = {"source": "str", "base": "int64", "sign": "int64", "tick": "int64"}
DTYPES = {
    "inputs.csv": {**KEY_DTYPES, **{f"code_{axis}": "float64" for axis in range(DIM)}},
    "scores.csv": {**KEY_DTYPES, "metric": "str", "score": "float64", "valid": "bool"},
}


def toy_codes():
    """Return raw (base, tick, dim) codes of a periodic Hadamard path and a constant path of normalized twos."""
    pair = np.array([[1.0, 1.0], [1.0, -1.0]])
    periodic = np.tile(np.kron(np.kron(pair, pair), pair), (TICKS // DIM, 1))
    return CENTRE + SCALE * np.stack([periodic, np.full((TICKS, DIM), 2.0)])


def toy_frames():
    """Return the input and score tables ordered by source, base, sign, one-based tick and metric."""
    codes, paths = toy_codes(), len(WITNESSES)
    keys = pd.DataFrame({"source": SOURCE_ID, "base": np.repeat(np.arange(paths), TICKS), "sign": SIGN,
                         "tick": np.tile(np.arange(1, TICKS + 1), paths)})
    inputs = keys.assign(**{f"code_{axis}": codes[:, :, axis].ravel() for axis in range(DIM)})
    arms = [bridge_scores.lr_js_scores(codes, centre=CENTRE, scale=SCALE, metric=metric)
            for metric in bridge_scores.METRICS]
    values, valid = (np.stack(arrays, axis=-1).ravel() for arrays in zip(*arms))
    scores = keys.loc[keys.index.repeat(len(arms))].reset_index(drop=True)
    scores = scores.assign(metric=np.tile(bridge_scores.METRICS, len(keys)), score=values, valid=valid)
    return inputs, scores


def day_65_score(length):
    """Return the closed-form day-65 score of a toy path whose past mean has this squared length in the metric."""
    factor = min(1.0 - (DIM - 2) / (bridge_scores.MEMORY * length), 1.0 / math.sqrt(length))
    return length * factor * (1.0 - factor / 2.0)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _csv_bytes(frame):
    buffer = io.StringIO()
    save_fair_csv(frame, buffer)
    return buffer.getvalue().encode()


def _manifest(tables):
    return {
        "schema": "BRIDGE_V1_TOY_FIXTURE",
        "source": SOURCE_ID,
        "role": ROLE_ID,
        "generator": {"path": "experiments/dec27_ia_c09.py", "sha256": _digest(Path(__file__).read_bytes())},
        "scorer_pin": {"path": "jepadrift/monitors/bridge_scores.py", "sha256": SCORER_SHA256},
        "row_order": [*KEY_DTYPES, "metric"],
        "codes": {"axes": ["base", "tick", "dim"], "shape": [len(WITNESSES), TICKS, DIM], "dtype": "float64",
                  "values": "RAW", "signs": [SIGN], "signed_pairing": "NONE"},
        "normalizer": {"rule": "(code - centre) / scale", "origin": "ANALYTIC_FROZEN", "dtype": "float64",
                       "centre": CENTRE.tolist(), "scale": SCALE.tolist()},
        "metrics": list(bridge_scores.METRICS),
        "validity": {"first_tick": 1, "first_valid_tick": bridge_scores.SCORE_START, "invalid_score": 0.0},
        "access": {"mode": "CUTOFF_FREE", "cutoff": None},
        "comparison": {"rtol": 1e-10, "atol": 1e-10},
        "witnesses": [{"base": base, "kind": kind, "tick": bridge_scores.SCORE_START,
                       "scores": {metric: day_65_score(length) for metric, length in lengths.items()}}
                      for base, (kind, lengths) in enumerate(WITNESSES)],
        "files": {name: {"bytes": len(data), "sha256": _digest(data), "dtypes": DTYPES[name]}
                  for name, data in tables.items()},
    }


def render_artifacts():
    """Return the three public files as bytes by name, refusing an unpinned scorer or a total above the size cap."""
    if _digest(Path(bridge_scores.__file__).read_bytes()) != SCORER_SHA256:
        raise RuntimeError("bridge_scores.py does not match its pinned SHA-256")
    inputs, scores = toy_frames()
    artifacts = {"inputs.csv": _csv_bytes(inputs), "scores.csv": _csv_bytes(scores)}
    manifest = json.dumps(_manifest(artifacts), indent=2, allow_nan=False) + "\n"
    artifacts["manifest.json"] = manifest.encode()
    total = sum(map(len, artifacts.values()))
    if total > SIZE_CAP:
        raise ValueError(f"toy fixture takes {total} bytes, above the cap of {SIZE_CAP}")
    return artifacts


def main(argv=None):
    """Write the toy fixture into a new directory and print the SHA-256 of each file."""
    parser = argparse.ArgumentParser(description="Publish the synthetic BRIDGE_V1 toy fixture.")
    parser.add_argument("--out", type=Path, required=True, help="output directory, which must not exist")
    args = parser.parse_args(argv)
    artifacts = render_artifacts()
    args.out.mkdir(parents=True)
    for name, data in artifacts.items():
        (args.out / name).write_bytes(data)
        print(f"{_digest(data)}  {name}")


if __name__ == "__main__":
    main()

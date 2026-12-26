"""L24 frozen synthetic view interface: the four L4-RISK views as validated local callables.

CLI: python -m experiments.dec26_l4_l24 --source-csv CSV --checkpoint-dir DIR --device cuda:0
     --output CSV
Exit status is 0 for a published table of four qualified views. A lineage, role or probe failure
raises and publishes nothing. Nothing is trained, selected, calibrated or overwritten.

Entry point: load_views(source_csv, directory, device=DEVICE) -> {arm: FrozenView}. The arms are
JEPA, RECONSTRUCTION and SHUFFLED_JEPA, each TOKEN_PCA at width 8, and PCA at width 8 of the
inputs, all on world 101 and initialization 0. L12 first verifies the exact L05 table, the L13
manifest and every state, normalizer and projection against regenerated PRETRAIN rows.

Call: view(rows) maps raw observations, a finite float64 array (n, 64) with n >= 1, to finite
float64 codes (n, 8) in row order. A code reads its own full row and the frozen fit only, so it
is available with that row. NaN is refused, not read as missing. A view takes no label,
threshold, history or target, and keeps no state between calls.

Numerics: batches of one shape give identical codes for identical rows. Another batch shape may
change the rounding, so a consumer should calibrate and score with one shape.

Consumer: codes are not scores, and their units differ between arms. A score reference must be
specific to its source view or predictable, that is, fixed before the scored row. Scoring and
calibration stay with the consumer. The interface is synthetic and for local use.

Probes: three fresh DIAG batches. The current row is the last one before the cut. future_change
replaces all rows after the cut and compares the codes through it. other_rows_change replaces
all rows but the current one. row_alone_change sends the current row by itself.
current_response replaces only the current row and must move its code. Values are the largest
absolute code change over the largest absolute code of the base batch. They check this deployed
transform path. They are no null calibration and no proof for another implementation.

Table: one row per view. TOKEN_PCA needs a neural checkpoint and a PRETRAIN readout fit. PCA is
fitted on PRETRAIN and needs neither. Its state_sha256 covers mean, gain and loadings, so its
normalizer, readout and initial encoder digests are empty.
"""
import argparse
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Callable, Mapping

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import DIAG, OBS_DIM, PRETRAIN, make_world, sample_rows
from experiments.masked_night_train import resolve_device

PRIMARY, WIDTH = risk.PRIMARY, risk.WIDTH
PROBE_ROWS, PROBE_CUT, PROBE_REPLICATES = 16, 8, (2400000, 2400001, 2400002)
SAME_SHAPE_RTOL, CROSS_SHAPE_RTOL = 0.0, 1e-4
PASS, NOT_APPLICABLE, CONSUMER = "PASS", "NOT_APPLICABLE", "CONSUMER"
INTERFACE = {
    "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": l03.PILOT_MECHANISTIC,
    "design": "FROZEN_VIEW_INTERFACE", "use": "SYNTHETIC_LOCAL_ONLY",
    "input": "FULL_RAW_CURRENT_ROW", "input_dtype": "float64", "input_dim": OBS_DIM,
    "availability": "WITH_CURRENT_ROW", "lookback_rows": 0, "lookahead_rows": 0,
    "score_treatment": "SOURCE_SPECIFIC_OR_PREDICTABLE", "scoring": CONSUMER,
    "calibration": CONSUMER}
PROBE = {
    "probe_scope": "DEPLOYED_TRANSFORM_PATH", "probe_role": DIAG,
    "probe_first_replicate": PROBE_REPLICATES[0], "probe_batches": len(PROBE_REPLICATES),
    "probe_rows": PROBE_ROWS, "probe_cut": PROBE_CUT, "same_shape_rtol": SAME_SHAPE_RTOL,
    "cross_shape_rtol": CROSS_SHAPE_RTOL}
MEASURES = ("future_change", "other_rows_change", "row_alone_change", "current_response")
DIGESTS = {l12.TOKEN: ("state_sha256", "normalizer_sha256", "readout_sha256"),
           l12.DIRECT: ("state_sha256",)}
COLUMNS = (
    *INTERFACE, "profile", "cell", "seed", "world_id", "init_id", "device", "arm", "control",
    "readout", "width", "rank", "encoder_fit_role", "readout_fit_role", "n_pretrain",
    "n_pre_dev", "needs_checkpoint", "needs_readout_fit", "checkpoint_rule", "checkpoint_epoch",
    "updates", "budget_updates", "state_sha256", "normalizer_sha256", "readout_sha256",
    "initial_encoder_sha256", "fitted_pretrain_sha256", "pretrain_sha256", "pre_dev_sha256",
    "recipe_sha256", "source_csv_sha256", "manifest_sha256", *PROBE, *MEASURES, "probe_status")


def _check(name, array, width):
    """The array, if it is a plain, nonempty and finite float64 matrix with width columns."""
    if type(array) is not np.ndarray or array.dtype != np.float64:
        raise ValueError(f"{name} must be a plain float64 NumPy array")
    if array.ndim != 2 or len(array) == 0 or array.shape[1] != width:
        raise ValueError(f"{name} must have shape (n, {width}), n >= 1, got {array.shape}")
    if not np.isfinite(array).all():
        raise ValueError(f"{name} must be finite")
    return array


@dataclass(frozen=True, eq=False)
class FrozenView:
    """One verified view: read-only metadata and a call from rows (n, 64) to codes (n, 8)."""
    fields: Mapping
    _encode: Callable = field(repr=False)
    _project: Callable = field(repr=False)

    def __call__(self, rows):
        """Codes of raw rows in row order, each from its own row only."""
        rows = np.array(_check("rows", rows, OBS_DIM), order="C")
        codes = _check("codes", self._project(self._encode(rows)), WIDTH)
        l12._match("number of codes", len(codes), len(rows))
        return codes


def _check_fit(key, fields):
    """Raise unless the frozen fields name this view, its PRETRAIN fits and its digests."""
    readout, arm, width = key
    found = tuple(fields.get(name) for name in ("readout", "arm", "width", "rank"))
    l12._match(f"{arm} view", found, (*key, width))
    expected = PRETRAIN, PRETRAIN if readout == l12.TOKEN else l03.NOT_FITTED
    found = fields.get("encoder_fit_role"), fields.get("readout_fit_role")
    l12._match(f"{arm} fit roles", found, expected)
    missing = [name for name in DIGESTS[readout] if not fields.get(name)]
    l12._match(f"{arm} missing digests", missing, [])


def load_views(source_csv, directory, *, device):
    """{arm: FrozenView} of the four verified views; any lineage mismatch raises ValueError."""
    device = resolve_device(device)
    l12._match("device", str(device), PRIMARY.device)
    families, provenance = l12.freeze_families(PRIMARY, source_csv, directory, device)
    found = {key: (family, view) for family in families for key, view in family.views.items()
             if key in risk.VIEWS}
    l12._match("frozen views", sorted(found), sorted(risk.VIEWS))
    views = {}
    for key in risk.VIEWS:
        (family, view), neural = found[key], key[0] == l12.TOKEN
        _check_fit(key, view.fields)
        fields = {**provenance, **view.fields, "needs_checkpoint": neural,
                  "needs_readout_fit": neural,
                  "checkpoint_rule": PROTOCOL.checkpoint_rule if neural else NOT_APPLICABLE}
        views[key[1]] = FrozenView(MappingProxyType(fields), family.encode, view.project)
    return views


def draw_probe(world):
    """Fresh DIAG rows (3, 16, 64): the base batch and two batches of replacement rows."""
    batches = np.stack([sample_rows(world, DIAG, PROBE_ROWS, replicate=replicate)
                        for replicate in PROBE_REPLICATES])
    distinct = len(np.unique(batches.reshape(-1, OBS_DIM), axis=0))
    l12._match("number of distinct probe rows", distinct, len(batches) * PROBE_ROWS)
    return batches


def probe(view, batches):
    """The four relative code changes of one view, and PASS or the names of failed probes."""
    (base, other, response), at = batches, PROBE_CUT - 1
    future, others, changed = base.copy(), other.copy(), base.copy()
    future[PROBE_CUT:], others[at], changed[at] = other[PROBE_CUT:], base[at], response[at]
    codes = view(base)
    changes = (view(future)[:PROBE_CUT] - codes[:PROBE_CUT], view(others)[at] - codes[at],
               view(base[at:PROBE_CUT])[0] - codes[at], view(changed)[at] - codes[at])
    scale = np.abs(codes).max() or 1.0
    measured = [float(np.abs(change).max() / scale) for change in changes]
    passed = (measured[0] <= SAME_SHAPE_RTOL, measured[1] <= SAME_SHAPE_RTOL,
              measured[2] <= CROSS_SHAPE_RTOL, measured[3] > CROSS_SHAPE_RTOL)
    failed = [name for name, valid in zip(MEASURES, passed) if not valid]
    status = f"FAILED:{'+'.join(failed)}" if failed else PASS
    return {**dict(zip(MEASURES, measured)), "probe_status": status}


def run(source_csv, directory, *, device):
    """Metadata table of the four views; a view that fails a causal probe raises ValueError."""
    views = load_views(source_csv, directory, device=device)
    batches, rows = draw_probe(make_world(e0.SEED, PRIMARY.screen.profile.world_id)), []
    for arm, view in views.items():
        measured = probe(view, batches)
        if measured["probe_status"] != PASS:
            raise ValueError(f"{arm} failed its causal probe: {measured}")
        rows.append({**INTERFACE, **view.fields, **PROBE, **measured})
    return pd.DataFrame(rows, columns=list(COLUMNS))


def main(argv=None):
    """Publish the metadata table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L24 frozen synthetic view interface")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the manifest and the fitted states")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new metadata CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table = run(args.source_csv, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

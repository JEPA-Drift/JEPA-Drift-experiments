import argparse
import json
import os
import tempfile
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser(description="Inventory pre-2020 D1 exposure.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    from experiments.pca_ia_matched_transfer import _public_d1_inputs

    panel = Path("data/derived/d1_etf4")
    values, bounds, _ = _public_d1_inputs(panel)
    dates = np.load(panel / "dates.npy", mmap_mode="r")[:len(values)]
    if not len(dates) or np.isnat(dates).any() or dates[-1] >= np.datetime64("2020-01-01"):
        raise ValueError("Invalid pre-2020 D1 calendar")
    roles = []
    for index, role in enumerate(("FIT", "CAL", "HOLD", "ALT")):
        embargo = 0 if index == 0 else 65
        start, stop = int(bounds[index]) + embargo, int(bounds[index + 1])
        segment = dates[start:stop]
        complete = np.isfinite(values[start:stop]).all(axis=1)
        cuts = np.flatnonzero(np.diff(np.r_[False, complete, False]))
        lengths = cuts[1::2] - cuts[::2]
        roles.append({
            "role": role,
            "first_day": str(segment[0]) if len(segment) else None,
            "last_day": str(segment[-1]) if len(segment) else None,
            "embargo_sessions": embargo,
            "sessions": len(segment),
            "complete_observations": int(complete.sum()),
            "disjoint_epoch_375": int((lengths // 375).sum()),
            "candidate_epoch_375": int(np.maximum(lengths - 374, 0).sum()),
        })
    result = {
        "source": "D1 ETF-4 public",
        "date_ceiling": "2019-12-31",
        "calendar": "pca_ia_matched_transfer._public_d1_inputs",
        "native_null": "UNIDENTIFIED",
        "diagnostic_windows_scored": 0,
        "roles": roles,
    }
    with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(handle.name, args.output)


if __name__ == "__main__":
    main()

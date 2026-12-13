import hashlib
import io
import math
import os
import re
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import jr_gaussian_eval as ev
from experiments import jr_gaussian_state as st
from experiments import pca_info_online as pio
from jepadrift.pipelines import save_fair_csv
from tools.ops import jr_audit

COMMON = ("design_id", "fit_id", "network_seed", "recipe", "role", "checkpoint_id", "readout_id",
          "calibration_id", "phase_id")
LONG = ("epoch", "metric", "view", "component", "coord")
VALUES = ("value", "status", "n_days", "n_tokens")
REPR = ("representation", "view", "variant", "metric", "coord")
REPR_VALUES = ("value", "status", "n_days", "effective_dim")
NULL_STATUS = ("null_qualification",)
TABLES = {
    "training_metrics.csv": (LONG, VALUES),
    "target_diagnostics.csv": (LONG, VALUES),
    "gradient_diagnostics.csv": (LONG + ("step", "block", "term"), VALUES),
    "representation_diagnostics.csv": (REPR, REPR_VALUES),
    "readout_comparisons.csv": (REPR + ("family", "left_cell", "right_cell"), REPR_VALUES + ("n_paths",)),
    "probe_metrics.csv": (("probe", "target", "baseline", "metric", "coord"), ("n_days", "value", "lo", "hi", "status")),
    "shift_sensitivity.csv": (("family", "direction_id", "scale", "kind", "metric"), ("value", "status", "rank")),
    "health_gates.csv": (("gate", "epoch", "metric"), ("threshold", "value", "status", "reason")),
    "candidate_selection.csv": (("selection_stage", "candidate"), ("score", "order", "chosen", "status", "reason")),
    "calibration.csv": (("cell",), ("n", "r", "order_index", "order_stat", "threshold", "status", "maxima_sha256")),
    "null_plan.csv": (("n_candidate",), ("k_ok_left", "k_ok_right", "k_fail_left", "k_fail_right", "p_left",
                                         "p_right", "diff", "q_upper", "power_left", "power_right", "power_tost",
                                         "n_hold", "status", "rule_sha256")),
    "null_checks.csv": (("cell",), ("n", "k", "fpr", "cp_lo", "cp_hi", "limit", "status")),
    "null_pairs.csv": (("left_cell", "right_cell", "left_calibration_id", "right_calibration_id"),
                       ("n", "b10", "b01", "diff", "lo", "hi", "margin", "equiv", "status")),
    "alt_metrics.csv": (("family", "cell"), ("n", "hits", "censored", "rmst", "rate", "status") + NULL_STATUS),
    "alt_contrasts.csv": (("family", "left_cell", "right_cell", "contrast"),
                          ("n", "estimate", "lo", "hi", "decision", "status") + NULL_STATUS),
    "detection_curves.csv": (("family", "cell", "day"), ("n", "cumulative_hits", "rate") + NULL_STATUS),
    "issues.csv": (("stage", "unit", "code"), ("severity", "detail")),
}
INT = frozenset({"network_seed", "epoch", "coord", "n_days", "n_tokens", "step", "block", "effective_dim", "n_paths",
                 "rank", "order", "n", "r", "order_index", "n_candidate", "k_ok_left", "k_ok_right", "k_fail_left",
                 "k_fail_right", "n_hold", "k", "b10", "b01", "hits", "censored", "day", "cumulative_hits"})
FLOAT = frozenset({"value", "lo", "hi", "threshold", "score", "order_stat", "p_left", "p_right", "diff", "q_upper",
                   "power_left", "power_right", "power_tost", "fpr", "cp_lo", "cp_hi", "limit", "margin", "estimate",
                   "rmst", "rate", "scale"})
BOOL = frozenset({"chosen", "equiv"})
OPTIONAL_COMMON = frozenset(COMMON) - {"design_id", "phase_id"}
TEXT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:+=,()<> -]{0,255}")


class QualStage(NamedTuple):
    root_fd: int
    rel: str
    design_id: str


def columns(name):
    """Return canonical FAIR table columns."""
    keys, values = TABLES[name]
    return COMMON + keys + values


def _dtype(col):
    return "Int64" if col in INT else "float64" if col in FLOAT else "boolean" if col in BOOL else "string"


def _cell(col, value):
    if value is None:
        return None
    dtype = _dtype(col)
    if dtype == "Int64" and type(value) is int and -(2**63) <= value < 2**63:
        return value
    if dtype == "float64" and type(value) in (float, int) and not math.isinf(value):
        return float(value)
    if dtype == "boolean" and type(value) is bool:
        return value
    if dtype == "string" and type(value) is str and value != "NaN" and TEXT.fullmatch(value):
        return value
    raise ValueError(f"{col}: invalid {dtype} cell")


def _encode(frame):
    buffer = io.StringIO()
    save_fair_csv(frame, buffer)
    return buffer.getvalue().encode("ascii")


def table_bytes(name, rows):
    """Encode and verify a typed and canonically ordered FAIR CSV."""
    cols = columns(name)
    keys, _ = TABLES[name]
    required = set(cols) - OPTIONAL_COMMON
    clean = []
    for row in rows:
        if not required <= set(row) <= set(cols):
            raise ValueError(f"{name}: invalid column set")
        record = {col: _cell(col, row.get(col)) for col in cols}
        if not st.SHA256.fullmatch(record["design_id"] or "") or not record["phase_id"]:
            raise ValueError(f"{name}: missing design or phase identity")
        if any(record[key] is None or (type(record[key]) is float and math.isnan(record[key])) for key in keys):
            raise ValueError(f"{name}: null key")
        if "status" in record and not record["status"]:
            raise ValueError(f"{name}: explicit status required")
        if "null_qualification" in record and not record["null_qualification"]:
            raise ValueError(f"{name}: explicit null qualification required")
        clean.append(record)

    def sort_key(r):
        return tuple((r[c] is not None, r[c]) for c in COMMON + keys)

    clean.sort(key=sort_key)
    if len({sort_key(row) for row in clean}) != len(clean):
        raise ValueError(f"{name}: duplicate key")
    dtypes = {c: _dtype(c) for c in cols}
    frame = pd.DataFrame({c: pd.Series([r[c] for r in clean], dtype=dtypes[c]) for c in cols}, columns=cols)
    raw = _encode(frame)
    if len(raw) >= st.PUBLISH_CAP:
        raise st.PathRefused(f"{name} reaches the publication cap")
    reread = pd.read_csv(io.BytesIO(raw), float_precision="round_trip", keep_default_na=False,
                         na_values=["NaN"], dtype=dtypes)
    if tuple(reread.columns) != cols or len(reread) != len(clean) or _encode(reread) != raw:
        raise st.StageCorrupt(f"{name}: CSV round trip disagrees")
    return raw


def _crossings(inputs, field):
    raw, horizon = inputs[field], inputs["horizon"]
    if (type(raw) is not list or type(horizon) is not int or horizon < 1
            or any(type(day) is not int or (day != -1 and not 1 <= day <= horizon) for day in raw)):
        raise st.StageCorrupt("invalid first crossing in sealed source partition")
    return np.asarray(raw, dtype=np.int64)


def _paired_crossings(inputs):
    left, right = (_crossings(inputs, key) for key in ("left_first", "right_first"))
    if not len(left) or left.shape != right.shape:
        raise st.StageCorrupt("sealed source pairs are incomplete")
    return left, right


def _recount_values(name, row, inputs):
    if name == "calibration.csv":
        if (inputs["design_id"], inputs["cell"], inputs["readout_id"]) != (row["design_id"], row["cell"], row["readout_id"]):
            raise st.StageCorrupt("sealed source calibration parameters differ")
        result = ev.calibration_record(inputs)
        if row["calibration_id"] != result["calibration_id"]:
            raise st.StageCorrupt("sealed source calibration identity differs")
        return {key: result[key] for key in TABLES[name][1]}
    if name in ("null_checks.csv", "alt_metrics.csv", "detection_curves.csv"):
        first = _crossings(inputs, "first")
        n = len(first)
        if name == "null_checks.csv":
            k = int(np.count_nonzero(first != -1))
            lo, hi, status = ev._cp_status(k, n)
            if status != jr_audit.cp_status_witness(k, n):
                raise st.StageCorrupt("sealed source CP status witness disagrees")
            return {"n": n, "k": k, "fpr": k / n, "cp_lo": lo, "cp_hi": hi,
                    "limit": ev.FPR_LIMIT, "status": status}
        if name == "alt_metrics.csv":
            return {**ev._alt_cell(first, inputs["horizon"]), "null_qualification": inputs["null_qualification"]}
        if not n or not 1 <= row["day"] <= inputs["horizon"]:
            raise st.StageCorrupt("invalid detection curve day in sealed source partition")
        hits = int(np.count_nonzero((first >= 1) & (first <= row["day"])))
        return {"n": n, "cumulative_hits": hits, "rate": hits / n, "null_qualification": inputs["null_qualification"]}
    if name in ("null_pairs.csv", "null_plan.csv", "alt_contrasts.csv"):
        left, right = _paired_crossings(inputs)
        n = len(left)
        a, b = left != -1, right != -1
        b10, b01 = int(np.count_nonzero(a & ~b)), int(np.count_nonzero(b & ~a))
        if name == "null_pairs.csv":
            lo, hi = ev.tango_interval(b10, b01, n, ev.CP_TAIL)
            equiv = -ev.MARGIN < lo <= hi < ev.MARGIN
            if equiv != jr_audit.tango_equiv_witness(b10, b01, n):
                raise st.StageCorrupt("sealed source Tango witness disagrees")
            return {"n": n, "b10": b10, "b01": b01, "diff": (b10 - b01) / n,
                    "lo": lo, "hi": hi, "margin": ev.MARGIN, "equiv": equiv, "status": "COMPUTED"}
        if name == "null_plan.csv":
            candidate = row["n_candidate"]
            if candidate not in ev.GRID:
                raise st.StageCorrupt("sealed source has an invalid HOLD grid candidate")
            q = pio.cp_bounds(b10 + b01, n, ev.CP_TAIL)[1]
            expected = ev._plan_row(candidate, float(a.mean()), float(b.mean()), (b10 - b01) / n, q)
            status, selected = jr_audit.plan_witness(left, right, frozenset(inputs["permissions"]))
            expected.update(status=status, n_hold=selected, rule_sha256=ev.RULE_SHA256)
            return {key: expected[key] for key in TABLES[name][1]}
        if row["contrast"] not in ("RMST_DIFF", "NI_10"):
            raise st.StageCorrupt("unrecognized paired contrast in sealed source")
        ratio = 1.10 if row["contrast"] == "NI_10" else 1.
        t_left, _ = ev._t_h(left, inputs["horizon"])
        t_right, _ = ev._t_h(right, inputs["horizon"])
        diff = t_left - ratio * t_right
        rng = np.random.default_rng(np.random.SeedSequence(inputs["bootstrap_words"]))
        reps = [diff[rng.integers(n, size=n)].mean() for _ in range(10000)]
        lo, hi = (float(np.quantile(reps, quantile, method="inverted_cdf")) for quantile in (.05, .95))
        return {"n": n, "estimate": float(diff.mean()), "lo": lo, "hi": hi,
                "decision": inputs["decision"], "status": inputs["status"], "null_qualification": inputs["null_qualification"]}
    return inputs["observations"]


def _recount(fd, name, rows, audit, sealed):
    sources = audit.get("sources", {}).get(name, [])
    if type(sources) is not list or len(sources) != len(rows):
        raise st.StageCorrupt("export must bind each row to a sealed source")
    keys, values = TABLES[name]
    bindings = {}
    try:
        for item in sources:
            if set(item) != {"key", "path"} or type(item["key"]) is not list:
                raise st.StageCorrupt("sealed source binding schema differs")
            key = st.dumps(item["key"])
            if key in bindings:
                raise st.StageCorrupt("duplicate sealed source key")
            bindings[key] = item["path"]
        for row in rows:
            key = [row.get(column) for column in COMMON + keys]
            path = bindings.pop(st.dumps(key), None)
            entry = sealed.get(path)
            if path == "AUDIT/audit.json" or entry is None or entry["schema"] != f"jr02/recount/{name}/1":
                raise st.StageCorrupt("export row has no matching sealed source schema")
            raw = st.read_regular(fd, path, min(entry["size"], 16 * 2**20))
            if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                raise st.StageCorrupt("sealed source bytes changed during recount")
            source = st.loads(raw)
            if set(source) != {"key", "inputs"} or st.dumps(source["key"]) != st.dumps(key):
                raise st.StageCorrupt("export key differs from the sealed source")
            expected = _recount_values(name, row, source["inputs"])
            if set(expected) != set(values):
                raise st.StageCorrupt("sealed source omits an export value")
            for col in values:
                found, wanted = _cell(col, row[col]), _cell(col, expected[col])
                if type(found) is float and type(wanted) is float:
                    match = math.isclose(found, wanted, rel_tol=1e-12, abs_tol=1e-12)
                else:
                    match = found == wanted
                if not match:
                    raise st.StageCorrupt(f"{name} {col} differs from the sealed source partition")
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        if isinstance(error, st.StageCorrupt):
            raise
        raise st.StageCorrupt("invalid values in sealed export source") from error


def export(stage, guard):
    """Publish verified tables within the attested technical QUAL root."""
    if type(stage) is not QualStage or not st.in_qual(stage.rel):
        raise st.PathRefused("export requires a technical QUAL root")
    guard("EXPORT")
    fd = st.open_qual(stage.root_fd, stage.rel)
    try:
        chain = st.sealed_chain(fd, "JR02", stage.design_id)
        if [phase for phase, _, _ in chain] != list(st.PHASES[:-1]):
            raise st.StageGap("export requires a complete AUDIT parent")
        audit = st.loads(st.read_regular(fd, "AUDIT/audit.json", 16 * 2**20))
        tables = audit["tables"]
        if set(tables) - set(TABLES) or set(audit.get("sources", {})) - set(tables):
            raise st.StageCorrupt("audit declares an unknown table schema")
        sealed = {f"{phase}/{entry['path']}": entry for phase, _, manifest in chain for entry in manifest["files"]}
        payloads, counts = {}, {}
        for name in TABLES:
            rows = tables.get(name, [])
            _recount(fd, name, rows, audit, sealed)
            payloads[name] = (f"jepa_gaussian_repair/csv/{name}", table_bytes(name, rows))
            counts[name] = len(rows)
        guard.reserve("EXPORT", sum(len(data) for _, data in payloads.values()))
        return st.commit_phase(fd, "JR02", "EXPORT", payloads, design_id=stage.design_id, counts=counts,
                               seed_registry_sha256=audit.get("seed_registry_sha256"),
                               upstream={"parent_phase": "AUDIT", "parent_sha256": chain[-1][1]},
                               status="EXPORTED")
    finally:
        os.close(fd)

import io
import tempfile
from collections import Counter
from pathlib import Path

import pandas as pd

from experiments import jepa_gaussian as cli
from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_state as state
from jepadrift import pipelines

AUDIT, PROFILE = "jepa_gaussian/audit/1", "jepa_gaussian/resource_profile/1"
NOT_MEASURED, SMALL = "NOT_MEASURED_IN_THIS_RUN", 64
LONG = ["metric", "coord", "value_type", "value", "value_json"]
CELL = ["family", "group", "cell", "repr_id", "policy_id", "calibration_id"]
PAIR = ["family", "group", "pair", "left_cell", "right_cell"]
TABLES = {
    "training_metrics.csv": ["arm", "checkpoint_sha256", "kind", "epoch", *LONG],
    "representation_diagnostics.csv": ["role", "family", "repr_id", "readout_sha256", *LONG],
    "calibration.csv": ["cell", "repr_id", "policy_id", "calibration_id", "phase_status", "rule", "alpha", "n", "r", "k",
                        "order_index", "order_stat", "h", "extra_json"],
    "null_checks.csv": [*CELL, "hold_status", "n", "k", "fpr", "cp_lo", "cp_hi", "tail", "limit", "status", "extra_json"],
    "null_pairs.csv": [*PAIR, "hold_status", "n", "left_k", "right_k", "b10", "b01", "diff", "tango_lo", "tango_hi", "tail",
                       "extra_json"],
    "alt_metrics.csv": [*CELL, "alt_status", "null_status", "n", "horizon", "hits", "censored", "detection_rate", "rmst",
                        "curve_days", "extra_json"],
    "alt_contrasts.csv": [*PAIR, "alt_status", "null_status", "n", "horizon", "left_rmst", "right_rmst", "mean_diff", "sd_diff",
                          "ci_lo", "ci_hi", "ci_defined", "level", "b10", "b01", "extra_json"],
    "detection_curves.csv": [*CELL, "day", "cumulative_detection_rate"],
    "issues.csv": ["issue_id", "phase", "kind", "status", "reason"],
}
TEXT = {"arm", "checkpoint_sha256", "kind", "metric", "value_type", "value_json", "repr_id", "readout_sha256", "cell",
        "policy_id", "calibration_id", "phase_status", "rule", "family", "group", "pair", "left_cell", "right_cell",
        "hold_status", "status", "alt_status", "null_status", "extra_json", "issue_id", "phase", "reason", "role"}


def _scalar(v):
    return v is None or isinstance(v, (bool, int, float, str))


def _flat(obj, path=""):
    if isinstance(obj, dict) and obj:
        for k in sorted(obj):
            yield from _flat(obj[k], f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list) and obj and len(obj) <= SMALL and all(map(_scalar, obj)):
        for i, v in enumerate(obj):
            yield path, i, v
    else:
        yield path, None, obj


def _long(obj, **base):
    rows = []
    for metric, coord, v in _flat(obj):
        kind = ("null" if v is None else "boolean" if isinstance(v, bool) else "integer" if isinstance(v, int)
                else "number" if isinstance(v, float) else "string" if isinstance(v, str)
                else "empty_list" if v == [] else "empty_object" if v == {} else "json")
        rows.append({**base, "metric": metric, "coord": coord, "value_type": kind,
                     "value": v if kind in ("integer", "number") else None, "value_json": state.canon(v)})
    return rows


def _training(t):
    rows = []
    for arm in cli.ARMS:
        base = {"arm": arm, "checkpoint_sha256": t["checkpoints"][arm]}
        tm = t["training_metrics"].get(arm)
        for epoch in tm["history"]:
            rows += _long({k: v for k, v in epoch.items() if k != "epoch"}, **base, kind="epoch", epoch=epoch["epoch"])
        fit = {k: v for k, v in tm.items() if k != "history"}
        if fit:
            rows += _long(fit, **base, kind="fit", epoch=None)
        for kind in ("control", "run"):
            rows += _long(t[kind + "s"].get(arm), **base, kind=kind, epoch=None)
    return rows + _long({"coupling_readable": t.get("coupling_readable")}, arm="primary_vs_no_coupling",
                        checkpoint_sha256=None, kind="contrast", epoch=None)


def _diagnostics(readout, dev):
    rows = []
    fit = readout.get("readout")
    if not fit:
        return rows
    fit_sha = fit["readout_sha256"]
    for name, metrics in sorted(fit["diagnostics"].items()):
        rows += _long(metrics, role="READOUT_FIT", family=None, repr_id=name, readout_sha256=fit_sha)
    for role, record in sorted(dev.get("roles", {}).items()):
        for group, views in sorted(record.get("diagnostics", {}).get("moments", {}).items()):
            for name, metrics in sorted(views.items()):
                rows += _long(metrics, role=role, family=group if role in state.ALT_ROLES else None,
                              repr_id=name, readout_sha256=fit_sha)
    return rows


def _split(doc, kind):
    reports = doc["reports"]
    if (kind == "NULL" and set(reports) != {"NULL"}) or (kind == "ALT" and not set(reports) <= set(state.FAMILIES)):
        raise state.StageCorrupt(f"invalid {kind} groups in sealed report")
    found = {"cell": [], "pair": []}
    for group, report in sorted(reports.items()):
        if set(report) != {"cells", "pairs"}:
            raise state.StageCorrupt(f"invalid {group} report schema")
        family = group if kind == "ALT" else None
        found["cell"] += [({"family": family, "group": kind, "cell": name}, row)
                          for name, row in sorted(report["cells"].items())]
        found["pair"] += [({"family": family, "group": kind, "pair": name}, row)
                          for name, row in sorted(report["pairs"].items())]
    return found


def _fields(name, lab, leaf, **more):
    cols, row = TABLES[name], {**lab, **more}
    for k, v in leaf.items():
        if k in cols and k not in row:
            row[k] = v if _scalar(v) else state.canon(v)
    row["extra_json"] = state.canon({k: v for k, v in leaf.items() if k not in cols and k != "curve"})
    return row


def _cell(c):
    return dict(zip(("repr_id", "policy_id"), ev.CELLS[c]))


def _pair(p):
    return dict(zip(("left_cell", "right_cell"), ev.PAIRS[p]))


def _tables(docs):
    t, ids = {n: [] for n in TABLES}, docs["CAL"].get("calibration_ids") or {}
    t["training_metrics.csv"] = _training(docs["TRAIN"])
    t["representation_diagnostics.csv"] = _diagnostics(docs["READOUT"], docs["DEV"])
    if docs["CAL"]["status"] == "RANKED":
        t["calibration.csv"] = [_fields("calibration.csv", {"cell": c, **_cell(c)}, v, phase_status="RANKED")
                                for c, v in sorted(docs["CAL"]["calibration"].items())]
    hold, alt = docs["HOLD"], docs["ALT"]
    if hold["status"] in cli.NULL_STATES:
        f = _split(hold, "NULL")
        t["null_checks.csv"] = [_fields("null_checks.csv", {**l, **_cell(l["cell"]), "calibration_id": ids.get(l["cell"])},
                                        v, hold_status=hold["status"]) for l, v in f["cell"]]
        t["null_pairs.csv"] = [_fields("null_pairs.csv", {**l, **_pair(l["pair"])}, v, hold_status=hold["status"])
                               for l, v in f["pair"]]
    if alt["status"] in ("COMPLETE", "DESCRIPTIVE_ONLY"):
        f = _split(alt, "ALT")
        st = {"alt_status": alt["status"], "null_status": alt.get("null_status")}
        for l, v in f["cell"]:
            lab, curve = {**l, **_cell(l["cell"]), "calibration_id": ids.get(l["cell"])}, v.get("curve")
            listed = isinstance(curve, list)
            t["alt_metrics.csv"].append(_fields("alt_metrics.csv", lab, v, **st, curve_days=len(curve) if listed else None))
            t["detection_curves.csv"] += [{**lab, "day": d, "cumulative_detection_rate": x}
                                          for d, x in enumerate(curve if listed else [], 1)]
        t["alt_contrasts.csv"] = [_fields("alt_contrasts.csv", {**l, **_pair(l["pair"])}, v, **st) for l, v in f["pair"]]
    return t


def _issues(s, measured):
    rows = [{"issue_id": f"{p['phase']}:{p['status']}", "phase": p["phase"], "status": p["status"], "reason": p.get("reason"),
             "kind": "skipped" if p["status"] == "SKIPPED" else "terminal" if p["status"] in cli.TERMINAL else "restricted"}
            for p in s["phases"][:len(cli.RUN_PHASES)] if p["status"] not in ("COMPLETE", "RANKED", "NULL_VALIDATED")]
    if not measured:
        rows.append({"issue_id": f"EXPORT:{NOT_MEASURED}", "phase": "EXPORT", "kind": "profile", "status": NOT_MEASURED,
                     "reason": "no measured resource profile was supplied for this run"})
    return rows


def _profile(desc, data):
    budget = (desc.get("config") or {}).get("pilot_budget")
    if data is None:
        if desc["mode"] == "pilot":
            raise cli.Refused("a pilot export needs the measured resource profile bytes")
        doc = {"schema": PROFILE, "design_id": state.design_id(desc), "mode": desc["mode"], "status": NOT_MEASURED}
        return (state.canon(doc) + "\n").encode(), False
    profile = state._loads(data) if isinstance(data, bytes) else None
    if not (desc["mode"] == "pilot" and state.valid_budget(budget) and isinstance(profile, dict)
            and profile.get("schema") == PROFILE and state.sha256(data) == budget["profile_sha256"]):
        raise cli.Refused("resource profile bytes are not the profile bound by pilot_budget")
    return data, True


def _csv(scratch, name, rows):
    cols, path = TABLES[name], scratch / name
    df = pd.DataFrame(rows, columns=cols)
    pipelines.save_fair_csv(df, path)
    data = path.read_bytes()
    dtypes = {c: str if c in TEXT else "boolean" if c == "ci_defined" else "float64" for c in cols}
    back = pd.read_csv(path, float_precision="round_trip", keep_default_na=False, na_values=["NaN"], dtype=dtypes)
    buf = io.StringIO()
    pipelines.save_fair_csv(back, buf)
    if list(back.columns) != cols or len(back) != len(df) or buf.getvalue().encode() != data:
        raise state.StageCorrupt(f"{name} does not survive its round-trip reread")
    return data


def _conclusion(s, docs):
    scope, t = "TECHNICAL_QUALIFICATION" if s["mode"] == "qualification" else "PILOT_DESCRIPTIVE", s["terminal"]
    if t:
        return f"{scope}:{t['status'] if t['status'].startswith('BLOCKED') else 'BLOCKED_' + t['status']}"
    return f"{scope}:{docs['ALT']['status']}_UNDER_{docs['HOLD']['status']}"


def _audit(s, desc, docs, tables, files, measured, conclusion):
    records = {f"DEV/{r}": v for r, v in (docs["DEV"].get("roles") or {}).items()}
    records.update({p: docs[p]["record"] for p in ("CAL", "HOLD", "ALT") if isinstance(docs[p].get("record"), dict)})
    return {"schema": AUDIT, "design_id": s["design_id"], "mode": s["mode"], "bound": {k: desc.get(k) for k in state.BOUND},
            "scope": {"data": "synthetic", "real_inputs_read": False, "raw_trajectories_exported": False,
                      "weights_exported": False, "path_identities": "sealed phase JSON"},
            "phases": [{k: p.get(k) for k in ("phase", "digest", "status", "reason")} for p in s["phases"][:6]],
            "terminal": s["terminal"],
            "upstream": {"checkpoints": docs["TRAIN"]["checkpoints"], "calibration_ids": docs["CAL"].get("calibration_ids"),
                         "readout_sha256": (docs["ALT"].get("upstream") or {}).get("readout_sha256")},
            "path_counts": {k: dict(sorted(Counter(p.get("family") or "NONE" for p in r.get("paths", [])).items()))
                            for k, r in sorted(records.items())},
            "tables": {n: {"sha256": state.sha256(files[n]), "bytes": len(files[n]), "rows": len(tables[n]),
                           "columns": len(TABLES[n]), "cells": len(tables[n]) * len(TABLES[n])} for n in TABLES},
            "resource_profile": {"sha256": state.sha256(files["resource_profile.json"]),
                                 "status": "SUPPLIED" if measured else NOT_MEASURED},
            "technical_conclusion": conclusion}


def _reuse(root, desc, phases, profile):
    digest, manifest, entries = state.read_phase(root, desc, "EXPORT", ("audit.json", "resource_profile.json"))
    audit = state._loads(entries["audit.json"])
    if not (set(manifest["files"]) == {*TABLES, "resource_profile.json", "audit.json"}
            and entries["resource_profile.json"] == profile and isinstance(audit, dict)
            and audit.get("schema") == AUDIT and audit.get("design_id") == state.design_id(desc)
            and audit.get("phases") == phases and audit.get("technical_conclusion") == manifest["meta"].get("conclusion")
            and {n: v["sha256"] for n, v in audit["tables"].items()} == {n: manifest["files"][n] for n in TABLES}):
        raise state.StageCorrupt("EXPORT does not match the sealed stage and resource profile")
    return digest


def publish(root, desc, summary, *, profile_bytes=None, guard=None):
    """Seal the FAIR exports for the current stage, or verify its existing publication."""
    root = Path(root)
    if guard is not None and not callable(guard):
        raise ValueError("the export guard must be callable")
    guard = guard if guard is not None else lambda phase: None
    s = cli.summary(root, desc)
    if not s["alt_marker"] or summary != s:
        raise state.StageGap("EXPORT needs the verified ALT marker and the current stage summary")
    profile, measured = _profile(desc, profile_bytes)
    phase_meta = [{k: p.get(k) for k in ("phase", "digest", "status", "reason")} for p in s["phases"][:len(cli.RUN_PHASES)]]
    if "EXPORT" in {p["phase"] for p in s["phases"]}:
        return _reuse(root, desc, phase_meta, profile)
    guard("EXPORT")
    docs = {}
    for p in s["phases"][:len(cli.RUN_PHASES)]:
        docs[p["phase"]] = cli.phase_json(root, desc, p["phase"])
        if {k: v for k, v in p.items() if k not in ("phase", "digest")} != cli._meta(docs[p["phase"]]):
            raise state.StageCorrupt(f"{p['phase']} metadata differs from its sealed phase record")
    tables = _tables(docs)
    tables["issues.csv"] = _issues(s, measured)
    with tempfile.TemporaryDirectory(prefix=".tmp-export-", dir=root) as scratch:
        files = {name: _csv(Path(scratch), name, tables[name]) for name in TABLES}
    conclusion = _conclusion(s, docs)
    files["resource_profile.json"] = profile
    files["audit.json"] = (state.canon(_audit(s, desc, docs, tables, files, measured, conclusion)) + "\n").encode()
    reserve = getattr(guard, "reserve", None)
    if reserve is None:
        guard("EXPORT")
    else:
        reserve("EXPORT", sum(map(len, files.values())))
    digest = state.commit_phase(root, desc, "EXPORT", files,
                                meta={"status": "EXPORTED", "reason": None, "conclusion": conclusion})
    guard("EXPORT")
    return digest

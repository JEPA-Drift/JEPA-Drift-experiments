"""IA-day W1: copy requested cells of existing aggregate tables into one evidence CSV; no simulation and no prose.

Requests: a JSON list; every entry has id, evidence_class, label and documentation, all analyst-supplied tokens.
Numbers: only SIMULATED_EXPLORATORY entries have them. Each names source, source_sha256, key and metrics, and its key
must resolve to one row of that exact file. Cells are copied as text, so no value is typed, rounded or recomputed.
Markers: the other classes hold no number; an identity, an open mechanism or absent native evidence is only labelled.
Context: background, target, access and calibration come from the same row. One that is absent there must be declared;
it is marked DECLARED and never replaces a source column. Interval, HOLD risk and scope are copied when present.
Reading: claim_limit is set here, so no request can turn a difference between two pipelines into a mechanism.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from pathlib import Path, PurePosixPath
from types import MappingProxyType

import pandas as pd

from jepadrift.pipelines import save_fair_csv

SIMULATED, MAX_ROWS = "SIMULATED_EXPLORATORY", 500
MARKERS = MappingProxyType({
    "EXACT_IDENTITY": "HOLDS_UNDER_ITS_DOCUMENTED_ASSUMPTIONS_ONLY",
    "UNRESOLVED_MECHANISM": "MECHANISM_NOT_IDENTIFIED",
    "NATIVE_UNAVAILABLE": "NO_NATIVE_EVIDENCE"})
POINT_LIMIT = "SIMULATED_POINT_NO_MECHANISM_IDENTIFIED"
DIFFERENCE_LIMIT = "SIMULATED_PIPELINE_DIFFERENCE_NO_MECHANISM_IDENTIFIED"
COMPARED = frozenset(("reference", "reference_arm", "reference_design", "contrast", "edge", "anchor_K"))
CONTEXT = MappingProxyType(dict(
    background=("background", "reference_background"),
    target=("target", "scenario"),
    access=("access",),
    calibration=("nominal_alpha", "cutoff", "reference_cutoff", "attainable", "cutoffs_attainable", "calibration",
                 "matched")))
DESIGN_COLUMNS = frozenset((
    "K", "anchor_K", "selected_rank", "generated_rank", "horizon", "duration", "reference_duration", "first_day",
    "last_day", "day", "declared_j", "raw_fixed_j", "clean_full_j", "full_j", "n_base", "n_paths", "n_hold", "n_cal"))
COMMON = frozenset(("id", "evidence_class", "label", "documentation"))
LINK = frozenset(("source", "source_sha256", "key", "metrics"))
COLUMNS = ("id", "evidence_class", "label", "documentation", "claim_limit", "source", "source_sha256", "row_key",
           "metric", "value", "uncertainty", "attained_risk", *CONTEXT, "scope")
ABSENT, NO_VALUE = "NOT_IN_SOURCE", "NO_NUMERIC_EVIDENCE"
TOKEN, REFERENCE = re.compile(r"[A-Z][A-Z0-9_]*"), re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./#:-]*")


def is_token(pattern, value):
    """Whether value is one string without spaces that matches the whole pattern."""
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def is_number(cell):
    """Whether a source cell reads as a float; NaN and inf do, True and False do not."""
    try:
        float(cell)
    except ValueError:
        return False
    return True


def packed(cells):
    """JSON object {source column: verbatim cell}, or ABSENT when the source row has none of the columns."""
    return json.dumps(cells, sort_keys=True) if cells else ABSENT


def check_request(request):
    """Raise ValueError unless the entry has exactly the fields of its class with valid types."""
    if not isinstance(request, dict):
        raise ValueError("every request must be a JSON object")
    name, kind = request.get("id"), request.get("evidence_class")
    if kind != SIMULATED and kind not in tuple(MARKERS):
        raise ValueError(f"{name}: evidence_class must be one of {(SIMULATED, *MARKERS)}")
    required, optional = (COMMON | LINK, {"declared"}) if kind == SIMULATED else (COMMON, set())
    if not required <= set(request) <= required | optional:
        raise ValueError(f"{name}: {kind} needs the fields {sorted(required)} and allows {sorted(optional)}")
    if not (is_token(TOKEN, name) and is_token(TOKEN, request["label"])
            and is_token(REFERENCE, request["documentation"])):
        raise ValueError(f"{name}: id and label must be uppercase tokens and documentation one reference, not prose")
    if kind != SIMULATED:
        return
    key, metrics, declared = request["key"], request["metrics"], request.get("declared", {})
    if not (isinstance(key, dict) and key and all(
            value is None or isinstance(value, (str, bool, int, float)) for value in key.values())):
        raise ValueError(f"{name}: key must map at least one column to a scalar")
    if not (isinstance(metrics, list) and metrics and all(isinstance(metric, str) for metric in metrics)
            and len(set(metrics)) == len(metrics) and not set(metrics) & set(key)):
        raise ValueError(f"{name}: metrics must be distinct column names outside the key")
    if not (isinstance(declared, dict) and set(declared) <= set(CONTEXT)
            and all(is_token(TOKEN, value) for value in declared.values())):
        raise ValueError(f"{name}: declared may only map {tuple(CONTEXT)} to uppercase tokens")


def read_table(root, source, expected):
    """(header, [{column: verbatim cell}]) of one CSV below root whose bytes still have the expected SHA-256."""
    relative = PurePosixPath(source) if isinstance(source, str) else PurePosixPath("/")
    if (relative.is_absolute() or ".." in relative.parts or relative.as_posix() != source
            or relative.suffix != ".csv"):
        raise ValueError(f"{source!r} is not a plain relative path to a CSV table")
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{source} leaves the results root")
    if not path.is_file():
        raise ValueError(f"missing source {source}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"stale link: {source} does not have the requested SHA-256")
    header, *rows = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
    if len(set(header)) != len(header) or any(len(row) != len(header) for row in rows):
        raise ValueError(f"{source} has duplicate columns or ragged rows")
    return header, [dict(zip(header, row)) for row in rows]


def matches(cell, wanted):
    """Whether a source cell equals one key value: numbers by value, null as NaN, strings and booleans as text."""
    if wanted is None:
        return cell == "NaN"
    if isinstance(wanted, (str, bool)):
        return cell == str(wanted)
    return is_number(cell) and float(cell) == wanted


def resolve(request, header, rows):
    """The single source row of the key; an unknown column, no row or several rows raise ValueError."""
    name, key = request["id"], request["key"]
    unknown = [column for column in (*key, *request["metrics"]) if column not in header]
    if unknown:
        raise ValueError(f"{name}: {request['source']} has no column {unknown}")
    found = [row for row in rows if all(matches(row[column], wanted) for column, wanted in key.items())]
    if len(found) != 1:
        raise ValueError(f"{name}: the key resolves to {len(found)} rows of {request['source']}, not to one")
    return found[0]


def interval_cells(metric, row):
    """Interval and standard-error cells of one metric under the column names of the IA-day table writers."""
    stems = [f"{metric}_"]
    stems += [metric[:-len("estimate")]] if metric.endswith("estimate") else []
    stems += [f"{metric[:-len('risk')]}wilson_"] if metric.endswith("risk") else []
    pairs = [(f"{stem}lower", f"{stem}upper") for stem in stems]
    names = [name for pair in pairs if set(pair) <= set(row) for name in pair]
    return {name: row[name] for name in (*names, f"{metric}_se") if name in row}


def is_risk(column):
    """Whether a column reports attained null risk or its Wilson bounds; at_risk is a survival count."""
    return column != "at_risk" and bool({"risk", "wilson"} & set(column.split("_")))


def linked_rows(request, row):
    """One evidence row per metric, each beside the interval, risk, context and scope of the same source row."""
    name, key, declared, context = request["id"], request["key"], request.get("declared", {}), {}
    for field, columns in CONTEXT.items():
        cells = {column: row[column] for column in columns if column in row}
        if bool(cells) == (field in declared):
            raise ValueError(f"{name}: {field} must be declared if and only if the source row has none of {columns}")
        context[field] = packed(cells) if cells else f"DECLARED:{declared[field]}"
    text = [column for column in request["metrics"] if not is_number(row[column])]
    if text:
        raise ValueError(f"{name}: metrics {text} are not numeric in the source row")
    placed = {*key, *(column for columns in CONTEXT.values() for column in columns)}
    shared = dict(
        {field: request[field] for field in (*COMMON, "source", "source_sha256")},
        claim_limit=DIFFERENCE_LIMIT if COMPARED & set(row) else POINT_LIMIT,
        row_key=packed({column: row[column] for column in key}),
        attained_risk=packed({column: cell for column, cell in row.items() if is_risk(column)}), **context,
        scope=packed({column: cell for column, cell in row.items()
                      if column not in placed and (column in DESIGN_COLUMNS or not is_number(cell))}))
    return [dict(shared, metric=metric, value=row[metric], uncertainty=packed(interval_cells(metric, row)))
            for metric in request["metrics"]]


def evidence_table(root, requests):
    """Evidence frame in request order; every request is validated and resolved before anything is returned."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests must be a non-empty JSON list")
    for request in requests:
        check_request(request)
    names = [request["id"] for request in requests]
    if len(set(names)) != len(names) or sum(len(request.get("metrics", "-")) for request in requests) > MAX_ROWS:
        raise ValueError(f"request ids must be unique and may ask for at most {MAX_ROWS} evidence rows")
    tables, evidence = {}, []
    for request in requests:
        if request["evidence_class"] != SIMULATED:
            evidence.append(dict(dict.fromkeys(COLUMNS, NO_VALUE), **request,
                                 claim_limit=MARKERS[request["evidence_class"]]))
            continue
        link = str(request["source"]), str(request["source_sha256"])
        if link not in tables:
            tables[link] = read_table(root, *link)
        evidence += linked_rows(request, resolve(request, *tables[link]))
    return pd.DataFrame(evidence, columns=list(COLUMNS))


def main(argv=None):
    """Command-line entry point: resolve every request, then write one new CSV; a refusal writes nothing."""
    parser = argparse.ArgumentParser(description="IA-day export of linked cells from saved aggregate tables.")
    parser.add_argument("--root", type=Path, required=True, help="campaign results root that holds every source")
    parser.add_argument("--requests", type=Path, required=True, help="JSON list of evidence requests")
    parser.add_argument("--output", type=Path, required=True, help="new CSV file in an existing directory")
    args = parser.parse_args(argv)
    if not (args.root.is_dir() and args.requests.is_file() and args.output.parent.is_dir()) or args.output.exists():
        parser.error("need an existing root, a request file and a new output file in an existing directory")
    try:
        table = evidence_table(args.root, json.loads(args.requests.read_text(encoding="utf-8")))
    except ValueError as problem:
        parser.error(str(problem))
    save_fair_csv(table, args.output)
    print(f"{len(table)} evidence rows saved", file=sys.stderr, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

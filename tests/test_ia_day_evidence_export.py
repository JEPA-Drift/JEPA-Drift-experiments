"""W1 evidence export: every number is one linked source cell, and no request can add a value or a causal reading."""
import csv
import hashlib
import json
from itertools import product

import pandas as pd
import pytest

from experiments import ia_day_evidence_export as run
from jepadrift.pipelines import save_fair_csv

PAIRED, HOLD = "q0/PAIRED.csv", "q0/HOLD.csv"
ACCESS = "CANONICAL_ROWS_AND_FROZEN_FIT"


@pytest.fixture
def root(tmp_path):
    """Results root with one synthetic contrast table and one synthetic HOLD table in the writer schema."""
    base, cells = tmp_path / "results", list(enumerate(product(("CLEAN", "QUARTER_X2"), (0.01, 0.05))))
    (base / "q0").mkdir(parents=True)
    save_fair_csv(pd.DataFrame([dict(
        background="GAUSSIAN", target="MARKET", stratum=stratum, arm="JOINT", reference="RAW", nominal_alpha=alpha,
        attainable=True, outcome="CAPPED_LOSS", n_base=8, estimate=-1.0 / 3.0 - m, lower=-2.0 / 3.0 - m,
        upper=0.1 - m, arm_hold_risk=alpha / 3.0, reference_hold_risk=alpha / 7.0,
        comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
        for m, (stratum, alpha) in cells]), base / PAIRED)
    save_fair_csv(pd.DataFrame([dict(
        background="GAUSSIAN", arm="JOINT", stratum=stratum, nominal_alpha=alpha, cutoff=9.0 + 1.0 / (m + 3),
        attainable=True, n_hold=7, events=m, risk=m / 7.0, wilson_lower=m / 11.0, wilson_upper=m / 5.0,
        max_stratum_risk=3.0 / 7.0, mean_useful_delay=float("nan"))
        for m, (stratum, alpha) in cells]), base / HOLD)
    return base


def link(root, source=PAIRED, **changes):
    """One valid numeric request on a synthetic table, with the given fields replaced."""
    declared = dict(access=ACCESS) if source == PAIRED else dict(access=ACCESS, target="NO_DRIFT")
    return dict(dict(
        id="Q0_ROW", evidence_class=run.SIMULATED, label="JOINT_BANK", documentation="q0/DESIGN.json", source=source,
        source_sha256=hashlib.sha256((root / source).read_bytes()).hexdigest(),
        key=dict(stratum="CLEAN", nominal_alpha=0.05), metrics=["estimate" if source == PAIRED else "risk"],
        declared=declared), **changes)


def marker(kind, **changes):
    """One request of a class without numbers."""
    return dict(dict(id=f"MARK_{kind}", evidence_class=kind, label="STATEMENT", documentation="notes/plan.md#H"),
                **changes)


def source_row(root, record):
    """The source row found again from the exported path and verbatim row key alone."""
    with open(root / record["source"], newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    key = json.loads(record["row_key"])
    (row,) = [row for row in rows if all(row[column] == cell for column, cell in key.items())]
    return row


def test_every_number_is_a_cell_of_its_linked_row(root):
    """Value, interval, risk, context and scope all equal the text of the row named by source, hash and key."""
    table = run.evidence_table(root, [
        link(root, metrics=["estimate", "arm_hold_risk"]),
        link(root, HOLD, id="Q0_HOLD", metrics=["risk", "events", "mean_useful_delay"])])
    assert list(table.columns) == list(run.COLUMNS) and len(table) == 5
    for record in table.to_dict("records"):
        data, row = (root / record["source"]).read_bytes(), source_row(root, record)
        assert record["source_sha256"] == hashlib.sha256(data).hexdigest()
        assert record["value"] == row[record["metric"]]
        for field in ("uncertainty", "attained_risk", *run.CONTEXT, "scope"):
            if record[field] != run.ABSENT and not record[field].startswith("DECLARED:"):
                assert json.loads(record[field]).items() <= row.items()
    assert float(table["value"][0]) == -1.0 / 3.0 - 1
    assert table["value"].iloc[-1] == "NaN"


def test_uncertainty_risk_and_context_stay_paired(root):
    """Each metric keeps its own interval, and missing companions are named instead of being filled in."""
    gain, risk, events = run.evidence_table(root, [
        link(root), link(root, HOLD, id="Q0_HOLD", metrics=["risk", "events"])]).to_dict("records")
    assert set(json.loads(gain["uncertainty"])) == {"lower", "upper"}
    assert set(json.loads(gain["attained_risk"])) == {"arm_hold_risk", "reference_hold_risk"}
    assert set(json.loads(gain["calibration"])) == {"nominal_alpha", "attainable"}
    scope = json.loads(gain["scope"])
    assert (scope["reference"], scope["outcome"], scope["n_base"]) == ("RAW", "CAPPED_LOSS", "8")
    assert set(json.loads(risk["uncertainty"])) == {"wilson_lower", "wilson_upper"}
    assert events["uncertainty"] == run.ABSENT
    assert (risk["target"], risk["access"]) == ("DECLARED:NO_DRIFT", f"DECLARED:{ACCESS}")
    assert json.loads(risk["background"]) == {"background": "GAUSSIAN"}
    assert not run.is_risk("at_risk") and run.is_risk("max_stratum_hold_risk")


def test_a_pipeline_comparison_is_never_exported_as_a_mechanism(root):
    """The claim limit follows the source schema and cannot be supplied, and prose is not a valid label."""
    gain, point = run.evidence_table(root, [link(root), link(root, HOLD, id="Q0_HOLD")]).to_dict("records")
    assert gain["claim_limit"] == run.DIFFERENCE_LIMIT and point["claim_limit"] == run.POINT_LIMIT
    assert all("NO_MECHANISM_IDENTIFIED" in row["claim_limit"] for row in (gain, point))
    assert json.loads(gain["scope"])["comparison"] == "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
    for changes in (dict(claim_limit="CAUSAL"), dict(label="the joint bank causes the gain"),
                    dict(evidence_class="CAUSAL_EFFECT"), dict(evidence_class="EXACT_IDENTITY")):
        with pytest.raises(ValueError):
            run.evidence_table(root, [link(root, **changes)])


def test_markers_are_distinct_and_hold_no_number(root):
    """Identities, open mechanisms and absent native evidence are labelled only, and a supplied value is refused."""
    table = run.evidence_table(root, [marker(kind) for kind in run.MARKERS])
    assert list(table["evidence_class"]) == list(run.MARKERS) and table["claim_limit"].nunique() == 3
    numeric = table[["source", "row_key", "metric", "value", "uncertainty", "attained_risk"]]
    assert (numeric == run.NO_VALUE).all(axis=None)
    for extra in (dict(value=0.93), dict(source=PAIRED), dict(metrics=["estimate"])):
        with pytest.raises(ValueError, match="needs the fields"):
            run.evidence_table(root, [marker("NATIVE_UNAVAILABLE", **extra)])
    with pytest.raises(ValueError, match="needs the fields"):
        run.evidence_table(root, [link(root, value=0.93)])


@pytest.mark.parametrize("changes, message", [
    (dict(key=dict(stratum="CLEAN")), "resolves to 2 rows"),
    (dict(key=dict(stratum="CLEAN", nominal_alpha=0.02)), "resolves to 0 rows"),
    (dict(key=dict(regime="CLEAN")), "no column"),
    (dict(metrics=["recall"]), "no column"),
    (dict(metrics=["outcome"]), "not numeric"),
    (dict(metrics=["attainable"]), "not numeric"),
    (dict(metrics=["nominal_alpha"]), "outside the key"),
    (dict(source="q0/ABSENT.csv"), "missing source"),
    (dict(source="../results/q0/PAIRED.csv"), "plain relative path"),
    (dict(source="q0/DESIGN.json"), "plain relative path"),
    (dict(source_sha256="0" * 64), "stale link")])
def test_broken_links_are_refused(root, changes, message):
    """Missing, ambiguous, stale, non-numeric and escaping links raise instead of giving a partial table."""
    request = dict(link(root), **changes)
    with pytest.raises(ValueError, match=message):
        run.evidence_table(root, [request])


def test_changed_or_outside_sources_are_refused(root, tmp_path):
    """An edit after the request makes the link stale, and neither an absolute path nor a symlink leaves the root."""
    request = link(root)
    outside = tmp_path / "outside.csv"
    outside.write_bytes((root / PAIRED).read_bytes())
    (root / "alias.csv").symlink_to(outside)
    for source, message in ((str(outside), "plain relative path"), ("alias.csv", "leaves the results root")):
        with pytest.raises(ValueError, match=message):
            run.evidence_table(root, [dict(request, source=source)])
    with open(root / PAIRED, "a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="stale link"):
        run.evidence_table(root, [request])


def test_context_is_declared_only_where_the_source_is_silent(root):
    """An absent access needs a declaration, and a declaration can never replace a column of the source row."""
    for declared in ({}, dict(access=ACCESS, background="GARCH_T7")):
        with pytest.raises(ValueError, match="must be declared if and only if"):
            run.evidence_table(root, [link(root, declared=declared)])


def test_requests_are_bounded_and_unique(root, monkeypatch):
    """Repeated ids and more evidence rows than the bound are refused."""
    pair = [link(root), link(root, HOLD, id="Q0_HOLD")]
    with pytest.raises(ValueError, match="unique"):
        run.evidence_table(root, [pair[0], pair[0]])
    monkeypatch.setattr(run, "MAX_ROWS", 1)
    with pytest.raises(ValueError, match="at most 1"):
        run.evidence_table(root, pair)


def test_main_writes_one_new_file_or_nothing(root, tmp_path):
    """The export is reproducible byte for byte, never overwrites a file and leaves none after a refusal."""
    requests, outputs = tmp_path / "requests.json", [tmp_path / name for name in ("a.csv", "b.csv", "c.csv")]
    requests.write_text(json.dumps([link(root), marker("UNRESOLVED_MECHANISM")]))
    argv = ["--root", str(root), "--requests", str(requests), "--output"]
    assert [run.main([*argv, str(path)]) for path in outputs[:2]] == [0, 0]
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    requests.write_text(json.dumps([link(root), link(root, id="BROKEN", source_sha256="0" * 64)]))
    for path in (outputs[0], outputs[2]):
        with pytest.raises(SystemExit):
            run.main([*argv, str(path)])
    assert outputs[0].read_bytes() == outputs[1].read_bytes() and not outputs[2].exists()

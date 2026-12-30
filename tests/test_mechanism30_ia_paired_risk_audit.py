"""Tests of the paired-risk audit on small runs written by the unchanged MI05 and MI02 producers."""
import json
import shutil

import numpy as np
import pandas as pd
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi02_radial64 as radial
from experiments import mechanism30_ia_mi05_nuisance_controls as nuisance
from experiments import mechanism30_ia_paired_risk_audit as audit

BASES = 16


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    """Small complete runs; the raised MI05 alpha only makes alarms frequent enough to test."""
    root = tmp_path_factory.mktemp("published")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(nuisance, "ALPHA", 0.5)
        patch.setattr(nuisance, "TIERS", dict(PREFERRED=(BASES, BASES, 2)))
        patch.setattr(radial, "TIERS", dict(PREFERRED=(40, 32, 2)))
        patch.setattr(audit, "HOLD_BASES", BASES)
        for module, folder in ((nuisance, "mi05_nuisance_controls"), (radial, "mi02_radial64")):
            run = root / folder
            run.mkdir()
            module.final(run, "PREFERRED")
        yield root


@pytest.fixture
def results(published, tmp_path):
    """Private copy of the published runs that a test may alter."""
    return shutil.copytree(published, tmp_path / "results")


def run_cli(results, output):
    """Run the command line on one results tree."""
    audit.main(["--results", str(results), "--output", str(output)])


def interaction_tables(alarmed):
    """Published-format radial tables of (bases, arms) alarm indicators in the frozen arm order."""
    cutoffs = np.full((len(mi02.ALPHAS), len(radial.ARMS)), 0.5)
    names = "HOLD_RISK", "HOLD_CONTRASTS", "HOLD_INTERACTION"
    return {name: pd.DataFrame(table) for name, table in zip(names, radial.hold_tables(alarmed, cutoffs))}


def test_marginal_groups_strata_within_base_and_keeps_sign():
    """Each base gives one value: PAST_RMS minus the original score, averaged over both strata."""
    assert audit.ORDINARY == ("NO_NORMALIZATION", "PAST_RMS")
    assert audit.PAIR == ("PAST_RMS", "NO_NORMALIZATION")
    original = [[0, 0, 1, 1, 0, 0], [0, 0, 0, 1, 1, 0]]
    rms = [[1, 1, 0, 0, 1, 0], [1, 0, 0, 0, 0, 1]]
    indicators = np.array([original, rms], dtype=bool)
    assert audit.marginal_counts(indicators) == [1, 1, 1, 2, 1]
    assert audit.marginal_counts(indicators[:, ::-1]) == [1, 1, 1, 2, 1]
    assert audit.marginal_counts(indicators[::-1]) == [1, 2, 1, 1, 1]


def test_summary_matches_the_published_paired_mean():
    """Support counts give the same moments and 95% interval as the base-level estimator."""
    counts = [2, 5, 40, 9, 3]
    values = np.repeat(audit.MI05_LEVELS, counts)
    row, reference = audit.summarize(audit.MI05_LEVELS, counts), mi02.paired_mean(values)
    assert (row["bases"], row["sum"], row["sum_of_squares"]) == (59, 3.0, 8.5)
    for name in ("mean_difference", "standard_error", "low95", "high95"):
        assert row[name] == pytest.approx(reference[name], abs=1e-14)
    assert row["low95"] < row["low90"] < row["mean_difference"] < row["high90"] < row["high95"]


def test_interaction_orientation_and_width_identity():
    """The interaction is the radial width difference minus the JS width difference."""
    assert radial.NAMES == ("JS8", "JS20", "RADIAL8", "RADIAL20")
    alarmed = np.array([
        [1, 0, 0, 1], [1, 0, 0, 1], [0, 1, 1, 0], [0, 0, 0, 1], [0, 1, 0, 0], [0, 0, 0, 0], [1, 1, 1, 1]], dtype=float)
    tables, design = interaction_tables(alarmed), dict(counts=dict(HOLD=7))
    levels, counts, row, checks = audit.audit_mi02(tables, design)
    assert levels == (-2, -1, 0, 1, 2) and counts == [1, 1, 2, 1, 2]
    assert (row["sum"], row["sum_of_squares"], row["mean_difference"]) == (2.0, 14.0, 2 / 7)
    assert {check["status"] for check in checks} == {"MATCH"}
    histogram = tables["HOLD_INTERACTION"]
    flipped = {f"count_{one}": histogram[f"count_{two}"] for one, two in (
        ("minus_two", "plus_two"), ("minus_one", "plus_one"), ("plus_one", "minus_one"), ("plus_two", "minus_two"))}
    checks = audit.audit_mi02(dict(tables, HOLD_INTERACTION=histogram.assign(**flipped)), design)[3]
    status = {check["quantity"]: check["status"] for check in checks}
    assert status["identity:published_width_differences"] == "MISMATCH"
    assert status["identity:published_alarm_counts"] == "MISMATCH"


def test_cli_reuses_only_published_hold_bases(results, tmp_path, monkeypatch):
    """The audit reproduces both runs, draws MI05 HOLD bases only and leaves the published files unchanged."""
    seen, original = [], nuisance.generator

    def recorded(role, base):
        seen.append((role, base))
        return original(role, base)

    def forbidden(*_):
        raise AssertionError("MI02 must not be resimulated")

    monkeypatch.setattr(nuisance, "generator", recorded)
    monkeypatch.setattr(radial, "generator", forbidden)
    before = {path: radial.digest(path) for path in results.rglob("*") if path.is_file()}
    output = tmp_path / "audit"
    run_cli(results, output)
    assert seen == [("HOLD", base) for base in range(BASES)]
    assert before == {path: radial.digest(path) for path in results.rglob("*") if path.is_file()}
    for study, bases in (("MI05", BASES), ("MI02", 32)):
        checks = audit.read_table(output / f"{study}_RECONCILIATION.csv")
        estimate = audit.read_table(output / f"{study}_ESTIMATE.csv").iloc[0]
        assert set(checks["status"]) == {"MATCH"}
        assert audit.read_table(output / f"{study}_SUPPORT.csv")["bases"].sum() == bases
        assert estimate["role90"] == "POST_HOC_ESTIMATION_ONLY" and estimate["equivalence"] == "NOT_ASSESSED"
    manifest = json.loads((output / "MANIFEST.json").read_text())["files"]
    assert "MI05_ESTIMATE.csv" in manifest and "MI02_ESTIMATE.csv" in manifest
    assert all(radial.digest(output / name) == value for name, value in manifest.items())


def test_changed_table_is_rejected(results):
    """A published table that no longer matches its manifest stops the audit."""
    with open(results / "mi05_nuisance_controls" / "POLICY_BOUNDS.csv", "a") as stream:
        stream.write("\n")
    with pytest.raises(RuntimeError, match="MI05_MANIFEST_MISMATCH"):
        audit.load_run(results, "MI05")


@pytest.mark.parametrize("study, folder, module", [
    ("MI05", "mi05_nuisance_controls", nuisance), ("MI02", "mi02_radial64", radial)])
def test_changed_design_is_rejected(results, study, folder, module):
    """A design that differs from the frozen rules stops the audit even under a consistent manifest."""
    run = results / folder
    design = json.loads((run / "DESIGN.json").read_text())
    design["seeds"]["root"] += 1
    (run / "DESIGN.json").write_text(json.dumps(design))
    (run / "MANIFEST.json").unlink()
    module.write_manifest(run)
    with pytest.raises(RuntimeError, match=f"{study}_FROZEN_DESIGN_MISMATCH.*seeds"):
        audit.load_run(results, study)


def test_cutoffs_come_from_policy_bounds_and_must_be_composite(results):
    """The two strata share the published cutoff, which must equal the larger component."""
    tables = audit.load_run(results, "MI05")[3]
    bounds, components = tables["POLICY_BOUNDS"], tables["CALIBRATION"]
    cutoffs = audit.composite_cutoffs(bounds, components)
    assert cutoffs.shape == (2, 2) and (cutoffs[:, 0] == cutoffs[:, 1]).all()
    with pytest.raises(RuntimeError, match="COMPOSITE_CUTOFF_MISMATCH"):
        audit.composite_cutoffs(bounds.assign(cutoff=bounds["cutoff"] + 1.0), components)


def test_mismatch_is_saved_before_failure(results, tmp_path):
    """An unreproduced published error stays visible in the output and gives a nonzero exit."""
    run, output = results / "mi02_radial64", tmp_path / "audit"
    table = audit.read_table(run / "HOLD_INTERACTION.csv")
    table.assign(standard_error=table["standard_error"] + 0.1).to_csv(run / "HOLD_INTERACTION.csv", index=False)
    (run / "MANIFEST.json").unlink()
    radial.write_manifest(run)
    with pytest.raises(SystemExit, match="RECONCILIATION_MISMATCH"):
        run_cli(results, output)
    checks = audit.read_table(output / "MI02_RECONCILIATION.csv").set_index("quantity")["status"]
    assert checks["estimate:standard_error"] == "MISMATCH"
    assert audit.read_table(output / "MI02_ESTIMATE.csv").iloc[0]["reconciliation"] == "MISMATCH"


def test_output_must_be_empty_and_outside_published_runs(results, tmp_path):
    """Existing files and published run folders are never written to."""
    (tmp_path / "kept.txt").write_text("kept")
    for output in (tmp_path, results / "mi02_radial64" / "audit"):
        with pytest.raises(SystemExit):
            run_cli(results, output)
    assert not (results / "mi02_radial64" / "audit").exists()

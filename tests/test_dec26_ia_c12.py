"""C12: K97 inputs and scores are the accepted ones, K239 runs past-only, and no final role can be drawn."""
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_c12 as c12
from experiments import dec26_ia_i01 as run
from experiments import ia_day_variance_score as original
from experiments.ia_day_design import K20, K97, MATRIX, ROLES, root_seed
from experiments.ia_day_precondition_run import NULL_CELLS, declared_cells
from experiments.pca_info_direction_run import ONSET

SEED = 7


@pytest.fixture(scope="module")
def wide():
    """K239 inputs of the test seed."""
    return c12.make_inputs(SEED, c12.K239)


@pytest.fixture(scope="module")
def study():
    """(status, drawn roles, score laws and scopes, {table: frame}) of one K20 profile with one batch per role."""
    roles, laws, tables, deliver, score = [], [], {}, run.deliver_law, run.score_arms

    def drawn(world, cell, role, bases):
        roles.append(role)
        return deliver(world, cell, role, bases)

    def scored(operators, raw, law, role, ledger, **scope):
        laws.append((law, scope))
        return score(operators, raw, law, role, ledger, **scope)

    def save(name, rows):
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "deliver_law", drawn)
        patch.setattr(run, "score_arms", scored)
        status = c12.run_profile(SEED, K20, save, 1)
    return status, roles, laws, tables


def test_the_cells_are_the_k97_templates_at_another_width():
    """Only name and width change; the historical matrix has no K239 cell and its helper refuses that width."""
    templates = {stratum: declared_cells(K97)[scenario] for stratum, scenario in NULL_CELLS.items()}
    assert c12.extended_cells(K97) == templates
    for stratum, cell in c12.extended_cells(c12.K239).items():
        own, template = asdict(cell), asdict(templates[stratum])
        assert {name for name in own if own[name] != template[name]} == {"name", "width"}
        assert cell.width == 239 and cell.name.startswith("K239_STRONG_QUARTER_X2_RAW")
    assert {cell.width for cell in MATRIX} == {K20, K97}
    with pytest.raises(ValueError):
        declared_cells(c12.K239)


def test_k97_inputs_rows_and_scores_equal_the_accepted_ones():
    """The adapters give the I04 cells, FIT, maps and both-sign rows; scores without a law equal I04 and R1."""
    own, accepted = c12.make_inputs(SEED, K97), run.make_inputs(SEED, K97, (c12.BACKGROUND,))
    assert own[2] == accepted[2] and list(own[0]) == list(accepted[0]) == ["GARCH_T7"]
    batches = zip(c12.deliveries(own, "DEV_ALT", 1), run.deliveries(accepted, "DEV_ALT", 1), strict=True)
    for (stratum, operators, raw), ((_, expected), frozen, rows, law) in batches:
        assert stratum == expected and raw.shape == (2, 375, K97)
        np.testing.assert_array_equal(operators.fit.rows, frozen.fit.rows)
        np.testing.assert_array_equal(operators.fitted["G0"].whitener, frozen.fitted["G0"].whitener)
        np.testing.assert_array_equal(raw, rows)
        paths, intensity = c12.score(operators, raw, "DEV_ALT", [])
        selected, _ = run.score_arms(frozen, rows, law, "DEV_ALT", [], diagonal=True, oracle=False)
        published, states = original.score(frozen, rows, law, "DEV_ALT", [])
        assert tuple(paths) == tuple(selected) == c12.ARMS
        np.testing.assert_array_equal(intensity, states)
        for arm, path in paths.items():
            np.testing.assert_array_equal(path, selected[arm])
            if arm in published:
                np.testing.assert_array_equal(path, published[arm])


def test_k239_signs_share_noise_and_strata_share_the_raw_shift(wide):
    """Signs agree before the onset and differ by a constant from it on; both strata carry the same raw shift."""
    shifts = []
    for _, _, raw in c12.deliveries(wide, "DEV_ALT", 1):
        plus, minus = raw
        np.testing.assert_array_equal(plus[:ONSET - 1], minus[:ONSET - 1])
        difference = (plus - minus)[ONSET - 1:]
        assert np.ptp(difference, axis=0).max() < 1e-9 < np.abs(difference).max()
        shifts.append(difference[0])
    np.testing.assert_allclose(*shifts, rtol=0.0, atol=1e-9)


def test_k239_covariances_have_fewer_rows_than_columns_and_stay_invertible(wide):
    """With 64 past rows the smallest eigenvalue of C_t is its shrinkage intensity; the dense solve is accurate."""
    _, operators, raw = next(c12.deliveries(wide, "DEV_NULL", 1))
    Y, _ = operators.transform(run.OPERATOR, operators.fit.canonical(raw))
    covariance, weight = run.past_covariance(Y[0, :run.MEMORY + 9])
    assert covariance.shape == (9, 239, 239) and run.MEMORY == 64
    np.testing.assert_allclose(np.linalg.eigvalsh(covariance)[:, 0], weight, rtol=1e-6)
    target = np.broadcast_to(Y[0, -1][:, None], (9, 239, 1))
    np.testing.assert_allclose(covariance @ np.linalg.solve(covariance, target), target, rtol=0.0, atol=1e-8)


def test_k239_scores_read_no_future_row(wide):
    """A shift of every row past day 150 moves no earlier path or shrinkage, and does move later paths."""
    rows = pd.DataFrame(c12.causality_rows(wide))
    assert len(rows) == 12 and set(rows["width"]) == {239} and set(rows["arm"]) == set(c12.ARMS)
    assert set(zip(rows["role"], rows["n_paths"])) == {("DEV_NULL", 1), ("DEV_ALT", 2)}
    assert rows["past_only"].all() and (rows["later_path_change"] > run.TOLERANCE).all()


@pytest.mark.parametrize("role", [role for role in ROLES if role not in ("DEV_NULL", "DEV_ALT")])
def test_final_roles_are_refused_before_any_draw(role):
    """CAL, HOLD, ALT and every other non-DEV role stop before the inputs are even read."""
    with pytest.raises(ValueError, match="DEV_NULL"):
        c12.deliveries(None, role, 1)


def test_the_profile_draws_dev_roles_only_and_gives_no_law_to_a_score(study):
    """Only DEV roles are drawn; every score call has no law, the diagonal arm and no oracle."""
    status, roles, laws, tables = study
    assert status == "PROFILED" and set(roles) == set(c12.DEV_ROLES)
    assert all(law is None and scope == dict(diagonal=True, oracle=False) for law, scope in laws)
    expected = dict(SETUP=1, CAUSALITY=12, PROFILE=4, PROJECTION=6, SUMMARY=1, COST=6)
    assert {name: len(table) for name, table in tables.items()} == expected
    assert set(tables["COST"]["suite"]) == set(c12.ARMS) and set(tables["COST"]["scored_paths"]) == {32}


def test_the_profile_measures_both_signs_and_a_memory_peak(study):
    """Batches hold 16 paths in both roles, wall time is delivery plus scoring, and the summary keeps the peak."""
    tables = study[3]
    profile = tables["PROFILE"]
    assert profile["role"].tolist() == ["DEV_NULL"] * 2 + ["DEV_ALT"] * 2
    assert profile["stratum"].tolist() == [*run.STRATA] * 2
    assert profile["n_base"].tolist() == [16, 16, 8, 8] and profile["n_signs"].tolist() == [1, 1, 2, 2]
    assert (profile["n_paths"] == 16).all() and (profile["scoring_seconds"] > 0.0).all()
    np.testing.assert_allclose(profile["wall_seconds"], profile["delivery_seconds"] + profile["scoring_seconds"])
    assert profile["peak_rss_mib"].min() > 0.0
    assert tables["SUMMARY"]["peak_rss_mib"].item() == profile["peak_rss_mib"].max()


def test_the_projection_keeps_roles_strata_and_workloads_apart(study):
    """CAL, HOLD and ALT have their declared bases, paths, batches and DEV reference; the total adds setup once."""
    projection, summary = study[3]["PROJECTION"], study[3]["SUMMARY"].iloc[0]
    plan = dict(CAL=("DEV_NULL", 256, 256, 16), HOLD=("DEV_NULL", 512, 512, 32), ALT=("DEV_ALT", 128, 256, 16))
    names = ["reference_role", "n_base", "n_paths", "n_batches"]
    total = summary["setup_seconds"]
    for role, workload in plan.items():
        own = projection[projection["role"] == role]
        assert own["stratum"].tolist() == [*run.STRATA]
        assert set(own[names].itertuples(index=False, name=None)) == {workload}
        np.testing.assert_allclose(own["projected_seconds"], own["n_batches"] * own["mean_batch_seconds"])
        assert summary[f"{role.lower()}_projected_seconds"] == pytest.approx(own["projected_seconds"].sum())
        total += own["projected_seconds"].sum()
    assert summary["total_projected_seconds"] == pytest.approx(total)
    assert summary["planned_stratum_batches"] == 128


def test_a_score_that_reads_the_future_stops_before_timing(monkeypatch):
    """Negative control: a path that uses the last row ends the run before any profile batch."""
    frozen, saved = c12.score, []

    def leaking(operators, raw, role, ledger):
        paths, intensity = frozen(operators, raw, role, ledger)
        return {arm: path + raw[:, -1, :1] for arm, path in paths.items()}, intensity

    monkeypatch.setattr(c12, "score", leaking)
    status = c12.run_profile(SEED, K20, lambda name, rows: saved.append(name), 1)
    assert status == "CAUSALITY_VIOLATION" and saved == ["SETUP", "CAUSALITY"]


def test_the_command_fixes_width_root_and_scope(tmp_path, monkeypatch):
    """The plan is written with K239, the C12 root, a Gaussian-reference J, DEV draws and no oracle."""
    output, calls = tmp_path / "profile", []

    def capture(*plan):
        calls.append(plan)
        return "PROFILED"

    monkeypatch.setattr(c12, "run_profile", capture)
    assert c12.main(["--output", str(output)]) == 0
    (seed, width, _, batches), = calls
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert (seed, width, batches) == (c12.SEED, 239, c12.BATCHES)
    assert (record["seed"], record["width"], record["status"]) == (seed, width, "DEV_PROFILE_ONLY")
    assert [cell["width"] for cell in record["cells"]] == [239, 239] and "oracle" not in record["formula"]
    assert record["data"]["j_meaning"] == {"GARCH_T7": "GAUSSIAN_REFERENCE_ONLY"}
    assert record["roles"]["drawn"] == ["DEV_NULL", "DEV_ALT"]
    assert record["roles"]["planned"] == dict(CAL=256, HOLD=512, ALT=128)
    assert set(record["arms"]) == set(c12.ARMS) and "VARIANCE_MINUS_DIAGONAL" in record["edges"]
    earlier = (run.SEED, run.DIAGONAL_SEED, run.SELECTED_SEED, original.SEED)
    others = {str(root_seed(other, width, role, "NOISE")) for other in earlier for role in ROLES}
    assert len(set(record["role_roots"].values()) - others) == len(ROLES)


@pytest.mark.parametrize("extra", [["--batches", "0"], ["--batches", "5"], ["--seed", "1"], ["--n-hold", "512"]])
def test_invalid_or_final_role_arguments_are_refused(tmp_path, extra):
    """Batch counts outside the small range, another root and any final-role size end before a directory is made."""
    output = tmp_path / "refused"
    with pytest.raises(SystemExit):
        c12.main(["--output", str(output), *extra])
    assert not output.exists()


def test_the_root_seed_is_new():
    """No other experiment module names this root seed."""
    own = Path(c12.__file__)
    others = [path for path in own.parent.glob("*.py") if path.name != own.name]
    assert not [path.name for path in others if str(c12.SEED) in path.read_text(encoding="utf-8")]

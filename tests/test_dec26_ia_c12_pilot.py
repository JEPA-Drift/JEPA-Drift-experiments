"""C12 pilot: the command is locked to its profile, roles run CAL, HOLD, ALT, and signs pair inside bases."""
import json
import shutil
from itertools import groupby
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_c12 as c12
from experiments import dec26_ia_c12_pilot as pilot
from experiments import dec26_ia_i01 as run
from experiments.ia_day_design import ALPHAS, K20

SEED, TINY = 7, dict(CAL=20, HOLD=4, ALT=9)
PROFILE = Path(c12.__file__).resolve().parents[1] / "results/dec27_ia/c12_k239_dev_profile"


@pytest.fixture(scope="module")
def study():
    """(ordered draw and save events, {table: frame}) of one tiny K20 pilot at the test seed."""
    events, tables, deliver = [], {}, run.deliver_law

    def drawn(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def save(name, rows):
        events.append(f"{name} SAVED")
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "deliver_law", drawn)
        pilot.run_pilot(SEED, K20, save, TINY)
    return events, tables


@pytest.fixture
def undrawn(monkeypatch):
    """Fail the test if any input is built or any role row is drawn."""
    def refuse(*args, **kwargs):
        pytest.fail("the command went past its profile check")

    monkeypatch.setattr(c12, "make_inputs", refuse)
    monkeypatch.setattr(run, "deliver_law", refuse)


def test_each_role_is_drawn_once_after_the_previous_table(study):
    """Cutoffs are saved before the first HOLD row, HOLD risk before the first ALT row, and no role comes back."""
    events, tables = study
    assert [event for event, _ in groupby(events)] == [
        "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "ALT", "OUTCOMES SAVED", "SIGNED SAVED", "PAIRED SAVED",
        "COST SAVED", "RESOURCES SAVED"]
    expected = dict(CALIBRATION=9, HOLD=18, OUTCOMES=18, SIGNED=36, PAIRED=108, COST=12, RESOURCES=4)
    assert {name: len(table) for name, table in tables.items()} == expected


def test_cost_and_memory_are_measured_for_every_arm_and_role(study):
    """Path denominators count both strata and both ALT signs; elapsed time and peak memory never decrease."""
    cost, resources = study[1]["COST"], study[1]["RESOURCES"]
    paths = cost.pivot(index="cohort", columns="suite", values="scored_paths")
    assert set(paths.columns) == {"ALL_ARMS_WALL", *c12.ARMS} and (cost["seconds"] > 0.0).all()
    for role, count in dict(CAL=40, HOLD=8, ALT=36).items():
        assert (paths.loc[role] == count).all()
    assert resources["stage"].tolist() == ["SETUP", "CAL", "HOLD", "ALT"]
    for name in ("elapsed_seconds", "peak_rss_mib"):
        assert resources[name].is_monotonic_increasing and resources[name].min() > 0.0


@pytest.mark.parametrize("width, bases", [(K20, 9), (c12.K239, 1)])
def test_the_three_paths_are_the_accepted_ones_without_a_law(width, bases, monkeypatch):
    """Every arm path equals the I04 cohort bit for bit over full and partial batches, with no law supplied."""
    inputs, laws, score = c12.make_inputs(SEED, width), [], run.score_arms

    def keep(key, path):
        return path.T

    def scored(operators, raw, law, role, ledger, **scope):
        laws.append(law)
        return score(operators, raw, law, role, ledger, **scope)

    accepted = run.cohort(inputs, "DEV_ALT", bases, keep, [], diagonal=True, oracle=False)
    monkeypatch.setattr(run, "score_arms", scored)
    own = pilot.cohort(inputs, "DEV_ALT", bases, keep, [])
    assert list(own) == list(accepted) and {arm for _, _, arm in own} == set(c12.ARMS)
    for key, paths in own.items():
        assert paths.shape == (375, 2 * bases)
        np.testing.assert_array_equal(paths, accepted[key])
    assert laws and all(law is None for law in laws)


def test_cutoffs_and_risks_are_strict_joins(study):
    """One composite cutoff serves both strata, and every risk is the HOLD risk of its own stratum, arm and alpha."""
    tables = study[1]
    cal, hold = tables["CALIBRATION"], tables["HOLD"]
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()
    cuts = cal.set_index(["arm", "nominal_alpha"])["cutoff"]
    risks = hold.set_index(["stratum", "arm", "nominal_alpha"])["risk"]
    assert cuts.index.is_unique and risks.index.is_unique and set(cal["nominal_alpha"]) == set(ALPHAS)
    cuts, risks = cuts.to_dict(), risks.to_dict()
    for name in ("HOLD", "OUTCOMES", "SIGNED"):
        table = tables[name]
        assert table["cutoff"].tolist() == [cuts[key] for key in zip(table["arm"], table["nominal_alpha"])]
    for name, arm, column in (
            ("OUTCOMES", "arm", "hold_risk"), ("PAIRED", "arm", "arm_hold_risk"),
            ("PAIRED", "reference_arm", "reference_hold_risk")):
        table = tables[name]
        keys = zip(table["stratum"], table[arm], table["nominal_alpha"])
        assert table[column].tolist() == [risks[key] for key in keys]


@pytest.mark.parametrize("fault, stratum, tampered", [
    ("missing", "QUARTER_X2", lambda rows: rows[:-1]), ("duplicated", "QUARTER_X2", lambda rows: rows + rows[-1:]),
    ("unexpected", "OTHER", lambda rows: rows + [dict(rows[-1], stratum="OTHER")])])
def test_a_missing_hold_reference_stops_the_run(monkeypatch, fault, stratum, tampered):
    """Negative control: a HOLD table off its roster is saved, then named in the error, and ALT is never entered."""
    saved, entered, complete, cohort = [], [], run.hold_rows, pilot.cohort

    def entering(inputs, role, *args):
        entered.append(role)
        return cohort(inputs, role, *args)

    monkeypatch.setattr(pilot, "cohort", entering)
    monkeypatch.setattr(run, "hold_rows", lambda cuts, hold: tampered(complete(cuts, hold)))
    with pytest.raises(ValueError, match=f"{fault}: .*'{stratum}'"):
        pilot.run_pilot(SEED, K20, lambda name, rows: saved.append(name), dict(CAL=2, HOLD=2, ALT=2))
    assert saved == ["CALIBRATION", "HOLD"] and entered == ["CAL", "HOLD"]


def test_signed_counts_and_paired_losses_follow_explicit_first_hits(study):
    """Hits recomputed day by day give each signed row; contrasts average the signs of a base before the interval."""
    tables, days = study[1], {}
    cuts = tables["CALIBRATION"].set_index(["arm", "nominal_alpha"])["cutoff"].to_dict()
    for (_, stratum), operators, raw, _ in run.deliveries(c12.make_inputs(SEED, K20), "ALT", TINY["ALT"]):
        for arm, path in c12.score(operators, raw, "ALT", [])[0].items():
            for alpha in ALPHAS:
                hits = [next((day for day, value in enumerate(row, 1) if day >= 65 and value > cuts[arm, alpha]), -1)
                        for row in path]
                days.setdefault((stratum, arm, alpha), []).append(np.reshape(hits, (2, -1)))
    days = {key: np.concatenate(parts, axis=1) for key, parts in days.items()}
    losses = {key: np.where((hit >= 126) & (hit <= 250), hit - 125, 125) for key, hit in days.items()}
    signed = tables["SIGNED"]
    for row in signed.to_dict("records"):
        key, sign = (row["stratum"], row["arm"], row["nominal_alpha"]), ("PLUS", "MINUS").index(row["sign"])
        hit = days[key][sign]
        early, useful = (hit >= 65) & (hit < 126), (hit >= 126) & (hit <= 250)
        counts = [int(group.sum()) for group in (early, useful, hit > 250, hit == -1)]
        assert [row[f"count_{name}"] for name in ("early", "useful", "late", "absent")] == counts
        assert row["n_base"] == sum(counts) == TINY["ALT"]
        assert row["prealarm_share"] == pytest.approx(early.mean())
        assert row["mean_capped_loss"] == pytest.approx(losses[key][sign].mean())
    assert (signed["count_useful"] > 0).any()
    paired = tables["PAIRED"]
    paired = paired[(paired["role"] == "ALT") & (paired["outcome"] == "CAPPED_LOSS")]
    assert len(paired) == 18 and (paired["edge"] == "VARIANCE_MINUS_DIAGONAL").sum() == 6
    for row in paired.to_dict("records"):
        own, reference = (losses[row["stratum"], row[name], row["nominal_alpha"]] for name in ("arm", "reference_arm"))
        difference = (own - reference).mean(axis=0)
        half = 1.96 * difference.std(ddof=1) / np.sqrt(TINY["ALT"])
        assert row["n_base"] == TINY["ALT"] and row["estimate"] == pytest.approx(difference.mean())
        assert (row["upper"] - row["lower"]) / 2.0 == pytest.approx(half, rel=1e-3, abs=1e-9)


def test_the_pinned_digests_are_those_of_the_profile_manifest():
    """The seven pins equal SHA256SUMS, and the real profile passes both the file and the design checks."""
    lines = (PROFILE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert {name: digest for digest, name in map(str.split, lines)} == dict(pilot.PROFILE_SHA256)
    lineage = pilot.verify_profile(PROFILE)
    assert lineage["sha256"] == dict(pilot.PROFILE_SHA256)
    assert lineage["slowest_projected_seconds"] == pytest.approx(1749.972618, abs=1e-6)
    written = pd.read_csv(PROFILE / "SUMMARY.csv", dtype=str, float_precision="round_trip").iloc[0]
    assert lineage["slowest_projected_seconds"] == float(written["slowest_total_projected_seconds"])
    assert lineage["peak_rss_mib"] == float(written["peak_rss_mib"])


def test_the_command_runs_the_profiled_selection_only(tmp_path, monkeypatch):
    """The plan holds lineage, sizes and source pins before the run, which gets the profiled seed, width and sizes."""
    output, calls = tmp_path / "pilot", []

    def capture(seed, width, save, sizes):
        calls.append((seed, width, sizes, (output / "DESIGN.json").exists()))

    monkeypatch.setattr(pilot, "run_pilot", capture)
    assert pilot.main(["--output", str(output), "--profile", str(PROFILE)]) == 0
    sizes = dict(CAL=256, HOLD=512, ALT=128)
    assert calls == [(c12.SEED, 239, sizes, True)]
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    profiled = json.loads((PROFILE / "DESIGN.json").read_text(encoding="utf-8"))
    for name in ("seed", "width", "cells", "arms", "edges", "formula", "clock", "fit", "data", "role_roots"):
        assert record[name] == profiled[name]
    assert record["sizes"] == sizes and record["profile"]["sha256"] == dict(pilot.PROFILE_SHA256)
    assert record["calibration"]["alphas"] == list(ALPHAS) and "oracle" not in record["formula"]
    pins = record["score_pin"]
    assert set(pins["sources"]) == set(pilot.SOURCES) and pins["driver"] == pilot.sha256(pilot.__file__)
    assert all(len(digest) == 64 for digest in pins["sources"].values())


@pytest.mark.parametrize("name", ["DESIGN.json", "SUMMARY.csv"])
def test_a_changed_profile_file_is_refused_before_any_draw(tmp_path, undrawn, capsys, name):
    """One added byte in a profile file ends the command without inputs, rows or an output directory."""
    copy, output = tmp_path / "profile", tmp_path / "refused"
    shutil.copytree(PROFILE, copy)
    with (copy / name).open("a", encoding="utf-8") as stream:
        stream.write("\n")
    with pytest.raises(SystemExit):
        pilot.main(["--output", str(output), "--profile", str(copy)])
    assert name in capsys.readouterr().err and not output.exists()


@pytest.mark.parametrize("name, value, field", [
    ("PILOT", MappingProxyType(dict(CAL=256, HOLD=1024, ALT=128)), "roles"), ("SEED", SEED, "seed")])
def test_a_design_that_left_the_profile_is_refused_before_any_draw(
        tmp_path, undrawn, monkeypatch, capsys, name, value, field):
    """With the genuine profile, a resized role or another root is named and refused before inputs exist."""
    output = tmp_path / "refused"
    monkeypatch.setattr(c12, name, value)
    with pytest.raises(SystemExit):
        pilot.main(["--output", str(output), "--profile", str(PROFILE)])
    error = capsys.readouterr().err
    assert "differs from the profiled one" in error and field in error and not output.exists()


@pytest.mark.parametrize("extra", [
    [], ["--profile", "absent"], ["--profile", str(PROFILE), "--seed", "1"],
    ["--profile", str(PROFILE), "--width", "97"], ["--profile", str(PROFILE), "--n-hold", "8"]])
def test_a_missing_profile_or_another_selection_is_refused(tmp_path, undrawn, extra):
    """The command has no seed, width or size option and does not start without its profile."""
    output = tmp_path / "refused"
    with pytest.raises(SystemExit):
        pilot.main(["--output", str(output), *extra])
    assert not output.exists()


def test_an_existing_output_is_never_overwritten(tmp_path, undrawn):
    """A second run into the same directory is refused and leaves it empty."""
    with pytest.raises(SystemExit):
        pilot.main(["--output", str(tmp_path), "--profile", str(PROFILE)])
    assert not list(tmp_path.iterdir())

"""Contracts of F28-I01: unchanged C08 calls, causal prefixes, FIT disposition, hit order, counts and role gating."""
import hashlib
import json
import math
from itertools import groupby

import numpy as np
import pytest

from experiments import dec28_ia_f28_i01 as run
from jepadrift.monitors import online_kernel_cusum as c08
from jepadrift.monitors.cusum import bilateral_delay_vec, cusum_max_bilateral_vec

SMALL = {"DEV": 2, "CAL": 19, "HOLD": 2, "ALT": 2}


@pytest.fixture(scope="module")
def frozen():
    return run.freeze("DEV_FIT")[0]


def test_c08_entry_points_are_called_unchanged(frozen, monkeypatch):
    calls = []

    def recorded(rows, **options):
        calls.append(options)
        return c08.fit_kernel_cusum(rows, **options)

    monkeypatch.setattr(run, "fit_kernel_cusum", recorded)
    run.fit_kernel(run.fit_rows("DEV_FIT"))
    assert calls[0] == dict(block_sizes=(4, 8, 16), reference_blocks=3)
    assert run.score_kernel_cusum is c08.score_kernel_cusum
    assert run.committed_sources() in ("MATCH", "UNAVAILABLE")
    rows = run.draw("DEV_NULL", range(2))[0]
    expected = [c08.score_kernel_cusum(frozen.kernel, row[64:])[0] for row in rows]
    path = run.kernel_path(frozen, rows)
    np.testing.assert_array_equal(path[:, 64:], expected)
    assert path.shape == (2, 375) and not path[:, :64].any()


def test_moment_control_is_the_existing_bilateral_page_maximum(frozen):
    rows = run.draw("DEV_NULL", range(3))[0]
    value = np.moveaxis((rows[:, 64:] - frozen.center) / frozen.scale, 1, 2)
    streams = ((value, 0.125), (value ** 2 - 1.0, 0.25))
    path = run.moment_path(frozen, rows)
    peaks = np.maximum.reduce([cusum_max_bilateral_vec(x, drift).max(axis=1) for x, drift in streams])
    np.testing.assert_allclose(run.maxima(run.MOMENT, path), peaks, rtol=0, atol=1e-12)
    cutoff = 0.5 * float(peaks.min())
    first = np.stack([bilateral_delay_vec(x, drift, cutoff) for x, drift in streams])
    expected = np.where(first < 0, 375, first).min(axis=(0, 2)) + 65
    np.testing.assert_array_equal(run.hits_at({run.MOMENT: cutoff})(run.MOMENT, path), expected)


def test_scores_are_causal_and_ignore_rows_before_day_65(frozen):
    rows = run.draw("DEV_NULL", range(1))[0]
    future, past = rows.copy(), rows.copy()
    future[:, 200:] += 10.0
    past[:, :64] += 10.0
    for score in run.ARMS.values():
        path = score(frozen, rows)
        altered = score(frozen, future)
        np.testing.assert_array_equal(altered[:, :200], path[:, :200])
        assert (altered[:, 200:] != path[:, 200:]).any()
        np.testing.assert_array_equal(score(frozen, past), path)


def test_alt_cells_share_innovations_and_end_on_day_189():
    up, down, double, half = cells = run.draw("DEV_ALT", range(2))
    step = (slice(None), slice(125, 189), 0)
    np.testing.assert_allclose(up[step] - down[step], 1.0, rtol=0, atol=1e-12)
    np.testing.assert_allclose(double[step], math.sqrt(2.0) * (up[step] - 0.5), rtol=0, atol=1e-12)
    np.testing.assert_allclose(half[step], math.sqrt(0.5) * (up[step] - 0.5), rtol=0, atol=1e-12)
    for cell in cells:
        cell[step] = 0.0
        np.testing.assert_array_equal(cell, up)
    assert len({run.generator(role, 0).standard_normal() for role in run.ROLES}) == len(run.ROLES)


def test_invalid_variance_disposition():
    fallback, failed = run.witnesses().values()
    kernel, attempts = run.fit_kernel(fallback)
    assert [(row["reference_blocks"], row["disposition"]) for row in attempts] == [(3, "REFUSED"), (1, "ACCEPTED")]
    assert attempts[0]["reason"] == run.VARIANCE_REFUSAL and (kernel.variance > 0.0).all()
    assert (attempts[1]["reference_rows"], attempts[1]["warm_start_rows"]) == (16, 15)
    np.testing.assert_array_equal(np.concatenate([*kernel.blocks, kernel.warm_start]), fallback[97:])
    kernel, attempts = run.fit_kernel(failed)
    assert kernel is None and [row["reason"] for row in attempts] == [run.VARIANCE_REFUSAL] * 2
    kernel, attempts = run.fit_kernel(np.ones((128, 8)))
    assert kernel is None and len(attempts) == 1 and "bandwidth" in attempts[0]["reason"]


def test_invalid_final_fit_stops_before_cal(monkeypatch):
    saved = []
    monkeypatch.setattr(run, "fit_rows", lambda role: run.witnesses()[run.FAILED_WITNESS])
    monkeypatch.setattr(run, "draw", lambda role, bases: pytest.fail(f"{role} was drawn"))
    result, ready = run.run_pilot(lambda name, rows: saved.append(name))
    assert (result["status"], result["reason"]) == ("PILOT_FAILED_CLOSED_INVALID_FIT", run.VARIANCE_REFUSAL)
    assert saved == ["FIT"] and ready is None


def test_first_crossing_is_strict_and_starts_on_day_65():
    path = np.zeros((3, 375))
    path[0, 63], path[0, 64], path[0, 129], path[0, 140] = 9.0, 1.0, 1.5, 9.0
    path[1, 64] = 1.5
    assert run.hits_at({"ARM": 1.0})("ARM", path).tolist() == [130, 65, -1]
    assert run.hits_at({"ARM": math.inf})("ARM", path).tolist() == [-1, -1, -1]
    np.testing.assert_array_equal(run.maxima("ARM", path), [9.0, 1.5, 0.0])
    assert run.strict_cutoff(np.arange(512.0), run.ALPHA) == (487.0, 488)


def test_counts_loss_delay_and_paired_aggregation():
    days = np.array([65, 125, 126, 189, 190, -1])
    missed = np.full((4, 6), -1)
    hits = {run.KERNEL: np.stack([days, days[::-1], *missed[2:]]), run.MOMENT: missed}
    risk = {arm: dict(hold_risk_estimate=value) for arm, value in ((run.KERNEL, 0.05), (run.MOMENT, 0.04))}
    cuts = dict.fromkeys(run.ARMS, 1.0)
    rows = {(row["arm"], row["target"], row["sign"]): row for row in run.outcome_rows(cuts, hits, risk)}
    names = ("n_base", "n_paths", "count_early", "count_useful", "count_late", "count_absent")
    assert len(rows) == 12
    assert [rows[run.KERNEL, "LOCATION", "PLUS"][name] for name in names] == [6, 6, 2, 2, 1, 1]
    assert [rows[run.KERNEL, "LOCATION", "BOTH"][name] for name in names] == [6, 12, 4, 4, 2, 2]
    for sign in ("PLUS", "MINUS", "BOTH"):
        row = rows[run.KERNEL, "LOCATION", sign]
        assert (row["capped_days_estimate"], row["mean_delay_given_useful"]) == (pytest.approx(53.5), 32.5)
    missing = rows[run.KERNEL, "SHAPE", "BOTH"]
    assert missing["capped_days_estimate"] == 64.0 and math.isnan(missing["mean_delay_given_useful"])
    paired = {(row["target"], row["sign"], row["outcome"]): row for row in run.paired_rows("ALT", hits, risk)}
    both, plus = (paired["LOCATION", sign, "CAPPED_DAYS"] for sign in ("BOTH", "PLUS"))
    assert both["estimate"] == pytest.approx(-10.5) and (both["n_base"], both["n_reference_larger"]) == (6, 2)
    assert plus["n_reference_larger"] == 1 and plus["arm_hold_risk_estimate"] == 0.05
    assert plus["reference_hold_risk_estimate"] == 0.04
    assert paired["SHAPE", "BOTH", "USEFUL_RECALL"]["estimate"] == 0.0


def test_reviewed_profile_gates_the_final_roles_in_order(tmp_path, monkeypatch):
    events, generator, writer = [], run.generator, run.save_fair_csv

    def drawn(role, base):
        events.append(f"draw {role}")
        return generator(role, base)

    def written(table, path):
        events.append(f"save {path.stem}")
        writer(table, path)

    def launch(name, *gate):
        events.clear()
        stage = "pilot" if gate else "profile"
        code = run.main(["--stage", stage, "--output", str(tmp_path / name), *gate])
        return code, json.loads((tmp_path / name / "RUN.json").read_text()), [event for event, _ in groupby(events)]

    for name, value in dict(SIZES=SMALL, REPEATS=1, generator=drawn, save_fair_csv=written,
                            committed_sources=lambda: "MATCH").items():
        monkeypatch.setattr(run, name, value)
    code, profile, seen = launch("dev")
    assert (code, profile["status"]) == (0, "PROFILE_COMPLETE")
    assert {event for event in seen if event.startswith("draw")} == {"draw DEV_FIT", "draw DEV_NULL", "draw DEV_ALT"}
    assert set(profile["projected_seconds_by_workload"]) == {"CAL", "HOLD", "ALT"}
    source = tmp_path / "dev" / "RUN.json"
    sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    reviewed = ("--profile", str(source), "--profile-sha256", sha256, "--ceiling-seconds")
    for name, gate, reason in (
            ("stale", (*reviewed[:3], "0" * 64, "--ceiling-seconds", "1e6"), "NOT_THE_REVIEWED_DEV_PROFILE"),
            ("costly", (*reviewed, "1e-9"), "PROJECTION_ABOVE_CEILING")):
        code, record, seen = launch(name, *gate)
        assert (code, record["refusal"], seen) == (3, reason, [])
    code, record, seen = launch("final", *reviewed, "1e6")
    assert (code, record["status"]) == (0, "PILOT_COMPLETE")
    assert seen == ["draw FIT", "save FIT", "draw CAL", "save CALIBRATION", "draw HOLD", "save HOLD",
                    "save HOLD_PAIRED", "draw ALT", "save OUTCOMES", "save PAIRED", "save COST"]
    ready = json.loads((tmp_path / "final" / "READY.json").read_text())
    assert ready["status"] == "READY" and ready["inputs"]["fit"]["shape"] == [128, 8]
    assert ready["lineage"]["profile_sha256"] == sha256 and ready["lineage"]["files"].items() <= record["files"].items()
    (tmp_path / "dev" / "PROFILE.csv").write_text("altered\n")
    code, record, seen = launch("altered", *reviewed, "1e6")
    assert (code, record["refusal"], seen) == (3, "DEV_PROFILE_TABLES_ALTERED", [])

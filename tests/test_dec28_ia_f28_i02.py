"""Contracts of F28-I02: accepted inputs, exact moments, prefix pairing, transport scope, signed counts and role gate."""
import csv
import hashlib
import json
import math
from itertools import groupby, product

import numpy as np
import pytest

from experiments import dec28_ia_f28_i01 as i01
from experiments import dec28_ia_f28_i02 as run
from jepadrift.monitors import online_kernel_cusum as c08

SMALL = dict(DEV=2, CAL=19, HOLD_IID=2, HOLD_AR=2, ALT=2)
FOLDER = run.REPO / run.ACCEPTED_DIR


@pytest.fixture(scope="module")
def frozen():
    return i01.freeze("DEV_FIT")[0]


def test_accepted_cutoffs_are_the_published_doubles():
    inputs = run.accepted()
    with open(FOLDER / "CALIBRATION.csv", newline="") as stream:
        published = {row["arm"]: row["cutoff"] for row in csv.DictReader(stream)}
    assert list(published) == list(i01.ARMS)
    for arm, text in published.items():
        assert inputs.cutoffs[arm] == float(text) and f"{inputs.cutoffs[arm]:.17g}" == text
    with pytest.raises(TypeError):
        inputs.cutoffs[i01.KERNEL] = 0.0
    assert run.PILOT_COMMIT == "65ef1e8daee819a2f7f8ee72fb5ba50f89abe2c4"
    assert i01.C08_COMMIT == "c4917839d50863d80a2a514235211bbc5f2095e4"
    assert run.committed_inputs() in ("MATCH", "UNAVAILABLE")


def test_altered_accepted_files_are_refused(tmp_path, monkeypatch):
    copy = tmp_path / "copy"
    copy.mkdir()
    for name in ("READY.json", *run.ACCEPTED_SHA256):
        (copy / name).write_bytes((FOLDER / name).read_bytes())
    monkeypatch.setattr(run, "ACCEPTED_DIR", str(copy))
    run.accepted()
    original = (copy / "CALIBRATION.csv").read_bytes()
    (copy / "CALIBRATION.csv").write_bytes(original.replace(b"3.5264992272608722", b"3.5264992272608731"))
    with pytest.raises(run.TransportError, match="CALIBRATION.csv is not the accepted"):
        run.accepted()
    (copy / "CALIBRATION.csv").write_bytes(original)
    record = json.loads((copy / "READY.json").read_text())
    cutoffs = record["frozen"]["cutoffs"]
    cutoffs[i01.KERNEL] = math.nextafter(cutoffs[i01.KERNEL], 4.0)
    (copy / "READY.json").write_text(json.dumps(record))
    with pytest.raises(run.TransportError, match="different cutoffs"):
        run.accepted()


def test_accepted_fit_is_redrawn_and_checked_before_use():
    inputs = run.accepted()
    state, record = run.accepted_state(inputs)
    rows = i01.fit_rows("FIT")
    assert hashlib.sha256(rows.tobytes()).hexdigest() == record["fit_sha256"] == run.FIT_SHA256
    assert state.kernel.blocks.shape == (3, 16, 8) and record["active_state_floats"] == 2304
    assert record["largest_relative_gap"] <= 1e-12
    np.testing.assert_array_equal(state.kernel.warm_start, rows[-15:])
    for changed, reason in (
            (inputs._replace(fit=dict(inputs.fit, fit_sha256="0" * 64)), "fingerprint"),
            (inputs._replace(fit=dict(inputs.fit, reference_rows=16)), "block policy")):
        with pytest.raises(run.TransportError, match=reason):
            run.accepted_state(changed)


def test_cohorts_read_the_unchanged_causal_scores_on_marginal_scale_rows(frozen):
    assert i01.score_kernel_cusum is c08.score_kernel_cusum
    rows = run.draw("DEV_NULL_AR", range(2))[0]
    future = rows.copy()
    future[:, 200:] += 10.0
    values, cost = run.cohort("DEV_NULL_AR", 2, frozen, run.maxima)
    cuts = dict.fromkeys(run.sources(run.AR), {arm: 0.5 * float(values[arm][run.PEAK].min()) for arm in i01.ARMS})
    hits, _ = run.cohort("DEV_NULL_AR", 2, frozen, run.hits_at(cuts, run.AR))
    for arm, score in i01.ARMS.items():
        path = score(frozen, rows)
        np.testing.assert_array_equal(values[arm][run.PEAK], i01.path_maxima(path)[None])
        for source, cut in cuts.items():
            np.testing.assert_array_equal(hits[arm][source], i01.strict_first_hit(path, cut[arm])[None])
        np.testing.assert_array_equal(score(frozen, future)[:, :200], path[:, :200])
    assert (cost["n_base"], cost["n_paths"]) == (2, 2)


def test_null_and_target_share_every_second_moment_but_not_the_fourth():
    maps = run.ar_rows(np.eye(run.LENGTH)[:, :, None])[:, :, 0]
    days = np.arange(run.LENGTH)
    np.testing.assert_allclose(maps.T @ maps, run.PHI ** np.abs(days[:, None] - days), rtol=0, atol=1e-12)
    multipliers, excess = np.array(run.MULTIPLIERS), np.zeros(run.LENGTH)
    excess[125:189] = 3.0 * (multipliers ** 2).mean() - 3.0
    assert multipliers.mean() == 1.0 and run.PHI == 0.4
    assert excess[125] == run.EXCESS == 1.6875
    np.testing.assert_allclose(excess @ maps ** 4, run.row_cumulants(), rtol=0, atol=1e-12)
    rows = {(row["law"], row["day"]): row for row in run.moment_rows()}
    for day in run.MOMENT_DAYS:
        null, target = rows[run.AR, day], rows[run.EQUAL_MOMENT, day]
        for name in ("innovation_mean", "innovation_variance", "row_mean", "row_variance", "lag_one_covariance"):
            assert null[name] == target[name]
        assert (target["innovation_excess_kurtosis"] > 0.0) == (126 <= day <= 189)
    kurtosis = [rows[run.EQUAL_MOMENT, day]["row_excess_kurtosis"] for day in (125, 126, 190)]
    assert kurtosis[0] == 0.0 and kurtosis[1] == pytest.approx(0.84 ** 2 * 1.6875) and kurtosis[2] > 0.0


def test_orientations_share_regimes_prefix_and_other_coordinates():
    bases, pulse = range(2), (slice(None), slice(125, 189), 0)
    normal, regimes = run.normals("DEV_ALT", bases), run.regimes("DEV_ALT", bases)
    background = run.ar_rows(normal)
    cells = dict(zip(run.CELLS, run.draw("DEV_ALT", bases)))
    assert set(np.unique(regimes)) == {0.25, 1.75} and regimes.shape == (2, 64)
    for sign, orientation in run.ORIENTATIONS.items():
        path = cells[run.EQUAL_MOMENT, sign]
        innovation = (path[:, 1:] - run.PHI * path[:, :-1]) / run.GAIN
        expected = normal.copy()
        expected[pulse] *= orientation * np.sqrt(regimes)
        np.testing.assert_allclose(innovation, expected[:, 1:], rtol=0, atol=1e-12)
        np.testing.assert_array_equal(path[:, :125], background[:, :125])
        np.testing.assert_array_equal(path[..., 1:], background[..., 1:])
        assert (path[:, 189, 0] != background[:, 189, 0]).all()
    for (target, sign), (mean, variance) in i01.CELLS.items():
        expected = background.copy()
        expected[pulse] = mean + math.sqrt(variance) * background[pulse]
        np.testing.assert_array_equal(cells[target, sign], expected)


def test_roles_are_independent_of_each_other_and_of_f28_i01():
    own = [run.seed_sequence(*key) for key in product(run.ROLES, range(2), run.STREAMS)]
    old = [np.random.SeedSequence([i01.SEED, i01.NAMESPACE], spawn_key=key)
           for key in product(i01.ROLES.values(), range(2))]
    assert len({tuple(sequence.generate_state(4)) for sequence in own + old}) == 28 + 14


def test_invalid_paths_stay_in_the_denominator(frozen, monkeypatch):
    rows = run.draw("DEV_NULL_AR", range(2))
    rows[0, 1, 70, 3] = math.nan
    monkeypatch.setattr(run, "draw", lambda role, bases: rows)
    cuts = dict.fromkeys(run.sources(run.AR), dict.fromkeys(i01.ARMS, 0.0))
    hold, _ = run.cohort("DEV_NULL_AR", 2, frozen, run.hits_at(cuts, run.AR))
    table = run.hold_rows(run.AR, hold, cuts)
    names = ("n_base", "n_invalid", "hold_risk_n", "hold_risk_events", "count_absent")
    assert [[row[name] for name in names] for row in table] == [[2, 1, 2, 1, 1]] * 4
    peaks, _ = run.cohort("DEV_NULL_AR", 2, frozen, run.maxima)
    assert run.invalid_paths(peaks) == dict.fromkeys(i01.ARMS, 1)


def test_transport_is_descriptive_and_the_matched_cutoff_has_no_iid_reading():
    cuts = {run.MATCHED: dict.fromkeys(i01.ARMS, 2.0), run.HISTORICAL: dict.fromkeys(i01.ARMS, 1.0)}
    matched, stress = (run.identity(i01.KERNEL, source, run.AR, cuts) for source in (run.MATCHED, run.HISTORICAL))
    assert (matched["cutoff"], matched["nominal_alpha"]) == (2.0, 0.05)
    assert stress["cutoff"] == 1.0 and math.isnan(stress["nominal_alpha"])
    assert stress["reading"] == "TRANSPORT_STRESS" and stress["scope"].startswith("DESCRIPTIVE_ONLY")
    assert run.sources(run.IID) == [run.HISTORICAL]
    with pytest.raises(KeyError):
        run.identity(i01.KERNEL, run.MATCHED, run.IID, cuts)
    assert run.strict_cutoff(np.arange(512.0), run.ALPHA) == (487.0, 488)


def test_signed_counts_loss_delay_and_paired_contrasts():
    days, missed = np.array([65, 125, 126, 189, 190, -1]), np.full((6, 6), -1)
    hits = np.stack([days, days[::-1], *missed[2:4], days, days])
    valid = np.ones((6, 6), dtype=bool)
    alt = {
        i01.KERNEL: {run.MATCHED: hits, run.HISTORICAL: missed, run.VALID: valid},
        i01.MOMENT: {run.MATCHED: missed, run.HISTORICAL: missed, run.VALID: valid}}
    cuts = dict.fromkeys(run.sources(run.AR), dict.fromkeys(i01.ARMS, 1.0))
    keys = product(i01.ARMS, (run.MATCHED, run.HISTORICAL))
    risk = {key: dict(hold_risk_estimate=value) for key, value in zip(keys, (0.05, 0.2, 0.04, 0.3))}
    rows = {(row["arm"], row["cutoff_source"], row["target"], row["sign"]): row
            for row in run.outcome_rows(alt, cuts, risk)}
    names = ("n_base", "n_paths", "count_early", "count_useful", "count_late", "count_absent")
    assert len(rows) == 36
    assert [rows[i01.KERNEL, run.MATCHED, "LOCATION", "PLUS"][name] for name in names] == [6, 6, 2, 2, 1, 1]
    for target in ("LOCATION", run.EQUAL_MOMENT):
        row = rows[i01.KERNEL, run.MATCHED, target, "BOTH"]
        assert [row[name] for name in names] == [6, 12, 4, 4, 2, 2] and row["n_invalid"] == 0
        assert (row["capped_days_estimate"], row["mean_delay_given_useful"]) == (pytest.approx(53.5), 32.5)
    empty = rows[i01.KERNEL, run.MATCHED, "SHAPE", "BOTH"]
    assert empty["capped_days_estimate"] == 64.0 and math.isnan(empty["mean_delay_given_useful"])
    paired = {(row["contrast"], row["own_arm"], row["own_cutoff_source"], row["target"], row["sign"], row["outcome"]):
              row for row in run.paired_rows("ALT", run.AR, alt, risk)}
    assert len(paired) == 108
    location, mixture = (paired["KERNEL_MINUS_MOMENT", i01.KERNEL, run.MATCHED, target, "BOTH", "CAPPED_DAYS"]
                         for target in ("LOCATION", run.EQUAL_MOMENT))
    assert [row["estimate"] for row in (location, mixture)] == [pytest.approx(-10.5)] * 2
    assert (location["n_reference_larger"], mixture["n_reference_larger"]) == (2, 1)
    assert (location["own_hold_risk_estimate"], location["reference_hold_risk_estimate"]) == (0.05, 0.04)
    shift = paired["HISTORICAL_MINUS_MATCHED_CUTOFF", i01.KERNEL, run.HISTORICAL, "LOCATION", "BOTH", "USEFUL_RECALL"]
    assert shift["estimate"] == pytest.approx(-1.0 / 3.0) and shift["own_hold_risk_estimate"] == 0.2


def test_reviewed_seal_gates_the_final_roles_in_order(tmp_path, monkeypatch):
    events, own, old, writer = [], run.generator, i01.generator, run.save_fair_csv

    def drawn(role, base, stream):
        events.append(f"draw {role}")
        return own(role, base, stream)

    def redrawn(role, base):
        events.append(f"accepted {role}")
        return old(role, base)

    def written(table, path):
        events.append(f"save {path.stem}")
        writer(table, path)

    def launch(name, *options):
        events.clear()
        code = run.main(["--stage", "pilot" if options else "profile", "--output", str(tmp_path / name), *options])
        record = json.loads((tmp_path / name / ("RUN.json" if options else "SEAL.json")).read_text())
        return code, record, [event for event, _ in groupby(events)]

    monkeypatch.setattr(i01, "generator", redrawn)
    changes = dict(SEED=11, SIZES=SMALL, REPEATS=1, generator=drawn, save_fair_csv=written,
                   committed_inputs=lambda: "MATCH")
    for name, value in changes.items():
        monkeypatch.setattr(run, name, value)
    code, seal, seen = launch("dev")
    assert (code, seal["status"]) == (0, "PROFILE_COMPLETE")
    assert seen == [
        "save MOMENTS", "accepted DEV_FIT", "save DEV_FIT", "draw DEV_NULL_AR", "draw DEV_NULL_IID",
        "draw DEV_NULL_AR", "draw DEV_ALT", "save PROFILE", "save PROJECTION"]
    assert set(seal["projected_seconds_by_workload"]) == {"CAL", "HOLD_IID", "HOLD_AR", "ALT"}
    source = tmp_path / "dev" / "SEAL.json"
    sha256 = hashlib.sha256(source.read_bytes()).hexdigest()

    def gate(digest=sha256, seconds="1e6", mib="1e6"):
        return "--seal", str(source), "--seal-sha256", digest, "--ceiling-seconds", seconds, "--ceiling-mib", mib

    for name, changed, reason in (
            ("stale", dict(digest="0" * 64), "NOT_THE_REVIEWED_DEV_SEAL"),
            ("costly", dict(seconds="1e-9"), "PROJECTION_ABOVE_CEILING"),
            ("large", dict(mib="1e-9"), "MEASURED_MEMORY_ABOVE_CEILING")):
        code, record, seen = launch(name, *gate(**changed))
        assert (code, record["refusal"], seen) == (3, reason, [])
    code, record, seen = launch("final", *gate())
    assert (code, record["status"], record["seal_sha256"]) == (0, "PILOT_COMPLETE", sha256)
    assert seen == [
        "accepted FIT", "save MOMENTS", "save FIT", "draw CAL", "save CALIBRATION", "draw HOLD_IID", "draw HOLD_AR",
        "save HOLD", "save HOLD_PAIRED", "draw ALT", "save OUTCOMES", "save PAIRED", "save COST"]
    assert record["invalid_paths"]["ALT"] == dict.fromkeys(i01.ARMS, 0)
    tables = {path.stem: run.read_table(path.read_bytes()) for path in (tmp_path / "final").glob("*.csv")}
    sizes = {name: len(tables[name]) for name in ("CALIBRATION", "HOLD", "HOLD_PAIRED", "OUTCOMES", "PAIRED")}
    assert sizes == dict(CALIBRATION=4, HOLD=6, HOLD_PAIRED=10, OUTCOMES=36, PAIRED=108)
    historical = [row for row in tables["CALIBRATION"] if row["cutoff_source"] == run.HISTORICAL]
    assert {row["arm"]: row["cutoff"] for row in historical} == dict(run.accepted().cutoffs)
    ready = json.loads((tmp_path / "final" / "READY.json").read_text())
    assert ready["status"] == "READY" and ready["lineage"]["files"].items() <= record["files"].items()
    plan = json.loads((tmp_path / "final" / "DESIGN.json").read_text())
    assert plan["reference"]["reference_rows"] == 48 and plan["reference"]["kernel_evaluations_per_row"] == 64
    (tmp_path / "dev" / "PROFILE.csv").write_text("altered\n")
    code, record, seen = launch("altered", *gate())
    assert (code, record["refusal"], seen) == (3, "DEV_TABLES_ALTERED", [])

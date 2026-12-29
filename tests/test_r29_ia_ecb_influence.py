"""Focused synthetic checks of the ECB29-I04 influence runner; no observation from the approved archive is used."""
import hashlib
import inspect
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_influence as influence
from experiments import r29_ia_ecb_pilot as pilot

from jepadrift.monitors import bridge_scores as kernel

RESULTS = Path(__file__).resolve().parents[1] / "results"
I01_READY = RESULTS / "ecb29_ia" / "i01" / "ECB_COMMON_READY.json"
I02_READY = RESULTS / "ecb29_ia" / "i02" / "ECB_DIMENSION_READY.json"
POISON = "POISON640271"
CODES = tuple(f"C{index:02d}" for index in range(27))
PROTOCOL = dict(
    json.loads((RESULTS / "r29_ia" / "ecb" / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))


def build():
    """Contract of a seeded one-factor panel with one constant refused column."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), 27)) + generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, 26] = 0.0
    levels = np.exp(np.cumsum(steps, axis=0))
    panel = pilot.Panel(sessions, CODES, levels, np.full(levels.shape, pilot.VALID, dtype=np.int8), {})
    approved = json.loads(json.dumps(shared.exposure_payload(panel, PROTOCOL)))
    return shared.reconcile(panel, PROTOCOL, approved, dict(vintage=PROTOCOL["vintage"], numpy=np.__version__))


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


def digest(path):
    """SHA-256 of one file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def argv(paths):
    """Command line of explicit paths."""
    return [part for name, path in paths.items() for part in (f"--{name.replace('_', '-')}", str(path))]


@pytest.fixture(scope="module")
def material(tmp_path_factory):
    """Synthetic contract, its I01 READY, a full accepted I02 run on it and the matching I02 READY."""
    root, contract = tmp_path_factory.mktemp("material"), build()
    ready = dict(json.loads(I01_READY.read_text()), contract=contract.metadata)
    (root / "READY").write_text(json.dumps(ready))
    paths = {name: root / name.upper() for name in ("input", "protocol", "exposure", "ready", "output")}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(dimension, "GROUP_DIGESTS", contract.metadata["group_digests"])
        patch.setattr(shared, "load_contract", lambda *_: contract)
        assert dimension.main(argv(paths)) == 0
    outputs = {path.name: digest(path) for path in paths["output"].iterdir()}
    design = dict(influence.I02_READY["design"], available_widths=list(dimension.WIDTHS), unavailable_widths={})
    approved = dict(influence.I02_READY, design=design, outputs_sha256=outputs)
    (root / "I02_READY").write_text(json.dumps(approved))
    return SimpleNamespace(root=root, contract=contract, approved=approved, stages=paths["output"])


def run(root, patch, material, load=None, **changed):
    """(exit code, output directory) of the CLI on the synthetic material bound by its own pins."""
    patch.setattr(dimension, "GROUP_DIGESTS", material.contract.metadata["group_digests"])
    patch.setattr(shared, "load_contract", load or (lambda *_: material.contract))
    patch.setattr(influence, "I01_READY_SHA256", digest(material.root / "READY"))
    patch.setattr(influence, "I02_READY", material.approved)
    paths = {name: root / name.upper() for name in ("input", "protocol", "exposure")}
    paths.update(ready=material.root / "READY", i02_ready=material.root / "I02_READY", output=root / "output")
    paths.update({f"i02_{name.lower()}": material.stages / f"{name}.json" for name in influence.STAGES})
    code = influence.main(argv(dict(paths, **changed)))
    return code, root / "output"


@pytest.fixture(scope="module")
def completed(material, tmp_path_factory):
    """Scoring and opening events of one full run, each beside the stages already written, and its output."""
    root, events = tmp_path_factory.mktemp("run"), []
    score, verify = pilot.score_arm, pilot.verified_bytes

    def written():
        return sorted(path.stem for path in (root / "output").iterdir())

    def scored(fit, arm, returns, seed):
        events.append((arm.name, len(returns), written()))
        return score(fit, arm, returns, seed)

    def opened(path, pin, label):
        events.append((label, 0, written()))
        return verify(path, pin, label)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pilot, "score_arm", scored)
        patch.setattr(pilot, "verified_bytes", opened)
        code, output = run(root, patch, material)
    assert code == 0
    return events, output


def case_rows(output, width):
    """Archived I02 rows of the fixed case without their redundant historical cap."""
    rows = read(output, "SENSITIVITY")["arms"][width]["variants"]
    chosen = [row for row in rows if (row["target"], row["information_nats"], row["duration"]) == ("PC1", 0.125, 64)]
    return [{name: value for name, value in row.items() if name != "original_64_cap"} for row in chosen]


def test_code_ready_and_stage_pins_are_exact(tmp_path):
    influence.check_code()
    reference, ready_sha256 = dimension.ready_contract(I01_READY)
    assert ready_sha256 == influence.I01_READY_SHA256
    assert reference["provenance"]["pilot_code_sha256"] == influence.PILOT_SHA256
    assert influence.approved_ready(I02_READY) == digest(I02_READY)
    altered = json.loads(I02_READY.read_text())
    altered["outputs_sha256"]["SENSITIVITY.json"] = "0" * 64
    (tmp_path / "READY").write_text(json.dumps(altered))
    with pytest.raises(pilot.Refusal, match="I02_READY_PIN_MISMATCH"):
        influence.approved_ready(tmp_path / "READY")


@pytest.mark.parametrize("maxima, binding, margin, boundaries", [
    ([1.0, 4.0, 2.0], [2], 2.0, [4.0, 2.0, 4.0]), ([3.0, 5.0, 5.0], [2, 3], 0.0, [5.0, 5.0, 5.0]),
    ([6.0, 6.0, 6.0], [1, 2, 3], 0.0, [6.0, 6.0, 6.0])])
def test_ties_and_ordinal_omission(maxima, binding, margin, boundaries):
    row = influence.influence_row(maxima, max(maxima))
    assert (row["binding_ordinals"], row["tied"], row["margin_to_runner_up"]) == (binding, len(binding) > 1, margin)
    assert [item["omitted_ordinal"] for item in row["omit_one"]] == [1, 2, 3]
    assert [item["boundary"] for item in row["omit_one"]] == boundaries
    assert {item["reading"] for item in row["omit_one"]} == {influence.INFLUENCE_ONLY}


@pytest.mark.parametrize("maxima, cutoff", [
    ([1.0, 2.0], 2.0), ([1.0, 2.0, 3.0], 2.0), ([1.0, float("inf"), 2.0], float("inf"))])
def test_inconsistent_archived_maxima_are_refused(maxima, cutoff):
    with pytest.raises(pilot.Refusal, match="ARCHIVED_CAL_MAXIMA_INCONSISTENT"):
        influence.influence_row(maxima, cutoff)


def test_crossing_is_strict_at_a_fixed_boundary():
    trace = np.full((6, 180), -np.inf)
    trace[:, 64:] = 0.0
    trace[:, 89] = 2.0
    equal, below = (influence.boundary_reading(trace, value) for value in (2.0, np.nextafter(2.0, 0.0)))
    assert equal["partitions"]["injected"] == dict(prealarm=0, useful=0, late=0, miss=4)
    assert below["partitions"]["unchanged"] == dict(prealarm=0, useful=2, late=0, miss=0)
    assert {row["useful_delay"] for row in equal["cases"]} == {None}
    assert {row["useful_delay"] for row in below["cases"]} == {10}


def test_every_case_is_paired_with_its_own_twin():
    rows = influence.paired_rows(np.array([120, 0, 90, 145, 80, 144]))
    assert [(row["sign"], row["background"]) for row in rows] == [(1, "B1"), (1, "B2"), (-1, "B1"), (-1, "B2")]
    assert [row["outcome"] for row in rows] == ["useful", "late", "prealarm", "useful"]
    assert [row["twin"]["outcome"] for row in rows] == ["useful", "miss", "useful", "miss"]
    assert [row["loss_minus_twin"] for row in rows] == [-30, 0, 24, 0]


def pc1_reference(rows):
    """Closed-form width-20 diagonal scores whose causal mean keeps only its first coordinate."""
    capital, scores = np.zeros((len(rows), 4)), np.full(rows.shape[:2], -np.inf)
    for tick in range(64, rows.shape[1]):
        scale = kernel._shrunk_covariance(rows[:, tick - 64:tick])[:, 0, 0]
        for column, window in enumerate(kernel.WINDOWS):
            count = min(tick, window)
            mean = rows[:, tick - count:tick, 0].mean(axis=1)
            theta = mean * (1.0 - 18.0 / np.maximum(count * mean ** 2 / scale, 18.0))
            theta = theta / np.maximum(np.abs(theta) / np.sqrt(scale), 1.0)
            step = theta / scale * (rows[:, tick, 0] - 0.5 * theta)
            capital[:, column] = np.maximum(0.0, capital[:, column] + step)
        scores[:, tick] = capital.max(axis=1)
    return scores


@pytest.fixture
def rows():
    """Seeded standardized paths with a late shift of the first coordinate."""
    values = np.random.default_rng(11).normal(size=(3, 180, 20))
    values[:, 80:, 0] += 3.0
    return values


def test_restricted_causal_mean_matches_its_closed_form_and_sees_no_injection_input(rows):
    restricted = influence.replay_scores(rows, "diagonal", 1)
    assert np.allclose(restricted, pc1_reference(rows), rtol=1e-10, atol=1e-10)
    assert (restricted[:, 64:] > 0.0).any()
    assert not np.allclose(restricted, influence.replay_scores(rows, "diagonal", 20))
    assert tuple(inspect.signature(influence.replay_scores).parameters) == ("rows", "metric", "kept")
    changed = rows.copy()
    changed[:, 120:] = 5.0 - 3.0 * changed[:, 120:]
    after = influence.replay_scores(changed, "diagonal", 1)
    assert np.allclose(after[:, :120], restricted[:, :120], rtol=1e-12, atol=1e-12)
    assert not np.allclose(after[:, 120:], restricted[:, 120:])


@pytest.mark.parametrize("metric", ["identity", "diagonal"])
def test_full_mean_replay_matches_the_accepted_working_metric(rows, metric):
    accepted, valid = kernel.lr_js_scores(rows, centre=np.zeros(20), scale=np.ones(20), metric=metric)
    replayed = influence.replay_scores(rows, metric, 20)
    assert np.allclose(replayed[valid], accepted[valid], rtol=1e-12, atol=1e-12)
    assert np.isneginf(replayed[~valid]).all()
    other = influence.replay_scores(rows, "diagonal" if metric == "identity" else "identity", 20)
    assert not np.allclose(other[valid], accepted[valid])


def test_cache_is_write_once_read_only_and_refuses_a_failed_witness(material, monkeypatch):
    fit, batch = material.contract.grid.fit, influence.case_batch(material.contract)
    assert np.array_equal(batch[:2], material.contract.backgrounds) and len(batch) == 6
    cache = influence.TraceCache(fit, batch)
    kept = cache.trace(20, "diagonal", 1)
    assert set(cache.traces) == {(20, "diagonal", 20), (20, "diagonal", 1)} and not kept.flags.writeable
    monkeypatch.setattr(influence, "replay_scores", lambda rows, *_: np.zeros(rows.shape[:2]))
    assert cache.trace(20, "diagonal", 1) is kept
    with pytest.raises(pilot.Refusal, match="DIAGNOSTIC_REPLAY_MISMATCH"):
        influence.TraceCache(fit, batch).trace(20, "identity", 20)


def test_boundaries_and_contrasts_are_frozen_before_scores_and_final_aggregates(completed):
    events, output = completed
    frozen = ["CAL_INFLUENCE", "DESIGN"]
    receipt = [*frozen, "TRACE_RECEIPT"]
    assert events == [
        ("I02_CALIBRATION", 0, []), ("I02_CAL_RECEIPT", 0, []), ("I02_STATUS", 0, []),
        ("PCA20_DIAGONAL", 6, frozen), ("PCA8_DIAGONAL", 6, frozen), ("PCA20_IDENTITY", 6, frozen),
        ("I02_SENSITIVITY", 0, receipt), ("I02_DIAGNOSTICS", 0, receipt), ("I02_HOLD", 0, ["ATTRIBUTION", *receipt])]
    for name in ("TRACE_RECEIPT", "ATTRIBUTION", "BOUNDARY_INFLUENCE"):
        record = read(output, name)
        assert record["design_sha256"] == digest(output / "DESIGN.json")
        assert record["cal_influence_sha256"] == digest(output / "CAL_INFLUENCE.json")


@pytest.mark.parametrize("name", influence.FROZEN)
def test_a_changed_frozen_stage_stops_before_any_score(tmp_path, monkeypatch, material, name):
    def load(*_):
        with open(tmp_path / "output" / f"{name}.json", "a") as stream:
            stream.write("\n")
        return material.contract

    monkeypatch.setattr(pilot, "score_arm", None)
    code, output = run(tmp_path, monkeypatch, material, load)
    assert (code, read(output, "STATUS")["reason"]) == (4, "FROZEN_STAGE_CHANGED")
    assert not (output / "TRACE_RECEIPT.json").exists()


def test_a_changed_final_aggregate_is_refused_by_its_pin(tmp_path, monkeypatch, material):
    altered = tmp_path / "SENSITIVITY"
    altered.write_bytes((material.stages / "SENSITIVITY.json").read_bytes() + b"\n")
    code, output = run(tmp_path, monkeypatch, material, i02_sensitivity=altered)
    assert (code, read(output, "STATUS")["reason"]) == (4, "I02_SENSITIVITY_DIGEST_MISMATCH")
    assert not (output / "ATTRIBUTION.json").exists()


def test_historical_boundaries_stay_fixed_and_every_omission_is_read(material, completed):
    output = completed[1]
    archived, arms = read(material.stages, "CALIBRATION")["arms"], read(output, "CAL_INFLUENCE")["arms"]
    assert {path.name: digest(path) for path in material.stages.iterdir()} == material.approved["outputs_sha256"]
    assert set(arms) == set(archived)
    for name, row in arms.items():
        maxima = archived[name]["cal_maxima"]
        assert row["cutoff"] == archived[name]["cutoff"] == max(maxima)
        assert [item["boundary"] for item in row["omit_one"]] == [max(maxima[1:]), max(maxima[::2]), max(maxima[:2])]
    record = read(output, "BOUNDARY_INFLUENCE")
    assert record["primary"]["boundary"] == arms["PCA20"]["cutoff"]
    assert record["primary"]["cases"] == case_rows(material.stages, "PCA20")
    found = [(item["omitted_ordinal"], item["boundary"], item["reading"]) for item in record["omit_one"]]
    assert found == [(i["omitted_ordinal"], i["boundary"], influence.INFLUENCE_ONLY) for i in arms["PCA20"]["omit_one"]]


def test_contrast_readings_are_separate_and_labelled(material, completed):
    record = read(completed[1], "ATTRIBUTION")
    cutoffs = {name: row["cutoff"] for name, row in read(material.stages, "CALIBRATION")["arms"].items()}
    original, common = record["original_operating_points"], record["common_numeric_reference"]
    assert set(original) == {"PCA20_DIAGONAL", "PCA8_DIAGONAL"}
    for width in ("PCA20", "PCA8"):
        row = original[f"{width}_DIAGONAL"]
        assert (row["boundary"], row["cases"]) == (cutoffs[width], case_rows(material.stages, width))
    assert common["value"] == cutoffs["PCA20"]
    assert set(common["arms"]) == {"PCA8_DIAGONAL", "PCA20_DIAGONAL_PC1_MEAN", "PCA20_IDENTITY"}
    for row in common["arms"].values():
        assert (row["boundary"], row["reading"]) == (cutoffs["PCA20"], influence.OTHER_SCALE)
    movement = record["score_movement"]
    assert all(row["change_from_anchor"] == 0.0 for row in movement["PCA20_DIAGONAL"]["cases"])
    assert movement["PCA20_DIAGONAL_PC1_MEAN"]["reading"] == "PRIVILEGED_PC1_SUBSPACE_MEAN_ATTRIBUTION_ONLY"
    assert {name: row["js_excess_dimension"] for name, row in movement.items()} == dict(
        PCA20_DIAGONAL=18, PCA8_DIAGONAL=6, PCA20_DIAGONAL_PC1_MEAN=18, PCA20_IDENTITY=18)


def test_a_departure_from_an_archived_endpoint_or_twin_is_refused(material, completed):
    cache = influence.TraceCache(material.contract.grid.fit, influence.case_batch(material.contract))
    traces = {row.name: cache.trace(row.width, row.metric, row.kept) for row in influence.CONTRASTS}
    boundaries, archive = read(completed[1], "CAL_INFLUENCE")["arms"], read(material.stages, "SENSITIVITY")
    influence.check_archived(traces, boundaries, archive)
    row = next(
        row for row in archive["arms"]["PCA8"]["variants"]
        if (row["target"], row["information_nats"], row["duration"]) == influence.CASE)
    row["twin"]["capped_loss"] += 1
    with pytest.raises(pilot.Refusal, match="ARCHIVED_ENDPOINT_MISMATCH"):
        influence.check_archived(traces, boundaries, archive)


def nodes(value):
    """Every container and scalar of a parsed JSON value."""
    parts = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [value, *(node for part in parts for node in nodes(part))]


def test_outputs_hold_permitted_aggregates_only(material, completed):
    files = sorted(completed[1].iterdir())
    assert [path.stem for path in files] == [
        "ATTRIBUTION", "BOUNDARY_INFLUENCE", "CAL_INFLUENCE", "DESIGN", "STATUS", "TRACE_RECEIPT"]
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d", path.read_text()) for path in files)
    contract, fit = material.contract, material.contract.grid.fit
    cache = influence.TraceCache(fit, influence.case_batch(contract))
    arrays = [cache.trace(row.width, row.metric, row.kept) for row in influence.CONTRASTS]
    arrays += [fit.centre, fit.loadings, fit.deviations, contract.grid.shifts, contract.backgrounds, cache.batch]
    arrays += [array for view in contract.views.values() for array in (view.levels, view.returns)]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(path.read_text()) for path in files]
    published = nodes(records)
    assert not private & {node for node in published if isinstance(node, float)}
    assert max(len(node) for node in published if isinstance(node, list)) <= 8
    assert all(record["gates"] == dimension.GATES for record in records)
    assert all(record["provenance"]["attribution"] == shared.ATTRIBUTION for record in records)


def test_internal_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, material):
    def broken(*_):
        raise RuntimeError(POISON)

    capsys.readouterr()
    code, output = run(tmp_path, monkeypatch, material, broken)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} CONTRACT UNEXPECTED_FAILURE\n")
    assert sorted(path.stem for path in output.iterdir()) == ["CAL_INFLUENCE", "DESIGN", "STATUS"]
    assert not any(POISON in path.read_text() for path in output.iterdir())

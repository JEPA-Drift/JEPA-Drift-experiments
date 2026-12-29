"""Focused synthetic checks of the ECB29-I02 widths; no observation from the approved archive is used."""
import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as bounded
from experiments import r29_ia_ecb_pilot as pilot

from jepadrift.monitors.bridge_scores import lr_js_scores

RESULTS = Path(__file__).resolve().parents[1] / "results"
READY = RESULTS / "ecb29_ia" / "i01" / "ECB_COMMON_READY.json"
POISON, NAMES = "POISON918273", tuple(bounded.WIDTHS)
CODES = tuple(f"C{index:02d}" for index in range(27))
PROTOCOL = dict(
    json.loads((RESULTS / "r29_ia" / "ecb" / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))


def build(power=1.0):
    """Contract of a seeded one-factor panel whose levels from HOLD onwards are raised to a power."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), 27)) + generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, 26] = 0.0
    levels = np.exp(np.cumsum(steps, axis=0))
    levels[pilot.role_spans(sessions, PROTOCOL["roles"])["HOLD"].first:] **= power
    panel = pilot.Panel(sessions, CODES, levels, np.full(levels.shape, pilot.VALID, dtype=np.int8), {})
    approved = json.loads(json.dumps(shared.exposure_payload(panel, PROTOCOL)))
    return shared.reconcile(panel, PROTOCOL, approved, dict(vintage=PROTOCOL["vintage"], numpy=np.__version__))


@pytest.fixture(scope="module")
def contract():
    """Reference synthetic contract."""
    return build()


def run(root, patch, contract, load=None):
    """(exit code, output directory) of the CLI on a synthetic contract reconciled with its own READY record."""
    patch.setattr(bounded, "GROUP_DIGESTS", contract.metadata["group_digests"])
    patch.setattr(shared, "load_contract", load or (lambda *_: contract))
    ready = dict(json.loads(READY.read_text()), contract=contract.metadata)
    (root / "READY").write_text(json.dumps(ready))
    paths = dict(input="ARCHIVE", protocol="PROTOCOL", exposure="EXPOSURE", ready="READY", output="output")
    code = bounded.main([part for name, path in paths.items() for part in (f"--{name}", str(root / path))])
    return code, root / "output"


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def completed(contract, tmp_path_factory):
    """Scoring calls of one full run, each beside the CAL receipt state, and its output directory."""
    root, calls, original = tmp_path_factory.mktemp("run"), [], pilot.score_arm

    def watched(fit, arm, returns, seed):
        calls.append((arm.name, returns, (root / "output" / "CAL_RECEIPT.json").exists()))
        return original(fit, arm, returns, seed)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pilot, "score_arm", watched)
        code, output = run(root, patch, contract)
    assert code == 0
    return calls, output


def test_ready_and_code_pins_bind_the_reconciled_contract(tmp_path):
    bounded.check_code()
    reference = bounded.ready_contract(READY)[0]
    bounded.check_contract(dict(reference, provenance=dict(reference["provenance"], numpy="OTHER")), reference)
    with pytest.raises(pilot.Refusal, match="CONTRACT_METADATA_MISMATCH"):
        bounded.check_contract(dict(reference, covariance_rule="OTHER"), reference)
    altered = json.loads(READY.read_text())
    altered["contract"]["digests"]["source"]["CAL/levels"] = "0" * 64
    (tmp_path / "READY").write_text(json.dumps(altered))
    with pytest.raises(pilot.Refusal, match="READY_PIN_MISMATCH"):
        bounded.ready_contract(tmp_path / "READY")


def test_a_digest_group_mismatch_stops_before_any_score(tmp_path, monkeypatch, contract):
    groups = dict(contract.metadata["group_digests"], derived="0" * 64)
    other = replace(contract, metadata=dict(contract.metadata, group_digests=groups))
    monkeypatch.setattr(pilot, "score_arm", None)
    code, output = run(tmp_path, monkeypatch, contract, lambda *_: other)
    assert (code, read(output, "STATUS")["reason"]) == (4, "CONTRACT_DERIVED_GROUP_MISMATCH")
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]


def test_cal_is_sealed_before_final_roles_and_every_width_scores_one_raw_batch(contract, completed):
    calls, output = completed
    order = [(name, len(returns), sealed) for name, returns, sealed in calls]
    assert order == [(name, size, size != 3) for size in (3, 2, 98) for name in NAMES]
    digest = hashlib.sha256((output / "CALIBRATION.json").read_bytes()).hexdigest()
    sealed = [read(output, name)["calibration_sha256"] for name in ("CAL_RECEIPT", "HOLD", "SENSITIVITY")]
    assert sealed == [digest] * 3
    batch = calls[-1][1]
    assert all(np.array_equal(returns, batch) for _, returns, _ in calls[-4:])
    assert np.array_equal(batch[:2], contract.backgrounds)
    for variant, epoch in zip(shared.VARIANTS, batch[2:]):
        shift = contract.grid.shifts[shared.TARGETS.index(variant.target), shared.INFORMATION.index(variant.nats)]
        expected = np.zeros((180, 26))
        expected[80:80 + variant.duration] = variant.sign * shift
        assert np.allclose(epoch - contract.backgrounds[variant.background], expected, rtol=0.0, atol=1e-15)


def test_cutoffs_are_strict_cal_maxima_that_ignore_final_roles(tmp_path, monkeypatch, contract, completed):
    arms = read(completed[1], "CALIBRATION")["arms"]
    epochs = bounded.role_epochs(contract.views["CAL"])
    for name, width in bounded.WIDTHS.items():
        scores = pilot.score_arm(contract.grid.fit, pilot.Arm(name, width, "diagonal", False), epochs, None)
        cutoff = arms[name]["cutoff"]
        assert arms[name]["cal_maxima"] == scores.max(axis=1).tolist() and cutoff == scores.max()
        assert not pilot.first_hits(scores, cutoff).any()
        assert np.count_nonzero(pilot.first_hits(scores, np.nextafter(cutoff, -np.inf))) == 1
    code, output = run(tmp_path, monkeypatch, build(1.5))
    assert code == 0 and read(output, "CALIBRATION")["arms"] == arms


def test_retained_information_separates_discarded_axes_from_direction_failure(completed):
    arms = read(completed[1], "DIAGNOSTICS")["arms"]
    for name, width in bounded.WIDTHS.items():
        for row in arms[name]["retained_information"]:
            target, share = row["target"], row["retained_share"]
            if target in bounded.FAMILIES["PCA_AXIS"]:
                kept = int(target[2:]) <= width
                assert share == pytest.approx(float(kept), abs=1e-9)
                assert row["status"] == (bounded.RETAINED if kept else bounded.NEGLIGIBLE)
            else:
                assert share == pytest.approx(1.0) if name == "FULL26" else 1e-6 < share < 1.0
        for row in arms[name]["changed"]:
            discarded = row["target"].startswith("PC") and int(row["target"][2:]) > width
            assert (row["alignment"]["status"] == bounded.NEGLIGIBLE) == discarded


def test_signed_alignment_matches_exact_witnesses():
    directions, targets = np.zeros((2, 2, 4, 2)), np.array([[4.0, 3.0], [-4.0, -3.0]])
    directions[:, 0] = 3.0, 4.0
    for path, cosine in enumerate((0.96, -0.96)):
        row = bounded.alignment_row(directions[[path]], targets[[path]], bounded.RETAINED)["windows"]["16"]
        assert row["mean_cosine"] == pytest.approx(cosine) and row["positive_share"] == float(cosine > 0.0)
        assert (row["zero_directions"], row["directions"]) == (1, 1)
    assert bounded.alignment_row(0.0 * directions, targets, bounded.RETAINED)["status"] == bounded.NO_DIRECTION
    assert bounded.alignment_row(directions, targets, bounded.NEGLIGIBLE) == dict(status=bounded.NEGLIGIBLE)


def test_diagnostic_replay_matches_the_accepted_monitor_from_strictly_past_rows():
    rows = np.random.default_rng(11).normal(size=(3, 180, 8))
    rows[:, 80:] += 0.3
    rows[0] = np.where(np.arange(180) % 2, 1.0, -1.0)[:, None]
    trace = bounded.causal_trace(rows)
    accepted = lr_js_scores(rows, centre=np.zeros(8), scale=np.ones(8), metric="diagonal")[0]
    assert np.allclose(trace.scores, accepted, rtol=1e-12, atol=1e-12)
    assert not trace.gains[0].any() and not accepted[0].any() and (trace.gains[1:, 150:] > 0.0).any()
    assert np.array_equal(trace.gains > 0.0, trace.directions.any(axis=-1))
    changed = rows.copy()
    changed[:, 120:] = 5.0 - 3.0 * changed[:, 120:]
    after = bounded.causal_trace(changed)
    for name in ("gains", "conditions", "directions"):
        assert np.allclose(getattr(after, name)[:, :121], getattr(trace, name)[:, :121], rtol=1e-12, atol=1e-12)
    assert not np.allclose(after.directions[:, 121], trace.directions[:, 121])


def test_partitions_and_pairing_use_the_own_twin_at_both_durations(completed):
    hits = np.full(98, 90)
    hits[:2] = 120, 0
    rows = bounded.comparison_rows(hits)
    expected = {
        ("B1", 32): ("late", -22), ("B1", 64): ("useful", -30), ("B2", 32): ("miss", -22), ("B2", 64): ("miss", -54)}
    assert len(rows) == 96
    for row in rows:
        assert (row["outcome"], row["useful_delay"], row["capped_loss"]) == ("useful", 10, 10)
        assert (row["twin"]["outcome"], row["loss_minus_twin"]) == expected[row["background"], row["duration"]]
        assert ("original_64_cap" in row) == (row["duration"] == 64)
    contrasts = {(row["duration"], row["contrast"]["mean_difference"]) for row in bounded.family_rows(rows)}
    assert contrasts == {(32, -22.0), (64, -42.0)}
    for hit, duration, outcome, loss in (
            (80, 32, "prealarm", 32), (81, 32, "useful", 1), (112, 32, "useful", 32), (113, 32, "late", 32),
            (144, 64, "useful", 64), (145, 64, "late", 64), (0, 64, "miss", 64)):
        row = bounded.endpoint(hit, duration)
        assert (row["outcome"], row["capped_loss"]) == (outcome, loss)
    for arm in read(completed[1], "SENSITIVITY")["arms"].values():
        assert all((row["outcome"] == "prealarm") == (row["twin"]["outcome"] == "prealarm") for row in arm["variants"])


@pytest.mark.parametrize("share, reason", [
    (0.0, "NONPOSITIVE_RETAINED_EIGENVALUE"), (0.005, "CONDITION_ABOVE_LIMIT")])
def test_an_unavailable_width_is_recorded_while_the_others_continue(tmp_path, monkeypatch, contract, share, reason):
    fit = contract.grid.fit
    deviations = fit.deviations.copy()
    deviations[25] = share * deviations[0]
    other = replace(contract, grid=replace(contract.grid, fit=replace(fit, deviations=deviations)))
    code, output = run(tmp_path, monkeypatch, other)
    assert code == 0
    for name in ("CALIBRATION", "HOLD", "SENSITIVITY", "DIAGNOSTICS"):
        record = read(output, name)
        assert record["unavailable_widths"] == dict(FULL26=reason) and set(record["arms"]) == set(NAMES[:3])


def leaves(value):
    """Every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        return [leaf for part in (value.values() if isinstance(value, dict) else value) for leaf in leaves(part)]
    return [value]


def test_outputs_hold_neither_private_values_nor_dates(contract, completed):
    files = sorted(completed[1].iterdir())
    names = ["CALIBRATION", "CAL_RECEIPT", "DIAGNOSTICS", "HOLD", "SENSITIVITY", "STATUS"]
    assert [path.stem for path in files] == names
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d", path.read_text()) for path in files)
    grid, fit = contract.grid, contract.grid.fit
    arrays = [fit.centre, fit.loadings, fit.deviations, grid.covariance, grid.directions, grid.amplitudes, grid.shifts]
    arrays += [array for view in contract.views.values() for array in (view.levels, view.returns)]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(path.read_text()) for path in files]
    published = {leaf for leaf in leaves(records) if isinstance(leaf, float)}
    assert published and not private & published
    assert all(record["gates"] == bounded.GATES for record in records)
    assert all(record["provenance"]["attribution"] == shared.ATTRIBUTION for record in records)


def test_internal_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, contract):
    def broken(*_):
        raise RuntimeError(POISON)

    code, output = run(tmp_path, monkeypatch, contract, broken)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} CONTRACT UNEXPECTED_FAILURE\n")
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]
    assert POISON not in (output / "STATUS.json").read_text()

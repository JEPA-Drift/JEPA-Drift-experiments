"""Focused synthetic checks of the ECB29-I03 calibration sensitivity; no approved observation is used."""
import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from experiments import r29_ia_ecb_calibration as bounded
from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as dimension
from experiments import r29_ia_ecb_pilot as pilot

RESULTS = Path(__file__).resolve().parents[1] / "results"
COMMON_READY = RESULTS / "ecb29_ia" / "i01" / "ECB_COMMON_READY.json"
DIMENSION_READY = RESULTS / "ecb29_ia" / "i02" / "ECB_DIMENSION_READY.json"
NAMES, SENTINEL = ("PCA4", "PCA8", "PCA20"), 1234.5
ARM = pilot.Arm("PCA8", 8, "diagonal", False)
CODES = tuple(f"C{index:02d}" for index in range(27))
PROTOCOL = dict(
    json.loads((RESULTS / "r29_ia" / "ecb" / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))


@pytest.fixture(scope="module")
def contract():
    """Contract of a seeded one-factor panel on which only the 26-coordinate width is unavailable."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), 27)) + generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, 26] = 0.0
    state = np.full(steps.shape, pilot.VALID, dtype=np.int8)
    panel = pilot.Panel(sessions, CODES, np.exp(np.cumsum(steps, axis=0)), state, {})
    approved = json.loads(json.dumps(shared.exposure_payload(panel, PROTOCOL)))
    built = shared.reconcile(panel, PROTOCOL, approved, dict(vintage=PROTOCOL["vintage"], numpy=np.__version__))
    deviations = built.grid.fit.deviations.copy()
    deviations[25] = 0.005 * deviations[0]
    return replace(built, grid=replace(built.grid, fit=replace(built.grid.fit, deviations=deviations)))


@pytest.fixture(scope="module")
def primary(contract, tmp_path_factory):
    """Synthetic I02 stage aggregates holding one sentinel that rescoring could not reproduce."""
    fit, ledger = contract.grid.fit, dimension.Ledger(tmp_path_factory.mktemp("i02"), {})
    arms = bounded.admitted_arms(fit)
    table = dimension.calibrate(fit, arms, dimension.role_epochs(contract.views["CAL"]))
    cutoffs = {name: row["cutoff"] for name, row in table.items()}
    ledger.save("CALIBRATION", dict(rule=dimension.CUTOFF_RULE, arms=table))
    ledger.save("CAL_RECEIPT", dict(calibration_sha256=ledger.files["CALIBRATION.json"], final_roles=ledger.roles))
    hold = dimension.hold_payload(contract, arms, cutoffs)
    hold["arms"]["PCA4"]["mean_crossing_run"] = SENTINEL
    ledger.save("HOLD", hold)
    batch = dimension.sensitivity_batch(contract)
    ledger.save("SENSITIVITY", dimension.sensitivity_payload(fit, arms, cutoffs, batch)[0])
    return ledger


def run(root, patch, contract, primary, **pins):
    """(exit code, output directory) of the CLI with 40 surrogates and synthetic records under their own digests."""
    common = json.dumps(dict(json.loads(COMMON_READY.read_text()), contract=contract.metadata)).encode()
    common_sha256 = hashlib.sha256(common).hexdigest()
    outputs = {**bounded.OUTPUT_PINS, **primary.files, **{f"{name}.json": pin for name, pin in pins.items()}}
    ready = json.loads(DIMENSION_READY.read_text())
    ready["lineage"]["i01_ready_sha256"], ready["outputs_sha256"] = common_sha256, outputs
    (root / "READY").write_bytes(common)
    (root / "DIMENSION_READY").write_text(json.dumps(ready))
    patch.setattr(dimension, "GROUP_DIGESTS", contract.metadata["group_digests"])
    patch.setattr(shared, "load_contract", lambda *_: contract)
    values = dict(SURROGATES=40, RANK=39, COMMON_READY_SHA256=common_sha256, OUTPUT_PINS=outputs)
    for name, value in values.items():
        patch.setattr(bounded, name, value)
    paths = dict.fromkeys(bounded.ARGUMENTS, root / "ABSENT")
    paths.update(ready=root / "READY", dimension_ready=root / "DIMENSION_READY", output=root / "output")
    for name in ("CALIBRATION", "CAL_RECEIPT", "HOLD", "SENSITIVITY"):
        paths[name.lower()] = primary.output / f"{name}.json"
    code = bounded.main([
        part for name, path in paths.items() for part in (f"--{name.replace('_', '-')}", str(path))])
    return code, root / "output"


@pytest.fixture(scope="module")
def completed(contract, primary, tmp_path_factory):
    """Scoring and I02 reading events of one run, each beside the receipt state, and its output directory."""
    root, events = tmp_path_factory.mktemp("run"), []
    score, load = pilot.score_arm, bounded.stage_aggregate

    def note(name, returns):
        events.append((name, returns, (root / "output" / "POLICY_RECEIPT.json").exists()))

    def watched_score(fit, arm, returns, seed):
        note(arm.name, returns)
        return score(fit, arm, returns, seed)

    def watched_load(path, name):
        note(name, None)
        return load(path, name)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pilot, "score_arm", watched_score)
        patch.setattr(bounded, "stage_aggregate", watched_load)
        code, output = run(root, patch, contract, primary)
    assert code == 0
    return events, output


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


def reference_rows(eligible, replicate):
    """Scalar replay of one registered surrogate epoch."""
    words = np.random.SeedSequence((20261229, 3, 21, replicate))
    stream, starts = np.random.Generator(np.random.PCG64(words)), np.flatnonzero(eligible)
    fresh, renewed = starts[stream.integers(len(starts), size=180)], stream.integers(21, size=180) == 0
    path = [int(fresh[0])]
    for tick in range(1, 180):
        following = path[-1] + 1
        inside = following < len(eligible) and eligible[following]
        path.append(following if inside and not renewed[tick] else int(fresh[tick]))
    return path


def test_blocks_stay_contiguous_and_restart_at_gaps_and_the_role_boundary():
    eligible = np.ones(60, dtype=bool)
    eligible[25:28] = False
    rows, support = bounded.block_rows(eligible)
    assert rows.shape == (1024, 180) and eligible[rows].all()
    assert all(rows[replicate].tolist() == reference_rows(eligible, replicate) for replicate in (0, 1, 511, 1023))
    breaks = int((np.diff(rows, axis=1) != 1).sum())
    restarts = support["random_restarts"] + support["boundary_restarts"]
    assert support["boundary_restarts"] > 0 and breaks <= restarts and support["blocks"] == 1024 + restarts
    assert (support["eligible_rows"], support["eligible_runs"], support["longest_eligible_run"]) == (57, 2, 32)
    assert support["realized_mean_block"] == 1024 * 180 / support["blocks"] < support["nominal_mean_block"] == 21


def test_streams_are_isolated_reproducible_and_independent_of_the_replicate_count(monkeypatch):
    eligible, state = np.ones(50, dtype=bool), np.random.get_state()[1].copy()
    rows = bounded.block_rows(eligible)[0]
    assert np.array_equal(np.random.get_state()[1], state)
    assert len(np.unique(rows, axis=0)) == 1024
    monkeypatch.setattr(bounded, "SURROGATES", 8)
    assert np.array_equal(bounded.block_rows(eligible)[0], rows[:8])
    first, again, other = (bounded.seed_stream(index).integers(2 ** 62, size=4) for index in (5, 5, 6))
    assert np.array_equal(first, again) and not np.array_equal(first, other)


def test_every_width_scores_the_same_whole_vectors_in_bounded_batches(monkeypatch):
    returns, calls = np.arange(50.0)[:, None] * 100.0 + np.arange(26.0), []
    view = shared.RoleView(None, None, None, np.ones(50, dtype=bool), None, returns)

    def stub(fit, arm, batch, seed):
        calls.append((arm.name, batch))
        return batch[:, :, 0]

    monkeypatch.setattr(pilot, "score_arm", stub)
    monkeypatch.setattr(bounded, "SURROGATES", 100)
    monkeypatch.setattr(bounded, "RANK", 96)
    arms = [pilot.Arm(name, dimension.WIDTHS[name], "diagonal", False) for name in NAMES]
    policy = bounded.bootstrap_policy(None, arms, view)
    draws = [np.concatenate([batch for name, batch in calls if name == arm.name]) for arm in arms]
    rows = bounded.block_rows(view.eligible)[0]
    assert max(len(batch) for _, batch in calls) <= bounded.BATCH
    assert all(np.array_equal(draw, returns[rows]) for draw in draws)
    assert np.array_equal(draws[0] - draws[0][:, :, :1], np.broadcast_to(np.arange(26.0), (100, 180, 26)))
    assert policy.cutoffs() == {arm.name: policy.arms["PCA4"].cutoff for arm in arms}


def test_warm_up_and_reset_match_the_actual_experiment(contract):
    fit, view = contract.grid.fit, contract.views["CAL"]
    rows = np.vstack([np.arange(180), bounded.block_rows(view.eligible)[0][:66]])
    scores = bounded.surrogate_scores(fit, ARM, view.returns, rows)
    actual = pilot.score_arm(fit, ARM, dimension.role_epochs(view)[:1], None)
    alone = pilot.score_arm(fit, ARM, view.returns[rows[-1:]], None)
    assert np.isneginf(scores[:, :64]).all() and np.isfinite(scores[:, 64:]).all()
    assert np.allclose(scores[[0, -1], 64:], np.vstack([actual, alone])[:, 64:], rtol=1e-12, atol=1e-12)


def test_the_cutoff_is_the_registered_order_statistic_under_ties():
    assert (bounded.SURROGATES, bounded.RANK, bounded.ALPHA) == (1024, 974, 0.05)
    maxima = np.random.default_rng(3).permutation(1024).astype(float)
    tied = np.where((maxima >= 960) & (maxima <= 980), 973.0, maxima)
    for values, counts in ((maxima, (973, 1, 50)), (tied, (960, 21, 43))):
        scores = np.full((1024, 180), -np.inf)
        scores[:, 64:] = 0.0
        scores[:, 100] = values
        row = bounded.width_cutoff(ARM, scores)
        assert (row.cutoff, row.rank, row.surrogate_epochs) == (973.0, 974, 1024)
        assert (row.below_cutoff, row.tied_at_cutoff, row.above_cutoff) == counts
        assert np.count_nonzero(pilot.first_hits(scores, row.cutoff)) == counts[2]
    with pytest.raises(pilot.Refusal, match="ORDER_STATISTIC_MISMATCH"):
        bounded.width_cutoff(ARM, scores[:-1])


def test_ready_records_and_code_are_bound_by_their_published_digests(tmp_path):
    assert dimension.ready_contract(COMMON_READY)[1] == bounded.COMMON_READY_SHA256
    assert shared.file_sha256(dimension.__file__) == bounded.DIMENSION_SHA256
    assert bounded.dimension_ready(DIMENSION_READY) == shared.file_sha256(DIMENSION_READY)
    altered = json.loads(DIMENSION_READY.read_text())
    altered["outputs_sha256"]["HOLD.json"] = "0" * 64
    (tmp_path / "READY").write_text(json.dumps(altered))
    with pytest.raises(pilot.Refusal, match="I02_READY_PIN_MISMATCH"):
        bounded.dimension_ready(tmp_path / "READY")


def test_both_policies_are_sealed_before_any_final_role_or_final_aggregate(contract, completed):
    events, output = completed
    order = [(name, None if returns is None else len(returns), sealed) for name, returns, sealed in events]
    expected = [("CALIBRATION", None, False), ("CAL_RECEIPT", None, False), *((name, 40, False) for name in NAMES)]
    expected += [("HOLD", None, True), *((name, 2, True) for name in NAMES)]
    expected += [("SENSITIVITY", None, True), *((name, 98, True) for name in NAMES)]
    assert order == expected
    digests = {name: shared.file_sha256(output / name) for name in ("HISTORICAL_POLICY.json", "BOOTSTRAP_POLICY.json")}
    for name in ("POLICY_RECEIPT", "BOOTSTRAP_HOLD", "BOOTSTRAP_SENSITIVITY", "COMPARISON"):
        assert read(output, name)["policies_sha256"] == digests
    assert set(read(output, "POLICY_RECEIPT")["final_roles"].values()) == {pilot.NOT_REACHED}
    batch = dimension.sensitivity_batch(contract)
    assert all(np.array_equal(returns, batch) for _, returns, _ in events[-3:])


def test_the_cal_policy_cannot_depend_on_final_roles(tmp_path, monkeypatch, contract, primary, completed):
    blind = replace(contract, views=dict(CAL=contract.views["CAL"]), backgrounds=None)
    code, output = run(tmp_path, monkeypatch, blind, primary, HOLD="0" * 64)
    status = read(output, "STATUS")
    assert (code, status["phase"], status["reason"]) == (4, "HOLD", "I02_HOLD_DIGEST_MISMATCH")
    names = ["BOOTSTRAP_POLICY", "HISTORICAL_POLICY", "POLICY_RECEIPT", "STATUS"]
    assert sorted(path.stem for path in output.iterdir()) == names
    for field in ("arms", "support", "reproducibility"):
        assert read(output, "BOOTSTRAP_POLICY")[field] == read(completed[1], "BOOTSTRAP_POLICY")[field]


def test_primary_aggregates_are_reused_beside_the_secondary_endpoints(primary, completed):
    output, arms = completed[1], read(completed[1], "COMPARISON")["arms"]
    stored = {name: read(primary.output, name)["arms"] for name in ("CALIBRATION", "SENSITIVITY")}
    secondary = read(output, "BOOTSTRAP_SENSITIVITY")["arms"]
    policy = read(output, "BOOTSTRAP_POLICY")["arms"]
    assert arms["PCA4"]["hold"]["historical"]["mean_crossing_run"] == SENTINEL
    for name in NAMES:
        cutoffs, rows = arms[name]["cutoffs"], arms[name]["sensitivity"]["variants"]
        old, new = stored["CALIBRATION"][name]["cutoff"], policy[name]["cutoff"]
        assert (cutoffs["historical"], cutoffs["bootstrap"], cutoffs["difference"]) == (old, new, new - old)
        for side, source in (("historical", stored["SENSITIVITY"]), ("bootstrap", secondary)):
            for field in bounded.ENDPOINT:
                assert [row[side][field] for row in rows] == [row[field] for row in source[name]["variants"]]


def test_same_variant_changes_follow_the_original_design_and_twin():
    hits = np.full(98, 90)
    hits[:2] = 120, 0
    later = np.where(hits > 0, hits + 10, 0)
    later[2] = 0
    old, new = (dict(variants=dimension.comparison_rows(values)) for values in (hits, later))
    result = bounded.sensitivity_comparison(old, new, 1.0)
    assert result["reading"] == bounded.CHANGED and len(result["variants"]) == 96
    for row in result["by_target_and_background"]:
        key, change = (row["target"], row["duration"], row["background"]), row["change"]
        missed, twin = key == ("PC1", 32, "B1"), 10.0 if key[1:] == (64, "B1") else 0.0
        loss = 13.0 if missed else 10.0
        assert row["variants"] == 4 and (change["useful"], change["miss"]) == (-int(missed), int(missed))
        assert (change["mean_capped_loss"], change["mean_loss_minus_twin"]) == (loss, loss - twin)
    contrast = result["background_contrasts"][0]
    assert (contrast["useful"]["smaller"], contrast["useful"]["equal"]) == (1, 1)
    assert bounded.sensitivity_comparison(old, old, 0.0)["reading"] == bounded.UNCHANGED
    with pytest.raises(pilot.Refusal, match="POLICY_ORDER_MISMATCH"):
        bounded.sensitivity_comparison(old, new, -1.0)
    with pytest.raises(pilot.Refusal, match="VARIANT_ALIGNMENT_MISMATCH"):
        bounded.sensitivity_comparison(old, dict(variants=new["variants"][::-1]), 1.0)


def leaves(value):
    """Every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        return [leaf for part in (value.values() if isinstance(value, dict) else value) for leaf in leaves(part)]
    return [value]


def longest(value):
    """Length of the longest list inside a parsed JSON value."""
    parts = list(value.values()) if isinstance(value, dict) else value if isinstance(value, list) else []
    return max([len(value) if isinstance(value, list) else 0, *map(longest, parts)])


def test_outputs_are_bounded_attributed_aggregates_without_private_values_or_dates(contract, completed):
    files = sorted(completed[1].iterdir())
    names = [
        "BOOTSTRAP_HOLD", "BOOTSTRAP_POLICY", "BOOTSTRAP_SENSITIVITY", "COMPARISON", "HISTORICAL_POLICY",
        "POLICY_RECEIPT", "STATUS"]
    assert [path.stem for path in files] == names
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d", path.read_text()) for path in files)
    grid, fit = contract.grid, contract.grid.fit
    arrays = [fit.centre, fit.loadings, fit.deviations, grid.covariance, grid.directions, grid.amplitudes, grid.shifts]
    arrays += [array for view in contract.views.values() for array in (view.levels, view.returns)]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(path.read_text()) for path in files]
    published = {leaf for leaf in leaves(records) if isinstance(leaf, float)}
    assert published and not private & published
    assert longest(records) == 96
    assert all(record["gates"] == dimension.GATES for record in records)
    assert all(record["provenance"]["attribution"] == shared.ATTRIBUTION for record in records)


def test_internal_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, contract, primary):
    def broken(*_):
        raise RuntimeError("POISON918273")

    monkeypatch.setattr(bounded, "bootstrap_policy", broken)
    code, output = run(tmp_path, monkeypatch, contract, primary)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} CAL UNEXPECTED_FAILURE\n")
    assert "POISON918273" not in (output / "STATUS.json").read_text()

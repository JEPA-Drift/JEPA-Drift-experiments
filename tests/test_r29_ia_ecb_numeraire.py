"""Focused synthetic checks of the ECB29-I07 numeraire frames; no observation from the approved archive is used."""
import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as bounded
from experiments import r29_ia_ecb_nuisance as nuisance
from experiments import r29_ia_ecb_numeraire as numeraire
from experiments import r29_ia_ecb_pilot as pilot

RESULTS = Path(__file__).resolve().parents[1] / "results"
READY = RESULTS / "ecb29_ia" / "i01" / "ECB_COMMON_READY.json"
POISON, SLOT, QUIET = "POISON918273", 4, 7
CODES = tuple("USD" if index == SLOT else f"C{index:02d}" for index in range(27))
PROTOCOL = dict(
    json.loads((RESULTS / "r29_ia" / "ecb" / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))
FILES = ["DESIGN", "EUR_POLICY", "HOLD", "INFORMATION", "SEAL", "SENSITIVITY", "STATUS", "USD_POLICY"]


def build(power=1.0, start="HOLD"):
    """Contract of a seeded one-factor panel with one quiet code and later levels raised to a power."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), 27)) + generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, QUIET] *= 0.002
    steps[:, 26] = 0.0
    levels = np.exp(np.cumsum(steps, axis=0))
    levels[pilot.role_spans(sessions, PROTOCOL["roles"])[start].first:] **= power
    panel = pilot.Panel(sessions, CODES, levels, np.full(levels.shape, pilot.VALID, dtype=np.int8), {})
    approved = json.loads(json.dumps(shared.exposure_payload(panel, PROTOCOL)))
    return shared.reconcile(panel, PROTOCOL, approved, dict(vintage=PROTOCOL["vintage"], numpy=np.__version__))


def archive(contract):
    """Synthetic stand-in of the archived I02 calibration of one contract."""
    fit = contract.grid.fit
    arms = bounded.calibrate(fit, nuisance.ARMS, bounded.role_epochs(contract.views["CAL"]))
    record = dict(provenance=dict(contract={}), support=bounded.width_support(fit), arms=arms)
    return json.loads(json.dumps(record))


def run(root, patch, contract, policy, load=None):
    """(exit code, output directory) of the CLI on a synthetic contract; without a policy I02 validation stays real."""
    ready = json.dumps(dict(json.loads(READY.read_text()), contract=contract.metadata))
    (root / "READY").write_text(ready)
    patch.setattr(bounded, "GROUP_DIGESTS", contract.metadata["group_digests"])
    patch.setattr(shared, "load_contract", load or (lambda *_: contract))
    if policy:
        patch.setattr(nuisance, "archived_calibration", lambda _: policy)
    for name in ("I01_READY_SHA256", "I02_READY_SHA256"):
        patch.setattr(nuisance, name, hashlib.sha256(ready.encode()).hexdigest())
    paths = {
        "input": "ARCHIVE", "protocol": "PROTOCOL", "exposure": "EXPOSURE", "i01-ready": "READY", "i02-ready": "READY",
        "i02-stages": "STAGES", "output": "output"}
    code = numeraire.main([part for name, path in paths.items() for part in (f"--{name}", str(root / path))])
    return code, root / "output"


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def contract():
    """Reference synthetic contract whose raw 26-dimensional width fails the frozen support rule."""
    return build()


@pytest.fixture(scope="module")
def policy(contract):
    """Synthetic archived EUR calibration."""
    return archive(contract)


@pytest.fixture(scope="module")
def frames(contract):
    """EUR and USD frames of the reference contract."""
    return numeraire.numeraire_frames(contract)


@pytest.fixture(scope="module")
def completed(contract, policy, tmp_path_factory):
    """Scoring calls of one full run, each beside the seal state, and its output directory."""
    root, calls, original = tmp_path_factory.mktemp("run"), [], pilot.score_arm

    def watched(fit, arm, returns, seed):
        calls.append((fit, arm.name, returns, (root / "output" / "SEAL.json").exists()))
        return original(fit, arm, returns, seed)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pilot, "score_arm", watched)
        code, output = run(root, patch, contract, policy)
    assert code == 0
    return calls, output


def test_the_usd_slot_is_unique_and_the_row_map_is_its_own_inverse():
    codes = CODES[:26]
    assert numeraire.usd_slot(codes) == SLOT
    for altered, reason in (
            ((*codes[:SLOT], "XXX", *codes[SLOT + 1:]), "USD_SLOT_MISSING"),
            (("USD", *codes[1:]), "USD_SLOT_DUPLICATED"), (codes[:25], "USD_UNIVERSE_MISMATCH")):
        with pytest.raises(pilot.Refusal, match=reason):
            numeraire.usd_slot(altered)
    linear = numeraire.row_operator(26, SLOT)
    rows = np.random.default_rng(3).integers(-9, 10, (40, 26)).astype(np.float64)
    moved, expected = rows @ linear, rows - rows[:, [SLOT]]
    expected[:, SLOT] = -rows[:, SLOT]
    assert np.array_equal(moved, expected) and np.array_equal(moved @ linear, rows)
    assert moved.any(axis=0).all() and np.linalg.matrix_rank(moved) == 26


def test_full_information_is_invariant_while_a_projection_is_not():
    covariance, shift = np.array([[2.0, 1.0], [1.0, 2.0]]), np.array([[0.0, 1.0]])
    linear, first = numeraire.row_operator(2, 1), np.array([[1.0], [0.0]])
    congruent, moved = linear.T @ covariance @ linear, shift @ linear
    assert np.allclose(shared.gaussian_information(shift, covariance), 1 / 3)
    assert np.allclose(shared.gaussian_information(moved, congruent), 1 / 3)
    assert np.allclose(shared.retained_information(shift, covariance, first), 0.0)
    assert np.allclose(shared.retained_information(moved, congruent, first), 1 / 4)


def test_the_usd_frame_refits_on_transformed_train_rows_only(contract, frames):
    eur, usd = frames
    train = contract.views["TRAIN"].rows @ usd.linear
    assert eur.fit is contract.grid.fit and np.array_equal(eur.shifts, contract.grid.shifts[:2, 1])
    assert np.allclose(usd.fit.centre, train.mean(axis=0), rtol=0.0, atol=1e-15)
    assert np.allclose(numeraire.fitted_covariance(usd.fit), np.cov(train, rowvar=False), rtol=1e-9, atol=1e-15)
    later = numeraire.numeraire_frames(build(1.5, "DEV"))[1]
    assert all(np.array_equal(values, getattr(later.fit, name)) for name, values in vars(usd.fit).items())
    assert np.array_equal(later.shifts, usd.shifts)


def test_information_is_reported_by_frame_and_width_beside_the_raw_reference(frames, completed):
    record = read(completed[1], "INFORMATION")
    for frame in frames:
        row = record["frames"][frame.name]
        assert row["full_raw_nats"] == pytest.approx(dict(PC1=0.125, PC8=0.125), rel=1e-6)
        for name, width in (("PCA8", 8), ("PCA20", 20)):
            kept = [row["retained"][name]["targets"][target]["retained_nats"] for target in ("PC1", "PC8")]
            rest = shared.retained_information(frame.shifts, frame.covariance, frame.fit.loadings[:, width:])
            assert np.allclose(kept + rest, 0.125, rtol=1e-6)
    shares = [
        record["frames"][name]["retained"]["PCA8"]["targets"]["PC8"]["retained_share"] for name in ("EUR", "USD")]
    assert shares[0] == pytest.approx(1.0) and 0.0 < shares[1] < 1.0 - 1e-6


def test_rank_and_invariance_are_checked_before_scoring(frames):
    eur, usd = frames
    for covariance, reason in (
            (np.ones((26, 26)), "COVARIANCE_RANK_DEFICIENT"),
            (2.0 * usd.covariance, "NUMERAIRE_INVARIANCE_NOT_VERIFIED")):
        with pytest.raises(pilot.Refusal, match=reason):
            numeraire.numerical_witnesses((eur, replace(usd, covariance=covariance)))


@pytest.mark.parametrize("offset", [0.0, 1e-15])
def test_a_zero_or_tiny_train_centre_is_verified_on_the_dispersion_scale(offset):
    scales = np.arange(26, 52) / 8192.0
    rows = np.tile(np.kron(np.diag(scales), [[1.0], [-1.0]]), (10, 1)) + offset
    grid = shared.build_grid(rows, PROTOCOL["manifest_sha256"])
    views = dict(TRAIN=SimpleNamespace(rows=rows))
    eur, usd = numeraire.numeraire_frames(SimpleNamespace(codes=CODES[:26], grid=grid, views=views))

    def moved(step):
        centre = usd.fit.centre.copy()
        centre[SLOT] += step * numeraire.RELATIVE_TOLERANCE * np.sqrt(usd.covariance[SLOT, SLOT])
        return eur, replace(usd, fit=replace(usd.fit, centre=centre))

    assert rows.shape == (520, 26) and np.linalg.matrix_rank(rows) == 26
    assert offset or not (eur.fit.centre.any() or usd.fit.centre.any())
    with np.errstate(divide="raise", invalid="raise"):
        witnesses = numeraire.numerical_witnesses((eur, usd))
    assert witnesses["covariance_rank"] == dict(EUR=26, USD=26)
    assert max(witnesses["relative_gaps"].values()) <= numeraire.RELATIVE_TOLERANCE
    gap = numeraire.numerical_witnesses(moved(0.5))["relative_gaps"]["refit_centre"]
    assert gap == pytest.approx(0.5 * numeraire.RELATIVE_TOLERANCE, rel=1e-5)
    for step in (2.0, np.nan):
        with pytest.raises(pilot.Refusal, match="NUMERAIRE_INVARIANCE_NOT_VERIFIED"):
            numeraire.numerical_witnesses(moved(step))
    assert numeraire.centre_gap(np.zeros(2), np.zeros(2), np.zeros((2, 2))) == np.inf


def test_transported_interventions_equal_transported_shifts_on_unchanged_twins(contract, frames):
    cases = [(case.target, case.sign, case.background) for case in numeraire.CASES]
    assert cases == [(target, sign, base) for target in ("PC1", "PC8") for sign in (1, -1) for base in (0, 1)]
    batches, linear = numeraire.sensitivity_batches(contract, frames), frames[1].linear
    assert np.array_equal(batches["EUR"][:2], contract.backgrounds)
    assert np.array_equal(batches["USD"][:2], contract.backgrounds @ linear)
    for (target, sign, base), epoch in zip(cases, batches["USD"][2:]):
        expected = np.zeros((180, 26))
        expected[80:144] = sign * contract.grid.shifts[shared.TARGETS.index(target), 1] @ linear
        assert np.allclose(epoch - batches["USD"][base], expected, rtol=0.0, atol=1e-15)
    with pytest.raises(pilot.Refusal, match="TRANSPORTED_INTERVENTION_MISMATCH"):
        numeraire.sensitivity_batches(contract, (frames[0], replace(frames[1], shifts=-frames[1].shifts)))


def test_both_policies_and_the_design_are_sealed_before_any_final_score(contract, completed):
    calls, output = completed
    names = ("PCA8", "PCA20")
    order = [(name, len(returns), sealed) for _, name, returns, sealed in calls]
    assert order == [(name, 3, False) for name in names] + [
        (name, size, True) for size in (2, 10) for _ in ("EUR", "USD") for name in names]
    assert [call[0] is contract.grid.fit for call in calls] == [False] * 2 + [True, True, False, False] * 2
    assert calls[6][2] is calls[7][2] and calls[8][2] is calls[9][2]
    digests = {path.stem: hashlib.sha256(path.read_bytes()).hexdigest() for path in output.iterdir()}
    seal, plan = read(output, "SEAL"), read(output, "DESIGN")["scoring_plan"]
    assert seal["sealed_sha256"] == {name: digests[name] for name in numeraire.SEALED}
    assert set(seal["final_roles"].values()) == {pilot.NOT_REACHED}
    assert {read(output, role)["seal_sha256"] for role in ("HOLD", "SENSITIVITY")} == {digests["SEAL"]}
    assert (plan["usd_cal_paths"], plan["final_scored_paths"]) == (6, sum(len(call[2]) for call in calls[2:]))


def test_usd_cutoffs_are_strict_cal_maxima_that_ignore_final_roles(
        tmp_path, monkeypatch, contract, policy, frames, completed):
    usd, table = frames[1], read(completed[1], "USD_POLICY")["arms"]
    epochs = usd.seen(bounded.role_epochs(contract.views["CAL"]))
    assert read(completed[1], "EUR_POLICY")["arms"] == policy["arms"] != table
    for arm in usd.arms:
        scores, cutoff = pilot.score_arm(usd.fit, arm, epochs, None), table[arm.name]["cutoff"]
        assert table[arm.name]["cal_maxima"] == scores.max(axis=1).tolist() and cutoff == scores.max()
        assert not pilot.first_hits(scores, cutoff).any()
        assert np.count_nonzero(pilot.first_hits(scores, np.nextafter(cutoff, -np.inf))) == 1
    later = build(1.5)
    code, output = run(tmp_path, monkeypatch, later, archive(later))
    assert code == 0 and read(output, "USD_POLICY")["arms"] == table
    assert read(output, "INFORMATION")["frames"] == read(completed[1], "INFORMATION")["frames"]


def test_the_seal_refuses_a_changed_or_inexact_policy(tmp_path):
    for folder, cutoff, reason in (
            ("changed", 3.0, "USD_POLICY_DIGEST_MISMATCH"), ("inexact", 2.0, "CUTOFF_RULE_MISMATCH")):
        ledger = numeraire.Ledger(tmp_path / folder, {})
        ledger.output.mkdir()
        arms = dict(PCA8=dict(width=8, cal_maxima=[1.0, 3.0, 2.0], cutoff=cutoff))
        policies = dict(EUR=arms, USD=arms)
        ledger.save("DESIGN", dict(design=numeraire.DESIGN))
        ledger.save("INFORMATION", {})
        numeraire.seal_policies(ledger, policies)
        if folder == "changed":
            assert numeraire.sealed_cutoffs(ledger, policies) == dict(EUR=dict(PCA8=3.0), USD=dict(PCA8=3.0))
            path = ledger.output / "USD_POLICY.json"
            path.write_text(path.read_text().replace("3.0", "2.5"))
        with pytest.raises(pilot.Refusal, match=reason):
            numeraire.sealed_cutoffs(ledger, policies)


def test_unsupported_widths_are_marked_and_never_substituted(tmp_path, monkeypatch, contract, policy, frames):
    original, limit = bounded.width_support, "CONDITION_ABOVE_LIMIT"

    def narrowed(fit):
        support = original(fit)
        if fit is not contract.grid.fit:
            support["PCA20"]["state"] = limit
        return support

    monkeypatch.setattr(bounded, "width_support", narrowed)
    code, output = run(tmp_path, monkeypatch, contract, policy)
    sensitivity, design = read(output, "SENSITIVITY"), read(output, "DESIGN")
    assert code == 0 and set(sensitivity["frames"]["EUR"]) == {"PCA8", "PCA20"}
    assert set(sensitivity["frames"]["USD"]) == set(sensitivity["matched_contrasts"]) == {"PCA8"}
    assert read(output, "INFORMATION")["frames"]["USD"]["retained"]["PCA20"] == dict(status=limit)
    assert set(read(output, "USD_POLICY")["arms"]) == {"PCA8"}
    raw = dict(status=numeraire.UNAVAILABLE, states=dict(EUR=limit, USD=limit))
    assert design["support"]["raw_detector"] == raw
    supported = [replace(frame, support=dict(frame.support, FULL26=dict(state=pilot.SUPPORTED))) for frame in frames]
    assert numeraire.support_payload((supported[0], frames[1]))["raw_detector"]["status"] == numeraire.UNAVAILABLE
    with pytest.raises(pilot.Refusal, match="RAW_DETECTOR_EXCLUSION_NOT_CONFIRMED"):
        numeraire.support_payload(supported)


def test_eur_rows_match_the_accepted_i02_comparison_layout(contract, completed):
    output, fit = completed[1], contract.grid.fit
    cutoffs = {name: row["cutoff"] for name, row in read(output, "EUR_POLICY")["arms"].items()}
    batch = bounded.sensitivity_batch(contract)
    accepted = bounded.sensitivity_payload(fit, nuisance.ARMS, cutoffs, batch)[0]["arms"]
    native = bounded.hold_payload(contract, nuisance.ARMS, cutoffs)["arms"]
    hold, sensitivity = (read(output, role)["frames"]["EUR"] for role in ("HOLD", "SENSITIVITY"))
    for name, burden in native.items():
        assert sensitivity[name]["rows"] == [accepted[name]["variants"][index] for index in numeraire.POSITIONS]
        assert dict(hold[name], cost=None) == dict(burden, cost=None)


def test_both_signs_are_paired_within_each_base_history():
    eur_hits = np.full(10, 90)
    eur_hits[:2] = 120, 0
    usd_hits = eur_hits.copy()
    usd_hits[[2 + index for index, case in enumerate(numeraire.CASES) if case.sign == 1]] = 100
    eur, usd = numeraire.case_rows(eur_hits), numeraire.case_rows(usd_hits)
    contrasts = numeraire.frame_contrasts(eur, usd)
    assert [(row["background"], row["target"]) for row in contrasts] == [
        (base, target) for base in ("B1", "B2") for target in ("PC1", "PC8")]
    for row in contrasts:
        twin = dict(B1=40, B2=64)[row["background"]]
        assert row["eur"] == dict(
            twin_loss=twin, sign_averaged_loss=10.0, sign_averaged_loss_minus_twin=10.0 - twin)
        assert row["usd_minus_eur"] == dict(
            twin_loss=0, sign_averaged_loss=5.0, sign_averaged_loss_minus_twin=5.0)
    with pytest.raises(pilot.Refusal, match="SIGN_PAIR_INCOMPLETE"):
        numeraire.base_losses(eur[1:])


def leaves(value):
    """Every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        return [leaf for part in (value.values() if isinstance(value, dict) else value) for leaf in leaves(part)]
    return [value]


def test_outputs_hold_bounded_aggregates_without_private_values_or_dates(contract, frames, completed):
    files = sorted(completed[1].iterdir())
    assert [path.stem for path in files] == FILES
    texts = [path.read_text() for path in files]
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d|first_alarm_ticks", text) for text in texts)
    assert max(map(len, texts)) <= nuisance.OUTPUT_LIMIT
    arrays = [array for view in contract.views.values() for array in (view.levels, view.returns)]
    arrays += [view.returns @ frames[1].linear for view in contract.views.values()]
    for frame in frames:
        arrays += [frame.covariance, frame.shifts, *vars(frame.fit).values()]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(text) for text in texts]
    published = {leaf for leaf in leaves(records) if isinstance(leaf, float)}
    assert published and not private & published
    assert all(record["gates"] == bounded.GATES for record in records)
    assert all(record["provenance"]["commits"] == numeraire.COMMITS for record in records)


@pytest.mark.parametrize("case, phase, reason", [
    ("stages", "VERIFY", "I02_CALIBRATION_UNREADABLE"), ("slot", "DESIGN", "USD_SLOT_MISSING"),
    ("internal", "CONTRACT", "UNEXPECTED_FAILURE")])
def test_refusals_stop_before_any_score_with_fixed_identifiers(
        tmp_path, monkeypatch, capsys, contract, policy, case, phase, reason):
    def broken(*_):
        raise RuntimeError(POISON)

    codes = (*CODES[:SLOT], "XXX", *CODES[SLOT + 1:26])
    load = dict(slot=lambda *_: replace(contract, codes=codes), internal=broken).get(case)
    monkeypatch.setattr(pilot, "score_arm", None)
    code, output = run(tmp_path, monkeypatch, contract, None if case == "stages" else policy, load)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} {phase} {reason}\n")
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]
    assert POISON not in (output / "STATUS.json").read_text()

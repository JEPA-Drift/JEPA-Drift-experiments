"""Focused synthetic checks of the ECB29-I06 nuisances; every return, level and archive here is generated."""
import hashlib
import json
import math
import re
import shutil

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_dimension as bounded
from experiments import r29_ia_ecb_nuisance as ecb
from experiments import r29_ia_ecb_pilot as pilot

POISON, WIDTHS = "POISON918273", ("PCA8", "PCA20")


def geometry(deviations):
    """Seeded orthonormal TRAIN geometry with the given standard deviations."""
    generator = np.random.default_rng(3)
    count = len(deviations)
    centre, basis = generator.normal(size=count), np.linalg.qr(generator.normal(size=(count, count)))[0]
    return centre, basis, np.array(deviations)


def role(returns):
    """Fully eligible synthetic role view."""
    flags = np.ones((len(returns) + 1, 26), dtype=bool)
    return shared.RoleView(
        days=np.arange(len(flags)), valid=flags, common=flags[:, 0], eligible=flags[1:, 0],
        levels=np.ones(flags.shape), returns=returns)


@pytest.fixture(scope="module")
def contract():
    """Synthetic contract whose smallest TRAIN axis makes FULL26 unavailable, as in the archived policy."""
    generator = np.random.default_rng(29)
    scales = 0.01 * 0.9 ** np.arange(26)
    scales[25] = 5e-5
    basis = np.linalg.qr(generator.normal(size=(26, 26)))[0]

    def draw(count):
        return (generator.normal(size=(count, 26)) * scales) @ basis.T

    grid = shared.build_grid(draw(769), ecb.LINEAGE["manifest_sha256"])
    digests = {group: dict(synthetic="0" * 64) for group in bounded.GROUP_DIGESTS}
    metadata = dict(
        digests=digests, group_digests=shared.group_digests(digests),
        provenance=dict(ecb.LINEAGE, numpy=np.__version__, vintage="SYNTHETIC"),
        counts=dict(roles=dict(HOLD=dict(eligible_intervals=370))))
    views = dict(CAL=role(draw(550)), HOLD=role(draw(370)))
    return shared.Contract((), (), {}, views, grid, np.ones(20), draw(360).reshape(2, 180, 26), metadata)


def digest(path):
    """SHA-256 of one synthetic file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def archive(contract, tmp_path_factory):
    """Synthetic READY files and I02 stages written by the accepted I02 runner itself."""
    root = tmp_path_factory.mktemp("archive")
    ready = dict(bounded.READY_PINS, contract=contract.metadata, runner=dict(sha256=bounded.CONTRACT_SHA256))
    (root / "I01_READY").write_text(json.dumps(ready))
    (root / "I02_READY").write_text("{}")
    paths = dict(input="X", protocol="X", exposure="X", ready="I01_READY", output="i02")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(bounded, "GROUP_DIGESTS", contract.metadata["group_digests"])
        patch.setattr(shared, "load_contract", lambda *_: contract)
        assert bounded.main([part for name, path in paths.items() for part in (f"--{name}", str(root / path))]) == 0
    return root


def bind(patch, archive, contract):
    """Bind the digest pins to the synthetic archive."""
    patch.setattr(bounded, "GROUP_DIGESTS", contract.metadata["group_digests"])
    for name in ("I01_READY", "I02_READY"):
        patch.setattr(ecb, f"{name}_SHA256", digest(archive / name))
    stages = {name: digest(archive / "i02" / f"{name}.json") for name in ecb.STAGE_SHA256}
    patch.setattr(ecb, "STAGE_SHA256", stages)


def run(output, patch, archive, contract, load=None, stages=None):
    """Exit code of the I06 CLI on the synthetic archive, or on another stage directory under the same pins."""
    bind(patch, archive, contract)
    patch.setattr(shared, "load_contract", load or (lambda *_: contract))
    paths = {
        "input": archive / "X", "protocol": archive / "X", "exposure": archive / "X", "i01-ready": archive / "I01_READY",
        "i02-ready": archive / "I02_READY", "i02-stages": stages or archive / "i02", "output": output}
    return ecb.main([part for name, path in paths.items() for part in (f"--{name}", str(path))])


def read(output, name):
    """Parsed aggregate output."""
    return json.loads((output / f"{name}.json").read_text())


@pytest.fixture(scope="module")
def completed(contract, archive, tmp_path_factory):
    """Scoring calls of one full run, each beside the seal state, and its output directory."""
    output, calls, original = tmp_path_factory.mktemp("run") / "output", [], pilot.score_arm

    def watched(fit, arm, returns, seed):
        calls.append((arm.name, returns, (output / "SEAL.json").exists()))
        return original(fit, arm, returns, seed)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pilot, "score_arm", watched)
        assert run(output, patch, archive, contract) == 0
    return calls, output


def test_operators_act_on_disjoint_train_planes():
    centre, loadings, deviations = geometry(np.linspace(3.0, 1.0, 8))
    operators = ecb.fitted_operators(centre, loadings, deviations)
    maps = dict(operators.nuisances, target=operators.target)
    local = {name: loadings.T @ linear @ loadings for name, linear in maps.items()}
    moved = {name: np.flatnonzero(np.abs(part - np.eye(8)).max(axis=0) > 1e-12).tolist() for name, part in local.items()}
    assert moved == {ecb.IDENTITY: [], ecb.SCALE: list(range(8)), ecb.ROTATION: [1, 2], "target": [3, 4]}
    assert np.allclose(maps[ecb.SCALE], 1.5 * np.eye(8)) and np.linalg.det(operators.target) == pytest.approx(1.0)
    assert np.allclose(local[ecb.ROTATION][1, 1:3], [math.sqrt(0.75), 0.5])
    assert np.allclose(np.diag(local["target"])[3:5] ** 2, [1.5, 1 / 1.5])
    assert np.allclose(maps[ecb.ROTATION] @ maps[ecb.ROTATION].T, np.eye(8))


def test_witnesses_separate_the_shape_from_every_allowed_nuisance():
    centre, loadings, deviations = geometry(np.linspace(3.0, 1.0, 8))
    witnesses = ecb.fitted_operators(centre, loadings, deviations).witnesses
    second, third = deviations[1] ** 2, deviations[2] ** 2
    expected = math.sqrt(0.375) * (second - third) ** 2 / (second ** 2 + third ** 2)
    assert witnesses["rotation_commutator"] == pytest.approx(expected)
    assert witnesses["nuisance_ratio_drift"] < 1e-12
    assert set(witnesses["shape_separation"]) == set(ecb.NUISANCES)
    assert list(witnesses["shape_separation"].values()) == pytest.approx([math.log(2.25)] * 3)


@pytest.mark.parametrize("case, reason", [
    ("equal", "ROTATION_COMMUTES_WITH_TRAIN_COVARIANCE"), ("zero", "OPERATOR_GEOMETRY_DEGENERATE"),
    ("skewed", "OPERATOR_GEOMETRY_DEGENERATE"), ("nonfinite", "OPERATOR_GEOMETRY_INVALID"),
    ("small", "OPERATOR_GEOMETRY_INVALID")])
def test_degenerate_geometry_is_refused(case, reason):
    values = dict(equal=[3.0, 2.0, 2.0, 1.5, 1.0, 0.5], zero=[3.0, 2.0, 1.5, 1.0, 0.0, 0.0], small=[4.0, 3.0])
    centre, loadings, deviations = geometry(values.get(case, [3.0, 2.5, 2.0, 1.5, 1.0, 0.5]))
    if case == "skewed":
        loadings[:, 0] *= 1.01
    elif case == "nonfinite":
        centre[0] = np.nan
    with pytest.raises(pilot.Refusal) as caught:
        ecb.fitted_operators(centre, loadings, deviations)
    assert caught.value.reason == reason


def test_a_target_equal_to_an_allowed_nuisance_is_unidentifiable():
    centre, loadings, deviations = geometry(np.linspace(3.0, 1.0, 8))
    nuisances = ecb.fitted_operators(centre, loadings, deviations).nuisances
    for target in nuisances.values():
        with pytest.raises(pilot.Refusal, match="SHAPE_TARGET_UNIDENTIFIABLE"):
            ecb.geometry_witnesses(nuisances, target, loadings, deviations)


def test_interventions_cover_ticks_81_to_144_and_share_one_base(contract, completed):
    fit, batch = contract.grid.fit, completed[0][-1][1]
    operators = ecb.fitted_operators(fit.centre, fit.loadings, fit.deviations)
    paths, shift = dict(zip(ecb.PATHS, batch)), contract.grid.shifts[0, 1]
    assert len(paths) == len(batch) == 24
    for (background, nuisance, treatment), epoch in paths.items():
        index = bounded.BACKGROUNDS.index(background)
        raw, twin = contract.backgrounds[index], paths[background, nuisance, ecb.TWIN]
        changed = (np.flatnonzero((epoch != raw).any(axis=1)) + 1).tolist()
        unchanged = (nuisance, treatment) == (ecb.IDENTITY, ecb.TWIN)
        assert changed == ([] if unchanged else list(range(81, 145)))
        if treatment in ecb.SIGNS:
            assert np.array_equal(epoch[80:144], twin[80:144] + ecb.SIGNS[treatment] * shift)
            registered = shared.Variant("PC1", 0.125, 64, int(ecb.SIGNS[treatment]), index)
            if nuisance == ecb.IDENTITY:
                assert np.array_equal(epoch, shared.injected_epoch(contract, registered))
        elif treatment == ecb.SHAPE:
            stretched = ecb.transformed(raw, operators, operators.target)
            expected = ecb.transformed(stretched, operators, operators.nuisances[nuisance])
            assert np.allclose(epoch, expected, rtol=0.0, atol=1e-14)


def test_delivered_changes_are_demeaned_and_bounded(completed):
    for row in read(completed[1], "SENSITIVITY")["delivered_covariance"]:
        change = row["nuisance_against_raw"]
        scaled = row["nuisance"] == ecb.SCALE
        assert change["trace_ratio"] == pytest.approx(2.25 if scaled else 1.0)
        assert (change["relative_change"] == 0.0) == (row["nuisance"] == ecb.IDENTITY)
        assert not scaled or change["relative_change"] == pytest.approx(1.25 / 3.25)
        assert 0.0 < row["shape_against_twin"]["relative_change"] < 1.0
    base = np.random.default_rng(5).normal(size=(180, 3))
    assert ecb.covariance_change(base, base + 1.0)["relative_change"] == pytest.approx(0.0, abs=1e-12)


def test_paired_paths_reset_their_scores_and_agree_before_onset(contract, completed):
    batch = completed[0][-1][1]
    for arm in ecb.ARMS:
        scores = pilot.score_arm(contract.grid.fit, arm, batch, None)
        alone = np.concatenate([pilot.score_arm(contract.grid.fit, arm, epoch[None], None) for epoch in batch])
        assert np.isneginf(scores[:, :64]).all()
        assert np.allclose(scores[:, 64:], alone[:, 64:], rtol=1e-12, atol=1e-12)
        histories = scores.reshape(2, 12, 180)[..., 64:80]
        assert np.allclose(histories, histories[:, :1], rtol=1e-12, atol=1e-12)


def test_outcomes_use_the_matched_twin_and_signs_of_each_history():
    special = {
        ("B1", ecb.SCALE, ecb.TWIN): 120, ("B1", ecb.SCALE, "PC1_MINUS"): 144, ("B1", ecb.SCALE, ecb.SHAPE): 145,
        ("B2", ecb.ROTATION, ecb.TWIN): 80, ("B2", ecb.ROTATION, "PC1_PLUS"): 0}
    rows = ecb.outcome_rows([special.get(path, 90) for path in ecb.PATHS])
    table = {(row["background"], row["nuisance"]): row for row in rows}
    scaled, rotated = table["B1", ecb.SCALE], table["B2", ecb.ROTATION]
    assert len(table) == 6 and scaled["sign_averaged_loss"] == rotated["sign_averaged_loss"] == 37.0
    assert scaled["outcomes"]["PC1_MINUS"] == dict(outcome="useful", useful_delay=64, capped_loss=64)
    assert scaled["outcomes"][ecb.SHAPE] == dict(outcome="late", useful_delay=None, capped_loss=64)
    assert scaled["loss_minus_twin"] == {"PC1_PLUS": -30, "PC1_MINUS": 24, ecb.SHAPE: 24, "PC1_SIGN_AVERAGED": -3.0}
    assert scaled["loss_minus_identity"][ecb.TWIN] == 30
    assert [rotated["outcomes"][name]["outcome"] for name in (ecb.TWIN, "PC1_PLUS")] == ["prealarm", "miss"]
    assert rotated["loss_minus_twin"]["PC1_SIGN_AVERAGED"] == -27.0
    assert not any(table["B2", ecb.SCALE]["loss_minus_twin"].values())


def test_seal_precedes_every_score_and_keeps_the_strict_archived_cutoffs(contract, archive, completed):
    calls, output = completed
    order = [(name, len(returns), sealed) for name, returns, sealed in calls]
    assert order == [(name, size, True) for size in (2, 4, 24) for name in WIDTHS]
    published = read(archive / "i02", "CALIBRATION")["arms"]
    seal = read(output, "SEAL")
    assert seal["arms"] == {name: published[name] for name in WIDTHS}
    assert seal["design_sha256"] == digest(output / "DESIGN.json")
    assert set(seal["final_roles"].values()) == {pilot.NOT_REACHED}
    epochs = bounded.role_epochs(contract.views["CAL"])
    for arm in ecb.ARMS:
        scores, cutoff = pilot.score_arm(contract.grid.fit, arm, epochs, None), seal["arms"][arm.name]["cutoff"]
        assert not pilot.first_hits(scores, cutoff).any()
        assert np.count_nonzero(pilot.first_hits(scores, np.nextafter(cutoff, -np.inf))) == 1


def test_native_and_identity_rows_match_the_archived_i02_readings(archive, completed):
    hold, frozen = read(completed[1], "HOLD"), read(archive / "i02", "HOLD")
    own, old = (read(root, "SENSITIVITY")["arms"] for root in (completed[1], archive / "i02"))
    assert hold["native"]["label"] == ecb.NATIVE and hold["transformed"]["null_status"] == "UNKNOWN"
    for name in WIDTHS:
        native = [dict(part["arms"][name], cost=None) for part in (hold["native"], frozen)]
        assert native[0] == native[1]
        assert set(hold["transformed"]["arms"][name]["twins"]) == {ecb.SCALE, ecb.ROTATION}
        rows = {row["background"]: row for row in own[name]["rows"] if row["nuisance"] == ecb.IDENTITY}
        for row in old[name]["variants"]:
            if (row["target"], row["information_nats"], row["duration"]) == ("PC1", 0.125, 64):
                sign = "PC1_PLUS" if row["sign"] == 1 else "PC1_MINUS"
                assert rows[row["background"]]["outcomes"][sign]["outcome"] == row["outcome"]
                assert rows[row["background"]]["loss_minus_twin"][sign] == row["loss_minus_twin"]


@pytest.mark.parametrize("stage, keys, value, reason", [
    ("CALIBRATION", ("arms", "PCA8", "cutoff"), 1e9, "I02_CUTOFF_MISMATCH"),
    ("CALIBRATION", ("arms", "PCA20", "cal_maxima"), [1.0, 2.0], "I02_CUTOFF_MISMATCH"),
    ("CALIBRATION", ("arms", "PCA20", "cal_maxima"), [1.0, 2.0, math.inf], "I02_CUTOFF_MISMATCH"),
    ("CALIBRATION", ("rule",), "OTHER", "I02_CUTOFF_MISMATCH"),
    ("CAL_RECEIPT", ("final_roles", "HOLD"), "SCORED", "I02_ROLE_MISMATCH"),
    ("STATUS", ("outputs", "CALIBRATION.json"), "0" * 64, "I02_ROLE_MISMATCH"),
    ("STATUS", ("provenance", "code_sha256"), "0" * 64, "I02_LINEAGE_MISMATCH"),
    ("CAL_RECEIPT", ("schema",), "OTHER", "I02_SCHEMA_MISMATCH")])
def test_archived_policy_drift_is_refused(monkeypatch, archive, contract, stage, keys, value, reason):
    bind(monkeypatch, archive, contract)
    records = {name: read(archive / "i02", name) for name in ecb.STAGE_SHA256}
    ecb.check_policy(records)
    *parents, last = keys
    part = records[stage]
    for key in parents:
        part = part[key]
    part[last] = value
    with pytest.raises(pilot.Refusal, match=reason):
        ecb.check_policy(records)


def test_a_changed_stage_file_stops_before_any_score(tmp_path, monkeypatch, archive, contract):
    stages, output = tmp_path / "stages", tmp_path / "output"
    shutil.copytree(archive / "i02", stages)
    path = stages / "CALIBRATION.json"
    path.write_bytes(path.read_bytes() + b" ")
    monkeypatch.setattr(pilot, "score_arm", None)
    assert run(output, monkeypatch, archive, contract, stages=stages) == 4
    assert read(output, "STATUS")["reason"] == "I02_CALIBRATION_DIGEST_MISMATCH"
    assert [item.name for item in output.iterdir()] == ["STATUS.json"]


def test_a_changed_seal_or_policy_is_refused(tmp_path):
    ledger, policy = ecb.Ledger(tmp_path, {}), dict(PCA8=dict(width=8, cal_maxima=[1.0, 2.0, 3.0], cutoff=3.0))
    ledger.save("DESIGN", dict(design=ecb.DESIGN))
    ledger.save("SEAL", dict(design_sha256=ledger.files["DESIGN.json"], arms=policy))
    assert ecb.sealed_cutoffs(ledger, policy) == dict(PCA8=3.0)
    with pytest.raises(pilot.Refusal, match="SEAL_MISMATCH"):
        ecb.sealed_cutoffs(ledger, {})
    path = tmp_path / "SEAL.json"
    path.write_text(path.read_text().replace("3.0", "4.0"))
    with pytest.raises(pilot.Refusal, match="SEAL_DIGEST_MISMATCH"):
        ecb.sealed_cutoffs(ledger, policy)


def leaves(value):
    """Every scalar of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        return [leaf for part in (value.values() if isinstance(value, dict) else value) for leaf in leaves(part)]
    return [value]


def test_outputs_hold_neither_fitted_arrays_nor_returns_nor_dates(contract, completed):
    files = sorted(completed[1].iterdir())
    assert [path.stem for path in files] == ["DESIGN", "HOLD", "SEAL", "SENSITIVITY", "STATUS"]
    fit, grid = contract.grid.fit, contract.grid
    operators = ecb.fitted_operators(fit.centre, fit.loadings, fit.deviations)
    arrays = [fit.centre, fit.loadings, fit.deviations, grid.covariance, grid.shifts, contract.backgrounds]
    arrays += [operators.target, operators.nuisances[ecb.ROTATION], *(view.returns for view in contract.views.values())]
    private = set(np.concatenate([array.ravel() for array in arrays]).tolist()) - {0.0, 1.0}
    records = [json.loads(path.read_text()) for path in files]
    published = {leaf for leaf in leaves(records) if isinstance(leaf, float)}
    assert published and not private & published
    assert all(record["gates"] == bounded.GATES and record["schema"] == ecb.SCHEMA for record in records)
    assert not any(re.search(r"(19|20)\d\d-\d\d-\d\d", path.read_text()) for path in files)


def test_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, archive, contract):
    def broken(*_):
        raise RuntimeError(POISON)

    output = tmp_path / "output"
    code = run(output, monkeypatch, archive, contract, broken)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} CONTRACT UNEXPECTED_FAILURE\n")
    assert [path.name for path in output.iterdir()] == ["STATUS.json"]
    assert POISON not in (output / "STATUS.json").read_text()

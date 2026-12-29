"""Focused synthetic checks of the ECB29-I01 contract; no observation from the approved archive is used."""
import gzip
import hashlib
import json
import re
import struct
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from experiments import r29_ia_ecb_contract as shared
from experiments import r29_ia_ecb_pilot as pilot

ROOT = Path(__file__).resolve().parents[1] / "results" / "r29_ia" / "ecb"
POISON = "POISON918273"
CODES = tuple(f"C{index:02d}" for index in range(27))
PEGGED = 26
PROTOCOL = dict(
    json.loads((ROOT / "PROTOCOL.json").read_text()),
    universe=dict(documentary_candidate_codes=list(CODES), exclude={}))
LATER = pilot.ROLES[1:]
PILOT_SHA256 = shared.file_sha256(pilot.__file__)


@pytest.fixture(scope="module")
def panel():
    """Seeded one-factor synthetic panel on the frozen calendar with one pegged code."""
    sessions = pilot.open_sessions(*shared.analysis_window(PROTOCOL))
    generator = np.random.default_rng(7)
    steps = generator.normal(0.0, 0.005, (len(sessions), len(CODES)))
    steps += generator.normal(0.0, 0.005, (len(sessions), 1))
    steps[:, PEGGED] = 0.0
    state = np.full(steps.shape, pilot.VALID, dtype=np.int8)
    return pilot.Panel(sessions, CODES, np.exp(np.cumsum(steps, axis=0)), state, {})


def approve(panel):
    """Synthetic approved exposure of a panel, as read back from JSON and bound to the current pins."""
    provenance = dict(
        archive_sha256=pilot.ARCHIVE_SHA256, protocol_sha256=pilot.PROTOCOL_SHA256,
        manifest_sha256=PROTOCOL["manifest_sha256"], vintage=PROTOCOL["vintage"], attribution=shared.ATTRIBUTION,
        code_sha256=PILOT_SHA256)
    payload = shared.exposure_payload(panel, PROTOCOL)
    return json.loads(json.dumps(dict(schema=pilot.SCHEMA, provenance=provenance, **payload)))


def build(panel):
    """Contract of a synthetic panel against its own exposure."""
    return shared.reconcile(panel, PROTOCOL, approve(panel), {})


@pytest.fixture(scope="module")
def contract(panel):
    """Reference contract of the unchanged panel."""
    return build(panel)


def moved(panel, rows, columns, power):
    """Copy of a panel with selected levels raised to a power."""
    levels = panel.levels.copy()
    levels[rows, columns] **= power
    return replace(panel, levels=levels)


def test_calendar_roles_and_columns_reconcile_with_the_frozen_aggregates(panel, contract):
    frozen = json.loads((ROOT / "pilot" / "EXPOSURE.json").read_text())
    assert approve(panel)["roles"] == frozen["roles"]
    assert contract.codes == CODES[:PEGGED] and len(contract.codes) == frozen["selected_dimension"] == 26
    assert contract.views["TRAIN"].rows.shape == (769, 26)
    for role, view in contract.views.items():
        span = contract.spans[role]
        assert span.start - span.first == (0 if role == "TRAIN" else 65)
        assert len(view.days) == len(view.common) == len(view.returns) + 1 and (np.diff(view.days) > 0).all()
        assert np.allclose(view.rows, np.diff(np.log(view.levels), axis=0), atol=1e-14) and not view.returns.flags.writeable


@pytest.mark.parametrize("case, reason", [
    ("date", "CALENDAR_MISMATCH"), ("order", "COLUMN_ORDER_MISMATCH"), ("approved_order", "COLUMN_ORDER_MISMATCH"),
    ("role", "EXPOSURE_MISMATCH"), ("absent", "EXPOSURE_MISMATCH")])
def test_date_order_and_role_mismatches_are_refused(panel, case, reason):
    approved, swap = approve(panel), [1, 0, *range(2, len(CODES))]
    if case == "date":
        panel = replace(panel, sessions=(panel.sessions[1], panel.sessions[0], *panel.sessions[2:]))
    elif case == "order":
        panel = replace(panel, codes=tuple(CODES[i] for i in swap), levels=panel.levels[:, swap])
    elif case == "approved_order":
        approved["selected_codes"][:2] = approved["selected_codes"][1::-1]
    elif case == "role":
        approved["roles"]["HOLD"]["embargoed_sessions"] -= 1
    else:
        state = panel.state.copy()
        state[-1, 0] = pilot.ABSENT
        panel = replace(panel, state=state)
    with pytest.raises(pilot.Refusal) as caught:
        shared.reconcile(panel, PROTOCOL, approved, {})
    assert caught.value.reason == reason


def test_later_roles_change_their_digests_but_never_the_fitted_grid(panel, contract):
    later = build(moved(panel, slice(contract.spans["TRAIN"].stop, None), slice(None), 1.5))
    expected = {"fitted/norm_seed"} | {f"source/{role}/levels" for role in LATER}
    expected |= {f"derived/{role}/returns" for role in LATER}
    assert set(shared.differing_digests(contract.metadata, later.metadata)) == expected
    assert np.array_equal(later.grid.shifts, contract.grid.shifts)


def test_digests_are_stable_and_locate_a_changed_level(panel, contract):
    again = json.loads(json.dumps(build(panel).metadata))
    assert shared.differing_digests(contract.metadata, again) == ()
    assert again["group_digests"] == contract.metadata["group_digests"]
    changed = build(moved(panel, contract.spans["HOLD"].start + 5, 3, 1.01)).metadata
    assert shared.differing_digests(contract.metadata, changed) == ("derived/HOLD/returns", "source/HOLD/levels")
    groups = [name for name, value in changed["group_digests"].items() if value != again["group_digests"][name]]
    assert sorted(groups) == ["derived", "source"]


def test_digest_encoding_is_explicit_and_unambiguous():
    header = b'["R29_ECB_CONTRACT_DIGEST_V1","x","<f8",[1]]'
    data = struct.pack("<Q", len(header)) + header + struct.pack("<d", 1.0)
    assert shared.canonical_digest("x", np.array([1.0])) == hashlib.sha256(data).hexdigest()
    values = np.array([[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]])
    digest = shared.canonical_digest("x", values)
    same = (np.asfortranarray(values), values.astype(">f8"), np.where(values == 0.0, -0.0, values))
    assert {shared.canonical_digest("x", other) for other in same} == {digest}
    assert shared.canonical_digest("y", values) != digest != shared.canonical_digest("x", values.reshape(3, 2))
    assert shared.canonical_digest("x", values.astype(np.int64)) != digest
    assert shared.canonical_digest("x", ("AB", "C")) != shared.canonical_digest("x", ("A", "BC"))
    with pytest.raises(pilot.Refusal, match="DIGEST_VALUE_NONFINITE"):
        shared.canonical_digest("x", np.array([np.nan]))


def test_retained_and_discarded_information_match_exact_witnesses():
    covariance, shift = np.array([[2.0, 1.0], [1.0, 2.0]]), np.array([[1.0, 0.0]])
    assert np.allclose(shared.gaussian_information(shift, covariance), 1 / 3)
    assert np.allclose(shared.retained_information(shift, covariance, np.array([[1.0], [0.0]])), 1 / 4)
    for axis, kept in (([1.0, 1.0], 1 / 12), ([1.0, -1.0], 1 / 4)):
        linear = np.array(axis)[:, None]
        assert np.allclose(shared.retained_information(shift, covariance, linear), kept)
        assert np.allclose(shared.retained_information(shift, covariance, 7.0 * linear), kept)


def test_accepted_projections_keep_the_information_of_their_linear_map(contract):
    grid, train = contract.grid, contract.views["TRAIN"].rows
    total = np.broadcast_to(shared.INFORMATION, (6, 2))
    assert set(grid.maps) == {"PCA8", "PCA20"}
    for name, width in (("PCA8", 8), ("PCA20", 20)):
        linear, retained = grid.maps[name], grid.retained[name]
        moved_rows = pilot.standardize(grid.fit, width, train[:3] + grid.shifts[5, 1])
        assert np.allclose(moved_rows - pilot.standardize(grid.fit, width, train[:3]), grid.shifts[5, 1] @ linear)
        reached = np.array([rank <= width for rank in shared.PC_RANKS])[:, None]
        assert np.allclose(retained[:4], np.where(reached, total[:4], 0.0))
        rest = shared.retained_information(
            grid.shifts.reshape(-1, 26), grid.covariance, grid.fit.loadings[:, width:]).reshape(6, 2)
        assert np.allclose(retained + rest, total) and (retained[4:] < total[4:]).all() and (retained[4:] > 0.0).all()


def test_targets_are_scaled_on_train_and_keep_the_pilot_probe(contract):
    grid = contract.grid
    scaled = shared.gaussian_information(grid.shifts.reshape(-1, 26), grid.covariance).reshape(6, 2)
    assert np.allclose(scaled, shared.INFORMATION)
    assert np.allclose(grid.covariance, np.cov(contract.views["TRAIN"].rows, rowvar=False), rtol=1e-9, atol=1e-15)
    probe = pilot.SHIFT_SCALE * grid.fit.deviations[0] * grid.fit.loadings[:, 0]
    assert np.allclose(grid.shifts[0, 1], probe, rtol=1e-9, atol=0.0) and grid.rule == shared.RAW_RULE
    expected = contract.backgrounds[1].copy()
    expected[pilot.ONSET - 1:pilot.LAST_SHIFT] -= probe
    injected = shared.injected_epoch(contract, shared.Variant("PC1", 0.125, 64, -1, 1))
    assert np.allclose(injected, expected, rtol=0.0, atol=1e-12)
    coordinate = int(PROTOCOL["manifest_sha256"], 16) % 26
    assert np.flatnonzero(grid.directions[4]).tolist() == [coordinate]
    assert np.allclose(np.linalg.norm(grid.directions, axis=1), 1.0) and (grid.directions.sum(axis=1) >= 0.0).all()
    assert np.array_equal(shared.dense_direction(26), shared.dense_direction(26)) and grid.directions[5].all()


def test_singular_train_covariance_uses_the_disclosed_floor_and_keeps_pc1():
    rows = np.random.default_rng(5).normal(size=(400, 22))
    rows[:, 21] = rows[:, 20]
    grid = shared.build_grid(rows, PROTOCOL["manifest_sha256"])
    assert grid.rule == shared.FLOOR_RULE and np.linalg.eigvalsh(grid.covariance)[0] > 0.0
    assert np.allclose(grid.amplitudes[0], [0.25 * grid.fit.deviations[0], 0.5 * grid.fit.deviations[0]])


def test_episode_clock_endpoints_and_grid_size(contract):
    hits = np.array([0, 65, 80, 81, 112, 113, 144, 145, 180])
    for duration, useful in ((32, [1, 32]), (64, [1, 32, 33, 64])):
        masks, delay = shared.episode_partition(hits, duration)
        assert delay[masks["useful"]].tolist() == useful and not delay[~masks["useful"]].any()
        counts = {name: int(mask.sum()) for name, mask in masks.items()}
        assert counts == dict(prealarm=2, useful=len(useful), late=6 - len(useful), miss=1)
        epoch = shared.injected_epoch(contract, shared.Variant("DENSE", 0.03125, duration, 1, 0))
        changed = np.flatnonzero((epoch != contract.backgrounds[0]).any(axis=1)) + 1
        assert (changed[0], changed[-1], len(changed)) == (81, 80 + duration, duration)
    assert all(np.array_equal(masks[name], mask) for name, mask in pilot.partition(hits)[0].items())
    assert len(set(shared.VARIANTS)) == 96 and contract.backgrounds.shape == (2, 180, 26)
    valid = pilot.lr_js_scores(np.zeros((1, 70, 2)), centre=np.zeros(2), scale=np.ones(2))[1]
    assert np.flatnonzero(valid[0])[0] + 1 == shared.FIRST_SCORE == 65


def table(rows):
    """Compressed long table with one unused column."""
    lines = ["NOTE,CURRENCY,TIME_PERIOD,OBS_VALUE,OBS_STATUS", *rows, ""]
    return gzip.compress("\n".join(lines).encode(), compresslevel=1)


def run(tmp_path, monkeypatch, archive, source, tampered=None):
    """(exit code, output directory) of the CLI on pinned synthetic files, one of them altered afterwards if named."""
    for name, data in dict(ARCHIVE=archive, PROTOCOL=json.dumps(PROTOCOL).encode()).items():
        (tmp_path / name).write_bytes(data)
        monkeypatch.setattr(pilot, f"{name}_SHA256", hashlib.sha256(data).hexdigest())
    (tmp_path / "EXPOSURE").write_text(json.dumps(approve(source)))
    if tampered:
        path = tmp_path / tampered
        path.write_bytes(path.read_bytes().replace(b"PILOT", b"OTHER") + b" ")
    output = tmp_path / "output"
    return shared.main([
        "--input", str(tmp_path / "ARCHIVE"), "--protocol", str(tmp_path / "PROTOCOL"),
        "--exposure", str(tmp_path / "EXPOSURE"), "--output", str(output)]), output


def numbers(value):
    """Every float of a parsed JSON value."""
    if isinstance(value, (dict, list)):
        return [item for part in (value.values() if isinstance(value, dict) else value) for item in numbers(part)]
    return [value] if isinstance(value, float) else []


def test_cli_publishes_digests_and_counts_only(tmp_path, monkeypatch, capsys, panel, contract):
    archive = table([
        f"{POISON},{code},{day},{float(panel.levels[i, j])!r},A"
        for i, day in enumerate(panel.sessions) for j, code in enumerate(panel.codes)])
    parsed = pilot.read_panel(archive, CODES, *shared.analysis_window(PROTOCOL))
    code, output = run(tmp_path, monkeypatch, archive, parsed)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (0, "", f"{shared.STATUS}\n")
    assert [path.name for path in output.iterdir()] == ["CONTRACT.json"]
    text = (output / "CONTRACT.json").read_text()
    leaked = POISON in text or repr(float(panel.levels[-1, 0])) in text
    dated = re.search(r"(200[89]|201\d)-\d\d-\d\d", text) is not None
    assert not leaked and not dated
    record = json.loads(text)
    assert sorted(numbers(record)) == [0.03125, 0.125]
    assert shared.differing_digests(contract.metadata, record) == ()
    assert record["gates"]["global_finance"] == "CLOSED" and record["attribution"] == "Source: ECB statistics"
    assert record["counts"]["roles"]["TRAIN"]["eligible_intervals"] == 769


@pytest.mark.parametrize("case, reason", [
    ("date", "DATE_NOT_NORMALIZED"), ("internal", "UNEXPECTED_FAILURE"), ("lineage", "EXPOSURE_LINEAGE_MISMATCH"),
    ("digest", "ARCHIVE_DIGEST_MISMATCH")])
def test_failures_expose_fixed_identifiers_only(tmp_path, monkeypatch, capsys, panel, case, reason):
    def broken(*_):
        raise RuntimeError(POISON)

    if case != "date":
        monkeypatch.setattr(pilot, "read_panel", broken)
    archive = table([f"{POISON},C00,{POISON},{POISON},A"])
    code, output = run(tmp_path, monkeypatch, archive, panel, dict(lineage="EXPOSURE", digest="ARCHIVE").get(case))
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} {reason}\n")
    assert not any(output.iterdir())


def test_exposure_of_another_pilot_file_is_refused_before_parsing(tmp_path, monkeypatch, capsys, panel):
    other = tmp_path / "other_pilot.py"
    other.write_bytes(Path(pilot.__file__).read_bytes() + b"\n")
    monkeypatch.setattr(pilot, "__file__", str(other))
    code, output = run(tmp_path, monkeypatch, table([f"{POISON},C00,{POISON},{POISON},A"]), panel)
    captured = capsys.readouterr()
    assert (code, captured.out, captured.err) == (4, "", f"{pilot.FAILED} EXPOSURE_LINEAGE_MISMATCH\n")
    assert not any(output.iterdir())

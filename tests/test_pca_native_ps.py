import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
import yaml


def _npy_header_sha(path):
    with path.open("rb", buffering=0) as stream:
        return hashlib.sha256(stream.read(128)).hexdigest()


def test_p_t05_panel_pread_stays_inside_each_authorized_column(tmp_path, monkeypatch):
    from experiments import pca_native_ps_source as source

    matrix = np.arange(33, dtype="<f8").reshape((11, 3), order="F")
    matrix[7:] = np.nan
    path = tmp_path / "ret_wide.npy"
    np.save(path, matrix)
    spans = ((0, 3), (4, 7))
    expected = [(0, 128)] + [(128 + 8 * (column * 11 + a), 8 * (b - a))
                              for a, b in spans for column in range(3)]
    seen = []
    pread = os.pread

    def bounded_pread(fd, size, offset):
        assert (offset, size) in expected, (offset, size)
        seen.append((offset, size))
        return pread(fd, size, offset)

    monkeypatch.setattr(os, "pread", bounded_pread)
    permit = dict(shape=matrix.shape, cutoff=7, header_sha256=_npy_header_sha(path))
    blocks, evidence = source.read_panel(path, tmp_path, spans=spans, **permit)
    assert seen == expected
    assert list(evidence["reads"]) == expected
    for pair, block in zip(spans, blocks, strict=True):
        a, b = pair
        np.testing.assert_array_equal(block, matrix[a:b])
        assert evidence["span_sha256"][pair] == hashlib.sha256(matrix[a:b].tobytes(order="F")).hexdigest()
    seen.clear()
    with pytest.raises(ValueError):
        source.read_panel(path, tmp_path, spans=((0, 8),), **permit)
    with pytest.raises(ValueError):
        source.read_panel(path, tmp_path, spans=((0, 5), (4, 7)), **permit)
    assert seen == []


def test_p_t05_panel_declines_links_layout_and_identity_swap(tmp_path, monkeypatch):
    from experiments import pca_native_ps_source as source

    path = tmp_path / "panel.npy"
    matrix = np.asfortranarray(np.zeros((12, 3), dtype="<f8"))
    np.save(path, matrix)
    permit = dict(shape=matrix.shape, cutoff=7, spans=((0, 7),), header_sha256=_npy_header_sha(path))
    link = tmp_path / "link.npy"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        source.read_panel(link, tmp_path, **permit)
    hard_link = tmp_path / "hard.npy"
    hard_link.hardlink_to(path)
    with pytest.raises(ValueError):
        source.read_panel(path, tmp_path, **permit)
    hard_link.unlink()
    replacement = tmp_path / "replacement.npy"
    np.save(replacement, np.array(matrix, order="C"))
    with pytest.raises(ValueError):
        source.read_panel(replacement, tmp_path, **dict(permit, header_sha256=_npy_header_sha(replacement)))
    np.save(replacement, matrix)
    pread = os.pread

    def swap_after_header(fd, size, offset):
        assert (offset, size) == (0, 128), (offset, size)
        raw = pread(fd, size, offset)
        replacement.replace(path)
        return raw

    monkeypatch.setattr(os, "pread", swap_after_header)
    with pytest.raises(ValueError, match="identity"):
        source.read_panel(path, tmp_path, **permit)


def test_p_t05_spy_csv_reads_signed_prefix_only(tmp_path, monkeypatch):
    from experiments import pca_native_ps_source as source

    path = tmp_path / "spy.csv"
    prefix = b"Date,AdjustedClose\n2019-12-30,120.00000000000001\n2019-12-31,121\n"
    path.write_bytes(prefix + b"2020-01-02,POISON-SUFFIX\n")
    pread = os.pread
    seen = []

    def bounded_pread(fd, size, offset):
        assert (offset, size) == (0, len(prefix)), (offset, size)
        seen.append((offset, size))
        return pread(fd, size, offset)

    monkeypatch.setattr(os, "pread", bounded_pread)
    days, prices, evidence = source.read_price_prefix(
        path, tmp_path, prefix_bytes=len(prefix), prefix_sha256=hashlib.sha256(prefix).hexdigest(),
        rows=2, first_date="2019-12-30", last_date="2019-12-31",
    )
    np.testing.assert_array_equal(days, np.array(["2019-12-30", "2019-12-31"], dtype="datetime64[D]"))
    assert prices.tolist() == [120.00000000000001, 121.0]
    assert list(evidence["reads"]) == seen == [(0, len(prefix))]


def test_p_t05_calendar_reads_date_prefix_without_first_excluded_row(tmp_path, monkeypatch):
    from experiments import pca_native_ps_source as source

    days = np.array(["2019-12-30", "2019-12-31", "NaT"], dtype="datetime64[D]")
    path = tmp_path / "dates.npy"
    np.save(path, days)
    pread = os.pread
    seen = []

    def bounded_pread(fd, size, offset):
        assert (offset, size) in ((0, 128), (128, 16)), (offset, size)
        seen.append((offset, size))
        return pread(fd, size, offset)

    monkeypatch.setattr(os, "pread", bounded_pread)
    allowed, evidence = source.read_calendar_prefix(
        path, tmp_path, total_rows=3, cutoff=2, header_sha256=_npy_header_sha(path),
        prefix_sha256=hashlib.sha256(days[:2].tobytes()).hexdigest(), last_date="2019-12-31",
    )
    np.testing.assert_array_equal(allowed, days[:2])
    assert list(evidence["reads"]) == seen == [(0, 128), (128, 16)]


def test_p_t05_rejects_post2020_authorities_before_open(tmp_path, monkeypatch):
    from experiments import pca_native_ps_source as source

    def forbidden_open(*args, **kwargs):
        pytest.fail("a post-cut authority attempted to open a source")

    monkeypatch.setattr(os, "open", forbidden_open)
    pin = "1" * 64
    with pytest.raises(ValueError, match="date"):
        source.read_price_prefix(tmp_path / "spy.csv", tmp_path, prefix_bytes=64, prefix_sha256=pin,
                                 rows=2, first_date="2019-12-31", last_date="2020-01-02")
    with pytest.raises(ValueError, match="date"):
        source.read_calendar_prefix(tmp_path / "dates.npy", tmp_path, total_rows=3, cutoff=2,
                                    header_sha256=pin, prefix_sha256=pin, last_date="2020-01-02")


def test_p_t05_accepts_integer_prices_as_float64(tmp_path):
    from experiments import pca_native_ps_source as source

    path = tmp_path / "spy.csv"
    prefix = b"Date,AdjustedClose\n2019-12-30,120\n2019-12-31,121\n"
    path.write_bytes(prefix)
    _, prices, _ = source.read_price_prefix(
        path, tmp_path, prefix_bytes=len(prefix), prefix_sha256=hashlib.sha256(prefix).hexdigest(),
        rows=2, first_date="2019-12-30", last_date="2019-12-31",
    )
    assert prices.dtype == np.dtype("float64")
    assert prices.tolist() == [120.0, 121.0]


def _monitor_spec(design):
    root = Path(__file__).resolve().parents[1]
    cfg = yaml.safe_load((root / "configs/pca_native_ps_v2.yaml").read_text(encoding="utf-8"))
    return dict(cfg, design=design)


def _calendar_fixture():
    return np.datetime64("2000-01-03") + np.arange(5031)


def test_p_t06_bridge_and_expanded_calendars_match_attested_indices():
    from experiments import pca_native_ps as monitor

    calendar = _calendar_fixture()
    bridge, = monitor.build_walkforward(calendar, _monitor_spec("BRIDGE_VI2"))
    assert (bridge.fit, bridge.cal, bridge.eval, bridge.epoch_edges) == (
        (3275, 4025), (4090, 4528), (4593, 5031), (4593, 4843, 5031),
    )
    folds = monitor.build_walkforward(calendar, _monitor_spec("EXPANDED_PRE2020"))
    assert len(folds) == 10
    assert [(fold.eval[1] - fold.eval[0]) for fold in folds] == [250] * 9 + [245]
    assert folds[0].fit == (1256, 2006)
    assert folds[-1].cal == (4321, 4721)
    for left, right in zip(folds, folds[1:]):
        assert left.eval[1] == right.eval[0]
        assert right.cal[1] - left.eval[0] == 185
        assert right.cal[0] - right.fit[1] == right.eval[0] - right.cal[1] == 65
    with pytest.raises(ValueError):
        monitor.build_walkforward(np.r_[calendar, np.datetime64("2020-01-02")], _monitor_spec("BRIDGE_VI2"))


def test_p_t06_p_t12_reference_projection_matches_frozen_vi2():
    from experiments import pca_info_online_native as historical
    from experiments import pca_native_ps as monitor

    generator = np.random.default_rng(np.random.SeedSequence(90))
    fit = generator.normal(size=(750, 239)) * np.linspace(0.5, 2.0, 239)
    witness = historical.fit_reference(fit, "B_NATIVE_FIT_MEAN", {
        "role": "FIT_NATIVE", "rows": (3275, 4025), "block_sha256": historical._frame_digest(fit),
    })
    basis = monitor.fit_pca(fit)
    np.testing.assert_array_equal(basis.mean, witness.mean)
    np.testing.assert_array_equal(basis.lam, witness.lam)
    np.testing.assert_array_equal(basis.weights[:, 1:21], witness.W)
    projected = monitor.project_pca(fit[:14], basis)[:, 1:21]
    np.testing.assert_allclose(projected, historical.project(fit[:14], witness), atol=1e-14, rtol=1e-14)


def test_p_t07_mask_scan_rank_parity_and_cold_origin():
    from experiments import pca_info_online_native as historical
    from experiments import pca_native_ps as monitor

    generator = np.random.default_rng(np.random.SeedSequence(91))
    paths = generator.normal(size=(2, 134, 20))
    mask, scores = monitor.scan_paths(paths, "INFO")
    native = historical.score_paths(paths, "ONLINE_INFO_MIX_W128", 0.0034068772765664954, [134, 134])
    np.testing.assert_array_equal(mask, np.stack(native.masks))
    np.testing.assert_array_equal(scores, np.stack(native.scores))
    assert mask[:, 0].sum() == 2 and mask[:, 0, 0].all()
    future = paths.copy()
    future[:, 133] = 100.0
    changed_mask, changed_scores = monitor.scan_paths(future, "INFO")
    np.testing.assert_array_equal(changed_mask, mask)
    np.testing.assert_array_equal(changed_scores[:, :133], scores[:, :133])
    assert monitor.scan_paths(paths[:, :, :1], "FIXED")[0].all()
    for n, r, index in ((151, 6, 144), (189, 8, 180)):
        rank = monitor.calibration_threshold(np.arange(n, dtype=float))
        assert (rank.n, rank.r, rank.b, rank.h) == (n, r, index, np.nextafter(float(index), np.inf))


def test_p_t06_p_t09_cold_replay_first_alarm_then_shadow(monkeypatch):
    from experiments import pca_native_ps as monitor

    spec = _monitor_spec("BRIDGE_VI2")
    fold, = monitor.build_walkforward(_calendar_fixture(), spec)
    generator = np.random.default_rng(np.random.SeedSequence(92))
    panel = generator.normal(size=(750, 22)) * np.linspace(0.5, 2.0, 22)
    seen = []

    def null_maxima(scores, policy):
        assert scores.shape == (438, 20)
        return np.zeros(189)

    def crossing_scores(paths, policy):
        seen.append((paths.shape, policy))
        return np.ones(paths.shape, dtype=bool), np.broadcast_to(np.arange(paths.shape[1]), paths.shape[:2])

    monkeypatch.setattr(monitor, "calibration_maxima", null_maxima)
    frozen = monitor.fit_calibrate_fold({"panel": panel}, {"panel": panel[:438]}, dict(spec, fold=fold))
    monkeypatch.setattr(monitor, "scan_paths", crossing_scores)
    rows = monitor.replay_fold(frozen, {"panel": panel[-438:]}, dict(spec, fold=fold))
    assert len(rows) == 6
    assert sorted(row["first_alarm"] for row in rows) == [4594] * 3 + [4844] * 3
    assert sorted(len(row["shadow"]) for row in rows) == [188] * 3 + [250] * 3
    assert all(row["shadow"][-1] == len(row["shadow"]) - 1 for row in rows)
    assert len(seen) == 6 and {shape[1] for shape, _ in seen} == {188, 250}
    with pytest.raises(ValueError, match="causal frame"):
        monitor.replay_fold(frozen, {"panel": panel[-438:], "catalogue": []}, dict(spec, fold=fold))


def _catalogue(kind, *indices, status="AVAILABLE", directions=None):
    if directions is None:
        directions = [None] * len(indices)
    return {"catalogue": kind, "status": status, "events": [
        {"index": index, "direction": direction} for index, direction in zip(indices, directions, strict=True)
    ]}


def test_p_t10_catalogue_admission_is_independent_and_requires_ps_directions():
    from experiments import pca_native_ps as monitor

    spec = _monitor_spec("EXPANDED_PRE2020")
    epochs = (0, 250, 500, 750)
    onsets = (20, 90, 160, 230, 300, 370)
    ps = monitor.eligible_events(_catalogue("PS_SPY_MONTHLY", status="REFERENCE_UNAVAILABLE"), epochs, spec)
    assert ps["status"] == "REFERENCE_UNAVAILABLE"
    empty = monitor.eligible_events(_catalogue("MOSUM_RES_MEAN"), epochs, spec)
    assert empty["status"] == "REFERENCE_ZERO"
    mosum = monitor.eligible_events(_catalogue("MOSUM_RES_MEAN", *onsets), epochs, spec)
    assert mosum["status"] == "REFERENCE_ADMITTED_DESCRIPTIVE" and mosum["n"] == 6
    assert mosum["max_matches"] == 3
    ew = monitor.eligible_events(_catalogue("PS_EW", *onsets, directions=["bull"] * 5 + ["bear"]), epochs, spec)
    assert ew["status"] == "REFERENCE_SMALL" and ew["n"] == 6
    no_alarms = [{"epoch": (a, b), "first_alarm": None} for a, b in zip(epochs, epochs[1:])]
    assert monitor.match_alarms(empty, no_alarms, spec)["coverage"] is None
    with pytest.raises(ValueError, match="incomplete epoch"):
        monitor.match_alarms(empty, no_alarms[:-1], spec)


def test_p_t10_h60_lag_bounds_pretriggered_and_shadow():
    from experiments import pca_native_ps as monitor

    spec = _monitor_spec("BRIDGE_VI2")
    epochs = (0, 250, 500, 750, 1000)
    catalogue = _catalogue("MOSUM_RES_MEAN", 10, 230, 360, 500, 700, 720, 970)
    admitted = monitor.eligible_events(catalogue, epochs, spec)
    by_index = {row["index"]: row for row in admitted["events"]}
    assert by_index[230]["crossing_epoch"]
    assert by_index[700]["exclusion"] == "NEARBY_ONSET"
    assert by_index[970]["exclusion"] == "TRUNCATED"
    alarms = [{"epoch": (0, 250), "first_alarm": 10, "shadow": ()},
              {"epoch": (250, 500), "first_alarm": 270, "shadow": ()},
              {"epoch": (500, 750), "first_alarm": 559, "shadow": ()},
              {"epoch": (750, 1000), "first_alarm": None, "shadow": np.full(250, 1000.0)}]
    matched = monitor.match_alarms(admitted, alarms, spec)
    rows = {row["index"]: row for row in matched["events"]}
    assert (rows[10]["lag"], rows[10]["loss60"]) == (0, 0)
    assert (rows[500]["lag"], rows[500]["loss60"]) == (59, 59)
    assert (rows[230]["lag"], rows[230]["pretriggered"]) == (40, True)
    assert rows[360]["lag"] is None and rows[360]["loss60"] == 60 and rows[360]["pretriggered"]
    assert rows[720]["loss60"] == 60
    assert matched["coverage"] == 3 / 5


def test_p_t11_seals_refuse_wrong_order_then_resume_idempotently(tmp_path):
    from tools.ops import pca_native_ps_stage as stage

    design_id = "a" * 64
    with pytest.raises(ValueError, match="PRE_EVAL"):
        stage.seal_stage(tmp_path, design_id, "REPLAY", {"rows": []})
    assert not (tmp_path / "REPLAY.json").exists()
    stages = ("SOURCE", "FIT_CAL", "CATALOGUE", "ADMISSION", "PRE_EVAL", "REPLAY")
    for name in stages:
        payload = {"stage": name, "rows": []}
        digest = stage.seal_stage(tmp_path, design_id, name, payload)
        assert stage.seal_stage(tmp_path, design_id, name, payload) == digest
        assert stage.read_stage(tmp_path, design_id, name)["payload"] == payload
    with pytest.raises(ValueError, match="differ"):
        stage.seal_stage(tmp_path, design_id, "CATALOGUE", {"rows": [{"index": 1}]})
    (tmp_path / "ADMISSION.json").unlink()
    with pytest.raises(ValueError, match="ADMISSION"):
        stage.read_stage(tmp_path, design_id, "REPLAY")


def test_p_t11_partial_and_tampered_stages_cannot_authorize_work(tmp_path):
    from tools.ops import pca_native_ps_stage as stage

    design_id = "b" * 64
    (tmp_path / "SOURCE.json.part").write_text('{"design_id":', encoding="ascii")
    with pytest.raises(ValueError, match="SOURCE"):
        stage.seal_stage(tmp_path, design_id, "FIT_CAL", {})
    stage.seal_stage(tmp_path, design_id, "SOURCE", {"sealed": True})
    stage.seal_stage(tmp_path, design_id, "FIT_CAL", {"calibrated": True})
    source = tmp_path / "SOURCE.json"
    source.write_bytes(source.read_bytes().replace(b"true", b"null"))
    with pytest.raises(ValueError, match="digest|SOURCE"):
        stage.read_stage(tmp_path, design_id, "FIT_CAL")


def test_p_t11_reuse_binds_an_artifact_to_design_and_parent(tmp_path):
    from tools.ops import pca_native_ps_campaign as campaign

    path = tmp_path / "cohort.json"
    parent = "3" * 64
    design = "4" * 64
    campaign._save(path, {"design_id": design, "parent_sha256": parent, "rows": []})
    assert campaign._load_bound(path, design, parent)["rows"] == []
    with pytest.raises(ValueError, match="lineage"):
        campaign._load_bound(path, "5" * 64, parent)
    with pytest.raises(ValueError, match="lineage"):
        campaign._load_bound(path, design, "5" * 64)


def test_p_t12_fixed_cohorts_and_local_seed_namespaces():
    from tools.ops import pca_native_ps_qualify as qualification

    config = _monitor_spec("BRIDGE_VI2")
    length = 141
    generator_seed = np.random.SeedSequence(2026120901, spawn_key=(0, length, 0, 0))
    null, truth = qualification.generate_case(length, 0, generator_seed)
    assert null.shape == (length, 20) and truth == ()
    expected, _ = qualification.generate_case(length, 0, generator_seed)
    np.testing.assert_array_equal(null, expected)
    shifted, truth = qualification.generate_case(length, 7, generator_seed)
    assert truth == (length // 2,)
    expected_shift = np.zeros_like(null)
    expected_shift[length // 2:, 15] = 2.0
    np.testing.assert_allclose(shifted - null, expected_shift, atol=1e-14, rtol=0)
    for code in range(config["qualification"]["null_models"]):
        z, truth = qualification.generate_case(length, code, generator_seed)
        assert np.isfinite(z).all() and truth == ()
    assert config["qualification"]["on_fail"] == config["qualification"]["on_inconclusive"] == "CLOSED"


def test_p_t12_clopper_pearson_thresholds_and_recovery_boundaries():
    from tools.ops import pca_native_ps_qualify as qualification

    for count, status in ((0, "PASS"), (21, "PASS"), (22, "INCONCLUSIVE"),
                          (43, "INCONCLUSIVE"), (44, "FAIL"), (320, "FAIL")):
        decision = qualification.reduce_null(count, 320)
        assert decision["status"] == status
        assert decision["lower"] <= count / 320 <= decision["upper"]
    recovery = qualification.match_changes((100, 120), (118, 130, 160), 20)
    assert recovery == {"errors": [18, 10], "recovered": 2, "false_events": 1}
    recovery = qualification.match_changes((100,), (80, 121), 20)
    assert recovery == {"errors": [20], "recovered": 1, "false_events": 1}

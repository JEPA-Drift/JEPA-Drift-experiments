import ast
import hashlib
import inspect
import json
import math
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest


SHAPE = (6738, 239)
HEADER_SIZE = 128
HEADER_SHA256 = "b912ded578d5347fe8c7eeb345be7f100ac4bc36d8b9eebf01e4fcefbce3e83d"
AUTHORITY = "cb03e251f04cb047aafeaf56c94e274bf9455065304878c062367dbbcdaf12e4"
SPANS = ((1821, 2571), (3275, 4025), (4090, 5031))
LAST_ROW = 5031
MARKER = b"POST2019"
ROLE_BOUNDS = (
    {"FIT_OLD": (1821, 2571)},
    {"FIT_NATIVE": (3275, 4025), "HISTORICAL_CAL": (3366, 3766)},
    {"REFERENCE_SPAN": (4090, 5031), "A_LONG": (4090, 5031), "HISTORICAL_HOLD": (4090, 4490),
     "HISTORICAL_ALT_BUNDLE": (4555, 4955), "CAL_NATIVE": (4090, 4528), "EMBARGO_2018": (4528, 4593),
     "EVAL_PRE2020": (4593, 5031)},
)


def encoded_fixture_values(a, b):
    return (np.arange(a, b)[:, None] * 1000 + np.arange(SHAPE[1])).astype("<f8")


@pytest.fixture
def panel_files(tmp_path):
    panel, dates, assets, splits = (tmp_path / name for name in (
        "returns.npy", "dates.npy", "assets.json", "splits.yaml"
    ))
    values = np.zeros(SHAPE, dtype="<f8", order="F")
    values.view("S8")[:] = MARKER
    for a, b in SPANS:
        values[a:b] = encoded_fixture_values(a, b)
    np.save(panel, values, allow_pickle=False)
    days = np.datetime64("2019-12-31") + np.arange(1 - LAST_ROW, SHAPE[0] - LAST_ROW + 1)
    np.save(dates, days, allow_pickle=False)
    assets.write_text(json.dumps([f"asset-{i:03d}" for i in range(SHAPE[1])]), encoding="utf-8")
    splits.write_text("dataset: d3_239\nembargo_trading_days: 65\n", encoding="utf-8")
    return panel, dates, assets, splits


@pytest.fixture
def trace_returns(monkeypatch, panel_files):
    inode = panel_files[0].stat().st_ino
    read = os.pread
    trace = []

    def pread(fd, size, offset):
        data = read(fd, size, offset)
        if os.fstat(fd).st_ino == inode:
            trace.append((offset, size))
            assert MARKER not in data, (offset, size)
        return data

    monkeypatch.setattr(os, "pread", pread)
    return trace


def test_synthetic_fortran_header_matches_spec(panel_files):
    with panel_files[0].open("rb") as handle:
        assert hashlib.sha256(handle.read(HEADER_SIZE)).hexdigest() == HEADER_SHA256


@pytest.mark.parametrize("span", SPANS)
def test_read_span_trace_within_authorized_offsets(panel_files, trace_returns, span, monkeypatch):
    from experiments import pca_info_online_native as native

    dates, assets = panel_files[1:3]
    with dates.open("rb", buffering=0) as cal:
        calendar_digest = hashlib.sha256(cal.read(HEADER_SIZE + 8 * LAST_ROW)).hexdigest()
    assets_digest = hashlib.sha256(assets.read_bytes()).hexdigest()

    def forbidden(*args, **kwargs):
        pytest.fail("whole array I/O was called")

    for name in ("load", "memmap", "fromfile"):
        monkeypatch.setattr(np, name, forbidden)
    a, b = span
    with native.inspect_panel(*panel_files) as handle:
        assert trace_returns and all(offset + size <= HEADER_SIZE for offset, size in trace_returns)
        trace_returns.clear()
        result = native.read_span(handle, span, "hash_only", AUTHORITY)
    size = 8 * (b - a)
    expected = [(HEADER_SIZE + 8 * (j * SHAPE[0] + a), size) for j in range(SHAPE[1])]
    assert [entry for entry in trace_returns if entry[0] >= HEADER_SIZE] == expected
    assert result.bytes_read == size * SHAPE[1]
    assert result.pread_calls == SHAPE[1]
    expected_roles = {}
    for role, (lo, hi) in ROLE_BOUNDS[SPANS.index(span)].items():
        header = {"a": lo, "b": hi, "protocol": "32-native-hash-only-v1", "role": role,
                  "header_sha256": HEADER_SHA256, "calendar_sha256": calendar_digest,
                  "assets_order_sha256": assets_digest}
        bound = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\x00"
        expected_roles[role] = hashlib.sha256(bound + encoded_fixture_values(lo, hi).tobytes(order="F")).hexdigest()
    assert result.role_digests == expected_roles


def test_span_digests_change_for_affected_roles_and_metadata(panel_files):
    from experiments import pca_info_online_native as native

    def digests():
        with native.inspect_panel(*panel_files) as handle:
            return native.read_span(handle, SPANS[1], "hash_only", AUTHORITY).role_digests

    previous = digests()
    with panel_files[0].open("r+b", buffering=0) as panel:
        panel.seek(HEADER_SIZE + 8 * SPANS[1][0])
        panel.write(np.float64(-1.0).tobytes())
    changed = digests()
    assert {role for role in changed if changed[role] != previous[role]} == {"FIT_NATIVE"}

    assets = json.loads(panel_files[2].read_text(encoding="utf-8"))
    assets[0] = "asset-alternate"
    panel_files[2].write_text(json.dumps(assets), encoding="utf-8")
    previous, changed = changed, digests()
    assert all(changed[role] != previous[role] for role in changed)

    dates = np.load(panel_files[1], allow_pickle=False)
    dates[0] -= np.timedelta64(1, "D")
    np.save(panel_files[1], dates, allow_pickle=False)
    previous, changed = changed, digests()
    assert all(changed[role] != previous[role] for role in changed)


def test_calendar_read_stops_before_excluded_rows(panel_files, monkeypatch):
    from experiments import pca_info_online_native as native

    dates = panel_files[1]
    with dates.open("r+b", buffering=0) as f:
        f.seek(HEADER_SIZE + 8 * LAST_ROW)
        f.write(MARKER)
    inode = dates.stat().st_ino
    read = os.pread
    calls = []

    def traced(fd, size, offset):
        data = read(fd, size, offset)
        if os.fstat(fd).st_ino == inode:
            calls.append((offset, size))
            assert MARKER not in data, (offset, size)
        return data

    monkeypatch.setattr(os, "pread", traced)
    with native.inspect_panel(*panel_files):
        pass
    assert calls == [(0, HEADER_SIZE), (HEADER_SIZE, 8 * LAST_ROW)]


@pytest.mark.parametrize("path", ("relative.npy", "/outside.npy", "/tmp/../fixture.npy", "/tmp//fixture.npy", b"/tmp/fixture.npy"))
def test_invalid_fixture_path_is_refused_before_open(panel_files, monkeypatch, path):
    from experiments import pca_info_online_native as native

    def forbidden(*args, **kwargs):
        pytest.fail("invalid input reached os.open")

    monkeypatch.setattr(os, "open", forbidden)
    with pytest.raises(native.NativeSourceError):
        native.inspect_panel(path, *panel_files[1:])


def test_repeated_or_closed_span_is_refused_before_pread(panel_files, trace_returns):
    from experiments import pca_info_online_native as native

    with native.inspect_panel(*panel_files) as handle:
        native.read_span(handle, SPANS[0], "hash_only", AUTHORITY)
        trace_returns.clear()
        with pytest.raises(native.NativeSourceError):
            native.read_span(handle, SPANS[0], "hash_only", AUTHORITY)
    with pytest.raises(native.NativeSourceError):
        native.read_span(handle, SPANS[1], "hash_only", AUTHORITY)
    assert trace_returns == []


def test_c_order_offsets_are_contiguous_before_the_row_cut():
    from experiments import pca_info_online_native as native

    a, b = SPANS[-1]
    assert list(native._value_extents(SHAPE, False, a, b)) == [
        (HEADER_SIZE + 8 * a * SHAPE[1], 8 * (b - a) * SHAPE[1])
    ]


@pytest.mark.parametrize(("span", "mode", "authority"), (
    ((4090, 5032), "hash_only", AUTHORITY),
    ((4090, 5030), "hash_only", AUTHORITY),
    ((4090.0, 5031), "hash_only", AUTHORITY),
    (SPANS[-1], "values", AUTHORITY),
    (SPANS[-1], "hash_only", {"FROZEN.json": True}),
))
def test_unapproved_values_are_refused_before_any_panel_read(panel_files, trace_returns, span, mode, authority):
    from experiments import pca_info_online_native as native

    with native.inspect_panel(*panel_files) as handle:
        trace_returns.clear()
        with pytest.raises(native.NativeSourceError):
            native.read_span(handle, span, mode, authority)
        assert trace_returns == []


def test_date_cut_is_independent_of_approved_row_cut(panel_files, trace_returns):
    from experiments import pca_info_online_native as native

    dates = panel_files[1]
    days = np.datetime64("2020-01-01") + np.arange(1 - LAST_ROW, SHAPE[0] - LAST_ROW + 1)
    np.save(dates, days, allow_pickle=False)
    with pytest.raises(native.NativeSourceError):
        native.inspect_panel(*panel_files)
    assert all(offset + size <= HEADER_SIZE for offset, size in trace_returns)


def test_malformed_header_cannot_extend_the_metadata_read(panel_files, trace_returns):
    from experiments import pca_info_online_native as native

    with panel_files[0].open("r+b", buffering=0) as panel:
        panel.seek(8)
        panel.write(b"\xff\xff")
    with pytest.raises(native.NativeSourceError):
        native.inspect_panel(*panel_files)
    assert trace_returns and all(offset + size <= HEADER_SIZE for offset, size in trace_returns)


@pytest.mark.parametrize("mutation", ("leaf_link", "ancestor_link", "replace", "truncate", "short_read"))
def test_refuses_links_and_file_mutation(panel_files, trace_returns, mutation, monkeypatch):
    from experiments import pca_info_online_native as native

    panel = panel_files[0]
    if mutation in {"leaf_link", "ancestor_link"}:
        link = panel.with_name("link.npy")
        if mutation == "leaf_link":
            link.symlink_to(panel)
        else:
            link.symlink_to(panel.parent, target_is_directory=True)
            link = link / panel.name
        with pytest.raises(native.NativeSourceError):
            native.inspect_panel(link, *panel_files[1:])
        assert trace_returns == []
        return

    with native.inspect_panel(*panel_files) as handle:
        trace_returns.clear()
        if mutation == "replace":
            panel.rename(panel.with_name("old.npy"))
            panel.write_bytes(b"replacement")
        elif mutation == "truncate":
            os.truncate(panel, HEADER_SIZE)
        else:
            pread = os.pread

            def short_pread(fd, size, offset):
                result = pread(fd, size, offset)
                return result[:-1] if offset >= HEADER_SIZE else result

            monkeypatch.setattr(os, "pread", short_pread)
        with pytest.raises(native.NativeSourceError):
            native.read_span(handle, SPANS[0], "hash_only", AUTHORITY)
        reads = [entry for entry in trace_returns if entry[0] >= HEADER_SIZE]
        assert reads == ([(HEADER_SIZE + 8 * SPANS[0][0], 8 * (SPANS[0][1] - SPANS[0][0]))]
                         if mutation == "short_read" else [])


@pytest.fixture
def calendar_files(panel_files):
    anchors = {
        0: "2000-01-03",
        1821: "2007-04-03",
        2570: "2010-03-24",
        3275: "2013-01-10",
        3366: "2013-05-22",
        3765: "2014-12-19",
        4024: "2015-12-31",
        4090: "2016-04-07",
        4184: "2016-08-19",
        4231: "2016-10-26",
        4489: "2017-11-03",
        4527: "2017-12-29",
        4528: "2018-01-02",
        4555: "2018-02-09",
        4592: "2018-04-05",
        4593: "2018-04-06",
        4710: "2018-09-21",
        4775: "2018-12-26",
        4890: "2019-06-12",
        4937: "2019-08-19",
        4954: "2019-09-12",
        5030: "2019-12-31",
        6737: "2026-10-16",
    }
    anchor_days = np.array(tuple(anchors.values()), dtype="datetime64[D]").astype(np.int64)
    days = np.interp(np.arange(SHAPE[0]), tuple(anchors), anchor_days).astype("datetime64[D]")
    np.save(panel_files[1], days, allow_pickle=False)
    return panel_files, days


def test_calendar_matches_spec(calendar_files):
    from experiments import pca_info_online_native as native

    files, _ = calendar_files
    with native.inspect_panel(*files) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})

    assert calendar.spans == {
        "FIT_OLD": (1821, 2571), "FIT_NATIVE": (3275, 4025), "HISTORICAL_CAL": (3366, 3766),
        "EMBARGO_2016": (4025, 4090), "A_LONG": (4090, 5031), "HISTORICAL_HOLD": (4090, 4490),
        "HISTORICAL_ALT_BUNDLE": (4555, 4955), "CAL_NATIVE": (4090, 4528),
        "EMBARGO_2018": (4528, 4593), "EVAL_PRE2020": (4593, 5031), "REFERENCE_SPAN": (4090, 5031),
    }
    assert calendar.starts == {
        "HISTORICAL_CAL": range(3366, 3517), "HISTORICAL_HOLD": range(4090, 4241),
        "HISTORICAL_ALT_BUNDLE": range(4555, 4706), "A_LONG": range(4090, 4782),
        "CAL_NATIVE": range(4090, 4279), "EVAL_PRE2020": range(4593, 4782),
    }
    assert calendar.epochs == {
        "A_LONG": ((4090, 4340), (4340, 4590), (4590, 4840), (4840, 5031)),
        "EVAL_PRE2020": ((4593, 4843), (4843, 5031)),
    }
    assert calendar.onset_support == {
        "L1": range(4090, 5031), "T15": range(4231, 4891), "T10": range(4184, 4938),
    }
    assert calendar.quiet_starts == {
        "A_LONG": {"L1": range(4110, 4762), "T15": range(4251, 4622), "T10": range(4204, 4669)},
        "EVAL_PRE2020": {"L1": range(4593, 4762), "T15": range(4593, 4622), "T10": range(4593, 4669)},
    }

    spans = {role: set(range(*bounds)) for role, bounds in calendar.spans.items()}
    assert len(spans["EMBARGO_2016"]) == len(spans["EMBARGO_2018"]) == 65
    assert spans["HISTORICAL_HOLD"] <= spans["CAL_NATIVE"]
    assert len(spans["HISTORICAL_ALT_BUNDLE"] & spans["EMBARGO_2018"]) == 38
    assert len(spans["HISTORICAL_ALT_BUNDLE"] & spans["EVAL_PRE2020"]) == 362
    a_rows = spans["FIT_OLD"] | spans["HISTORICAL_CAL"] | spans["A_LONG"]
    b_rows = spans["FIT_NATIVE"] | spans["REFERENCE_SPAN"]
    assert (len(a_rows & b_rows), len(a_rows | b_rows)) == (1341, 2441)
    assert len(a_rows & (spans["FIT_NATIVE"] | spans["CAL_NATIVE"] | spans["EVAL_PRE2020"])) == 1276

    reused = set(calendar.starts["HISTORICAL_HOLD"]) | set(calendar.starts["HISTORICAL_ALT_BUNDLE"])
    a_starts = reused | set(calendar.starts["A_LONG"]) | set(calendar.starts["HISTORICAL_CAL"])
    b_starts = set(calendar.starts["CAL_NATIVE"]) | set(calendar.starts["EVAL_PRE2020"])
    assert (len(reused & set(calendar.starts["A_LONG"])), len(a_starts), len(b_starts)) == (302, 843, 378)


@pytest.mark.parametrize("issue", ("date", "horizon"))
def test_calendar_refuses_signed_design_deviation(calendar_files, issue):
    from experiments import pca_info_online_native as native

    files, dates = calendar_files
    horizon = 250
    if issue == "date":
        dates[4528] = np.datetime64("2018-01-01")
        np.save(files[1], dates, allow_pickle=False)
    else:
        horizon = 249
    with native.inspect_panel(*files) as metadata, pytest.raises(native.NativeSourceError):
        native.build_calendar(metadata, {"horizon": horizon})


def fit_provenance(frame, kind):
    roles = {"A_OLD_ZERO_CENTER": ("FIT_OLD", (1821, 2571)), "B_NATIVE_FIT_MEAN": ("FIT_NATIVE", (3275, 4025))}
    role, rows = roles[kind]
    header = json.dumps({"dtype": "<f8", "order": "C", "shape": frame.shape},
                        sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(header + b"\x00" + frame.astype("<f8", copy=False).tobytes(order="C"))
    return {"role": role, "rows": rows, "block_sha256": digest.hexdigest()}


@pytest.fixture
def fit_fixture():
    rng = np.random.default_rng(np.random.SeedSequence([42, 32, 3]))
    columns = SHAPE[1]
    return rng.standard_normal((758, columns)) * np.linspace(1.0, 20.0, columns) + np.linspace(-2.0, 4.0, columns)


@pytest.mark.parametrize("kind", ("A_OLD_ZERO_CENTER", "B_NATIVE_FIT_MEAN"))
def test_fit_invariance_and_projection_orientation(fit_fixture, kind):
    from experiments import pca_info_online_native as native
    from jepadrift.stats.covariance import ledoit_wolf

    fit, cal = fit_fixture[:750], fit_fixture[750:754]
    provenance = fit_provenance(fit, kind)
    state = native.fit_reference(fit, kind, provenance)
    before = native.project(cal, state)
    fit_fixture[754:] = np.nan
    repeated = native.fit_reference(fit, kind, provenance)
    np.testing.assert_array_equal(native.project(cal, repeated), before)
    fit_fixture[750:754] += 100.0
    np.testing.assert_array_equal(native.fit_reference(fit, kind, provenance).W, state.W)
    np.testing.assert_array_equal(state.mean, fit.mean(axis=0))
    assert not state.W.flags.writeable and not state.center.flags.writeable

    sigma, shrinkage = ledoit_wolf(fit)
    values, vectors = np.linalg.eigh(sigma)
    selected = vectors[:, ::-1][:, 1:21]
    oriented = selected * np.where(selected.sum(axis=0) < 0, -1.0, 1.0)
    expected_weights = oriented / np.sqrt(values[::-1][1:21])
    np.testing.assert_allclose(state.W, expected_weights, rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(state.lam, values[::-1], rtol=1e-10, atol=1e-12)
    assert state.shrinkage == shrinkage

    probe = fit[:4].copy()
    if kind == "A_OLD_ZERO_CENTER":
        signs = np.array([1.0, -1.0, 1.0, -1.0])[:, None]
        np.testing.assert_array_equal(state.center, np.zeros(SHAPE[1]))
        np.testing.assert_allclose(native.project(probe * signs, state), probe @ expected_weights * signs,
                                   rtol=1e-10, atol=1e-12)
    else:
        np.testing.assert_array_equal(state.center, state.mean)
        np.testing.assert_allclose(native.project(probe, state), (probe - fit.mean(axis=0)) @ expected_weights,
                                   rtol=1e-10, atol=1e-12)


@pytest.mark.parametrize(("problem", "diagnostic"), (("zero", "SPD"), ("tied", "eigengap")))
def test_fit_refuses_nonidentifiable_basis(problem, diagnostic):
    from experiments import pca_info_online_native as native

    frame = np.zeros((750, SHAPE[1]))
    if problem == "tied":
        frame[:SHAPE[1]] = np.eye(SHAPE[1])
        frame[SHAPE[1]:2 * SHAPE[1]] = -np.eye(SHAPE[1])
    kind = "B_NATIVE_FIT_MEAN"
    with pytest.raises(ValueError, match=diagnostic):
        native.fit_reference(frame, kind, fit_provenance(frame, kind))


def test_fit_refuses_mismatched_provenance_and_nonfinite_projection(fit_fixture):
    from experiments import pca_info_online_native as native

    fit = fit_fixture[:750]
    kind = "B_NATIVE_FIT_MEAN"
    provenance = fit_provenance(fit, kind)
    with pytest.raises(ValueError):
        native.fit_reference(fit, kind, {**provenance, "block_sha256": "0" * 64})
    with pytest.raises(ValueError):
        native.fit_reference(fit, kind, {**provenance, "rows": (1821, 2571)})
    state = native.fit_reference(fit, kind, provenance)
    invalid = fit[0:1].copy()
    invalid[0, 0] = np.inf
    with pytest.raises(ValueError):
        native.project(invalid, state)


PRIOR = 0.0034068772765664954
POLICIES = ("ONLINE_INFO_MIX_W128", "ONLINE_PREFIX_MIX_W128", "FULL_K")
HORIZONS = (1, 128, 129, 188, 191, 249, 250)


def scalar_masks(path, policy, costs):
    masks = np.zeros_like(path, dtype=bool)
    if policy == "FULL_K":
        masks[:] = True
        return masks
    masks[0, 0] = True
    for day in range(1, len(path)):
        window = path[max(day - 128, 0):day]
        size = len(window)
        means = [math.fsum(column) / size for column in window.T]
        values = [0.5 * max(0.0, mean**2 - 1.0 / size) for mean in means]
        axes = list(range(path.shape[1]))
        if policy == "ONLINE_INFO_MIX_W128":
            axes.sort(key=lambda axis: -values[axis])
        size = max(range(1, len(axes) + 1), key=lambda d: math.fsum(values[i] for i in axes[:d]) / costs[d - 1])
        masks[day, axes[:size]] = True
    return masks


def scalar_scan(path, masks, s2):
    selected = [list(zip(np.flatnonzero(mask), row[mask].tolist())) for row, mask in zip(path, masks)]
    scores = []
    for day in range(len(path)):
        counts = [0] * path.shape[1]
        sums = [0.0] * path.shape[1]
        terms = [0.0] * path.shape[1]
        best = -math.inf
        for observations in reversed(selected[:day + 1]):
            for axis, value in observations:
                counts[axis] += 1
                sums[axis] += value
                n, total = counts[axis], sums[axis]
                terms[axis] = -0.5 * math.log1p(n * s2) + s2 * total**2 / (2.0 * (1.0 + n * s2))
            best = max(best, math.fsum(terms))
        scores.append(best)
    return np.array(scores)


def test_historical_monitor_source_keeps_its_signed_bytes():
    from experiments import pca_info_online as historical

    path = Path(historical.__file__)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "09a88d3c8946ab68d6612735ba93c0c8dd10a80f2c101d07f40f11a4406bc20f"


@pytest.mark.parametrize("policy", POLICIES)
def test_scores_and_masks_match_scalar_oracle_at_all_horizons(policy):
    from experiments import pca_info_online as historical
    from experiments import pca_info_online_native as native

    rng = np.random.default_rng(np.random.SeedSequence([42, 32, 4]))
    path = rng.integers(-4, 5, size=(250, 20)) / 4.0
    path[:60, 3:5] += 3.0
    path[60:150, [7, 9]] -= 4.0
    path[150:, 1] += 6.0
    expected_masks = scalar_masks(path, policy, historical.cost_vectors(504, 20)["MIX"])
    expected_scores = scalar_scan(path, expected_masks, PRIOR)
    work = np.repeat(path[None, :, :], len(HORIZONS), axis=0)
    for row, horizon in zip(work, HORIZONS):
        row[horizon:] = np.nan

    result = native.score_paths(work, policy, PRIOR, HORIZONS)
    for horizon, masks, scores in zip(HORIZONS, result.masks, result.scores, strict=True):
        np.testing.assert_array_equal(masks, expected_masks[:horizon])
        np.testing.assert_allclose(scores, expected_scores[:horizon], rtol=1e-12, atol=1e-12)
    checkpoints = (2, 25, 60, 129, 250)
    endpoint = [scalar_scan(path[:end], np.broadcast_to(expected_masks[end - 1], (end, 20)), PRIOR)[-1]
                for end in checkpoints]
    assert np.allclose(endpoint, expected_scores[np.array(checkpoints) - 1], rtol=1e-12, atol=1e-12) == (policy == "FULL_K")


@pytest.mark.parametrize("policy", POLICIES)
def test_masks_are_predictable_with_ties_constants_and_poisoned_suffix(policy):
    from experiments import pca_info_online_native as native

    original = np.zeros((2, 9, 20))
    original[1] = 0.25
    poisoned = original.copy()
    poisoned[:, 5:, 4] = 32.0
    baseline = native.score_paths(original, policy, PRIOR, (9, 9))
    changed = native.score_paths(poisoned, policy, PRIOR, (9, 9))
    expected = np.ones(20, dtype=bool) if policy == "FULL_K" else np.arange(20) == 0
    for index in range(2):
        np.testing.assert_array_equal(baseline.masks[index], np.broadcast_to(expected, (9, 20)))
        np.testing.assert_array_equal(changed.masks[index][:6], baseline.masks[index][:6])
        np.testing.assert_array_equal(changed.scores[index][:5], baseline.scores[index][:5])


@pytest.mark.parametrize("problem", ("no_paths", "nonfinite_prefix", "short_prior", "over_horizon"))
def test_score_paths_refuses_invalid_active_inputs(problem):
    from experiments import pca_info_online_native as native

    paths = np.zeros((1, 3, 20))
    horizon, prior = (3,), PRIOR
    if problem == "no_paths":
        paths, horizon = paths[:0], ()
    elif problem == "nonfinite_prefix":
        paths[0, 0, 0] = np.inf
    elif problem == "short_prior":
        prior = 2.0 * math.log(3 / 0.05) / (3 * 20)
    else:
        horizon = (251,)
    with pytest.raises(ValueError):
        native.score_paths(paths, "FULL_K", prior, horizon)


@pytest.mark.parametrize(("threshold", "expected"), ((0.25, 1), (2.0, 3), (2.5, -1)))
def test_first_hit_includes_day_one_and_last_observed_day(threshold, expected):
    from experiments import pca_info_online_native as native

    assert native.first_hit(np.array([0.25, 0.9, 2.0]), threshold) == expected


def test_replay_preserves_cold_epochs_and_reuses_scores_between_readings(calendar_files, monkeypatch):
    from experiments import pca_info_online_native as native

    files, _ = calendar_files
    with native.inspect_panel(*files) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
    calendar = replace(calendar, starts={
        "A_LONG": range(4090, 4092),
        "HISTORICAL_HOLD": range(4090, 4091),
        "HISTORICAL_ALT_BUNDLE": range(4555, 4556),
    })
    policy = "ONLINE_INFO_MIX_W128"
    frame_id = "synthetic-fit-a"
    projected = np.broadcast_to(np.linspace(2.0, 6.0, 941)[:, None], (941, 20)).copy()
    cache = native.ScoreCache(frame_id, "A_LONG", projected)
    calls = []
    score = native.score_paths

    def observe(paths, policy, prior, horizons):
        calls.extend(horizons)
        return score(paths, policy, prior, horizons)

    monkeypatch.setattr(native, "score_paths", observe)
    thresholds = {"BRIDGE_D6_THRESH": {policy: -1.0}, "BRIDGE_NATIVE_THRESH": {policy: 1e6}}
    tables = native.replay(calendar, frame_id, (policy,), thresholds, cache)
    assert sorted(calls) == [191, 250, 250, 250, 250, 250]
    assert len(tables.epochs) == len(tables.windows) == 8
    assert len(tables.paths) == 6

    for start, stop in calendar.epochs["A_LONG"]:
        old, revised = sorted((row for row in tables.epochs if row.start == start), key=lambda row: row.reading)
        assert old.score_id == revised.score_id
        assert (old.first_hit, revised.first_hit) == (1, -1)
        assert old.alarm_index == start and revised.alarm_index is None
        assert old.alarm_date == calendar.dates[start] and revised.alarm_date is None
        assert old.as_of == revised.as_of == calendar.dates[stop - 1]
        trajectory = tables.paths[old.score_id]
        assert len(trajectory.scores) == stop - start
        np.testing.assert_array_equal(trajectory.dates, calendar.dates[start:stop])
        np.testing.assert_array_equal(np.flatnonzero(trajectory.masks[0]), [0])
        assert trajectory.scores[-1] > trajectory.scores[0]

    for row in (*tables.epochs, *tables.windows):
        path = projected[row.start - 4090:row.stop - 4090]
        cold = score(path[None], policy, PRIOR, (len(path),))
        observed = tables.paths[row.score_id]
        assert observed.scores.tobytes() == cold.scores[0].tobytes()
        assert observed.masks.tobytes() == cold.masks[0].tobytes()

    shared = {row.score_id for row in (*tables.epochs, *tables.windows) if row.start == 4090}
    assert len(shared) == 1
    repeated = native.replay(calendar, frame_id, (policy,), thresholds, cache)
    assert sorted(calls) == [191, 250, 250, 250, 250, 250]
    assert [row.score_id for row in repeated.windows] == [row.score_id for row in tables.windows]


def test_replay_score_identity_changes_only_for_paths_with_changed_inputs(calendar_files):
    from experiments import pca_info_online_native as native

    files, _ = calendar_files
    with native.inspect_panel(*files) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
    calendar = replace(calendar, starts={"EVAL_PRE2020": range(4593, 4594)})
    frame_id, role, policy = "synthetic-fit-b", "EVAL_PRE2020", "FULL_K"
    thresholds = {"NATIVE_FROZEN_REFERENCE": {policy: 0.1}}

    def replay(frame):
        return native.replay(calendar, frame_id, (policy,), thresholds, native.ScoreCache(frame_id, role, frame))

    projected = np.zeros((438, 20))
    original = replay(projected)
    projected[252:, 0] = 10.0
    revised = replay(projected)
    earlier, changed = revised.epochs
    assert earlier.score_id == original.epochs[0].score_id
    assert changed.score_id != original.epochs[1].score_id
    assert changed.first_hit == 3 and original.epochs[1].first_hit == -1
    assert len(revised.paths[changed.score_id].scores) == 188


def test_replay_rejects_unsigned_epochs_and_window_bounds(calendar_files):
    from experiments import pca_info_online_native as native

    files, _ = calendar_files
    with native.inspect_panel(*files) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
    role, policy, frame_id = "A_LONG", "FULL_K", "synthetic-fit-a"
    starts = {"A_LONG": range(4090, 4091), "HISTORICAL_HOLD": range(4090, 4091),
              "HISTORICAL_ALT_BUNDLE": range(4555, 4556)}
    wrong_epochs = replace(calendar, epochs={role: ((4090, 4100),)}, starts=starts)
    wrong_window = replace(calendar, starts={**starts, "HISTORICAL_HOLD": range(4090, 4242)})
    thresholds = {"BRIDGE_D6_THRESH": {policy: 0.1}, "BRIDGE_NATIVE_THRESH": {policy: 0.2}}
    for candidate in (wrong_epochs, wrong_window):
        cache = native.ScoreCache(frame_id, role, np.zeros((941, 20)))
        with pytest.raises(ValueError, match="signed"):
            native.replay(candidate, frame_id, (policy,), thresholds, cache)


def test_monitor_module_has_no_reference_import_or_catalogue_argument():
    from experiments import pca_info_online_native as native

    source = Path(native.__file__).read_text(encoding="utf-8")
    if os.environ.get("STREAM32_NATIVE_A06_NEGATIVE_CONTROL") == "1":
        source += "\nfrom experiments import native_reference_qp\n"
    imports = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.extend(alias.name for alias in node.names)
    forbidden = ("native_reference", "audit_stream32_native", "pca_info_online_d6", "pca_info_online_t7")
    assert not [name for name in imports if any(part in name for part in forbidden)]
    public = {
        native.build_calendar: ("metadata", "design"),
        native.fit_reference: ("frame", "fit_kind", "provenance"),
        native.project: ("frame", "state"),
        native.score_paths: ("y", "policy", "s2", "horizons"),
        native.replay: ("calendar", "frame_id", "policies", "thresholds", "score_cache"),
    }
    assert all(tuple(inspect.signature(function).parameters) == args for function, args in public.items())


def test_monitor_replay_is_bitwise_invariant_to_catalogue_canaries(calendar_files, fit_fixture, monkeypatch):
    from experiments import pca_info_online_native as native

    files, _ = calendar_files
    with native.inspect_panel(*files) as metadata:
        calendar = native.build_calendar(metadata, {"horizon": 250})
    calendar = replace(calendar, starts={"EVAL_PRE2020": range(4593, 4594)})
    policy = "ONLINE_INFO_MIX_W128"
    frame_id, role = "synthetic-fit-b", "EVAL_PRE2020"
    fit_kind = "B_NATIVE_FIT_MEAN"
    fit, cal = fit_fixture[:750], fit_fixture[750:754]
    observed = fit_fixture[np.arange(438) % len(fit_fixture)]
    canary = files[0].with_name("reference.json")
    monkeypatch.setenv("STREAM32_NATIVE_CATALOGUE_CANARY", str(canary))

    def snapshot():
        fitted = native.fit_reference(fit, fit_kind, fit_provenance(fit, fit_kind))
        cal_paths = native.score_paths(native.project(cal, fitted)[None], policy, PRIOR, (len(cal),))
        cache = native.ScoreCache(frame_id, role, native.project(observed, fitted))
        level = 1e6
        if os.environ.get("STREAM32_NATIVE_A06_NEGATIVE_CONTROL") == "1" and canary.exists():
            catalogue = json.loads(canary.read_text(encoding="utf-8"))
            level = -1e6 if catalogue["onsets"] else level
        replay = native.replay(calendar, frame_id, (policy,), {"NATIVE_FROZEN_REFERENCE": {policy: level}}, cache)
        arrays = [fitted.mean, fitted.W, *cal_paths.scores, *cal_paths.masks]
        for path in replay.paths.values():
            arrays.extend((path.dates, path.scores, path.masks))
        return (replay.epochs, replay.windows, tuple(replay.paths), tuple(array.tobytes() for array in arrays))

    baseline = snapshot()
    for onsets, diagnostic in (([4600], "OFF"), ([4700, 4880], "OFF"), ([4700, 4880], "ON")):
        canary.write_text(json.dumps({"onsets": onsets, "q7": diagnostic}), encoding="utf-8")
        monkeypatch.setenv("STREAM32_NATIVE_Q7_CANARY", diagnostic)
        assert snapshot() == baseline, (onsets, diagnostic)

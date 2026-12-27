"""Focused B-PARITY-1 checks on toy views; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_parity as parity
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256

SIZES, LEAK, PCA = {"NORM": 4, "CAL": 40, "ALT": 4}, 0.2, risk.PCA
WORLD, COMMIT, LOAD = d0.make_world(e0.SEED, 101), "0123456789" * 4, b01.load_arrays
CACHES = ["norm", "cal-clean", "cal-x2", "alt-mean-clean", "alt-mean-x2"]
RAW, ODD, EVEN = parity.COMPONENTS
CLEAN, SCALED = d0.CLEAN, d0.PRIVATE_SCALE_X2


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + LEAK * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views():
    """Four toy views with the fields that B01 checks."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed, "world_id": WORLD.world_id,
              "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


@pytest.fixture(scope="module", autouse=True)
def root(tmp_path_factory):
    """The five caches of the study with few bases; no HOLD directory exists."""
    path = tmp_path_factory.mktemp("caches")
    with pytest.MonkeyPatch.context() as patch:
        for name, size in SIZES.items():
            patch.setitem(b01.KEYS, name, b01.KEYS[name]._replace(n_base=size))
        for name in CACHES:
            b01.write_cohort(toy_views(), b03.COHORTS[name], path / name, world=WORLD,
                             code_commit=COMMIT)
        yield path


def argv(caches, out, *extra):
    """Command line with both outputs in out."""
    return ["--cache-root", str(caches), "--output", str(out / "parity.csv"),
            "--receipt", str(out / "parity.json"), *extra]


@pytest.fixture(scope="module")
def study(root, tmp_path_factory):
    """(table, receipt, seal, opened directories, output directory) of one sealed run."""
    out, opened = tmp_path_factory.mktemp("study"), []
    seal = b03.make_seal(root)
    b03.write_seal(seal, out / "seal.json")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(b01, "load_arrays", lambda path: opened.append(path.name) or LOAD(path))
        assert parity.main(argv(root, out, "--seal", str(out / "seal.json"))) == 0
    table = pd.read_csv(out / "parity.csv", float_precision="round_trip", low_memory=False)
    return table, json.loads((out / "parity.json").read_text()), seal, opened, out


def pick(table, metric, **where):
    """Rows of one metric with the given fields, in table order."""
    found = table[table["metric"] == metric]
    for name, value in where.items():
        found = found[found[name] == value]
    assert len(found)
    return found


def scale_of(root, view):
    """Historical NORM scale of one view."""
    return parity.fit_parts(LOAD(root / "norm")[view])[RAW].reference.scale


def test_reflection_defines_the_components():
    """Raw is even plus signed odd, and swapping the signs negates odd and keeps even."""
    codes = np.random.default_rng(1).standard_normal((3, 2, 375, 8))
    parts, swapped = parity.components(codes), parity.components(codes[:, ::-1])
    np.testing.assert_allclose(parts[ODD] + parts[EVEN], codes, atol=1e-14)
    np.testing.assert_array_equal(parts[ODD][:, 1], -parts[ODD][:, 0])
    np.testing.assert_array_equal(parts[EVEN][:, 1], parts[EVEN][:, 0])
    np.testing.assert_array_equal(swapped[ODD], -parts[ODD])
    np.testing.assert_array_equal(swapped[EVEN], parts[EVEN])


def test_even_leakage_is_a_known_location_shift(root, study):
    """Doubling the private scale moves LEAK p^2 by 3 LEAK in both signs, and odd codes by none."""
    table, expected = study[0], 3.0 * LEAK / scale_of(root, JEPA)
    where = {"view": JEPA, "contrast": parity.PAIRED}
    for component, side in ((EVEN, "pos"), (EVEN, "neg"), (RAW, "pos"), (RAW, "neg")):
        found = pick(table, "LOCATION_SHIFT", component=component, sign=side, **where)
        assert (abs(found["estimate"] - expected) < 5.0 * found["se"]).all()
    found = pick(table, "LOCATION_SHIFT_NORM", component=ODD, segment="POST", **where)
    assert (found["estimate"] < 3.0 * found["noise_floor"]).all()
    prefix = pick(table, "LOCATION_SHIFT_NORM", segment="PREFIX", contrast=parity.PAIRED)
    assert len(prefix) == 24 and (prefix["estimate"] == 0.0).all()
    assert (pick(table, "KURTOSIS", view=JEPA, component=EVEN)["estimate"] > 6.0).all()


def test_linear_control_is_free_of_drift(study):
    """An affine view has a constant even part, no location shift and the exact scale change."""
    table, where = study[0], {"view": PCA, "role": d0.CAL}
    for component in (RAW, ODD):
        found = pick(table, "LOCATION_SHIFT_NORM", component=component, **where)
        assert (found["estimate"] <= 3.0 * found["noise_floor"]).all()
    found = pick(table, "LOCATION_SHIFT_NORM", component=EVEN, **where)
    assert (found["estimate"] < 1e-9).all()
    for view in (PCA, RECONSTRUCTION):
        found = pick(table, "CUTOFF", view=view, component=EVEN)
        assert set(found["status"]) == {r0.NORM_CONSTANT}
    assert set(pick(table, "KURTOSIS", component=EVEN, **where)["status"]) == {"UNDEFINED"}
    shared = np.diag(d0.source_covariance(WORLD))[24:32]
    found = pick(table, "SD_RATIO", component=ODD, sign="pos", **where)
    expected = np.sqrt((shared + 4.0) / (shared + 1.0))
    assert (abs(found["estimate"] - expected) < 5.0 * found["se"]).all()


def test_alt_roles_of_both_signs(root, study):
    """The odd response flips with the sign, the even one does not, and affine twins are exact."""
    table, target = study[0], d0.make_target(WORLD, d0.MEAN, b01.KL)
    for component, sign in ((ODD, -1.0), (EVEN, 1.0)):
        plus, minus = (pick(table, "LOCATION_SHIFT", component=component, sign=side,
                            contrast=parity.WITHIN)["estimate"].to_numpy() for side in b03.SIDES)
        np.testing.assert_allclose(minus, sign * plus, atol=1e-12)
    expected = d0.target_moments(WORLD, target)[0][24:32] / scale_of(root, PCA)
    for stratum in b01.STRATA:
        for side, sign in zip(b03.SIDES, b01.SIGNS):
            found = pick(table, "LOCATION_SHIFT", view=PCA, component=RAW, sign=side,
                         condition=stratum, contrast=parity.MATCHED)
            np.testing.assert_allclose(found["estimate"], sign * expected, rtol=1e-6, atol=1e-9)
    found = pick(table, "LOCATION_SHIFT_NORM", view=JEPA, contrast=parity.MATCHED)
    assert set(found["status"]) == {"UNAVAILABLE"} and len(found) == 12
    assert found["estimate"].isna().all() and found["reason"].notna().all()


def test_privileged_information_matches_the_generator(study):
    """The affine view has the closed form in both strata, and even scatter only loses some."""
    table, target = study[0], d0.make_target(WORLD, d0.MEAN, b01.KL)
    shift, covariance = d0.target_moments(WORLD, target)
    for stratum, private in ((CLEAN, 1.0), (SCALED, 4.0)):
        scatter = covariance[24:32, 24:32] + private * np.eye(8)
        expected = shift[24:32] @ np.linalg.solve(scatter, shift[24:32])
        for component in (RAW, ODD):
            row = pick(table, "LINEAR_ACCESSIBLE_INFORMATION", view=PCA, condition=stratum,
                       component=component).iloc[0]
            assert abs(row["estimate"] - expected) < 5.0 * row["se"] + 1e-3
        raw, odd, even = (pick(table, "LINEAR_ACCESSIBLE_INFORMATION", view=JEPA,
                               condition=stratum, component=name)["estimate"].iloc[0]
                          for name in parity.COMPONENTS)
        assert even == 0.0 and 0.0 < raw < odd < 2.0 * b01.KL
    nonlinear = d0.make_world(e0.SEED, 101, nonlinear=True)
    found = parity.location_score(nonlinear, target, CLEAN)
    assert found.weights is None and found.reason


def test_cutoffs_are_the_sealed_ones(study):
    """Raw cutoffs repeat the B03 seal, and the ratio keeps CLEAN as its denominator."""
    table, _, seal, *_ = study
    for row in seal["cuts"]:
        if row["detector"] != kernels.DIAGONAL:
            continue
        where = {"view": row["view"], "component": RAW, "alpha": row["cut"]["alpha"],
                 "condition": "COMPOSITE"}
        boundary = row["cut"]["boundary"]
        assert pick(table, "CUTOFF", **where)["estimate"].iloc[0] == pytest.approx(boundary)
        ratio = pick(table, "CUTOFF_OVER_CLEAN", **where)["estimate"].iloc[0]
        assert ratio == pytest.approx(boundary / row["cut"]["stratum_boundaries"][CLEAN])
        assert ratio >= 1.0


def test_receipt_and_files(root, study):
    """The receipt names every verified cohort, no HOLD is opened and nothing is overwritten."""
    table, receipt, seal, opened, out = study
    assert opened == CACHES and receipt["seal_sha256"] == seal["seal_sha256"]
    assert list(receipt["cohorts"]) == [d0.NORM, d0.CAL, d0.ALT]
    for role, strata in receipt["cohorts"].items():
        for found in strata.values():
            assert found["raw_digests_reproduced"] and found["reflected_pairs"] == SIZES[role]
            assert min(found["lowest_witness_cosine"].values()) > 0.5
    assert receipt["csv_sha256"] == e0._sha256((out / "parity.csv").read_bytes())
    assert receipt["linear_maps"][PCA]["affine"] and not receipt["linear_maps"][JEPA]["affine"]
    assert tuple(table.columns) == parity.COLUMNS
    assert str(root) not in (out / "parity.json").read_text()
    with pytest.raises(FileExistsError):
        parity.main(argv(root, out))


def test_odd_fit_has_zero_center_and_norm_scale():
    """Odd rows keep the sign exactly, and absent or narrow components are not scored."""
    rng = np.random.default_rng(2)
    odd, even = rng.standard_normal((4, 375, 8)), 0.3 * rng.standard_normal((4, 375, 8)) + 1.0
    codes = np.stack([even + odd, even - odd], axis=1)
    fits, parts = parity.fit_parts(codes), parity.components(codes)
    reference = fits[ODD].reference
    historical = b02.fit_geometry(codes.reshape(-1, 8), role=d0.NORM).reference
    assert not reference.center.any()
    np.testing.assert_allclose(reference.scale, np.sqrt((odd ** 2).mean(axis=(0, 1))))
    np.testing.assert_array_equal(fits[RAW].reference.center, historical.center)
    np.testing.assert_array_equal(fits[RAW].reference.scale, historical.scale)
    mapped = b02.diagonal(fits[ODD], parts[ODD])
    np.testing.assert_array_equal(mapped[:, 1], -mapped[:, 0])
    few = odd * (np.arange(8) < 2)
    absent = parity.fit_parts(np.stack([even, even], axis=1))
    narrow = parity.fit_parts(np.stack([even + few, even - few], axis=1))
    assert parity.scoring_status(absent[ODD]) == r0.NORM_CONSTANT
    assert parity.scoring_status(narrow[ODD]) == parity.BELOW_DIM


def test_direction_comes_from_the_accepted_kernel():
    """A capped constant path has a closed form, and the current row moves the increment only."""
    variance = 1 / 64 + 63 / 64 * 9
    radius = np.sqrt(72 / variance)
    found = parity.trace_paths(np.full((1, 375, 8), 3.0))
    np.testing.assert_allclose(found.level[0, 0, 1], [radius - 0.5, radius, 0.5], rtol=1e-9)
    np.testing.assert_allclose(found.direction, 3.0 / radius, rtol=1e-9)
    np.testing.assert_allclose(found.variance, variance, rtol=1e-9)
    rows = np.random.default_rng(3).standard_normal((2, 375, 8))
    last, later = rows.copy(), rows.copy()
    last[:, -1], later[:, 125:] = 9.0, -4.0 * rows[:, 125:]
    base, last, later = map(parity.trace_paths, (rows, last, later))
    np.testing.assert_array_equal(last.direction, base.direction)
    np.testing.assert_array_equal(last.variance, base.variance)
    np.testing.assert_array_equal(last.level[..., 2], base.level[..., 2])
    assert (last.level[:, :, 1, 0] != base.level[:, :, 1, 0]).any()
    np.testing.assert_array_equal(later.level[:, :, 0], base.level[:, :, 0])
    accepted = kernels.score_arm(kernels.DIAGONAL, rows).path
    np.testing.assert_array_equal(base.maxima, accepted.max(axis=1))


def edit(folder, change):
    """Change one manifest in place."""
    path = folder / b01.READY_FILE
    manifest = json.loads(path.read_text())
    change(manifest)
    path.write_text(json.dumps(manifest))


def rewrite(folder, change, signed=True):
    """Change the JEPA codes in place, and by default renew their digests."""
    codes = np.load(folder / f"{JEPA}.npy")
    change(codes)
    np.save(folder / f"{JEPA}.npy", codes)
    if signed:
        prefix = np.ascontiguousarray(codes[:, :, :125])
        edit(folder, lambda found: found["views"][JEPA].update(
            codes_sha256=array_sha256(codes), prefix_codes_sha256=array_sha256(prefix)))


def swap(codes):
    """Exchange the signs of one base."""
    codes[3] = codes[3, ::-1].copy()


def spoil(codes):
    """Lose one value after the common prefix."""
    codes[0, 1, 300, 2] = np.nan


def forge(name):
    """Change of one digest or key in a manifest."""
    return partial(edit, change=lambda found: found.update({name: "0" * 64}))


# Changed directories and their change, by the message of the refusal.
REFUSED = {
    "JEPA codes_sha256 is": (["cal-x2"], partial(rewrite, change=swap, signed=False)),
    "orientation witness": (["cal-clean", "cal-x2"], partial(rewrite, change=swap)),
    "codes must be finite": (["cal-x2"], partial(rewrite, change=spoil)),
    "CLEAN raw input_sha256 is": (["cal-clean"], forge("input_sha256")),
    "raw prefix_sha256 is": (["cal-clean", "cal-x2"], forge("prefix_sha256")),
    "cal-x2 base_range is": (["cal-x2"], forge("base_range")),
    "cal-x2 source is": (["cal-x2"], partial(
        edit, change=lambda found: found["source"].update(manifest_sha256="other")))}


@pytest.mark.parametrize("message", REFUSED)
def test_invalid_caches_are_refused(root, tmp_path, message):
    """A digest, sign, finiteness, raw or lineage failure publishes nothing."""
    names, change = REFUSED[message]
    for name in CACHES:
        shutil.copytree(root / name, tmp_path / name)
    for name in names:
        change(tmp_path / name)
    with pytest.raises(ValueError, match=message):
        parity.main(argv(tmp_path, tmp_path))
    assert not (tmp_path / "parity.csv").exists()
    assert not (tmp_path / "parity.json").exists()

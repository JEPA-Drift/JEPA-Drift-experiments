"""Focused B-PARITY-3-S checks on the smoke keys; run `python -m pytest` from the root."""
import json
from functools import partial
from itertools import combinations
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_parity_asymmetric as pa
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec27_l4_parity_transfer_outcomes as po
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import array_sha256

ENCODERS, RETURNS = (d0.make_world(e0.SEED, world_id) for world_id in (101, 113))
COMMIT, SMOKE, CLEAN, HOLD = "0123456789" * 4, pt.SMOKE, d0.CLEAN, d0.HOLD
ANY, PLUS, KEY = pc.BASE_ANY, pc.PLUS, ["arm", "endpoint", "policy"]
WRITER = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
          "--code-commit", COMMIT]


def rescale(seal):
    """Double both regime cutoffs of one odd arm, with every dependent row kept consistent."""
    composites = {
        (row["arm"], row["endpoint"]): pt.composite(row["cut"]["stratum_boundaries"], SMOKE)
        for row in seal["cuts"] if row["policy"] == b06.COMPOSITE}
    arm = "ODD_JEPA8", PLUS
    levels = composites[arm].stratum_boundaries
    composites[arm] = pt.composite({name: 2.0 * level for name, level in levels.items()}, SMOKE)
    seal["cuts"] = pc.cut_rows(composites)


# Edit of the seal, whose digest is then renewed, by its refusal.
SEALS = {
    "seal cuts is": lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9),
    "seal worlds is": (
        lambda seal: seal["design"]["worlds"]["return_generator"].update(world_id=101)),
    "sealed transforms is": (
        lambda seal: seal["transforms"]["ODD_JEPA8"].update(center="NORM_MEAN")),
    "sealed ODD_JEPA8 ORIENTATION_PLUS cutoffs differ": rescale}
# Edit of the stress manifest, by its refusal.
MANIFESTS = {
    "generator is": lambda found: found["generator"].update(first=4029000),
    "stress is": lambda found: found["stress"].update(coefficient=0.5),
    "negative is": lambda found: found.update(negative="REFLECTED_OBSERVED_PATH_AFTER_STRATUM"),
    "views is": lambda found: found["views"][risk.PCA].update(state_sha256="other"),
    "raw generator_rows_sha256 is": lambda found: found.update(generator_rows_sha256="other"),
    "raw input_sha256 is": lambda found: found.update(input_sha256="other")}


def toy_codes(index, rows):
    """Four views that read the stressed columns: one with an even part and one saturated."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 48:56]
    if index == 0:
        return linear + 0.2 * rows[:, 48:56] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def toy_views():
    """Four toy views with the W101 identity that L24 gives to the real ones."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": ENCODERS.seed, "world_id": 101,
              "init_id": 0, "cell": ENCODERS.kind, "source_csv_sha256": l12.PRIMARY.source_sha256}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        neural = readout == l12.TOKEN
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN,
                  "readout_fit_role": d0.PRETRAIN if neural else l24.l03.NOT_FITTED,
                  **({"checkpoint_epoch": 40} if neural else {}),
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def run(study, stage, *extra, scope=("--smoke",), **changed):
    """Exit status of one stress stage on the files of study, some of them changed."""
    found = {**vars(study), **changed}
    return pa.main([
        stage, *scope, "--lineage-root", str(found["lineage"]), "--cache-root",
        str(found["cache"]), "--stress-root", str(found["stress"]), "--seal", str(found["seal"]),
        "--seal-sha256", found["digest"], *map(str, extra)])


def refuse(study, monkeypatch, message, **changed):
    """Neither stage loads a view, draws a stress row or writes into the empty stress root."""
    root, opened = changed["stress"], []
    monkeypatch.setattr(l24, "load_views", lambda *args, device: opened.append("views"))
    monkeypatch.setattr(pa, "draw_base", lambda *args: opened.append("draw"))
    for stage, extra in (("cache", WRITER), ("assess", ["--output", root / "out.csv"])):
        with pytest.raises(ValueError, match=message):
            run(study, stage, *extra, **changed)
    assert not opened and not list(root.iterdir())


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def keys_of(table):
    """Arm, endpoint and policy of every row in order."""
    return list(table[KEY].itertuples(index=False, name=None))


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """A smoke study up to the symmetric HOLD table, then the stress, with every ranked cohort."""
    path, rank, ranked = tmp_path_factory.mktemp("study"), monitor.calibrate, []
    found = SimpleNamespace(
        lineage=path / "b03", cache=path / "fresh", stress=path / "stress",
        seal=path / "seal.json", hold=path / "hold.csv", table=path / "stress.csv",
        base=path / "base.csv")

    def calibrate(maxima, bases, **options):
        """Record the role and the bases, and rank them."""
        ranked.append((options["role"], int(bases[0]), len(bases)))
        return rank(maxima, bases, **options)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(monitor, "calibrate", calibrate)
        for root in (found.lineage, found.cache, found.stress):
            root.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=ENCODERS,
                         code_commit=COMMIT)
        roots = ["--smoke", "--lineage-root", str(found.lineage), "--cache-root", str(found.cache)]
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert pt.main(["seal", *roots, "--output", str(found.seal)]) == 0
        found.digest = json.loads(found.seal.read_text())["seal_sha256"]
        sealed = ["--seal", str(found.seal), "--seal-sha256", found.digest]
        for name in b03.PAIRS[HOLD]:
            assert pt.main(["cache", *roots, "--cohort", name, *WRITER, *sealed]) == 0
        assert po.main(["hold", *roots, *sealed, "--output", str(found.hold)]) == 0
        digest = e0._sha256(found.hold.read_bytes())
        found.published = "--hold-table", found.hold, "--hold-sha256", digest
        ranked.clear()
        assert run(found, "cache", *WRITER) == 0
        assert run(found, "assess", "--output", found.table, "--base-output", found.base,
                   *found.published) == 0
        found.ranked = set(ranked)
        found.sealed, found.fits = pt.verify_seal(
            found.seal, found.cache, found.lineage, SMOKE, found.digest)
        found.manifest = json.loads((found.stress / pa.NAME / b01.READY_FILE).read_text())
        yield found


def test_the_transform_is_exact_in_four_columns_at_any_scale():
    """The declared map at the marginal scales, equal bits elsewhere and an unchanged input."""
    rows = np.random.default_rng(0).standard_normal((50, 64))
    kept, scales = rows.copy(), np.array([1.0, 2.0, 0.5, 3.0])
    changed = pa.transform(rows, scales)
    np.testing.assert_array_equal(rows, kept)
    others = [*range(48), *range(52, 64)]
    np.testing.assert_array_equal(changed[:, others], rows[:, others])
    for column, scale in zip(range(48, 52), scales):
        z = rows[:, column] / scale
        expected = scale * (z + 0.25 * (z ** 2 - 1.0)) / np.sqrt(1.0 + 2.0 * 0.25 ** 2)
        np.testing.assert_allclose(changed[:, column], expected, rtol=1e-12, atol=1e-12)
    # The generator scales of the private block, not those of a drawn sample.
    np.testing.assert_array_equal(pa.marginal_scales(RETURNS), np.ones(4))


def test_the_map_keeps_two_moments_and_changes_more_than_the_third():
    """Gaussian quadrature gives mean 0, variance 1, the skewness and also a changed kurtosis."""
    nodes, weights = np.polynomial.hermite_e.hermegauss(12)
    rows, scales = np.zeros((12, 64)), np.array([1.0, 2.0, 0.5, 3.0])
    rows[:, 48:52] = nodes[:, None] * scales
    values, weights = pa.transform(rows, scales)[:, 48:52] / scales, weights / weights.sum()
    found = [weights @ values ** order for order in range(1, 5)]
    expected = [0.0, 1.0, 1.625 / 1.125 ** 1.5, 3.0 + 3.1875 / 1.125 ** 2]
    np.testing.assert_allclose(found, np.tile(expected, (4, 1)).T, atol=1e-9)


def test_stress_keys_and_root_are_isolated(study):
    """512 locked bases and a few separate ones that no other plan uses, outside both roots."""
    assert pa.KEYS == {pt.PRIMARY: (HOLD, 4040000, 512), SMOKE: (HOLD, 4049000, 4)}
    plans = pa.KEYS, *pt.KEYS.values(), *pc.KEYS.values(), b01.KEYS, b06.KEYS
    spans = [set(range(key.first, key.first + key.n_base))
             for plan in plans for key in plan.values()]
    # The separate estimated-center assay.
    spans.append(set(range(4050000, 4050032)))
    assert not any(left & right for left, right in combinations(spans, 2))
    assert [path.name for path in study.stress.iterdir()] == [pa.NAME]
    assert not (study.cache / pa.NAME).exists()
    assert (study.stress / pa.NAME / ".gitignore").read_text() == "*\n"
    for root in (study.cache, study.cache / "inside", study.lineage):
        with pytest.raises(SystemExit):
            run(study, "cache", *WRITER, stress=root)
    assert not (study.cache / "inside").exists()


def test_one_transformed_path_is_reflected(study):
    """Sign +1 is the map of the generated W113 path, and sign -1 the negative of that path."""
    rows = np.stack([d0.sample_rows(RETURNS, HOLD, 375, replicate=4049000 + base)
                     for base in range(4)])
    changed, z = rows.copy(), rows[:, :, 48:52]
    changed[:, :, 48:52] = (z + 0.25 * (z * z - 1.0)) / np.sqrt(1.125)
    signed, manifest = np.stack([changed, -changed], axis=1), study.manifest
    assert manifest["generator_rows_sha256"] == array_sha256(rows)
    assert manifest["input_sha256"] == array_sha256(signed)
    assert manifest["prefix_sha256"] == array_sha256(np.ascontiguousarray(signed[:, :, :125]))
    assert manifest["generator"] == {
        "seed": 20261225, "world_id": 113, "role": HOLD, "first": 4049000, "n_base": 4}
    # The map of the reflected input is another path, so the order matters.
    late = pa.transform(-rows, np.ones(4))
    assert not np.array_equal(late[:, :, 48:52], -changed[:, :, 48:52])
    np.testing.assert_array_equal(late[:, :, 52:], -changed[:, :, 52:])
    arrays = b01.load_arrays(study.stress / pa.NAME)
    for index, view in enumerate(b03.VIEWS):
        expected = toy_codes(index, signed.reshape(-1, 64)).reshape(4, 2, 375, 8)
        np.testing.assert_allclose(arrays[view], expected, rtol=1e-12)


def test_encoder_and_generator_digests_stay_apart(study):
    """Each row names its W101 state, readout and basis, and the W113 rows before and after."""
    table, manifest = read(study.table), study.manifest
    assert list(table) == list(pa.COLUMNS)
    assert keys_of(table) == list(pa.ARM_KEYS)
    for row in table.itertuples():
        state, readout = (f"{row.view} {name}_sha256" for name in ("state", "readout"))
        assert row.encoder_source_state_sha256 == state
        assert pd.isna(row.encoder_source_readout_sha256) == (row.view == risk.PCA)
        assert row.encoder_source_basis_sha256 == (state if row.view == risk.PCA else readout)
    shared = {
        "encoder_source_world_id": 101, "return_generator_world_id": 113,
        "return_generator_loadings_sha256": array_sha256(RETURNS.loadings),
        "generator_rows_sha256": manifest["generator_rows_sha256"],
        "transformed_input_sha256": manifest["input_sha256"], "stressed_columns": "48 49 50 51",
        "coefficient": 0.25, "first_replicate": 4049000, "stress_calibration": "NONE",
        "estimated_center": "SEPARATE_ASSAY_NOT_IN_THIS_TABLE"}
    assert {name: set(table[name]) for name in shared} == {
        name: {value} for name, value in shared.items()}


def test_sealed_cutoffs_and_geometry_are_used_unchanged(study):
    """Every cutoff is the CLEAN or composite one of the seal, and only CAL bases are ranked."""
    seal, table = json.loads(study.seal.read_text()), read(study.table)
    expected = {
        tuple(row[name] for name in KEY): row["cut"]["boundary"]
        for row in seal["cuts"] if row["regime"] in (CLEAN, None)}
    assert dict(zip(keys_of(table), table["boundary"])) == expected
    assert len(expected) == 36 and set(table["seal_sha256"]) == {study.digest}
    assert study.ranked == {(d0.CAL, 4019000, 40)}
    for name, part in table.groupby("arm"):
        sealed = seal["transforms"][name]
        for field in ("transform_sha256", "center"):
            assert set(part[field]) == {sealed[field]}


def test_attained_risks_count_bases_at_both_endpoints(study):
    """Counts and risks follow from the scores, and the local first hits agree with them."""
    table, base = read(study.table).set_index(KEY), read(study.base)
    arrays = b01.load_arrays(study.stress / pa.NAME)
    for name, arm in pc.ARMS.items():
        paths = b03.map_paths(study.fits[name], pc.arm_codes(name, arrays[arm.view]))
        peaks = b03.score(kernels.DIAGONAL, study.fits[name], paths).max(axis=1).reshape(4, 2)
        for endpoint, policy in pr.CUTS:
            row = table.loc[(name, endpoint, policy)]
            alarms = peaks[:, :2 if endpoint == ANY else 1] > row["boundary"]
            count = int(alarms.any(axis=1).sum())
            assert (row["n_alarm_base"], row["n_base"]) == (count, 4)
            assert row["attained_risk"] == count / 4
            hits = base.loc[base["arm"] == name, f"first_hit_{endpoint}_{policy}".lower()]
            assert [hits.notna().sum(), (hits > 0).sum()] == [alarms.size, alarms.sum()]
    assert set(table["base_csv_sha256"]) == {e0._sha256(study.base.read_bytes())}


def test_base_any_and_plus_are_distinct_risks_of_one_base(study):
    """Two signs never give two units, and null and negative differences keep their rows."""
    hits = dict.fromkeys(pa.ARM_KEYS, np.array([[5, -1], [-1, 7], [9, 9], [-1, -1]]))
    table = pa.build_table(
        study.sealed, study.manifest, hits, dict.fromkeys(pc.ARMS, {}),
        symmetric=dict.fromkeys(pa.ARM_KEYS, (3, 4)))
    names = ["n_alarm_base", "n_base", "attained_risk", "risk_minus_symmetric_hold"]
    found = {endpoint: part[names].drop_duplicates().to_numpy().tolist()
             for endpoint, part in table.groupby("endpoint")}
    assert found == {ANY: [[3, 4, 0.75, 0.0]], PLUS: [[2, 4, 0.5, -0.25]]}
    assert len(table) == 36 and table.loc[table["endpoint"] == PLUS, "n_alarm_neg"].isna().all()


def test_the_symmetric_hold_is_a_verified_description(study, tmp_path):
    """The published CLEAN counts are carried and labeled, and are optional but never unverified."""
    table, hold = read(study.table), read(study.hold)
    rows = hold[(hold["record"] == "ARM") & (hold["condition"] == CLEAN)]
    assert keys_of(rows) == list(pa.ARM_KEYS)
    assert list(table["symmetric_hold_n_alarm_base"]) == list(rows["n_alarm_base"])
    assert list(table["symmetric_hold_risk"]) == list(rows["hold_risk"])
    difference = table["attained_risk"] - table["symmetric_hold_risk"]
    np.testing.assert_allclose(table["risk_minus_symmetric_hold"], difference)
    assert set(table["comparison"]) == {pa.COMPARED}
    output = tmp_path / "out.csv"
    with pytest.raises(ValueError, match="HOLD file sha256 is"):
        run(study, "assess", "--output", output, *study.published[:3], "0" * 64)
    with pytest.raises(SystemExit):
        run(study, "assess", "--output", output, *study.published[:2])
    assert not output.exists()
    assert run(study, "assess", "--output", output) == 0
    alone = read(output)
    assert set(alone["comparison"]) == {pa.UNREAD} and alone["symmetric_hold_risk"].isna().all()
    assert list(alone["attained_risk"]) == list(table["attained_risk"])


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_stress(study, tmp_path, monkeypatch, message):
    """A renewed digest does not help: cutoffs, worlds and transforms are all checked."""
    seal, path, root = json.loads(study.seal.read_text()), tmp_path / "seal.json", tmp_path / "new"
    SEALS[message](seal)
    del seal["seal_sha256"]
    seal["seal_sha256"] = risk._json_sha256(seal)
    path.write_text(json.dumps(seal))
    root.mkdir()
    refuse(study, monkeypatch, message, seal=path, digest=seal["seal_sha256"], stress=root)


def test_the_published_digest_and_profile_are_required(study, tmp_path, monkeypatch):
    """Another published digest and a seal of the other profile open nothing."""
    refuse(study, monkeypatch, "published seal sha256 is", stress=tmp_path, digest="0" * 64)
    refuse(study, monkeypatch, "seal profile is", stress=tmp_path, scope=())


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_stress_cohort_is_refused(study, tmp_path, message):
    """The manifest and the raw rows alone decide: no array exists here that could be opened."""
    manifest = json.loads(json.dumps(study.manifest))
    MANIFESTS[message](manifest)
    ready = tmp_path / pa.NAME / b01.READY_FILE
    ready.parent.mkdir()
    ready.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=f"{pa.NAME} {message}"):
        pa.load(tmp_path, SMOKE, study.sealed.body["lineage"])

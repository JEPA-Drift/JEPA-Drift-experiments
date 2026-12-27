"""Focused F28-L01 checks on toy views; run `python -m pytest` from the root."""
import json
from functools import partial
from itertools import combinations, product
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
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_c04_reference as c04
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_train import COMPLETE

COMMIT, PLAN, AFFINE = "0123456789" * 4, ic.PLANS[ic.SYNTHETIC], ("AFFINE",)
SOURCE, TRANSLATED = ic.NULLS
ENCODERS = d0.make_world(e0.SEED, 101)
MIX = np.eye(64)[:, :8] + np.eye(64)[:, -8:]
BAD_ROWS = {
    "declared size": lambda rows: rows[:127],
    "must be finite": lambda rows: np.where(rows == rows[5, 5], np.nan, rows),
    "constant column": lambda rows: np.where(np.arange(64) == 3, 1.0, rows),
    "distinct and unreflected": lambda rows: np.concatenate([rows[:64], -rows[:64]]),
    "plain float64": lambda rows: rows.astype(np.float32),
    "must have shape": lambda rows: rows[:, :63]}
BAD_VIEWS = {
    "causal_prefix": lambda rows: rows @ MIX + rows.mean(),
    "constant column in NORM": lambda rows: np.ones((len(rows), 8)),
    "ODD_KNOWN has a constant column": lambda rows: (rows @ MIX) ** 2}


def toy_codes(index, rows):
    """A curved, a saturated and two affine views, the last one in the place of PCA."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
    return np.tanh(linear) if index == 1 else linear + 0.5


def frozen_views(**changed):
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
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}, **changed}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def fit(rows, size=128, role=ic.CENTER_FIT):
    """Input center of some rows."""
    return ic.fit_center(rows, size, role=role)


def coordinates(plan):
    """(world, generator role, replicate) of every base that one plan may draw."""
    return {(plan.world_id, key.role, base) for key in plan.keys.values()
            for base in range(key.first, key.first + key.n_base)}


@pytest.fixture
def rows():
    """The unreflected FIT stream of the toy world."""
    return ic.draw(PLAN, ic.CENTER_FIT, SOURCE)[0]


@pytest.fixture
def drawn(monkeypatch):
    """Coordinates of every row draw of F28-L01, while a draw with a target fails."""
    found, sample = set(), d0.sample_rows

    def record(world, role, n, *, replicate=0):
        """Note the generator coordinates and draw."""
        found.add((world.world_id, role, replicate))
        return sample(world, role, n, replicate=replicate)

    monkeypatch.setattr(d0, "sample_rows", record)
    monkeypatch.setattr(d0, "sample_pair", None)
    return found


def test_keys_arms_and_access_are_locked():
    """Fresh keys, six arms with one privileged, and no way to draw a final role."""
    assert ic.PLANS == {
        ic.W101: (ic.W101, 101, {
            "CENTER_FIT": ("DIAG", 4300000, 1), "NORM": ("NORM", 4301000, 32),
            "DEV": ("DIAG", 4302000, 4)}),
        ic.SYNTHETIC: (ic.SYNTHETIC, 990001, {
            "CENTER_FIT": ("DIAG", 4309000, 1), "NORM": ("NORM", 4309100, 4),
            "DEV": ("DIAG", 4309200, 2)})}
    assert ic.RESERVED == {
        "CAL": ("CAL", 4310000, 512), "HOLD": ("HOLD", 4320000, 1024),
        "ALT": ("ALT", 4330000, 128)}
    plans = (*pt.KEYS.values(), *pc.KEYS.values(), b01.KEYS, b06.KEYS, ic.RESERVED,
             *(plan.keys for plan in ic.PLANS.values()))
    spans = [set(range(key.first, key.first + key.n_base))
             for plan in plans for key in plan.values()]
    spans += [set(range(4040000, 4040512)), set(range(4050000, 4050032)),
              set(range(4059000, 4059004))]
    assert not any(left & right for left, right in combinations(spans, 2))
    assert list(ic.SIZES.values()) == [128, 1024] and len(ic.ARMS) == 6
    assert [name for name in ic.ARMS if ic.access(name) == ic.PRIVILEGED] == ["ODD_KNOWN"]
    for plan, role in product(ic.PLANS.values(), (d0.CAL, d0.HOLD, d0.ALT)):
        with pytest.raises(ValueError, match=f"{role} is closed"):
            ic.draw(plan, role, SOURCE)
    shared = PLAN._replace(keys={**PLAN.keys, ic.DEV: PLAN.keys[ic.CENTER_FIT]})
    with pytest.raises(ValueError, match="share a replicate"):
        ic.make_lock(shared, None)


def test_the_w101_band_reuses_no_c04_draw():
    """No W101 coordinate or raw row is one of C04, though the former FIT key gave its rows."""
    plan, world = ic.PLANS[ic.W101], d0.make_world(e0.SEED, 101)
    band = [*plan.keys.values(), *ic.RESERVED.values()]
    own = {base for key in band for base in range(key.first, key.first + key.n_base)}
    taken = {base for key in map(c04.reservoir_key, c04.FIRST)
             for base in range(key.first, key.first + key.n_base)}
    assert min(own) == 4300000 and max(own) == 4330127 and not own & taken
    dev = c04.reservoir_key(ic.DEV)
    known = np.concatenate([d0.sample_rows(world, dev.role, c04.ROWS, replicate=base)
                            for base in range(dev.first, dev.first + dev.n_base)])

    def nearest(rows):
        """Smallest gap over four columns from some rows to the C04 DEV reservoir."""
        return np.abs(rows[:, None, :4] - known[None, :, :4]).max(axis=-1).min()

    for role in plan.keys:
        assert nearest(ic.draw(plan, role, SOURCE).reshape(-1, 64)) > 1e-9
    assert nearest(d0.sample_rows(world, d0.DIAG, 1024, replicate=4100000)) < 1e-9


def test_the_center_is_a_frozen_causal_prefix(rows):
    """Later FIT rows cannot reach the small center, and nothing can change a fitted one."""
    small, large = fit(rows), fit(rows, 1024)
    np.testing.assert_array_equal(small.value, rows[:128].mean(axis=0))
    np.testing.assert_array_equal(large.value, rows.mean(axis=0))
    later, early = rows.copy(), rows.copy()
    later[128:], early[127] = np.nan, early[127] + 1.0
    np.testing.assert_array_equal(fit(later).value, small.value)
    assert (fit(early).value != small.value).all()
    with pytest.raises(ValueError, match="must be finite"):
        fit(later, 1024)
    kept = small.value.copy()
    rows[:] = 0.0
    np.testing.assert_array_equal(small.value, kept)
    with pytest.raises(ValueError):
        small.value.setflags(write=True)


@pytest.mark.parametrize("message", BAD_ROWS)
def test_invalid_fit_rows_are_refused(rows, message):
    """Short, nonfinite, constant, reflected, mistyped or narrow rows give no center."""
    with pytest.raises(ValueError, match=message):
        fit(BAD_ROWS[message](rows))


@pytest.mark.parametrize("role", (d0.NORM, ic.DEV, d0.CAL, d0.HOLD, d0.ALT))
def test_fit_roles_are_isolated(rows, role):
    """Only CENTER_FIT gives an input center, and only NORM a latent one."""
    with pytest.raises(ValueError, match="on CENTER_FIT only"):
        fit(rows, role=role)
    codes = ic.encode(ic.toy_views(), rows[None], ic.fit_centers(PLAN, SOURCE)[1])["AFFINE"]
    with pytest.raises(ValueError, match="expected role 'NORM'"):
        ic.fit_arm("ODD_FIT128_RECENTERED", codes, role=ic.CENTER_FIT)


@pytest.mark.parametrize("change", (1e12, np.nan))
@pytest.mark.parametrize("every", (False, True))
def test_unread_endpoints_cannot_reach_an_operational_fit(every, change):
    """Moving the privileged or every unread endpoint leaves each deployable arm bit for bit."""
    views, centers = ic.toy_views(), ic.fit_centers(PLAN, SOURCE)[1]
    codes = [ic.encode(views, ic.draw(PLAN, role, SOURCE), centers) for role in (d0.NORM, ic.DEV)]
    truth = 1 + ic.CENTERS.index(ic.TRUE)
    for view, (name, arm) in product(views, ic.ARMS.items()):
        if ic.access(name) == ic.PRIVILEGED:
            continue
        read = {0} if arm.center is None else {0, 1 + ic.CENTERS.index(arm.center)}
        unread = sorted({1, 2, 3} - read) if every else [truth]
        before = [part[view] for part in codes]
        after = [part.copy() for part in before]
        for part in after:
            part[:, unread] += change
        fits = [ic.fit_arm(name, norm, role=d0.NORM) for norm, _ in (before, after)]
        assert [found.status for found in fits] == [COMPLETE, COMPLETE]
        for field in ("active", "center", "scale"):
            np.testing.assert_array_equal(*(getattr(found.reference, field) for found in fits))
        digests = {b02.transform_sha256(found, b02.DIAGONAL) for found in fits}
        left, right = (b02.diagonal(found, ic.arm_codes(name, dev))[:, :d0.ONSET]
                       for found, (_, dev) in zip(fits, (before, after)))
        assert len(digests) == 1
        np.testing.assert_array_equal(left, right)


def test_the_privileged_arm_still_follows_its_own_endpoint():
    """ODD_KNOWN changes with the codes at its reflection, and refuses them once they swamp x."""
    codes = ic.encode(ic.toy_views(), ic.draw(PLAN, d0.NORM, SOURCE),
                      ic.fit_centers(PLAN, SOURCE)[1])["AFFINE"]
    doubled = codes.copy()
    doubled[:, 1 + ic.CENTERS.index(ic.TRUE)] *= 2.0
    before, after = (ic.fit_arm("ODD_KNOWN", part, role=d0.NORM) for part in (codes, doubled))
    assert (after.reference.scale > 1.1 * before.reference.scale).all()
    with pytest.raises(ValueError, match="ODD_KNOWN has a constant column"):
        ic.fit_arm("ODD_KNOWN", ic.move_truth(codes), role=d0.NORM)


def test_the_smoke_refuses_a_floor_over_every_endpoint(monkeypatch):
    """The former floor lets the privileged codes decide validity, and the witness sees it."""
    own_fit = ic.fit_arm

    def leaking(name, codes, *, role):
        """The own fit under a floor that also reads the privileged endpoint."""
        fitted = own_fit(name, codes, role=role)
        floor = monitor.CONSTANT_RTOL * np.abs(codes).max(axis=(0, 1, 2))
        if not (fitted.reference.scale > floor).all():
            raise ValueError("constant column")
        return fitted

    monkeypatch.setattr(ic, "fit_arm", leaking)
    with pytest.raises(ValueError, match="AFFINE RAW failed access"):
        ic.measure(PLAN, ic.toy_views(), SOURCE, AFFINE)


def test_affine_and_reflection_identities():
    """O_c = (x - c)A, O_c(2c - x) = -O_c(x), and two reflections return x up to rounding."""
    paths, centers = ic.draw(PLAN, ic.DEV, TRANSLATED), ic.fit_centers(PLAN, TRANSLATED)[1]
    codes = ic.encode(ic.toy_views(), paths, centers)
    for endpoint, center in enumerate(centers.values(), start=1):
        gap = ic.odd(codes["AFFINE"], endpoint) - (paths - center) @ MIX
        assert np.abs(gap).max() <= ic.AFFINE_RTOL * np.abs(codes["AFFINE"]).max()
        again = ic.encode(ic.toy_views(), ic.reflect(paths, center), {"AGAIN": center})
        for view, found in again.items():
            np.testing.assert_allclose(
                ic.odd(found, 1), -ic.odd(codes[view], endpoint), rtol=0.0, atol=1e-12)
        ic.check_involution(paths, center)
        np.testing.assert_array_equal(ic.reflect(center, center), center)
    zero = np.zeros(64)
    np.testing.assert_array_equal(ic.reflect(ic.reflect(paths, zero), zero), paths)
    with pytest.raises(ValueError, match="must be finite"):
        ic.reflect(paths, np.full(64, np.inf))
    with pytest.raises(ValueError, match="needs 64 columns"):
        ic.reflect(paths, np.zeros(8))


def test_reflected_rows_are_encoded_as_inputs():
    """The view receives x and every 2c - x, which a cached code of -x cannot replace."""
    paths, centers = ic.draw(PLAN, ic.DEV, SOURCE), ic.fit_centers(PLAN, SOURCE)[1]
    seen, curved = [], ic.toy_views()["CURVED"]

    def view(batch):
        """Record the batch and encode it."""
        seen.append(batch)
        return curved(batch)

    codes = ic.encode({"CURVED": view}, paths, centers)["CURVED"]
    expected = np.stack([[path, *(2.0 * center - path for center in centers.values())]
                         for path in paths]).reshape(-1, 64)
    np.testing.assert_array_equal(np.concatenate(seen)[:len(expected)], expected)
    for endpoint in (2, 3):
        assert np.abs(codes[:, endpoint] - curved(-paths)).max() > 1e-2


def test_only_the_known_arm_reads_the_truth(monkeypatch):
    """Another truth leaves every deployable arm and its NORM transform as they were."""
    def digests():
        """{(view, arm): digests of the NORM codes and of the transform}."""
        return {(row["view"], row["arm"]): (row["norm_rows_sha256"], row["transform_sha256"])
                for row in ic.measure(PLAN, ic.toy_views(), SOURCE, AFFINE)}

    before = digests()
    monkeypatch.setattr(ic, "true_center", lambda null: np.full(64, 0.25))
    after = digests()
    assert {arm for view, arm in before if before[view, arm] != after[view, arm]} == {"ODD_KNOWN"}


def test_the_origin_is_not_taken_as_known():
    """A translation moves every center with it, and a reflection about the origin misses it."""
    views, found = {"AFFINE": ic.toy_views()["AFFINE"]}, {}
    for null in ic.NULLS:
        centers, paths = ic.fit_centers(PLAN, null)[1], ic.draw(PLAN, ic.DEV, null)
        centers["ORIGIN"] = np.zeros(64)
        found[null] = centers, ic.encode(views, paths, centers)["AFFINE"]
    (left, source), (right, moved) = found[SOURCE], found[TRANSLATED]
    for endpoint, name in enumerate(ic.CENTERS, start=1):
        np.testing.assert_allclose(right[name] - left[name], 0.5, rtol=0.0, atol=1e-12)
        np.testing.assert_allclose(
            ic.odd(moved, endpoint), ic.odd(source, endpoint), rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(ic.odd(moved, 4) - ic.odd(moved, 1), 1.0, rtol=0.0, atol=1e-12)


def test_recentering_replaces_the_input_center_for_an_affine_view_only():
    """Standardized odd codes about the origin and the truth agree for one view of two."""
    paths = ic.draw(PLAN, d0.NORM, TRANSLATED)
    centers = {"ORIGIN": np.zeros(64), "TRUTH": ic.true_center(TRANSLATED)}
    for view, codes in ic.encode(ic.toy_views(), paths, centers).items():
        parts = [ic.odd(codes, endpoint).reshape(-1, 8) for endpoint in (1, 2)]
        origin, truth = ((part - part.mean(axis=0)) / part.std(axis=0) for part in parts)
        gap = np.abs(origin - truth).max()
        assert gap < 1e-9 if view == "AFFINE" else gap > 1e-2


@pytest.mark.parametrize("message", BAD_VIEWS)
def test_a_leaking_or_degenerate_view_fails(message):
    """A view that reads other rows, or has no odd part, publishes no row."""
    with pytest.raises(ValueError, match=message):
        ic.measure(PLAN, {"BAD": BAD_VIEWS[message]}, SOURCE, ())


def test_a_false_affine_claim_fails():
    """The identity check is no constant."""
    with pytest.raises(ValueError, match="CURVED ODD_KNOWN failed affine"):
        ic.measure(PLAN, ic.toy_views(), SOURCE, ("CURVED",))


def test_synthetic_smoke_draws_no_final_role(drawn, capsys):
    """The toy stage draws its FIT, NORM and DEV keys alone, and only ODD_KNOWN reads the truth."""
    assert ic.main(["synthetic"]) == 0
    assert drawn == coordinates(PLAN)
    lines = [line for line in capsys.readouterr().out.splitlines() if line.endswith("PASS")]
    assert len(lines) == 2 * 2 * 6
    assert all(("truth=True" in line) == (" ODD_KNOWN " in line) for line in lines)


def test_lock_precedes_a_verified_smoke(tmp_path, monkeypatch, drawn):
    """The CLI needs the exact lock and the locked encoders, and reads one manifest alone."""
    root, lock, output, loads = tmp_path / "b03", tmp_path / "lock.json", tmp_path / "x.csv", []
    root.mkdir()
    b01.write_cohort(frozen_views(), b03.COHORTS["norm"], root / "norm", world=ENCODERS,
                     code_commit=COMMIT)
    for path in (root / "norm").glob("*.npy"):
        path.unlink()

    def run(path, digest, views):
        """Exit status of stage smoke with some views behind the loader."""
        monkeypatch.setattr(l24, "load_views", lambda *args, device: loads.append(1) or views)
        return ic.main([
            "smoke", "--lineage-root", str(root), "--lock", str(path), "--lock-sha256", digest,
            "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0",
            "--code-commit", COMMIT, "--output", str(output)])

    assert ic.main(["lock", "--lineage-root", str(root), "--output", str(lock)]) == 0
    body = json.loads(lock.read_text())
    digest = body.pop("lock_sha256")
    assert body["encoders"] == pt.read_lineage(root)
    assert body["roles"]["CENTER_FIT"] == {
        "seed": e0.SEED, "world_id": 101, "role": "DIAG", "first": 4300000, "n_base": 1,
        "base_range": [4300000, 4300001], "rows_per_base": 1024}
    planned = {**body["roles"], **body["reserved_and_closed"]}
    assert {role: found["base_range"] for role, found in planned.items()} == {
        "CENTER_FIT": [4300000, 4300001], "NORM": [4301000, 4301032], "DEV": [4302000, 4302004],
        "CAL": [4310000, 4310512], "HOLD": [4320000, 4321024], "ALT": [4330000, 4330128]}
    with pytest.raises(ValueError, match="^published lock sha256 is"):
        run(lock, "f" * 64, frozen_views())
    body["nulls"]["translation"][TRANSLATED] = 0.0
    renewed, changed = risk._json_sha256(body), tmp_path / "changed.json"
    changed.write_text(json.dumps({**body, "lock_sha256": renewed}))
    with pytest.raises(ValueError, match="^lock nulls is"):
        run(changed, renewed, frozen_views())
    assert not loads
    with pytest.raises(ValueError, match="^loaded source is"):
        run(lock, digest, frozen_views(manifest_sha256="other"))
    assert not output.exists()
    assert run(lock, digest, frozen_views()) == 0
    table = pd.read_csv(output)
    assert len(table) == 2 * 4 * 6 and set(table["status"]) == {l24.PASS}
    assert set(table.loc[table["depends_on_truth"], "arm"]) == {"ODD_KNOWN"}
    assert set(table["lock_sha256"]) == {digest}
    assert drawn == coordinates(ic.PLANS[ic.W101])

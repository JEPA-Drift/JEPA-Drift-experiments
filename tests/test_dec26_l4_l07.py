"""Focused L07 checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l07 as l07
from experiments import masked_night_counterexamples as s0
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_monitor import MEAN_BANK

TOKEN_PCA, MEAN, ALPHA = "TOKEN_PCA", "MEAN", 0.05
PRIVATE, SHARED, NULL_TWIN = s0.PRIVATE_TARGET, s0.SHARED_NUISANCE, "NULL_TWIN"
KEYS = [*((readout, arm) for arm in a0.ARMS for readout in (TOKEN_PCA, MEAN)),
        *((l03.DIRECT, arm) for arm in ("PCA", "MASKED_RIDGE", "RAW", s0.DIRECT_ENDPOINT))]


def _spy(patch, module, name, calls):
    """Record the name, arguments and result of every call of one module function."""
    real = getattr(module, name)

    def logged(*args, **options):
        calls.append((name, args, real(*args, **options)))
        return calls[-1][2]

    patch.setattr(module, name, logged)


def _log_keys(patch, module):
    """Stub the samplers of one module and return the list of (role, replicate) they log."""
    keys, row = [], np.zeros((1, d0.OBS_DIM))

    def rows(world, role, n, *, replicate=0):
        keys.append((role, replicate))
        return row

    def pair(world, target, *, replicate=0):
        keys.append((d0.ALT, replicate))
        return row, row

    patch.setattr(module, "sample_rows", rows)
    patch.setattr(module, "sample_pair", pair)
    return keys


def _world():
    return d0.make_world(e0.SEED, e0.SMOKE.world_id)


def _endpoint_screen(norm, cohorts):
    """The privileged comparator screened at one alpha."""
    return s0._measure(s0.endpoint_rows, {"dim": 1}, norm, cohorts, (ALPHA,))


@pytest.fixture(scope="module")
def drawn():
    return l07.draw_cohorts(_world(), r0.SMOKE)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Published smoke table and the ordered names of the fit and held-out draw calls."""
    calls, path = [], tmp_path_factory.mktemp("l07") / "l07.csv"
    command = ["--smoke", "--device", "cpu", "--output", str(path)]
    with pytest.MonkeyPatch.context() as patch:
        _spy(patch, l03, "fit_arm", calls)
        _spy(patch, l07, "draw_cohorts", calls)
        assert l07.main(command) == 0
    with pytest.raises(FileExistsError):
        l07.main(command)
    return pd.read_csv(path, float_precision="round_trip"), [call[0] for call in calls]


def test_keys_are_fresh_and_disjoint_at_pilot_sizes(monkeypatch):
    screen, world = l03.screen_for(PROTOCOL.pilot), _world()
    historical, fresh = (_log_keys(monkeypatch, module) for module in (r0, l07))
    r0._draw(world, screen)
    l07.draw_cohorts(world, screen)
    sizes = {d0.CAL: screen.n_cal, d0.HOLD: screen.n_hold, d0.ALT: screen.n_alt}
    expected = {(d0.NORM, 3), *(
        (role, 20000 + base) for role, n in sizes.items() for base in range(n))}
    assert len(fresh) == len(expected) and set(fresh) == expected
    assert (d0.NORM, 1) in historical and not expected & set(historical)
    assert (screen.profile.world_id, screen.alphas) == (101, PROTOCOL.alphas)


def test_twins_share_prefixes_and_only_private_moves_the_endpoint(drawn):
    _, null, cohorts = drawn
    private, shared = cohorts[PRIVATE], cohorts[SHARED]
    target = d0.make_target(_world(), d0.MEAN, s0.KL_TARGET)
    for base in range(len(null)):
        twin, alt = d0.sample_pair(_world(), target, replicate=20000 + base)
        np.testing.assert_array_equal(null[base], twin)
        np.testing.assert_array_equal(shared[base], alt)
    for changed in (private, shared):
        assert changed[:, :125].tobytes() == null[:, :125].tobytes()
    assert shared[:, :, s0.ENDPOINT].tobytes() == null[:, :, s0.ENDPOINT].tobytes()
    moved = (private - null)[:, 125:, s0.ENDPOINT]
    np.testing.assert_allclose(moved, s0.PRIVATE_SHIFT, rtol=1e-12)
    for name, tick, column in ((PRIVATE, 124, s0.ENDPOINT), (PRIVATE, 200, 0),
                               (SHARED, 124, 0), (SHARED, 200, s0.ENDPOINT)):
        broken = {PRIVATE: private.copy(), SHARED: shared.copy()}
        broken[name][0, tick, column] += 1e-6
        with pytest.raises(ValueError, match=name):
            l07.check_twins(null, broken)


def test_private_coordinate_is_a_positive_control_and_nuisance_is_not(drawn):
    norm, null, cohorts = drawn
    loud = null.copy()
    loud[:, 125:, s0.ENDPOINT] += 10.0
    screened = _endpoint_screen(norm, {**cohorts, PRIVATE: loud, NULL_TWIN: null})
    hits = screened.monitor(MEAN_BANK, ALPHA).hits
    np.testing.assert_array_equal(hits[SHARED], hits[NULL_TWIN])
    early = (hits[NULL_TWIN] > 0) & (hits[NULL_TWIN] <= 125)
    useful = s0._base_values(PRIVATE, hits[PRIVATE])[r0.USEFUL]
    np.testing.assert_array_equal(useful, ~early)


def test_unresolved_path_withholds_only_its_rows_and_pairs(drawn):
    norm, _, cohorts = drawn
    facts, jepa = s0.mechanism_facts(_world()), (TOKEN_PCA, a0.JEPA)
    paths = cohorts[PRIVATE].copy()
    paths[0, 64:] = np.nan
    clean = _endpoint_screen(norm, cohorts)
    broken = _endpoint_screen(norm, {**cohorts, PRIVATE: paths})
    private, shared = l07._arm_rows(jepa, broken, facts, (ALPHA,))
    assert (private["status"], private["n_invalid"]) == (s0.y2.WITHHELD, 1)
    assert np.isnan([private["useful_recall"], private["mean_loss"]]).all()
    assert (shared["status"], shared["n_invalid"]) == (r0.COMPLETE, 0)
    screens = {**dict.fromkeys(KEYS, clean), jepa: broken}
    for row in l07._contrast_rows(screens, facts, (ALPHA,)):
        affected = row["mechanism"] == PRIVATE and (row["readout"], row["arm"]) == jepa
        assert row["status"] == (r0.PAIR_INVALID if affected else r0.COMPLETE)


def test_smoke_reuses_frozen_encoders_and_labels_access(smoke):
    table, calls = smoke
    assert calls == ["fit_arm"] * len(a0.ARMS) + ["draw_cohorts"]
    assert list(table) == list(l07.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert set(table["scope"]) == {l03.SMOKE_ONLY} and set(table["cell"]) == {d0.LINEAR_SHARED}
    fits, arms, contrasts = (
        table[table["record"] == name] for name in (l03.FIT, r0.ARM, r0.CONTRAST))
    assert (len(fits), len(contrasts)) == (11, 21)
    assert list(zip(arms["readout"], arms["arm"])) == [key for key in KEYS for _ in s0.MECHANISMS]
    neural = fits[fits["readout"] != l03.DIRECT]
    for name in ("state_sha256", "normalizer_sha256", "initial_encoder_sha256"):
        assert neural[name].notna().all() and set(neural.groupby("arm")[name].nunique()) == {1}
    within = contrasts[contrasts["arm"] == contrasts["reference_arm"]]
    assert set(zip(within["readout"], within["reference_readout"])) == {(TOKEN_PCA, MEAN)}
    assert (within["state_sha256"] == within["reference_state_sha256"]).all()
    privileged = table[table["access"] == l07.PRIVILEGED_ENDPOINT]
    assert set(zip(privileged["arm"], privileged["dim"])) == {(s0.DIRECT_ENDPOINT, 1)}
    assert s0.DIRECT_ENDPOINT not in {*contrasts["arm"], *contrasts["reference_arm"]}
    assert set(contrasts.loc[~contrasts["dim_matched"], "reference_arm"]) == {"RAW"}


def test_private_success_is_distinct_from_nuisance_alarms(smoke):
    table = smoke[0]
    for name, flag, absent, metrics in (
            (PRIVATE, "n_useful", ["n_task_irrelevant", "task_irrelevant_rate"],
             {r0.USEFUL, r0.LOSS}),
            (SHARED, "n_task_irrelevant", ["n_useful", "useful_recall", "mean_loss"],
             {s0.TASK_IRRELEVANT})):
        rows = table[table["mechanism"] == name]
        arms = rows[rows["record"] == r0.ARM]
        assert arms[absent].isna().all().all() and arms["hold_risk"].notna().all()
        parts = arms[["n_prealarm", flag, "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
        assert (parts == arms["n_base"]).all()
        assert set(rows["metric"].dropna()) == metrics
    assert (table.loc[table["mechanism"] == SHARED, "endpoint_kl"] == 0.0).all()


def test_fit_rows_match_a_fresh_l04_factorial(smoke):
    names = ["readout", "arm", "status", "updates", "budget_updates", "pretrain_sha256",
             "state_sha256", "normalizer_sha256", "readout_sha256"]
    _, records = l03.freeze_arms(
        d0.LINEAR_SHARED, r0.SMOKE.profile, PROTOCOL.pilot.init_id, device="cpu", factorial=True)
    found = smoke[0].loc[smoke[0]["record"] == l03.FIT, names].reset_index(drop=True)
    expected = pd.DataFrame(records)[names]
    pd.testing.assert_frame_equal(found.fillna(""), expected.fillna(""), check_dtype=False)


def test_unavailable_readout_keeps_its_rows_and_pair_statuses(monkeypatch):
    restored, real = [], l03.column_latents
    _spy(monkeypatch, l03, "restore_arm", restored)

    def broken(model, *args):
        latents = real(model, *args)
        return latents * np.nan if model is restored[0][2] else latents

    monkeypatch.setattr(l03, "column_latents", broken)
    table, _ = l07.run_pilot(device="cpu", smoke=True)
    failed = (table["readout"] == TOKEN_PCA) & (table["arm"] == a0.JEPA)
    pairs = failed & (table["record"] == r0.CONTRAST)
    assert (int((failed & ~pairs).sum()), int(pairs.sum())) == (3, 12)
    assert set(table.loc[failed & ~pairs, "status"]) == {l03.READOUT_NONFINITE}
    assert set(table.loc[pairs, "status"]) == {r0.PAIR_UNUSABLE}
    missing = ["boundary", "useful_recall", "hold_risk", "delta"]
    assert table.loc[failed, missing].isna().all().all()
    assert table.loc[pairs, "reference_hold_risk"].notna().all()
    assert set(table.loc[~failed, "status"]) == {r0.COMPLETE}

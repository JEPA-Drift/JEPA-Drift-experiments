"""C14: tied composites, one score per path for both scopes, frozen role boundaries and signed denominators."""
import json
import math
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as i01
from experiments import dec26_ia_risk as previous
from experiments import dec27_ia_c14_calibration_scope as run
from experiments.ia_day_design import K20, STREAMS, STRONG_J, root_seed
from experiments.ia_day_tail_transport import make_worlds
from jepadrift.monitors.bridge_scores import METRICS, lr_js_scores

SEED, COUNTS = 7, dict(CAL=20, HOLD=3, ALT=3)
GAUSSIAN, GARCH = run.FAMILIES
CLEAN, QUARTER = run.STRATA


@pytest.fixture(scope="module")
def inputs():
    """Worlds and cells at the test seed."""
    return run.make_inputs(SEED)


def planted():
    """CAL maxima 1..40 in each cell plus an offset; the two cells with offset 3 tie."""
    offsets = {(GAUSSIAN, CLEAN): 0, (GAUSSIAN, QUARTER): 3, (GARCH, CLEAN): 3, (GARCH, QUARTER): 1}
    return {(*cell, arm): np.arange(40.0, 0.0, -1.0) + offset for cell, offset in offsets.items() for arm in run.ARMS}


def size_flags(counts):
    """Command-line size arguments."""
    return [text for role, n in counts.items() for text in (f"--n-{role.lower()}", str(n))]


def final_arguments(profile, output, digest=None, counts=COUNTS, seconds="1e6"):
    """Final-mode arguments that the gate accepts unless one of them is overridden."""
    return ["final", "--output", str(output), *size_flags(counts), "--reviewed-profile", str(profile),
            "--profile-sha256", digest or run.file_digest(profile), "--max-seconds", seconds]


def recorded(arguments):
    """Ordered draws and saves of one command-line run at the test seed, so the frozen seed stays unopened."""
    events, draw, write = [], run.latent_paths, run.save_fair_csv

    def latent(world, role, bases):
        events.append(role)
        return draw(world, role, bases)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        for name, value in dict(SEED=SEED, PROBE_BATCHES=1, latent_paths=latent, save_fair_csv=save).items():
            patch.setattr(run, name, value)
        assert run.main(arguments) == 0
    return [event for event, _ in groupby(events)]


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(profile events, final events, PROFILE path, {table: frame}, design record) of one tiny gated study."""
    root = tmp_path_factory.mktemp("c14")
    profile = root / "profile" / "PROFILE.csv"
    probed = recorded(["profile", "--output", str(profile.parent), *size_flags(COUNTS)])
    drawn = recorded(final_arguments(profile, root / "final"))
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}
    return probed, drawn, profile, tables, json.loads((root / "final" / "DESIGN.json").read_text(encoding="utf-8"))


def test_composites_are_strict_maxima_and_keep_every_tied_cell():
    """Both scopes take the largest cell cutoff, name all tied cells and never alarm at equality."""
    cal = planted()
    cuts, first, second = run.freeze_cuts(cal), (GAUSSIAN, QUARTER), (GARCH, CLEAN)
    assert set(cuts) == set(product(run.FAMILIES, run.ARMS))
    for (family, _), records in cuts.items():
        assert [(record["scope"], record["nominal_alpha"]) for record in records] == list(run.DECISIONS)
        for record in records:
            broad = record["scope"] == run.BROAD
            if record["nominal_alpha"] == 0.01:
                assert record["cutoff"] == math.inf and len(record["binding"]) == (4 if broad else 2)
                continue
            expected = {0.025: 43.0, 0.05: 42.0}[record["nominal_alpha"]]
            own = first if family == GAUSSIAN else second
            assert record["cutoff"] == expected and record["binding"] == ((first, second) if broad else (own,))
            path = np.zeros((2, run.LENGTH))
            path[:, 129] = expected, np.nextafter(expected, np.inf)
            assert run.first_hits(path, [record])[0].tolist() == [-1, 130]
    table = pd.DataFrame(run.calibration_rows(cuts, cal))
    assert len(table) == 72
    cells = table[(table["scope"] == run.BROAD) & (table["nominal_alpha"] == 0.05) & (table["arm"] == "C02_FULL")]
    assert cells["cell_rank_k"].tolist() == [39] * 4 and cells["cell_cutoff"].tolist() == [39.0, 42.0, 42.0, 40.0]
    assert cells["cell_binding"].tolist() == [False, True, True, False]
    assert cells["cell_events_composite"].tolist() == [0, 1, 1, 0]
    assert set(cells["binding_cells"]) == {"GAUSSIAN/QUARTER_X2;GARCH_T7/CLEAN"}


def test_every_case_uses_the_one_gaussian_fit(inputs):
    """GARCH-t7 keeps its own noise but is read in the clean Gaussian FIT units, not in those of its own FIT."""
    worlds, original = inputs[0], make_worlds(SEED, K20)
    assert worlds[GARCH].fit is worlds[GAUSSIAN].fit and worlds[GARCH].background == GARCH
    np.testing.assert_array_equal(worlds[GARCH].fit.scale, original[GAUSSIAN].fit.scale)
    assert not np.array_equal(worlds[GARCH].fit.scale, original[GARCH].fit.scale)


def test_both_scopes_read_one_c02_score_per_arm(inputs, monkeypatch):
    """Each cell batch calls C02 once per metric, and both scopes give the hits of that same raw-row score."""
    calls, (worlds, cells), bases = [], inputs, range(2)

    def counted(codes, **options):
        calls.append(options["metric"])
        return lr_js_scores(codes, **options)

    monkeypatch.setattr(run.bridge_scores, "lr_js_scores", counted)
    records = tuple(dict(cutoff=cutoff) for cutoff in (3.0, 2.0, 1.0, 5.0, 4.0, 3.0))
    cuts = dict.fromkeys(product(run.FAMILIES, run.ARMS), records)
    hits, _ = run.cohort(inputs, "DEV_NULL", len(bases), run.hit_days(cuts), [])
    assert calls == list(METRICS) * 4 and len(hits) == 12
    for (family, stratum, arm), days in hits.items():
        world = worlds[family]
        latent = run.latent_paths(world, "DEV_NULL", bases)
        _, truth = run.realize(world, cells[stratum], "DEV_NULL", bases, latent)
        raw = truth.scale * world.population.returns(latent)
        path, _ = lr_js_scores(raw, centre=world.fit.center, scale=world.fit.scale, metric=run.ARMS[arm])
        np.testing.assert_array_equal(days, run.first_hits(path, records))
        known, broad = run.by_scope(days)
        assert ((broad == -1) | ((known > 0) & (known <= broad))).all()
    assert max(days.max() for days in hits.values()) > 0


def test_signed_counts_keep_their_denominators():
    """Early, useful, late and absent hits of both signs give exact totals, base means and paired scope effects."""
    key, cuts = (GAUSSIAN, QUARTER, "C02_FULL"), run.freeze_cuts(planted())
    hold = {key: np.array([[70, -1]] * 3 + [[-1, -1]] * 3)}
    hits = {key: np.array([[[100, 126], [250, 251]]] * 3 + [[[-1, 130], [250, -1]]] * 3)}
    risk = run.hold_rows(cuts, hold)
    assert [(row["false_alarms"], row["n_hold"]) for row in risk] == [(1, 2)] * 3 + [(0, 2)] * 3
    rows = run.alt_rows(cuts, hits, {key[:2]: np.array([0.1, 0.3])}, risk)
    expected = dict(
        prealarm_total_plus=1, prealarm_total_minus=0, useful_recall_total_plus=1, useful_recall_total_minus=1,
        capped_loss_total_plus=126, capped_loss_total_minus=250, count_early=1, count_useful=2, count_late=1,
        count_absent=0, n_base=2, n_paths=4, n_hold=2, hold_false_alarms=1, useful_recall_estimate=0.5,
        capped_loss_estimate=94.0, prealarm_estimate=0.25)
    assert {name: rows[0][name] for name in expected} == expected
    assert (rows[-1]["capped_loss_total_plus"], rows[-1]["count_absent"], rows[-1]["hold_risk"]) == (130, 2, 0.0)
    effects = {row["outcome"]: row for row in run.scope_rows("ALT", cuts, hits) if row["nominal_alpha"] == 0.05}
    names = ("known_family_total", "broad_total", "estimate", "n_base", "n_paths", "paths_changed")
    assert {outcome: tuple(row[name] for name in names) for outcome, row in effects.items()} == dict(
        PREALARM=(1, 0, -0.25, 2, 4, 3), USEFUL_RECALL=(2, 2, 0.0, 2, 4, 3), CAPPED_LOSS=(376, 380, 1.0, 2, 4, 3))
    null = run.scope_rows("HOLD", cuts, hold)[0]
    assert tuple(null[name] for name in names) == (1, 0, -0.5, 2, 2, 1)


def test_orderings_keep_ties_and_flag_a_scope_change():
    """Equal totals stay equalities, and an order that differs between scopes is marked on both rows."""
    assert run.ordering(dict(A=2, B=5, C=2), "LOWEST") == "A = C > B"
    assert run.ordering(dict(A=2, B=5, C=2), "HIGHEST") == "B > A = C"
    hold = {(GARCH, CLEAN, arm): np.full((6, 2), -1) for arm in run.ARMS}
    hold[GARCH, CLEAN, "C02_IDENTITY"][:3, 0] = 70
    rows = run.ordering_rows("HOLD", hold)
    assert [row["scope"] for row in rows] == list(run.SCOPES) * 3
    assert rows[0]["ordering"] == "C02_DIAGONAL = C02_FULL > C02_IDENTITY"
    assert rows[1]["ordering"] == "C02_IDENTITY = C02_DIAGONAL = C02_FULL"
    assert not any(row["same_order_in_both_scopes"] for row in rows)


def test_profile_is_dev_only_and_final_roles_open_in_order(study):
    """The profile draws DEV alone; CALIBRATION precedes HOLD and every HOLD table precedes ALT."""
    probed, drawn, _, tables, record = study
    assert probed == ["DEV_NULL", "DEV_ALT", "PROFILE SAVED"]
    assert drawn == [
        "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "HOLD_SCOPE SAVED", "HOLD_ORDERING SAVED", "ALT",
        "ALT SAVED", "ALT_SCOPE SAVED", "ALT_ORDERING SAVED", "COST SAVED"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=12, CALIBRATION=72, HOLD=72, HOLD_SCOPE=36, HOLD_ORDERING=24, ALT=72, ALT_SCOPE=108, ALT_ORDERING=72,
        COST=12)
    plan = tables["PROFILE"].groupby("planned_role")[["planned_bases", "planned_paths"]].first()
    assert plan.loc["CAL"].tolist() == [20, 20] and plan.loc["ALT"].tolist() == [3, 6]
    assert record["invocation"]["mode"] == "final" and record["sizes"] == COUNTS


def test_final_tables_report_both_scopes_and_the_j_reading(study):
    """Counts fill their denominators, BROAD never adds an alarm and J is a Gaussian reference on GARCH-t7."""
    hold, alt, scope = (study[3][name] for name in ("HOLD", "ALT", "HOLD_SCOPE"))
    counts = ["count_early", "count_useful", "count_late", "count_absent"]
    assert (hold[counts].sum(axis=1) == 3).all() and (alt[counts].sum(axis=1) == 6).all()
    assert (scope["broad_total"] <= scope["known_family_total"]).all()
    assert (scope["broad_cutoff"] >= scope["known_family_cutoff"]).all()
    assert dict(zip(alt["background"], alt["j_meaning"])) == {
        GAUSSIAN: "EXACT_GAUSSIAN_KL", GARCH: "GAUSSIAN_REFERENCE_ONLY"}
    np.testing.assert_allclose(alt.loc[alt["stratum"] == CLEAN, "j_true_scale_mean"], STRONG_J, rtol=1e-9)


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(counts=dict(COUNTS, HOLD=4)), dict(seconds="1e-9"), dict(seconds="nan"),
    dict(seed=SEED + 1)])
def test_the_gate_refuses_an_unapproved_final_run(study, tmp_path, monkeypatch, change):
    """Another digest, size, seed or budget ends before any draw or directory."""
    def forbidden(*_):
        raise AssertionError("a role was drawn")

    change = dict(change)
    for name, value in dict(SEED=change.pop("seed", SEED), PROBE_BATCHES=1, latent_paths=forbidden).items():
        monkeypatch.setattr(run, name, value)
    with pytest.raises(SystemExit):
        run.main(final_arguments(study[2], tmp_path / "refused", **change))
    assert not (tmp_path / "refused").exists()


def test_the_frozen_plan_has_fresh_separate_keys():
    """The pilot seed, sizes and levels are fixed, and no role root repeats or occurs under an earlier IA seed."""
    record = run.design(run.SEED, run.SIZES)
    assert (run.SEED, dict(run.SIZES)) == (2026122714, dict(CAL=512, HOLD=1024, ALT=128))
    assert run.LEVELS == (0.01, 0.025, 0.05) and tuple(run.ARMS.values()) == METRICS
    assert [run.planned_batches(role, n) for role, n in run.SIZES.items()] == [32, 64, 16]
    roots = {root for group in record["keys"]["roots"].values() for root in group.values()}
    seeds = (i01.SEED, i01.DIAGONAL_SEED, i01.SELECTED_SEED, previous.SEED)
    others = {
        str(root_seed(seed, K20, role, stream)) for seed, role, stream in product(seeds, run.KEY_ROLES, STREAMS)}
    assert record["keys"]["all_roots_distinct"] and not roots & others
    assert record["size_profile"] == "PRESPECIFIED"

"""L05 synthesis and curves on small L03-shaped tables built from the declared row keys."""
import json

import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l05 as l05
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL, Unit
from experiments.masked_night_data import ALT, HOLD, LINEAR_SHARED, NONLINEAR_SHARED
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_monitor import LOSS_CAP
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA
from jepadrift.pipelines import save_fair_csv

FAILED, PREALARMS = "INCOMPLETE_NONFINITE", 3
HITS = {(101, 0): 8, (101, 1): 16, (102, 0): 32}
UNBALANCED = [(*unit, LINEAR_SHARED) for unit in HITS]
PILOT = [(101, 0, cell) for cell in PROTOCOL.cells]


def _values(arm, key, alpha, sizes):
    """Counts and metric values of one synthetic arm; only JEPA recall depends on the unit."""
    level, cell = PROTOCOL.alphas.index(alpha), PROTOCOL.cells.index(key[2])
    hold = 2 + level + 5 * cell + (arm != JEPA)
    useful = (HITS[key[:2]] if arm == JEPA else 4) + level
    return {"hold": hold, "useful": useful, r0.ALARM: hold / sizes["n_hold"],
            r0.USEFUL: useful / sizes["n_alt"], r0.PREALARM: PREALARMS / sizes["n_alt"],
            r0.LOSS: LOSS_CAP * (1.0 - useful / (2 * sizes["n_alt"]))}


def _fill(row, key, sizes, failed):
    """Measurements of one producer row, empty where the failed arm is involved."""
    arm, paired = row["arm"], row["record"] == l05.CONTRAST
    if row.get("role") not in (HOLD, ALT):
        return {"status": FAILED if arm == failed else r0.COMPLETE, "dim": l05.SIDES[arm]["dim"]}
    names = {"": arm, "reference_": row["reference_arm"]} if paired else {"": arm}
    values = {name: _values(name, key, row["alpha"], sizes) for name in names.values()}
    fields = {}
    for prefix, name in names.items():
        if name != failed:
            fields.update({f"{prefix}hold_n_alarm": values[name]["hold"],
                           f"{prefix}hold_n_base": sizes["n_hold"], f"{prefix}hold_n_invalid": 0,
                           f"{prefix}hold_risk": values[name][r0.ALARM]})
    if failed in values:
        return {**fields, "status": r0.PAIR_UNUSABLE if paired else FAILED}
    if paired:
        delta = values[arm][row["metric"]] - values[row["reference_arm"]][row["metric"]]
        return {**fields, "status": r0.COMPLETE, "delta": delta, "se": 0.01, "lo95": delta - 0.02,
                "hi95": delta + 0.02, "interval": "WALD", "n_pairs": sizes["n_alt"]}
    n, useful = sizes["n_alt"], values[arm]["useful"]
    return {**fields, "status": r0.COMPLETE, "n_base": n, "n_invalid": 0, "n_late": 0,
            "n_alarm": useful + PREALARMS, "n_prealarm": PREALARMS, "n_useful": useful,
            "n_no_alarm": n - useful - PREALARMS, "useful_recall": values[arm][r0.USEFUL],
            "prealarm_rate": values[arm][r0.PREALARM], "mean_loss": values[arm][r0.LOSS]}


def _table(key, failed=None):
    """L03-shaped table of one (world_id, init_id, cell) with at most one failed arm."""
    screen = l03.screen_for(Unit(*key[:2]))
    recipe = json.dumps(e0.recipe_payload(screen.profile), sort_keys=True)
    sizes = {name: getattr(screen, name) for name in ("n_norm", "n_cal", "n_hold", "n_alt")}
    identity = {**dict.fromkeys(l05.SHARED, "digest"), **l05.LABELS, **sizes,
                **dict(zip(l05.RUN_KEY, key)), "profile": screen.profile.name,
                "seed": PROTOCOL.seed, "recipe_sha256": e0._sha256(recipe.encode())}
    rows = [{"record": record, **dict(zip(names, values))} for record, names in l05.KEYS.items()
            for values in l05.SCHEMA.expected[record]]
    return pd.DataFrame([{**identity, **row, **_fill(row, key, sizes, failed)} for row in rows],
                        columns=list(l03.COLUMNS))


def _synthesize(directory, keys, failed=None):
    """Source paths, output directory and the three published tables."""
    paths = []
    for number, key in enumerate(keys):
        paths.append(directory / f"run{number}.csv")
        save_fair_csv(_table(key, (failed or {}).get(key)), paths[-1])
    output = directory / "out"
    command = ["synthesize", "--l03", *map(str, paths), "--output-dir", str(output)]
    assert l05.main(command) == 0
    return (paths, output, *(pd.read_csv(output / name, float_precision="round_trip")
                             for name in (l05.POINTS, l05.CONTRASTS, l05.SYNTHESIS)))


def _pick(table, **values):
    for name, value in values.items():
        table = table[table[name] == value]
    return table


def test_worlds_weigh_equally_over_unbalanced_initializations(tmp_path):
    _, _, points, _, synthesis = _synthesize(tmp_path, UNBALANCED)
    assert set(points["core_coverage"]) == {l05.PARTIAL_CORE}
    jepa = _pick(synthesis, cell=LINEAR_SHARED, alpha=0.01, arm=JEPA)
    low, high = (8 + 16) / 2 / 64, 32 / 64
    for record, name, offset, n in ((l05.ARM, "useful_recall", 0.0, 16),
                                    (l05.CONTRAST, "useful_delta", 4 / 64, 32)):
        rows = _pick(jepa, record=record)
        assert len(rows) == n and set(rows["evidence"]) == {l05.PARTIAL_CORE}
        for column, value in ((name, (low + high) / 2), (f"{name}_world_min", low),
                              (f"{name}_world_max", high)):
            assert rows[column].tolist() == pytest.approx([value - offset] * n)
        assert set(zip(rows["n_worlds"], rows["n_init_pairs"])) == {(2, 3)}
        assert set(rows["units_used"]) == {"101:0 101:1 102:0"}
    absent = _pick(synthesis, cell=NONLINEAR_SHARED)
    assert len(absent) == len(synthesis) / 2 and set(absent["evidence"]) == {l05.UNAVAILABLE}
    assert absent[["useful_recall", "useful_delta"]].isna().all(axis=None)


def test_cells_alphas_and_unit_contrasts_are_preserved(tmp_path):
    paths, _, points, contrasts, synthesis = _synthesize(tmp_path, PILOT)
    assert (len(points), len(contrasts), len(synthesis)) == (672, 624, 864)
    assert set(points["scenario"]) == set(l05.SCENARIOS) == set(synthesis["scenario"])
    assert not points.duplicated(["scenario", "alpha", "arm"]).any()
    assert set(points["alpha"]) == set(PROTOCOL.alphas)
    for cell, count in zip(PROTOCOL.cells, (2, 7)):
        rows = _pick(points, cell=cell, arm=JEPA, alpha=0.01)
        assert set(rows["hold_risk"]) == {count / 256}
    assert set(_pick(points, dim_matched=False)["arm"]) == {RAW}
    assert set(synthesis["core_coverage"]) == set(synthesis["evidence"]) == {l05.PILOT_DESCRIPTIVE}
    tables = {path.name: pd.read_csv(path, float_precision="round_trip") for path in paths}
    names = ["metric", "delta", "se", "lo95", "hi95", "n_pairs", "hold_risk", "reference_hold_risk"]
    for row in contrasts.to_dict("records"):
        source = tables[row["source_file"]].iloc[row["source_line"] - 2]
        assert [row[name] for name in names] == source[names].tolist()
    assert set(points["source_sha256"]) == {e0._sha256(path.read_bytes()) for path in paths}


def test_failed_arm_is_kept_and_only_its_own_pairs_are_lost(tmp_path):
    failed = {(101, 1, LINEAR_SHARED): RECONSTRUCTION}
    _, _, points, contrasts, synthesis = _synthesize(tmp_path, UNBALANCED, failed)
    lost = _pick(points, init_id=1, arm=RECONSTRUCTION)
    assert len(lost) == 48 and not lost["usable"].any() and set(lost["reason"]) == {FAILED}
    assert lost[["hold_risk", "useful_recall", "mean_loss"]].isna().all(axis=None)
    pairs = _pick(contrasts, init_id=1, reference_arm=RECONSTRUCTION)
    assert set(pairs["status"]) == {r0.PAIR_UNUSABLE} and pairs["hold_risk"].notna().all()
    rows = _pick(synthesis, record=l05.CONTRAST, cell=LINEAR_SHARED, alpha=0.01)
    for reference, n, value in ((RECONSTRUCTION, 2, (8 + 32) / 2 - 4),
                                (SHUFFLED_JEPA, 3, (12 + 32) / 2 - 4)):
        part = _pick(rows, reference_arm=reference)
        assert len(part) == 16 and set(part["n_init_pairs"]) == {n}
        assert part["useful_delta"].tolist() == pytest.approx([value / 64] * len(part))
    part = _pick(rows, reference_arm=RECONSTRUCTION)
    assert part["units_unavailable"].str.contains(f"101:1={r0.PAIR_UNUSABLE}").all()


@pytest.mark.parametrize("edit, match", [
    (lambda table: table.assign(scope=l03.SMOKE_ONLY), "scope"),
    (lambda table: table.assign(scope=l03.PILOT_MECHANISTIC), "scope"),
    (lambda table: table.reindex(columns=list(l03.L04_COLUMNS)), "columns"),
    (lambda table: table.assign(world_id=PROTOCOL.smoke_world_id), "world_id must"),
    (lambda table: table.assign(cell="OTHER"), "unknown cell"),
    (lambda table: table.assign(recipe_sha256="other"), "recipe_sha256"),
    (lambda table: table.assign(dim=8), "dimensions"),
    (lambda table: table.iloc[1:], "row keys"),
    (lambda table: pd.concat([table, table.iloc[-1:]]), "row keys")])
def test_tables_outside_the_primary_core_are_refused(tmp_path, edit, match):
    path = tmp_path / "run.csv"
    save_fair_csv(edit(_table(PILOT[0])), path)
    with pytest.raises(ValueError, match=match):
        l05.publish_synthesis([path], tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_repeated_runs_and_unmatched_draws_are_refused(tmp_path):
    first, repeated, other = (tmp_path / f"{name}.csv" for name in ("a", "b", "c"))
    save_fair_csv(_table(UNBALANCED[0]), first)
    save_fair_csv(_table(UNBALANCED[0]).assign(device="cuda"), repeated)
    save_fair_csv(_table(UNBALANCED[1]).assign(pretrain_sha256="other"), other)
    for path, match in ((repeated, "repeats the run"), (other, "observed other rows")):
        with pytest.raises(ValueError, match=match):
            l05.load_runs([first, path])


def test_curves_show_every_measured_alpha_of_the_named_scenarios(tmp_path):
    _, output, *_ = _synthesize(tmp_path, PILOT, {PILOT[0]: PCA})
    source, target = output / l05.POINTS, tmp_path / "plot"
    scenario = next(iter(l05.SCENARIOS))
    command = ["plot", "--points", str(source), "--scenario", scenario, "--output-dir"]
    assert l05.main([*command, str(target)]) == 0
    assert (target / "curves.png").read_bytes().startswith(b"\x89PNG")
    assert (target / "curves.pdf").read_bytes().startswith(b"%PDF")
    points, _ = l05.read_points(source)
    ax = l05.draw_curves(points, [scenario]).axes[0]
    drawn = {int(line.get_gid().split(":")[0]): line for line in ax.lines if line.get_gid()}
    shown = _pick(points, scenario=scenario, usable=True)
    assert set(drawn) == set(shown.index) and len(drawn) == 6 * len(PROTOCOL.alphas)
    for index, line in drawn.items():
        row = shown.loc[index]
        found = line.get_xdata()[0], line.get_ydata()[0]
        assert found == (row["hold_risk"], row["useful_recall"])
        assert (line.get_markeredgecolor() == "black") == (row["arm"] == RAW)
    text = " ".join(item.get_text() for item in ax.texts)
    assert f"{FAILED}: PCA init 0" in text and f"init 1: {l05.NOT_SUPPLIED}" in text
    with pytest.raises(ValueError, match="no points"):
        l05.plot_curves(source, ["OTHER"], tmp_path / "unknown")
    with pytest.raises(FileExistsError):
        l05.main([*command, str(target)])

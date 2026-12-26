"""L25 evidence matrix and figures on a fabricated tree built from the declared row keys."""
import json
import math
from itertools import product

import pandas as pd
import pytest

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l05 as l05
from experiments import dec26_l4_l11 as l11
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_l25 as l25
from experiments import dec26_l4_temp as temp
from experiments import masked_night_checkpoint_ablation as ck1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CLEAN, COVARIANCE, HOLD, MEAN, PRIVATE_SCALE_X2
from experiments.masked_night_linear import PCA
from experiments.masked_night_monitor import LOSS_CAP, MEAN_BANK, SECOND_MOMENT_BANK
from experiments.masked_night_reconstruction import RECONSTRUCTION, SHUFFLED_JEPA
from jepadrift.pipelines import save_fair_csv

FAILED, N_HOLD, N_ALT = "CAL_INVALID", 64, 32
INCREASE, DECREASE = 20.1, -10.3
SETTING = {"bank": SECOND_MOMENT_BANK, "alpha": 0.05, "role": ALT, "target_kind": COVARIANCE,
           "kl_alt_null": math.log(1.25), "stratum": PRIVATE_SCALE_X2}
OTHERS = ({"alpha": 0.01}, {"kl_alt_null": 0.05}, {"stratum": CLEAN}, {"bank": MEAN_BANK},
          {"target_kind": MEAN}, {"role": HOLD})


def _hold(number, prefix=""):
    """HOLD fields of one side, whose counts include both endpoints."""
    count = (0, 3, 5, N_HOLD)[number % 4]
    return {f"{prefix}hold_n_base": N_HOLD, f"{prefix}hold_n_alarm": count,
            f"{prefix}hold_n_invalid": 0, f"{prefix}hold_risk": count / N_HOLD}


def _measured(row, number):
    """Measurements of one complete ARM or CONTRAST row."""
    fields = {"status": r0.COMPLETE, **_hold(number)}
    if row["record"] == l25.CONTRAST:
        delta = INCREASE if row.get("reference_checkpoint") == ck1.SELECTED else DECREASE
        return {**fields, **_hold(number + 1, "reference_"), "n_pairs": N_ALT, "delta": delta,
                "se": 0.5, "lo95": delta - 1.0, "hi95": delta + 1.0, "interval": "WALD"}
    fields.update(n_invalid=0, n_base=N_HOLD, n_alarm=fields["hold_n_alarm"])
    if row["role"] == ALT:
        useful = number % (N_ALT + 1)
        fields.update(
            n_base=N_ALT, n_alarm=useful, n_useful=useful, useful_recall=useful / N_ALT,
            n_prealarm=0, prealarm_rate=0.0, mean_loss=LOSS_CAP * (1.0 - useful / (2 * N_ALT)))
    return fields


def _core(row, unavailable):
    """L05 values of one synthesis row with a range over worlds."""
    fields = l05.SCENARIOS[row["scenario"]]
    if unavailable:
        return {**fields, "evidence": l05.UNAVAILABLE}
    names = l05.ARM_VALUES if row["record"] == l25.ARM else l05.PAIR_VALUES
    ranges = {"": 0.5, "_world_min": 0.25, "_world_max": 0.75}
    return {**fields, "evidence": l05.FULL_CORE, **{
        f"{name}{suffix}": value for name in names for suffix, value in ranges.items()}}


def _ck1_keys():
    """Every CK1 arm and contrast in the declared setting, after six settings to leave out."""
    for setting in (*({**SETTING, **other} for other in OTHERS), SETTING):
        for side in dict.fromkeys(side for pair in ck1.PAIRS for side in pair):
            yield {"record": l25.ARM, "checkpoint": side[0], "arm": side[1], **setting}
        for (left, right), metric in product(ck1.PAIRS, r0.METRICS[ALT]):
            yield {"record": l25.CONTRAST, "checkpoint": left[0], "arm": left[1],
                   "reference_checkpoint": right[0], "reference_arm": right[1],
                   "metric": metric, **setting}


def _table(spec):
    """Fabricated table of one source with the columns of its producer."""
    keys = _ck1_keys() if spec.group == l25.CK1 else (
        {"record": record, **dict(zip(names, key))} for record, names in spec.keys.items()
        for key in spec.expected[record])
    rows = []
    for number, row in enumerate(keys):
        if spec.group == l25.CORE:
            fields = _core(row, number == 0)
        elif spec.group == l25.LABELS:
            fields = {**dict.fromkeys(l11.MEASURES, 0.5), "status": r0.COMPLETE}
        else:
            fields = _measured(row, number)
        rows.append({**spec.fixed, **row, **fields})
    return pd.DataFrame(rows, columns=list(spec.columns))


def _withhold(table):
    """Withdraw the measurements of one L4-TEMP rule and view on the AR source."""
    lost = ((table["record"] == l25.ARM) & (table["arm"] == PCA)
            & (table["rule"] == temp.NORM_CAL) & (table["condition"] == l18.AR))
    table.loc[lost, "status"] = FAILED
    table.loc[lost, ["hold_risk", "useful_recall", "prealarm_rate", "mean_loss"]] = math.nan
    return table


def _write(root, group, edit):
    """Write all seven sources below root, with one source group edited."""
    for spec in l25.SOURCES:
        path = root / spec.path
        path.parent.mkdir(parents=True, exist_ok=True)
        table = _table(spec)
        save_fair_csv(edit(table) if spec.group == group else table, path)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    root = tmp_path_factory.mktemp("l25")
    output = root / "out"
    _write(root, l25.TEMP, _withhold)
    assert l25.main(["--root", str(root), "--output-dir", str(output)]) == 0
    return root, output, l25.read_evidence(output / l25.EVIDENCE)


def _rows(published, group, **values):
    return l25._pick(published[2], source_group=group, **values)


def test_ck1_keeps_only_the_declared_rows_and_the_negative_gate(published):
    rows = _rows(published, l25.CK1)
    assert len(rows) == 10 and set(rows["cell"]) == set(e0.CELLS)
    for name, value in SETTING.items():
        assert set(rows[name]) == {value}
    for _, part in rows.groupby("cell"):
        arms, pairs = (l25._pick(part, record=record) for record in (l25.ARM, l25.CONTRAST))
        assert set(zip(arms["checkpoint"], arms["arm"])) == {l25.FINAL_JEPA, *l25.CK1_REFERENCES}
        assert set(zip(pairs["checkpoint"], pairs["arm"])) == {l25.FINAL_JEPA}
        assert set(pairs["metric"]) == {r0.LOSS}
        assert dict(zip(pairs["reference_checkpoint"], pairs["delta"])) == {
            ck1.SELECTED: INCREASE, ck1.FINAL_EPOCH: DECREASE}
    assert set(rows["confirmation_gate"]) == {"NOT_MET"}
    assert set(rows["annotated_readout"]) == {"MEAN"}
    assert set(rows["evidence_status"]) == {"WORLD_0_POST_HOC_DIAGNOSTIC"}


def test_core_rows_keep_cells_controls_and_ranges(published):
    rows = _rows(published, l25.CORE)
    spec = next(spec for spec in l25.SOURCES if spec.group == l25.CORE)
    assert rows["record"].value_counts().to_dict() == {
        record: len(keys) for record, keys in spec.expected.items()}
    assert set(rows["cell"]) == set(e0.CELLS) and set(rows["arm"]) == set(l05.SIDES)
    pairs = l25._pick(rows, record=l25.CONTRAST)
    assert set(pairs["reference_arm"]) == {RECONSTRUCTION, SHUFFLED_JEPA}
    assert set(pairs["loss_delta_world_min"]) == {0.25}
    assert set(pairs["loss_delta_world_max"]) == {0.75}
    assert rows[["lo95", "hi95", "se", "checkpoint"]].isna().all(axis=None)
    lost = l25._pick(rows, evidence=l05.UNAVAILABLE)
    assert len(lost) == 1 and lost[list(l05.ARM_VALUES)].isna().all(axis=None)
    assert dict(zip(rows["arm"], rows["checkpoint_protocol"])) == {
        arm: ck1.FINAL_EPOCH if arm in l25.TRAINED else "NOT_APPLICABLE" for arm in l05.SIDES}


def test_roles_and_access_stay_apart(published):
    heads = _rows(published, l25.LABELS, record=l11.HEAD)
    assert set(heads["access"]) == {l11.HEAD_ACCESS}
    assert set(heads["train_labels"]) == set(l11.PRIMARY.budgets)
    assert (heads[list(l11.MEASURES)] == 0.5).all(axis=None)
    bayes = _rows(published, l25.LABELS, record=l11.BAYES_RISK)
    assert dict(zip(bayes["access"], bayes["access_class"])) == {
        l11.OBSERVED_X: "OBSERVED_X_BAYES_KNOWN_GENERATOR",
        l11.PRIVILEGED_LATENT: "TRUE_LATENT_KNOWN_GENERATOR"}
    regret = _rows(published, l25.LABELS, record=l11.PAIRED_REGRET)
    assert set(zip(regret["access"], regret["truth_access"])) == {
        (l11.OBSERVED_X, l11.PRIVILEGED_LATENT)}
    filters = _rows(published, l25.INNOV)
    oracle = filters["access_class"] == l25.KNOWN_AR
    assert oracle.any() and (oracle == (filters["filter"] == innov.RAW_ORACLE)).all()
    assert set(_rows(published, l25.TEMP)["rule"]) == set(temp.RULES)
    for group in (l25.RISK, l25.TEMP, l25.INNOV):
        assert set(_rows(published, group)["role"]) == {HOLD, ALT}


def test_every_row_leads_back_to_its_source_line(published):
    root, _, evidence = published
    assert not evidence.duplicated(["source_path", "source_line"]).any()
    for spec in l25.SOURCES:
        path = root / spec.path
        table = pd.read_csv(path, float_precision="round_trip", low_memory=False)
        part = l25._pick(evidence, source_path=spec.path)
        assert set(part["source_sha256"]) == {e0._sha256(path.read_bytes())}
        assert len(part) == sum(map(len, spec.expected.values()))
        source = table.iloc[part["source_line"].to_numpy() - 2][spec.names]
        for left, right in zip(part[spec.names].to_dict("records"), source.to_dict("records")):
            assert all((pd.isna(left[name]) and pd.isna(right[name])) or left[name] == right[name]
                       for name in spec.names)


def test_figures_show_every_measured_row_and_count_the_rest(published):
    root, output, evidence = published
    names = {f"{name}.{kind}" for name, kind in product(l25.FIGURES, ("png", "pdf"))}
    assert {path.name for path in output.iterdir()} == {*names, l25.EVIDENCE, "metadata.json"}
    panels = json.loads((output / "metadata.json").read_text())["panels"]
    attained = []
    for name, draw in l25.FIGURES.items():
        assert (output / f"{name}.png").read_bytes().startswith(b"\x89PNG")
        assert (output / f"{name}.pdf").read_bytes().startswith(b"%PDF")
        fig, counts = draw(evidence)
        assert counts == panels[name]
        drawn = [line for ax in fig.axes for line in ax.lines if line.get_gid()]
        omitted = sum(sum(panel["omitted"].values()) for panel in counts.values())
        assert len(drawn) == sum(panel["rows"] for panel in counts.values()) - omitted
        assert omitted == (name == l25.TEMP_INNOV)
        for line in drawn:
            row = evidence.iloc[int(line.get_gid().split(":")[1]) - 2]
            if row["record"] == l25.CONTRAST:
                assert line.get_ydata()[0] == row["delta"]
            else:
                attained.append(row["hold_risk"])
                assert (line.get_xdata()[0], line.get_ydata()[0]) == (attained[-1], row["mean_loss"])
    assert {0.0, 1.0} <= set(attained)
    text = " ".join(item.get_text() for item in fig.axes[0].texts)
    assert "omitted 1 of 12" in text and FAILED in text
    with pytest.raises(FileExistsError):
        l25.main(["--root", str(root), "--output-dir", str(output)])


@pytest.mark.parametrize("group, edit, match", [
    (l25.TEMP, lambda table: table.drop(columns="mean_loss"), "missing"),
    (l25.TEMP, lambda table: pd.concat([table, table[["record"]]], axis=1), "repeated"),
    (l25.CK1, lambda table: pd.concat([table, table]), "row keys"),
    (l25.CORE, lambda table: table.iloc[1:], "row keys"),
    (l25.LABELS, lambda table: table.assign(truth_access=l11.OBSERVED_X), "row keys"),
    (l25.RISK, lambda table: table.assign(scope=l03.SMOKE_ONLY), "scope"),
    (l25.RISK, lambda table: table.assign(hold_risk=1.5), "out of range"),
    (l25.RISK, lambda table: table.assign(mean_loss="high"), "not numeric"),
    (l25.INNOV, lambda table: table.assign(mean_loss=table["mean_loss"] * math.inf), "infinite"),
    (l25.INNOV, lambda table: table.assign(mean_loss=math.nan), "no measurements"),
    (l25.CK1, lambda table: table.assign(delta=-1.0, lo95=-2.0, hi95=0.0), "contradicts")])
def test_malformed_sources_publish_nothing(tmp_path, group, edit, match):
    _write(tmp_path, group, edit)
    with pytest.raises(ValueError, match=match):
        l25.publish(tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()

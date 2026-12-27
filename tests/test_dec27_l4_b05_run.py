"""Reduced end-to-end B05 pilot checks; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b05 as b05
from experiments import dec27_l4_b05_run as run
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

SIZES = {d0.NORM: 4, d0.CAL: 40, d0.HOLD: 6, d0.ALT: 4}
WORLD, COMMIT, LOAD = d0.make_world(e0.SEED, 101), "0123456789" * 4, b01.load_arrays
PLACE, PCA, BANK = ["view", "arm", "condition", "alpha"], risk.PCA, monitor.SECOND_MOMENT_BANK
# Directories that B01 writes just before each stage, and the arrays that the stage opens.
WRITTEN = {"seal": ["norm", *b03.PAIRS[d0.CAL]], "hold": list(b03.PAIRS[d0.HOLD]),
           "alt": list(run.CHANGED)}
OPENED = {"seal": WRITTEN["seal"], "hold": ["norm", *WRITTEN["hold"]],
          "alt": ["norm", *WRITTEN["alt"]]}
# Change, whether its digest is renewed, and the arrays opened before the refusal.
SEALS = {
    "seal sha256": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), False, []),
    "composite": (lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9), True, []),
    "seal target_sha256": (lambda seal: seal["design"].update(target_sha256="other"), True, []),
    "seal cutoffs": (lambda seal: seal["cuts"].pop(), True, []),
    "sealed transforms": (lambda seal: seal["transforms"]["JEPA"]["arms"]["FULL_LIFT"].update(
        lift_transform_sha256="other"), True, ["norm"])}
TABLES = {
    "seal": lambda table: table.assign(seal_sha256="f" * 64),
    "arms": lambda table: table.iloc[1:],
    "contrasts": lambda table: table.iloc[:-1],
    "status": lambda table: table.assign(status=risk.WITHHELD),
    "finite risks": lambda table: table.assign(hold_risk_base_any=np.nan)}
CACHES = {
    "alt-cov-x2 role": lambda found: found.update(role=d0.HOLD),
    "alt-cov-x2 stratum": lambda found: found.update(stratum=d0.CLEAN),
    "alt-cov-x2 target": lambda found: found.update(target=d0.MEAN),
    "alt-cov-x2 target_sha256": lambda found: found.update(target_sha256="other"),
    "alt-cov-x2 kl_alt_null": lambda found: found.update(kl_alt_null=0.05),
    "alt-cov-x2 base_range": lambda found: found.update(base_range=[0, 4]),
    "alt-cov-x2 signs": lambda found: found.update(signs=[-1, 1]),
    "alt-cov-x2 shape": lambda found: found.update(shape=[4, 2, 375, 7]),
    "alt-cov-x2 source": lambda found: found["source"].update(manifest_sha256="other"),
    "alt-cov-x2 views": lambda found: found["views"][PCA].update(state_sha256="other"),
    "alt-cov-x2 view order": lambda found: found.update(views=dict(reversed(found["views"].items()))),
    "alt-cov-x2 complete digests": lambda found: found["views"][PCA].pop("codes_sha256"),
    "ALT pair prefix_sha256": lambda found: found.update(prefix_sha256="other"),
    f"ALT pair {PCA} prefix_codes_sha256":
        lambda found: found["views"][PCA].update(prefix_codes_sha256="other")}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views():
    """Four distinct toy views with the fields that B01 checks."""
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


def argv(caches, out, stage):
    """Command line of one stage with its files in out."""
    name = "seal.json" if stage == "seal" else f"{stage}.csv"
    found = [stage, "--cache-root", str(caches), "--output", str(out / name)]
    if stage != "seal":
        found += ["--seal", str(out / "seal.json")]
    if stage == "alt":
        found += ["--hold-table", str(out / "hold.csv")]
    return found


def record(patch):
    """List that receives the name of every cache directory whose arrays are opened."""
    names = []
    patch.setattr(b01, "load_arrays", lambda path: names.append(path.name) or LOAD(path))
    return names


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(caches, files, opened arrays) of a study whose caches are written stage by stage."""
    caches, out, opened = tmp_path_factory.mktemp("caches"), tmp_path_factory.mktemp("out"), {}
    with pytest.MonkeyPatch.context() as patch:
        for name, count in SIZES.items():
            patch.setitem(b01.KEYS, name, b01.KEYS[name]._replace(n_base=count))
        for stage, names in WRITTEN.items():
            for name in names:
                cohort = {**run.COHORTS, **run.CHANGED}[name]
                b01.write_cohort(
                    toy_views(), cohort, caches / name, world=WORLD, code_commit=COMMIT)
            with pytest.MonkeyPatch.context() as inner:
                opened[stage] = record(inner)
                assert run.main(argv(caches, out, stage)) == 0
        yield caches, out, opened


def by_place(table):
    """{(view, arm, condition, alpha): row} of a table with one row per place."""
    return {tuple(getattr(row, name) for name in PLACE): row for row in table.itertuples()}


def direct(caches, arm, names):
    """(base, sign, tick) JEPA scores of several cohorts, all paths of a cohort at once."""
    norm = np.array(LOAD(caches / "norm")["JEPA"]).reshape(-1, 8)
    fits = b05.fit_lifts(norm, role=d0.NORM)
    return [b05.score(arm, fits, np.array(LOAD(caches / name)["JEPA"])).reshape(-1, 2, 375)
            for name in names]


def test_three_stages_agree_with_a_direct_computation(study):
    """Paired rank cutoffs, HOLD risks, ALT outcomes and lift contrasts of one view."""
    caches, out, opened = study
    assert opened == OPENED
    seal = json.loads((out / "seal.json").read_text())
    hold, alt = (pd.read_csv(out / f"{name}.csv", float_precision="round_trip")
                 for name in ("hold", "alt"))
    assert (len(hold), len(alt)) == (112, 144)
    for table in (hold, alt):
        assert list(table) == list(run.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
        assert set(table["seal_sha256"]) == {seal["seal_sha256"]}
    assert set(alt["target"]) == {d0.COVARIANCE} and set(alt["kl_alt_null"]) == {run.KL}
    cuts = {(row["view"], row["arm"], row["cut"]["alpha"]): row for row in seal["cuts"]}
    risks, changes = (by_place(table[table["record"] == r0.ARM]) for table in (hold, alt))
    losses = {}
    for arm in run.ARMS:
        cal, null, changed = (direct(caches, arm, names) for names in (
            b03.PAIRS[d0.CAL], b03.PAIRS[d0.HOLD], run.CHANGED))
        for alpha, rank in zip(run.ALPHAS, (2, 1)):
            row = cuts["JEPA", arm, alpha]
            cut, parts = row["cut"], [
                np.sort(scores.max(axis=(1, 2)))[40 - rank] for scores in cal]
            assert cut["stratum_boundaries"] == dict(zip(b01.STRATA, parts))
            assert (row["rank"], cut["rank_level"], cut["boundary"]) == (
                rank, rank / 41, max(parts))
            for stratum, before, after in zip(b01.STRATA, null, changed):
                key = "JEPA", arm, stratum, alpha
                alarm, crossed = ((scores > cut["boundary"]) for scores in (before, after))
                alarm = alarm.any(axis=2)
                expected = alarm.mean(), alarm.any(axis=1).mean()
                for found in (risks[key], changes[key]):
                    attained = found.hold_risk_sign_mean, found.hold_risk_base_any
                    assert attained == pytest.approx(expected)
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                useful = (first >= 126) & (first <= 250)
                losses[key] = np.where(useful, first - 125, 125).mean(axis=1)
                assert changes[key].mean_loss == pytest.approx(losses[key].mean())
                assert changes[key].useful_recall == pytest.approx(useful.mean())
                assert changes[key].n_prealarm_pos == ((first > 0) & (first < 126))[:, 0].sum()
    for key, row in by_place(alt[alt["metric"] == r0.LOSS]).items():
        other = key[0], BANK, *key[2:]
        assert row.reference_arm == BANK and row.n_pairs == 4
        assert row.hold_risk_base_any == risks[key].hold_risk_base_any
        assert row.reference_hold_risk_base_any == risks[other].hold_risk_base_any
        if key[0] == "JEPA":
            assert row.delta == pytest.approx((losses[key] - losses[other]).mean())
    for stage in WRITTEN:
        with pytest.raises(FileExistsError):
            run.main(argv(caches, out, stage))


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_hold_array(study, tmp_path, monkeypatch, message):
    """Another content, choice, cutoff or map is refused on the seal and NORM alone."""
    (caches, out, _), (change, renewed, expected) = study, SEALS[message]
    seal = json.loads((out / "seal.json").read_text())
    change(seal)
    if renewed:
        del seal["seal_sha256"]
        seal["seal_sha256"] = risk._json_sha256(seal)
    (tmp_path / "seal.json").write_text(json.dumps(seal))
    opened = record(monkeypatch)
    with pytest.raises(ValueError, match=f"{message} is"):
        run.main(argv(caches, tmp_path, "hold"))
    assert opened == expected and not (tmp_path / "hold.csv").exists()


@pytest.mark.parametrize("message", TABLES)
def test_alt_needs_the_complete_finite_hold_table(study, tmp_path, monkeypatch, message):
    """A missing, foreign, incomplete or nonfinite HOLD table is refused before any array."""
    caches, out, _ = study
    shutil.copy(out / "seal.json", tmp_path / "seal.json")
    opened = record(monkeypatch)
    with pytest.raises(FileNotFoundError):
        run.main(argv(caches, tmp_path, "alt"))
    table = pd.read_csv(out / "hold.csv", float_precision="round_trip")
    TABLES[message](table).to_csv(tmp_path / "hold.csv", index=False)
    with pytest.raises(ValueError, match=f"HOLD table {message} is"):
        run.main(argv(caches, tmp_path, "alt"))
    assert not opened and not (tmp_path / "alt.csv").exists()


@pytest.mark.parametrize("message", CACHES)
def test_a_foreign_covariance_cache_opens_no_array(study, tmp_path, monkeypatch, message):
    """Another role, target, layout, lineage or prefix is refused on the manifests alone."""
    caches, out, _ = study
    for name in OPENED["alt"]:
        (tmp_path / name).mkdir()
        shutil.copy(caches / name / b01.READY_FILE, tmp_path / name)
    path = tmp_path / "alt-cov-x2" / b01.READY_FILE
    manifest = json.loads(path.read_text())
    CACHES[message](manifest)
    path.write_text(json.dumps(manifest))
    opened, sealed = record(monkeypatch), run.read_seal(out / "seal.json")
    with pytest.raises(ValueError, match=f"{message} is"):
        run.load_changed(tmp_path, sealed)
    assert not opened


def test_a_failed_hold_path_stays_in_the_table_and_closes_alt(study, tmp_path):
    """Invalid paths are counted, withhold their readings and stop the ALT stage."""
    caches, out, _ = study
    sealed, key = run.read_seal(out / "seal.json"), run.KEYS[0]
    manifests = {stratum: b03.read_cohort(caches, name, sealed.body["lineage"])
                 for stratum, name in zip(b01.STRATA, b03.PAIRS[d0.HOLD])}
    hits = {place: np.full((6, 2), monitor.NO_ALARM) for place in run.KEYS}
    hits[key][:2] = [[70, monitor.INVALID], [monitor.NO_ALARM, monitor.INVALID]]
    table = run.build_table(d0.HOLD, sealed, manifests, hits)
    row = table.iloc[0]
    counts = [row[name] for name in ("n_invalid_neg", "n_alarm_any", "n_invalid_any")]
    assert key[1] == BANK and row["status"] == risk.WITHHELD and counts == [2, 1, 1]
    assert np.isnan(row["hold_risk_sign_mean"]) and np.isnan(row["hold_risk_base_any"])
    assert (table["status"] == r0.PAIR_INVALID).sum() == 4
    e0.publish(table, tmp_path / "hold.csv")
    with pytest.raises(ValueError, match="HOLD table status is"):
        run.read_hold(tmp_path / "hold.csv", sealed)

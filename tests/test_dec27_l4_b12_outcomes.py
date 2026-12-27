"""Focused B12 outcome checks on one reduced synthetic study; run `python -m pytest`."""
import json
import re
from dataclasses import replace
from functools import partial
from itertools import product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b12 as b12
from experiments import dec27_l4_b12_outcomes as b12r
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_train import COMPLETE

PRODUCTION, WORLD = b12r.PLAN, d0.make_world(e0.SEED, r0.SMOKE.profile.world_id)
FITS = {d0.HEAD_TRAIN: 4, d0.NORM: 2}
DEV_PLAN = risk.Plan("DEV_ONLY", WORLD.world_id, {**FITS, d0.DIAG: 2}, b12.PLAN.first)
PLAN = risk.Plan(PRODUCTION.scope, WORLD.world_id,
                 {**FITS, d0.CAL: 40, d0.HOLD: 6, d0.ALT: 4}, PRODUCTION.first)
TARGET = d0.make_target(WORLD, d0.MEAN, d0.KL_LEVELS[1])
SHIFT, SCALE = d0.target_moments(WORLD, TARGET)[0], (20.84 / 0.64 / 125) ** 0.5
STAGES, SETS = ("cal", "hold", "alt"), {"base_sha256": "a" * 64, "rows_sha256": "b" * 64}


def change(row, name, value):
    """Edit of one cell of a table."""
    def edit(table):
        table[name] = table[name].astype(object)
        table.loc[row, name] = value
        return table
    return edit


# Edit of a table whose file digest is then renewed, by the start of its refusal.
DEV_EDITS = {
    "DEV columns is": lambda table: table.drop(columns="n_active"),
    "DEV rows is": change(5, "status", b02.CHECK_FAILED),
    "DEV row 0 frozen_sha256 is": lambda table: table.assign(frozen_sha256="f" * 64),
    "DEV row 2 shift_scale is": change(2, "shift_scale", 0.5),
    "DEV row 4 monitor_reference_sha256 is": change(4, "monitor_reference_sha256", "f" * 64)}
HOLD_EDITS = {
    "HOLD columns is": lambda table: table.drop(columns="n_active"),
    "HOLD rows is 14": lambda table: table.drop(index=14),
    "HOLD row 0 seal_sha256 is": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD row 0 boundary is": change(0, "boundary", 1e9),
    "HOLD row 8 filter_sha256 is": change(8, "filter_sha256", "f" * 64),
    "HOLD counts": change(0, "n_alarm", 7),
    "HOLD JEPA UNFILTERED risk link hold_risk is": change(0, "hold_risk", 0.123),
    "HOLD JEPA RAW_FITTED contrast reference_hold_risk is": change(
        9, "reference_hold_risk", 0.123),
    "HOLD JEPA RAW_FITTED contrast is": change(9, "delta", 0.51)}
# Edit of a seal whose digest is then renewed and published, by the start of its refusal.
SEAL_EDITS = {
    "seal alpha is": lambda seal: seal["design"].update(alpha=0.1),
    "seal roles is": lambda seal: seal["design"]["roles"].update(HOLD=[0, 6]),
    "seal sources is": lambda seal: seal["design"].update(sources={}),
    "seal CAL cohort is": lambda seal: seal["cal"].update(first_replicate=0),
    "seal arms is": lambda seal: seal["cuts"].pop(),
    "seal thresholds is": lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9),
    "sealed targets is": lambda seal: seal["targets"]["OBSERVED_STEP"].update(raw_block_kl=1.0),
    "sealed frozen_sha256 is": lambda seal: seal.update(frozen_sha256="f" * 64)}


def linear(index, rows):
    """Codes (n, 8) of one fixed random linear map with an offset."""
    weights = np.random.default_rng(index).standard_normal((d0.OBS_DIM, 8))
    return rows @ weights + index


def make_views():
    """{view: FrozenView} of three synthetic linear views of the smoke world."""
    views = {}
    for index, key in enumerate(b12.VIEWS, 1):
        fields = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed,
                  "world_id": WORLD.world_id, **dict(zip(("readout", "arm", "width"), key)),
                  "state_sha256": f"state {key[1]}"}
        views[key] = l24.FrozenView(MappingProxyType(fields), partial(linear, index), np.asarray)
    return views


def watch(patch):
    """List that receives every drawn (role, replicate) and every load of the views."""
    events = []

    def rows(world, role, n, *, replicate):
        """Log and draw null rows."""
        events.append((role, replicate))
        return d0.sample_rows(world, role, n, replicate=replicate)

    def pair(world, target, *, replicate):
        """Log and draw ALT twins."""
        events.append((d0.ALT, replicate))
        return d0.sample_pair(world, target, replicate=replicate)

    def load(*args):
        """Log and build the synthetic views."""
        events.append("views")
        return make_views()

    patch.setattr(temp, "sample_rows", rows)
    patch.setattr(temp, "sample_pair", pair)
    patch.setattr(b12, "load_frozen", load)
    return events


def run(study, stage):
    """Exit status of one stage on the files of study."""
    argv = [stage, "--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cuda:0"]
    if stage == "cal":
        argv += ["--dev-table", study.dev, "--dev-sha256", study.dev_sha256,
                 "--output", study.out / "seal.json"]
    else:
        argv += ["--seal", study.seal, "--seal-sha256", study.seal_sha256, "--output",
                 study.out / f"{stage}.csv", "--base-output", study.out / f"{stage}-hits.csv"]
    if stage == "alt":
        argv += ["--hold-table", study.hold, "--hold-sha256", study.hold_sha256]
    return b12r.main(list(map(str, argv)))


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All three stages of one reduced study, with everything that each stage drew."""
    path = tmp_path_factory.mktemp("study")
    found = SimpleNamespace(out=path, dev=path / "dev.csv", seal=path / "seal.json",
                            hold=path / "hold.csv", events={})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(b12r, "PLAN", PLAN)
        found.dev_sha256 = e0.publish(b12.run(make_views(), DEV_PLAN)[0], found.dev)
        events = watch(patch)
        for stage in STAGES:
            events.clear()
            assert run(found, stage) == 0
            found.events[stage] = list(events)
            if stage == "cal":
                found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
            if stage == "hold":
                found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        yield found


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The files of study with an empty output directory, and a record of every draw."""
    (tmp_path / "out").mkdir()
    return SimpleNamespace(**{**vars(study), "out": tmp_path / "out"}), watch(monkeypatch)


def refuse(study, events, stage, message, roles=()):
    """The stage raises the message, draws no other role and writes nothing."""
    with pytest.raises(ValueError, match=re.escape(message)):
        run(study, stage)
    assert {event[0] for event in events if event != "views"} <= set(roles)
    assert not list(study.out.iterdir())


def opened(study):
    """(Study, b03.Sealed) of the reduced study."""
    return b12r.prepare(make_views()), b12r.read_seal(study.seal, study.seal_sha256)


def direct(prepared, role):
    """{cell: (base, tick) scores} of one role, from explicit rows of all bases at once."""
    bases = range(PLAN.first[role], PLAN.first[role] + PLAN.n[role])
    if role == d0.ALT:
        null = np.stack([d0.sample_pair(WORLD, TARGET, replicate=base)[0] for base in bases])
        step = l18.autoregress(null)
        step[:, 125:] += SHIFT
        cohorts = {innov.OBSERVED_STEP: step}
        for name, gain in ((innov.INNOVATION_SHIFT, 1.0), (b12.MATCHED_SHIFT, SCALE)):
            rows = null.copy()
            rows[:, 125:] += gain * SHIFT
            cohorts[name] = l18.autoregress(rows)
    else:
        null = [d0.sample_rows(WORLD, role, 375, replicate=base) for base in bases]
        cohorts = {innov.AR_NULL: l18.autoregress(np.stack(null))}
    found = {}
    for (cohort, rows), key, name in product(cohorts.items(), b12.VIEWS, b12.FILTERS):
        arm, encode = prepared.arms[key, name], prepared.embed[key]
        codes = innov.arm_codes(encode, {name: arm.filter.operator}, rows)[name]
        found[cohort, key[1], name] = b12.score_codes(arm.fit, codes)
    return found


def test_the_locked_design():
    """World 101, fixed roles and clock, nine arms, three targets and every declared pair."""
    assert (PRODUCTION.world_id, b12r.ALPHA) == (101, 0.05)
    spans = {role: (first, first + PRODUCTION.n[role]) for role, first in PRODUCTION.first.items()}
    assert spans == {
        d0.HEAD_TRAIN: (5730000, 5730032), d0.NORM: (5740000, 5740016),
        d0.CAL: (5760000, 5760512), d0.HOLD: (5770000, 5771024), d0.ALT: (5780000, 5780128)}
    assert tuple(l12.HORIZON.values()) == (375, 65, 125, 126, 250, 125)
    assert (kernels.FIRST_TICK, kernels.WINDOWS) == (65, (16, 32, 64, 128))
    assert b12r.ARMS == tuple(product(("JEPA", "RECONSTRUCTION", "PCA"), (
        "UNFILTERED", "RAW_FITTED", "LATENT_FITTED")))
    assert b12r.TARGETS == ("OBSERVED_STEP", "INNOVATION_SHIFT", "INNOVATION_SHIFT_RAW_KL")
    sizes = [len(part[role]) for part in (b12r.CELLS, b12r.PAIRS) for role in (d0.HOLD, d0.ALT)]
    assert sizes == [9, 27, 6, 18 + 2 * 9]
    assert len(set(b12r.COLUMNS)) == len(b12r.COLUMNS)
    cut = temp.fresh_cut(innov.AR_NULL, np.arange(512.0)).threshold
    assert (cut.boundary, cut.rank_level) == (487.0, 25 / 513)


def test_each_stage_draws_its_own_role_last(study):
    """Every stage repeats the fits, and only its own role follows, in replicate order."""
    def keys(role):
        """Every key of one role."""
        return [(role, PLAN.first[role] + base) for base in range(PLAN.n[role])]

    fits = ["views", *keys(d0.HEAD_TRAIN), *keys(d0.NORM)]
    assert study.events == {
        stage: [*fits, *keys(stage.upper())] for stage in STAGES}


def test_cutoffs_rank_the_complete_cal_maxima(study):
    """Each arm has the second largest of 40 path maxima, and the seal binds its origin."""
    prepared, sealed = opened(study)
    for (_, *arm), scores in direct(prepared, d0.CAL).items():
        cut = sealed.cuts[tuple(arm)].threshold
        assert cut.boundary == pytest.approx(np.sort(scores.max(axis=1))[-2])
        assert (cut.rank_level, cut.n_base, cut.ticks) == (2 / 41, 40, 375)
    dev = read(study.dev)
    assert sealed.body["dev_csv_sha256"] == study.dev_sha256
    for name in ("frozen_sha256", "target_lock_sha256"):
        assert {sealed.body[name]} == set(dev[name])


def test_no_target_information_reaches_an_arm_or_a_cutoff(study, monkeypatch):
    """Another shift changes the lock only, and neither the frozen arms nor the cutoffs."""
    before = b12r.prepare(make_views())
    monkeypatch.setattr(b12r, "target_moments", lambda *args: (-3.0 * SHIFT, None))
    after = b12r.prepare(make_views())
    names = "target_lock_sha256", "frozen_sha256"
    same = [before.identity[name] == after.identity[name] for name in names]
    assert same == [False, True]
    seals = [b12r.make_seal(found, study.dev_sha256) for found in (before, after)]
    assert seals[0]["cuts"] == seals[1]["cuts"] and seals[0]["cal"] == seals[1]["cal"]


def test_the_targets_are_the_b12_constructions(study, monkeypatch):
    """On one innovation base, the three ALT cohorts equal the DEV constructions of B12."""
    prepared = b12r.prepare(make_views())
    [(null, cohorts)] = b12r.batches(prepared, d0.ALT)
    monkeypatch.setattr(innov, "collect", lambda *args: (null, {}))
    expected = b12.draw_dev(prepared.draws, prepared.locked)[2]
    assert tuple(cohorts) == b12r.TARGETS == tuple(expected)[1:]
    for name, rows in cohorts.items():
        np.testing.assert_array_equal(rows, expected[name][0])
    locked = read(study.out / "alt.csv").groupby("cohort")["raw_block_kl"].first()
    observed, matched = (locked[name] for name in (innov.OBSERVED_STEP, b12.MATCHED_SHIFT))
    assert observed == pytest.approx(matched) and locked[innov.INNOVATION_SHIFT] > 3 * observed


def test_tables_agree_with_direct_first_hits(study):
    """Arms, private hits and paired deltas follow from the scores, beside both HOLD risks."""
    prepared, sealed = opened(study)
    risks = read(study.hold).iloc[:9].set_index(["arm", "filter"])["hold_risk"]
    for role in (d0.HOLD, d0.ALT):
        table = read(study.out / f"{role.lower()}.csv").to_dict("records")
        private, values = read(study.out / f"{role.lower()}-hits.csv"), {}
        groups = private.groupby(["cohort", "arm", "filter"])["first_hit"]
        for cell, scores in direct(prepared, role).items():
            crossed = scores > sealed.cuts[cell[1:]].threshold.boundary
            first = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1, -1)
            np.testing.assert_array_equal(groups.get_group(cell).fillna(-1), first)
            useful = (first >= 126) & (first <= 250)
            values[cell] = {
                r0.ALARM: first > 0, r0.USEFUL: useful, r0.PREALARM: (first > 0) & (first < 126),
                r0.LOSS: np.where(useful, first - 125, 125)}
        cells, metrics = b12r.CELLS[role], r0.METRICS[role]
        columns = {r0.ALARM: "hold_risk", r0.USEFUL: "useful_recall",
                   r0.PREALARM: "prealarm_rate", r0.LOSS: "mean_loss"}
        for cell, row in zip(cells, table):
            assert (row["cohort"], row["arm"], row["filter"]) == cell
            assert row["hold_risk"] == risks[cell[1:]]
            for metric in metrics:
                assert row[columns[metric]] == pytest.approx(values[cell][metric].mean())
        pairs = list(product(b12r.PAIRS[role], metrics))
        assert len(table) == len(cells) + len(pairs)
        for ((label, left, right), metric), row in zip(pairs, table[len(cells):]):
            gap = 1.0 * values[left][metric] - values[right][metric]
            assert (row["contrast"], row["metric"], row["n_pairs"]) == (label, metric, len(gap))
            assert row["delta"] == pytest.approx(gap.mean(), abs=1e-12)
            if gap.std() > 0:
                assert row["se"] == pytest.approx(gap.std(ddof=1) / len(gap) ** 0.5)
            found = row["cohort"], row["filter"], row["reference_cohort"], row["reference_filter"]
            assert found == (left[0], left[2], right[0], right[2])
            assert (row["hold_risk"], row["reference_hold_risk"]) == (
                risks[left[1:]], risks[right[1:]])


def test_exact_first_hits_and_failed_paths(study, monkeypatch):
    """A tie is no alarm, tick 126 is useful, and a path that fails first is INVALID."""
    prepared, sealed = opened(study)
    cuts = {arm: r0.Monitor(COMPLETE, replace(cut.threshold, boundary=1.0))
            for arm, cut in sealed.cuts.items()}

    def scores(fit, codes):
        """Four paths at the cutoff with one alarm, failure, both, or neither."""
        paths = np.ones((4, 375))
        paths[0, 125:], paths[1, 150:] = 2.0, np.nan
        paths[2, 99], paths[2, 200:] = 2.0, np.nan
        return paths

    monkeypatch.setattr(b12, "score_codes", scores)
    links = {arm: b12r.attained(COMPLETE, 6, (1, 5, 0)) for arm in b12r.ARMS}
    table, private, _ = b12r.evaluate(
        d0.ALT, prepared, sealed._replace(cuts=cuts), links=links, hold_sha256="d" * 64)
    for _, part in private.groupby(["cohort", "arm", "filter"]):
        assert part["first_hit"].fillna(-1).tolist() == [126, -1, 100, -1]
        assert part["status"].tolist() == ["ALARM", "INVALID", "ALARM", "NO_ALARM"]
        np.testing.assert_array_equal(part["loss"], [1.0, np.nan, 125.0, 125.0])
    arms, pairs = table.iloc[:27], table.iloc[27:]
    counts = {"n_failed": 2, "n_alarm": 2, "n_invalid": 1, "n_no_alarm": 1, "n_prealarm": 1,
              "n_useful": 1, "n_late": 0, "hold_n_alarm": 1, "hold_n_base": 6}
    for name, value in counts.items():
        assert (arms[name] == value).all()
    assert set(arms["status"]) == {risk.WITHHELD} and arms["mean_loss"].isna().all()
    assert set(pairs["status"]) == {r0.PAIR_INVALID} and pairs["delta"].isna().all()


def test_failed_arms_and_paths_keep_their_hold_rows(study, tmp_path):
    """A failed path withholds its risk, an arm without a cutoff stays, and both links hold."""
    sealed, lost, uncut = opened(study)[1], ("JEPA", "UNFILTERED"), ("PCA", "LATENT_FITTED")
    sealed = sealed._replace(cuts={**sealed.cuts, uncut: r0.Monitor(r0.CAL_INVALID)})
    hits = {cell: np.array([-1, 126, -1, 300, 80, -1]) for cell in b12r.CELLS[d0.HOLD]
            if cell[1:] != uncut}
    hits[(innov.AR_NULL, *lost)][0] = 0
    table = b12r.build_table(
        d0.HOLD, sealed, hits, dict.fromkeys(hits, 0), {innov.AR_NULL: SETS})
    path = tmp_path / "hold.csv"
    digest = e0.publish(table.assign(base_csv_sha256="c" * 64), path)
    links = b12r.read_hold(path, digest, sealed)
    assert list(links[lost].values()) == [risk.WITHHELD, 6, 3, 2, 1, None]
    assert list(links[uncut].values()) == [r0.CAL_INVALID, *[None] * 5]
    assert links["PCA", "RAW_FITTED"]["hold_risk"] == 0.5
    assert table["status"].iloc[9:].tolist() == [
        *[r0.PAIR_INVALID] * 2, *[COMPLETE] * 3, r0.PAIR_UNUSABLE]
    assert set(b12r.base_table(d0.HOLD, sealed, hits)["status"]) == {
        "ALARM", "NO_ALARM", "INVALID", r0.CAL_INVALID}


def test_unpublished_digests_load_nothing(closed):
    """A digest that was not published stops a stage before any view or path."""
    study, events = closed
    for name, stages, message in (
            ("dev_sha256", ("cal",), "DEV file sha256 is"),
            ("hold_sha256", ("alt",), "HOLD file sha256 is"),
            ("seal_sha256", ("hold", "alt"), "published seal sha256 is")):
        changed = SimpleNamespace(**{**vars(study), name: "f" * 64})
        for stage in stages:
            refuse(changed, events, stage, message)
    assert events == []


@pytest.mark.parametrize("message", DEV_EDITS)
def test_another_dev_table_is_never_calibrated(closed, tmp_path, message):
    """A failed row, another lock or another frozen arm is refused before any CAL path."""
    study, events = closed
    table, study.dev = read(study.dev), tmp_path / "dev.csv"
    DEV_EDITS[message](table).to_csv(study.dev, index=False)
    study.dev_sha256 = e0._sha256(study.dev.read_bytes())
    refuse(study, events, "cal", message, FITS)


@pytest.mark.parametrize("message", SEAL_EDITS)
def test_a_changed_seal_opens_no_hold(closed, tmp_path, message):
    """Another choice, cutoff, target or fit is refused even with a renewed digest."""
    study, events = closed
    seal = json.loads(study.seal.read_text())
    del seal["seal_sha256"]
    SEAL_EDITS[message](seal)
    study.seal, study.seal_sha256 = tmp_path / "seal.json", risk._json_sha256(seal)
    study.seal.write_text(json.dumps({**seal, "seal_sha256": study.seal_sha256}))
    refuse(study, events, "hold", message, FITS)


@pytest.mark.parametrize("message", HOLD_EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, tmp_path, message):
    """Another row, identity, count, risk link or delta is refused before a view is loaded."""
    study, events = closed
    table, study.hold = read(study.hold), tmp_path / "hold.csv"
    HOLD_EDITS[message](table).to_csv(study.hold, index=False)
    study.hold_sha256 = e0._sha256(study.hold.read_bytes())
    refuse(study, events, "alt", message)
    assert events == []


def test_published_files_are_new_audited_and_aggregate(study):
    """Metadata holds both digests and all counts, hits are read-only, and nothing is replaced."""
    seal = json.loads(study.seal.read_text())
    for role in (d0.HOLD, d0.ALT):
        stem = role.lower()
        output, private = study.out / f"{stem}.csv", study.out / f"{stem}-hits.csv"
        notes, table = json.loads((study.out / f"{stem}.json").read_text()), read(output)
        digests = [e0._sha256(path.read_bytes()) for path in (output, private)]
        assert [file["sha256"] for file in notes["files"]] == digests
        assert set(table["base_csv_sha256"]) == {digests[1]} and "base_id" not in table
        assert private.stat().st_mode & 0o777 == 0o400
        total = len(b12r.CELLS[role]) * PLAN.n[role]
        assert len(read(private)) == sum(row[-1] for row in notes["path_counts"]) == total
        assert notes["seal_sha256"] == seal["seal_sha256"]
        assert set(table["encoded_block_kl_status"].dropna()) <= {temp.UNAVAILABLE}
        for name in ("risk_equivalence", "anytime_validity"):
            assert set(table[name]) == {risk.NOT_ESTABLISHED}
    assert set(read(study.out / "alt.csv")["hold_csv_sha256"]) == {study.hold_sha256}
    for stage in STAGES:
        with pytest.raises(FileExistsError):
            run(study, stage)
    with pytest.raises(SystemExit):
        b12r.main(["alt", "--seal", str(study.seal)])

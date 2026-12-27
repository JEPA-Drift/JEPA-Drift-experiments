"""Focused B-PARITY-2-R checks on the smoke keys; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from itertools import product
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
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

WORLD, COMMIT, SCORE = d0.make_world(e0.SEED, 101), "0123456789" * 4, b03.score
LOAD, SMOKE, CLEAN = b01.load_arrays, pc.SMOKE, d0.CLEAN
ANY, PLUS, STAGES = pc.BASE_ANY, pc.PLUS, ("hold", "cache-alt", "alt")
SIZES = {role: pc.KEYS[SMOKE][role].n_base for role in (d0.HOLD, d0.ALT)}
ARM = ["arm", "endpoint", "condition", "policy"]
WRITER = ["--source-csv", "l05.csv", "--checkpoint-dir", "l13", "--device", "cpu",
          "--code-commit", COMMIT]
READING = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
           r0.PREALARM: "prealarm_rate"}
COUNTS = ["n_alarm_pos", "n_no_alarm_pos", "n_alarm_neg", "n_no_alarm_neg", "n_alarm_base",
          "hold_risk"]


def change(row, names, values):
    """Edit of some cells of one row of a table."""
    def edit(table):
        table.loc[row, names] = values
        return table
    return edit


def swap(name):
    """Edit that reverses one column, which exchanges the endpoints and the conditions."""
    return lambda table: table.assign(**{name: table[name].to_numpy()[::-1]})


def more_alarms_at_the_higher_cutoff(table):
    """Consistent counts of two rows that alarm at the composite cutoff only."""
    table = change(0, COUNTS, [0, 4, 0, 4, 0, 0.0])(table)
    return change(1, COUNTS, [4, 0, 4, 0, 4, 1.0])(table)


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
FIRST, LAST = "HOLD RAW_JEPA8 BASE_ANY CLEAN", "HOLD RAW_PCA4 RAW_PCA8 ORIENTATION_PLUS"
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="n_active"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD seal_sha256": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD role": lambda table: table.assign(role=d0.CAL),
    "HOLD endpoint": swap("endpoint"),
    "HOLD condition": swap("condition"),
    "HOLD input_sha256": swap("input_sha256"),
    "HOLD boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    f"{FIRST} KNOWN_REGIME counts": change(0, "n_invalid_pos", 1),
    f"{FIRST} KNOWN_REGIME risk": lambda table: change(0, "hold_risk", 0.123)(
        table.astype({"hold_risk": float})),
    "HOLD RAW_JEPA8 ORIENTATION_PLUS CLEAN KNOWN_REGIME unread sign": change(4, "n_alarm_neg", 1),
    f"{FIRST} policy order": more_alarms_at_the_higher_cutoff,
    f"{LAST} PRIVATE_SCALE_X2 COMPOSITE ALARM contrast": change(111, "delta", 0.5)}
MANIFESTS = {
    "hold-x2 role": lambda found: found.update(role=d0.CAL),
    "hold-x2 stratum": lambda found: found.update(stratum=CLEAN),
    "hold-x2 generator": lambda found: found["generator"].update(first=3819000)}


def toy_codes(index, rows):
    """An even private leak for JEPA, a saturated RECONSTRUCTION and two affine views."""
    linear = rows[:, 8 * index:8 * index + 8] + rows[:, 56:]
    if index == 0:
        return linear + 0.2 * rows[:, 56:] ** 2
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


def run(study, stage, cohort="alt-mean-clean", extra=()):
    """Exit status of one outcome stage on the files of study."""
    found = [stage, "--smoke", "--lineage-root", str(study.lineage), "--cache-root",
             str(study.cache), "--seal", str(study.seal), "--seal-sha256", study.seal_sha256]
    if stage != "hold":
        found += ["--hold-table", str(study.hold), "--hold-sha256", study.hold_sha256]
    if stage == "cache-alt":
        return pr.main([*found, "--cohort", cohort, *WRITER, *extra])
    output = study.hold if stage == "hold" else study.alt
    return pr.main([*found, "--output", str(output), *extra])


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def arms_of(table):
    """ARM rows by arm, endpoint, condition and policy."""
    return table[table["record"] == r0.ARM].set_index(ARM)


def first_hits(scores, boundary):
    """First strict crossing of (base, sign, tick) scores, by definition."""
    crossed = scores > boundary
    return np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)


def cut(level):
    """A cutoff at one level."""
    return monitor.Threshold(level, 0.05, 0.05, (), {}, 40, 375)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All stages of one smoke study, with the scored paths of HOLD and ALT."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(
        lineage=path / "b03", cache=path / "fresh", seal=path / "seal.json",
        hold=path / "hold.csv", alt=path / "alt.csv", base=path / "base.csv",
        cost=path / "cost.json", scored={})

    def score(detector, fit, paths):
        """Record the detector of every path, and score them."""
        scored.extend([detector] * len(paths))
        return SCORE(detector, fit, paths)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        patch.setattr(b03, "score", score)
        found.lineage.mkdir()
        found.cache.mkdir()
        b01.write_cohort(toy_views(), b03.COHORTS["norm"], found.lineage / "norm", world=WORLD,
                         code_commit=COMMIT)
        roots = ["--smoke", "--lineage-root", str(found.lineage), "--cache-root", str(found.cache)]
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert pc.main(["cache", *roots, "--cohort", name, *WRITER]) == 0
        assert pc.main(["seal", *roots, "--output", str(found.seal)]) == 0
        found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
        sealed = ["--seal", str(found.seal), "--seal-sha256", found.seal_sha256]
        for name in b03.PAIRS[d0.HOLD]:
            assert pc.main(["cache", *roots, "--cohort", name, *WRITER, *sealed]) == 0
        scored.clear()
        assert run(found, "hold") == 0
        found.scored[d0.HOLD] = list(scored)
        found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        assert run(found, "cache-alt", extra=("--cost-output", str(found.cost))) == 0
        assert run(found, "cache-alt", "alt-mean-x2") == 0
        scored.clear()
        assert run(found, "alt", extra=("--base-output", str(found.base))) == 0
        found.scored[d0.ALT] = list(scored)
        yield found


def test_complete_grid_of_both_roles(study):
    """All 72 arms and every pair in both tables, each path scored once, and HOLD risks kept."""
    hold, alt = read(study.hold), read(study.alt)
    assert [len(hold), len(alt)] == [72 + 40, 72 + 40 * 3]
    expected = list(product(pc.ARMS, pc.ENDPOINTS, b01.STRATA, b06.POLICIES))
    for role, table in ((d0.HOLD, hold), (d0.ALT, alt)):
        arms, contrasts = (table[table["record"] == kind] for kind in (r0.ARM, r0.CONTRAST))
        assert list(arms[ARM].itertuples(index=False, name=None)) == expected
        pairs = dict.fromkeys(zip(contrasts["arm"], contrasts["reference_arm"]))
        assert list(pairs) == [*((f"ODD_{view}8", f"RAW_{view}8") for view in b03.VIEWS),
                               ("RAW_PCA4", "RAW_PCA8")]
        assert set(table["status"]) == {b03.COMPLETE}
        assert set(table["risk_equivalence"]) == {risk.NOT_ESTABLISHED}
        assert set(zip(arms["component"], arms["encoder_passes_per_raw_row"])) == {
            ("RAW", 1), ("ODD", 2)}
        assert study.scored[role] == [kernels.DIAGONAL] * (9 * 2 * 2 * SIZES[role])
        assert arms[["n_invalid_pos", "n_invalid_neg"]].sum().sum() == 0
    assert hold["hold_csv_sha256"].isna().all()
    assert set(alt["hold_csv_sha256"]) == {study.hold_sha256}
    pd.testing.assert_series_equal(arms_of(hold)["hold_risk"], arms_of(alt)["hold_risk"])
    for stage in STAGES:
        with pytest.raises(FileExistsError):
            run(study, stage)


def test_tables_agree_with_a_direct_reading(study):
    """Cutoffs, risks, endpoints and paired base differences follow from the scores alone."""
    sealed, fits = pc.verify_seal(study.seal, study.cache, study.lineage, SMOKE,
                                  study.seal_sha256)
    for role, path in ((d0.HOLD, study.hold), (d0.ALT, study.alt)):
        table, values = read(path), {}
        arms, places = arms_of(table), tuple(zip(b01.STRATA, b03.PAIRS[role]))
        for (name, arm), (stratum, folder) in product(pc.ARMS.items(), places):
            codes = pc.arm_codes(name, LOAD(study.cache / folder)[arm.view])
            paths = b03.map_paths(fits[name], codes)
            scores = SCORE(kernels.DIAGONAL, fits[name], paths).reshape(-1, 2, 375)
            for endpoint, policy in pr.CUTS:
                regime = stratum if policy == b06.KNOWN else None
                boundary = sealed.cuts[name, endpoint, policy, regime].boundary
                first = first_hits(scores[:, :2 if endpoint == ANY else 1], boundary)
                useful, early = (first >= 126) & (first <= 250), (first > 0) & (first < 126)
                found = {r0.ALARM: (first > 0).any(axis=1).astype(float)}
                if role == d0.ALT:
                    found = {r0.LOSS: np.where(useful, first - 125, 125).mean(axis=1),
                             r0.USEFUL: useful.mean(axis=1), r0.PREALARM: early.mean(axis=1)}
                values[name, endpoint, stratum, policy] = found
                row = arms.loc[(name, endpoint, stratum, policy)]
                assert row["boundary"] == boundary
                assert {metric: row[READING[metric]] for metric in found} == pytest.approx(
                    {metric: value.mean() for metric, value in found.items()})
        for row in table[table["record"] == r0.CONTRAST].itertuples():
            place = row.endpoint, row.condition, row.policy
            left, right = (values[(name, *place)][row.metric]
                           for name in (row.arm, row.reference_arm))
            gap = left - right
            assert row.n_pairs == SIZES[role]
            assert row.hold_risk == arms.loc[(row.arm, *place)]["hold_risk"]
            assert row.delta == pytest.approx(gap.mean(), abs=1e-12)
            if row.interval == "DEGENERATE_NO_INTERVAL":
                assert np.ptp(gap) == 0.0
            else:
                assert row.se == pytest.approx(gap.std(ddof=1) / len(gap) ** 0.5)


def test_raw_endpoint_risks_differ_and_odd_ones_agree():
    """An even drift makes sign -1 alone alarm for raw codes; odd codes alarm on both or none."""
    rng = np.random.default_rng(5)
    norm = rng.standard_normal((4, 2, 375, 8))
    even, odd = (scale * rng.standard_normal((12, 375, 8)) for scale in (0.3, 1.0))
    even[:, 125:] += 1.0
    odd[:, 125:] -= 0.9
    codes = np.stack([even + odd, even - odd], axis=1)
    for name in ("RAW_JEPA8", "ODD_JEPA8"):
        fit = pc.fit_arm(name, norm)
        plus, minus = pc.scan(name, fit, codes)[0].T
        level = np.median(plus)
        if name == "RAW_JEPA8":
            assert plus.max() < minus.min()
            level = (plus.max() + minus.min()) / 2.0
        hits, reflection = pr.scan(name, fit, codes, [cut(level)])
        paired, single = (pr.arm_fields(d0.HOLD, endpoint, hits[:, :, 0])
                          for endpoint in (ANY, PLUS))
        assert "n_alarm_neg" not in single
        if name == "RAW_JEPA8":
            assert (paired["hold_risk"], single["hold_risk"]) == (1.0, 0.0)
            assert reflection["sign_scores"] == pr.UNCONSTRAINED
            continue
        np.testing.assert_array_equal(hits[:, 0], hits[:, 1])
        assert paired["hold_risk"] == single["hold_risk"] == 0.5
        assert paired["n_alarm_pos"] == paired["n_alarm_neg"] == 6
        losses = [pr.arm_fields(d0.ALT, endpoint, hits[:, :, 0])["mean_loss"]
                  for endpoint in (ANY, PLUS)]
        assert losses[0] == losses[1]


def test_identical_reflected_paths_are_labeled_and_read_alike(monkeypatch):
    """Equal Page paths give equal first hits at every cutoff, and a real gap stops an odd arm."""
    codes = np.random.default_rng(6).standard_normal((4, 2, 375, 8))
    fit, cuts = pc.fit_arm("ODD_PCA8", codes), [cut(0.5), cut(2.0)]
    for slope, label in ((0.0, pr.EXACT), (1e-12, pr.WITHIN_RTOL), (1e-3, None)):
        def score(*args, slope=slope):
            """Give sign -1 the path of sign +1, changed by a relative amount."""
            scores = SCORE(*args)
            scores[1::2] = (1.0 + slope) * scores[::2]
            return scores
        monkeypatch.setattr(b03, "score", score)
        if label is None:
            with pytest.raises(ValueError, match="differ between signs"):
                pr.scan("ODD_PCA8", fit, codes, cuts)
            continue
        hits, reflection = pr.scan("ODD_PCA8", fit, codes, cuts)
        assert reflection["sign_scores"] == label
        np.testing.assert_array_equal(hits[:, 0], hits[:, 1])
        assert (hits > 0).any()


def test_base_level_endpoints_of_known_first_hits():
    """Signs average within a base, sign +1 reads alone, and the partition closes."""
    hits = np.array([[130, 200], [100, -1], [251, 126]])
    paired, single = (pr.arm_fields(d0.ALT, endpoint, hits) for endpoint in (ANY, PLUS))
    names = "mean_loss", "useful_recall", "prealarm_rate", "n_delay_base", "mean_delay"
    assert [paired[name] for name in names] == pytest.approx([76.0, 0.5, 1 / 6, 2, 20.5])
    assert [single[name] for name in names] == pytest.approx([85.0, 1 / 3, 1 / 3, 1, 5.0])
    parts = "prealarm", "useful", "late", "no_alarm"
    assert [paired[f"supplementary_earliest_n_{part}"] for part in parts] == [1, 2, 0, 0]
    assert [[paired[f"n_{part}_{side}"] for part in parts] for side in b03.SIDES] == [
        [1, 1, 1, 0], [0, 2, 0, 1]]
    assert not [name for name in single if "earliest" in name or name.endswith("_neg")]
    hits = np.array([[-1, 200], [100, -1], [-1, -1]])
    paired, single = (pr.arm_fields(d0.HOLD, endpoint, hits) for endpoint in (ANY, PLUS))
    assert (paired["n_alarm_base"], single["n_alarm_base"]) == (2, 1)
    assert [paired["hold_risk"], single["hold_risk"]] == pytest.approx([2 / 3, 1 / 3])


def test_private_files_and_cost_probe(study):
    """Optional first hits are linked by digest, and the probe uses its own rows and one batch."""
    base = read(study.base)
    assert len(base) == 9 * 2 * 2 * SIZES[d0.ALT]
    assert set(read(study.alt)["base_csv_sha256"]) == {e0._sha256(study.base.read_bytes())}
    for policy in b06.POLICIES:
        unread = base[f"first_hit_{PLUS}_{policy}".lower()].isna()
        assert (unread == (base["sign"] == -1)).all()
        assert base[f"first_hit_{ANY}_{policy}".lower()].notna().all()
    cost = json.loads(study.cost.read_text())
    assert list(cost["views"]) == list(b03.VIEWS) and cost["use"] == "TIMING_CONTEXT_ONLY"
    assert all(part["raw_seconds"] > 0.0 for part in cost["views"].values())
    norms = [keys[d0.NORM] for keys in (*pc.KEYS.values(), b01.KEYS)]
    assert all(not key.first <= pr.PROBE_REPLICATE < key.first + key.n_base for key in norms)
    seen = []
    pr.cost_probe({"JEPA": seen.append}, "cpu")
    assert len(seen) == 3 * (pr.PROBE_REPEATS + 1)
    assert {rows.shape for rows in seen} == {(b01.ENCODE_ROWS, d0.OBS_DIM)}
    np.testing.assert_array_equal(seen[2], -seen[1])


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The study before ALT, with NORM, the other manifests alone and a record of what opens."""
    found = SimpleNamespace(**{
        **vars(study), "cache": tmp_path / "fresh", "hold": tmp_path / "hold.csv",
        "alt": tmp_path / "alt.csv", "opened": []})
    shutil.copytree(study.cache / "norm", found.cache / "norm")
    for name in (*b03.PAIRS[d0.CAL], *b03.PAIRS[d0.HOLD]):
        (found.cache / name).mkdir()
        shutil.copy(study.cache / name / b01.READY_FILE, found.cache / name)
    shutil.copy(study.hold, found.hold)
    monkeypatch.setattr(
        b01, "load_arrays", lambda path: found.opened.append(path.name) or LOAD(path))
    monkeypatch.setattr(
        l24, "load_views", lambda *args, device: found.opened.append("views") or toy_views())
    return found


def refuse(closed, error, message, stages=STAGES[1:]):
    """No stage draws, opens or writes a final role."""
    for stage in stages:
        with pytest.raises(error, match=message):
            run(closed, stage)
    assert set(closed.opened) <= {"norm"} and not closed.alt.exists()
    assert not [name for name in b03.PAIRS[d0.ALT] if (closed.cache / name).exists()]


def test_every_stage_needs_the_published_files(closed):
    """Another seal digest, another HOLD digest and a missing HOLD table are all refused."""
    digest, closed.hold_sha256 = closed.hold_sha256, "f" * 64
    refuse(closed, ValueError, "HOLD file sha256 is")
    closed.hold_sha256 = digest
    closed.hold.unlink()
    refuse(closed, FileNotFoundError, "hold.csv")
    closed.seal_sha256 = "f" * 64
    refuse(closed, ValueError, "published seal sha256 is", STAGES)
    assert not closed.hold.exists()


@pytest.mark.parametrize("message", MANIFESTS)
def test_a_foreign_hold_cohort_stops_every_stage(closed, message):
    """Another role, condition or key in a HOLD manifest is refused before its arrays open."""
    path = closed.cache / "hold-x2" / b01.READY_FILE
    manifest = json.loads(path.read_text())
    MANIFESTS[message](manifest)
    path.write_text(json.dumps(manifest))
    refuse(closed, ValueError, f"{message} is")
    closed.hold.unlink()
    refuse(closed, ValueError, f"{message} is", STAGES[:1])


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, message):
    """A missing cell, another endpoint, condition or role, and altered counts are refused."""
    EDITS[message](read(closed.hold)).to_csv(closed.hold, index=False)
    closed.hold_sha256 = e0._sha256(closed.hold.read_bytes())
    refuse(closed, ValueError, f"{message} ")

"""Focused L4-ACCESS checks on untrained stub views; run `python -m pytest` from the root."""
import contextlib
import io
from dataclasses import replace
from itertools import groupby
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_access as access
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l15 as l15
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_data as d0
from experiments import masked_night_heads as h1
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import RAW
from experiments.masked_night_reconstruction import JEPA, array_sha256

PROFILE, COMPLETE = r0.SMOKE.profile, e0.COMPLETE
STUDY = replace(l12.PRIMARY, screen=r0.SMOKE, device="cpu")
FIRST = access.SMOKE.first
PLAN = replace(access.SMOKE, n={
    **access.SMOKE.n, d0.NORM: 512, d0.CAL: 19, d0.HOLD: 6, d0.ALT: 4, d0.DIAG: 256})
JEPA_ARMS, RAW_ARMS = ("JEPA8_FITTED_P0", "JEPA8_TRUE_P0"), ("RAW64_FITTED_P0", "RAW64_TRUE_P0")
SCALAR = "SCALAR_LOCAL_SCORE"
WEIGHTS = np.random.default_rng(7).standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
OFFLINE = (l15.PROBE, i0.CONTROL)


@pytest.fixture(scope="module")
def families():
    """Linear stub tokens for JEPA beside the real linear views, both from smoke PRETRAIN rows."""
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    return [l12.token_family(JEPA, lambda rows: rows @ WEIGHTS, pretrain, {}),
            l12.linear_family(pretrain)]


@pytest.fixture(scope="module")
def sources(families):
    """Encoders, smoke concept and shared head, as run() fixes them."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
        encoders, _, _ = access.load_views(STUDY, None, None, "cpu")
    concept = y0.make_concept(d0.make_world(e0.SEED, PLAN.world_id), access.KL_TARGET)
    return access.Sources(encoders, concept, access.fit_shared_head(encoders, concept, PLAN)[0])


@pytest.fixture(scope="module")
def sealed(sources):
    """NORM references and CAL cutoffs of the small plan."""
    return access.seal(sources, PLAN, {})


def run_stub(patch, families):
    """Table of one small run on stub families, without any file."""
    patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
    return access.run(STUDY, PLAN, None, None, device="cpu")[0]


def log_call(patch, owner, name, events, label):
    """Append label(*args, **options) to events before every call of owner.name."""
    real = getattr(owner, name)

    def logged(*args, **options):
        """The real function after its log entry."""
        events.append(label(*args, **options))
        return real(*args, **options)

    patch.setattr(owner, name, logged)


@pytest.fixture(scope="module")
def published(tmp_path_factory, families):
    """One smoke CLI run on stub families: raw table, CSV table, printed text and call order."""
    root, printed, events, kept = tmp_path_factory.mktemp("access"), io.StringIO(), [], []
    argv = ["--checkpoint-dir", str(root / "private"), "--source-csv", str(root / "l05.csv"),
            "--device", "cpu", "--smoke", "--output", str(root / "access.csv")]
    real = access.run

    def keep(*args, **options):
        """Keep the table that main publishes."""
        kept.append(real(*args, **options))
        return kept[-1]

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "freeze_families", lambda *args: (families, {}))
        for name, value in (("PRIMARY", STUDY), ("SMOKE", PLAN), ("run", keep)):
            patch.setattr(access, name, value)
        log_call(patch, y0, "sample_labeled", events,
                 lambda concept, role, n, replicate=0: (role, replicate))
        log_call(patch, y0, "sample_pair", events, lambda concept, replicate: (d0.ALT, replicate))
        log_call(patch, access, "fit_head", events, lambda *args, **options: ("HEAD", None))
        log_call(patch, temp, "fresh_cut", events, lambda *args: ("CUT", None))
        log_call(patch, l15, "draw_split", events, lambda concept, at, n: (d0.DIAG, at))
        log_call(patch, l15, "fit_probe", events, lambda *args: ("PROBE", None))
        assert access.main(argv) == 0
        with pytest.raises(FileExistsError):
            access.main(argv)
    output = root / "access.csv"
    return SimpleNamespace(
        table=kept[0][0], csv=pd.read_csv(output, float_precision="round_trip"), events=events,
        printed=printed.getvalue(), digest=e0._sha256(output.read_bytes()))


def test_production_choices_are_fixed():
    """Exact L05 source, world 101, L06 concept and budget, five arms and declared counters."""
    study, plan = access.PRIMARY, access.FINAL
    assert study is l12.PRIMARY and study.source_sha256 == (
        "d185e9bb12703d0d207ec4a7de76fb8534dee1f2a09979a262da608333bfcb78")
    assert (plan.world_id, study.screen.profile.world_id, study.init_id) == (101, 101, 0)
    assert (access.KL_TARGET, access.BUDGET, access.ALPHA, r0.DEFF) == (0.02, 8192, 0.05, 1.0)
    assert plan.n == {d0.HEAD_TRAIN: 8192, d0.HEAD_DEV: 2048, d0.NORM: 4096, d0.CAL: 2048,
                      d0.HOLD: 4096, d0.ALT: 256, d0.DIAG: 8192}
    assert plan.first == {d0.HEAD_TRAIN: 200000, d0.HEAD_DEV: 200000, d0.NORM: 200001,
                          d0.CAL: 205000, d0.HOLD: 210000, d0.ALT: 220000, d0.DIAG: 230000}
    assert access.VIEWS == ((l12.TOKEN, JEPA, 8), (l12.DIRECT, RAW, 64))
    assert tuple(access.ARMS) == (*JEPA_ARMS, *RAW_ARMS, SCALAR)
    assert tuple(l12.HORIZON.values()) == (375, 65, 125, 126, 250, 125)
    assert access.SMOKE.world_id != 101 and access.SMOKE.n[d0.CAL] >= 19
    assert not set(access.SMOKE.first.values()) & set(plan.first.values())
    assert len(set(access.COLUMNS)) == len(access.COLUMNS)


def test_foreign_source_or_view_stops_before_any_labeled_row(monkeypatch, tmp_path, families):
    """The real L12 check refuses another table, and both exact views must be present."""
    def refuse(*args, **options):
        """Stand-in for the label sampler."""
        pytest.fail("drew a labeled row")

    monkeypatch.setattr(y0, "sample_labeled", refuse)
    source, output = tmp_path / "l05.csv", tmp_path / "access.csv"
    source.write_text("record\n")
    argv = ["--checkpoint-dir", str(tmp_path), "--source-csv", str(source), "--device", "cpu",
            "--output", str(output)]
    with pytest.raises(ValueError, match="device"):
        access.main(argv)
    monkeypatch.setattr(access, "PRIMARY", replace(l12.PRIMARY, device="cpu"))
    with pytest.raises(ValueError, match="source CSV sha256"):
        access.main(argv)
    with pytest.raises(ValueError, match="frozen views"):
        run_stub(monkeypatch, families[1:])
    assert not output.exists()


def test_roles_replicates_and_calibration_order(published):
    """Head, NORM, CAL and cutoffs precede HOLD and ALT, and the offline probes come last."""
    order = [name for name, _ in groupby(name for name, _ in published.events)]
    assert order == [d0.HEAD_TRAIN, d0.HEAD_DEV, "HEAD", d0.NORM, d0.CAL, "CUT", d0.HOLD, d0.ALT,
                     d0.DIAG, "PROBE", d0.DIAG]
    used = {role: [at for name, at in published.events if name == role] for role in FIRST}
    for role, at in FIRST.items():
        count = {d0.DIAG: 2}.get(role, PLAN.n[role] if role in (d0.CAL, d0.HOLD, d0.ALT) else 1)
        assert used[role] == list(range(at, at + count))
    assert [name for name, _ in published.events].count("CUT") == len(access.ARMS)


def test_twins_share_x_and_the_prefix_of_labels_and_scores(sources, sealed):
    """X is equal bit for bit, and no arm can move before the first changed label."""
    (rows, twin), = access.batches(sources.concept, PLAN, d0.ALT)
    assert rows[0].tobytes() == twin[0].tobytes() and not np.shares_memory(rows[0], twin[0])
    assert np.array_equal(rows[1][:, :d0.ONSET], twin[1][:, :d0.ONSET])
    assert (rows[1] != twin[1]).any()
    observed = access.observe(sources, rows[0])
    for name, arm in access.ARMS.items():
        alt, null = (access.score_arm(arm, sealed.kernels[name], observed, part[1])[0]
                     for part in (rows, twin))
        assert np.array_equal(alt[:, :d0.ONSET], null[:, :d0.ONSET])
        assert np.isneginf(alt[:, :64]).all() and (alt != null).any()


@pytest.mark.parametrize("part, failures", (("x", (1, 0, 0)), ("y", (0, 1, 1))))
def test_failed_twin_withholds_every_alt_measurement(monkeypatch, families, part, failures):
    """A moved X bit or an early label blanks ALT rows, and the HOLD risks stay."""
    real, base = y0.sample_pair, FIRST[d0.ALT] + 1

    def tampered(concept, *, replicate):
        """Twins with one defect in one base."""
        null, alt = real(concept, replicate=replicate)
        if replicate == base and part == "x":
            null[0][200, 5] = np.nextafter(null[0][200, 5], np.inf)
        elif replicate == base:
            alt[1][40] ^= 1
        return null, alt

    monkeypatch.setattr(y0, "sample_pair", tampered)
    table = run_stub(monkeypatch, families)
    assert set(table["gate"]) == {y2.WITHHELD} and set(table["gate_failed_bases"]) == {str(base)}
    assert tuple(table.iloc[0][list(access.GATE[1:4])]) == failures
    alt, hold = (table[table["role"] == role] for role in (d0.ALT, d0.HOLD))
    assert set(alt["status"]) == {y2.WITHHELD} and set(hold["status"]) == {COMPLETE}
    assert alt[["n_alarm", "useful_recall", "mean_loss", "delta"]].isna().all().all()
    assert alt["hold_risk"].notna().all() and hold["n_alarm"].notna().any()


def test_true_and_fitted_arms_have_one_form_when_p0_agrees(sources):
    """With equal probabilities the two arms of a view have equal references and scores."""
    def agree(x):
        """Observed inputs whose fitted p0 is replaced by the true one."""
        observed = access.observe(sources, x)
        truth = observed.p0[access.TRUE].values
        assert (observed.p0[access.FITTED].values != truth).any()
        return observed._replace(p0={
            name: replace(part, values=truth) for name, part in observed.p0.items()})

    x, y = y0.sample_labeled(sources.concept, d0.NORM, 512, replicate=1)
    path, labels = y0.sample_labeled(sources.concept, d0.HOLD, d0.TICKS, replicate=1)
    for pair in (JEPA_ARMS, RAW_ARMS):
        found = []
        for arm in map(access.ARMS.get, pair):
            status, kernel = access.fit_score(arm, agree(x), y, COMPLETE)
            scores, _ = access.score_arm(arm, kernel, agree(path[None]), labels[None])
            found.append((status, risk._reference_sha256(kernel.score), scores.tobytes()))
        assert found[0] == found[1] and found[0][0] == COMPLETE


def test_local_score_matches_direct_windows(sources, sealed):
    """The scalar arm is the NORM-scaled (Y - p0) h in the fixed two-window scan."""
    concept = sources.concept

    def direct(x, y):
        """Local score from the written Y0 law."""
        z = (x[:, [0, 8, 1, 9]] - np.array(concept.center)) / np.array(concept.scale)
        p0 = 1.0 / (1.0 + np.exp(-0.8 * np.tanh((z[:, 0] + z[:, 1]) / np.sqrt(2.0))))
        return (y - p0) * np.tanh(z[:, 2]) * np.tanh(z[:, 3])

    norm = direct(*y0.sample_labeled(concept, d0.NORM, 512, replicate=FIRST[d0.NORM]))
    x, y = y0.sample_labeled(concept, d0.HOLD, d0.TICKS, replicate=7)
    s = (direct(x, y) - norm.mean()) / norm.std()
    scores, status = access.score_arm(
        access.ARMS[SCALAR], sealed.kernels[SCALAR], access.observe(sources, x[None]), y[None])
    assert status.tolist() == ["OK"] and np.isneginf(scores[0, :64]).all()
    for tick in (65, 128, d0.TICKS):
        shifts = [w * (s[tick - w:tick].mean() - s[tick - 2 * w:tick - w].mean()) ** 2 / 2.0
                  for w in (16, 32, 64) if tick >= 2 * w]
        assert scores[0, tick - 1] == pytest.approx(max(shifts), rel=1e-8)


def test_references_use_norm_and_cutoffs_use_cal_only(sources, sealed):
    """Final counters change nothing, CAL moves cutoffs only, and NORM moves references."""
    bases = range(FIRST[d0.CAL], FIRST[d0.CAL] + 19)
    x, y = y2._stack(y0.sample_labeled(sources.concept, d0.CAL, d0.TICKS, replicate=base)
                     for base in bases)
    observed, seals = access.observe(sources, x), {}
    for name, monitor in sealed.monitors.items():
        scores, _ = access.score_arm(access.ARMS[name], sealed.kernels[name], observed, y)
        assert monitor.threshold.boundary == scores.max() and not monitor.hits
        assert monitor.threshold.rank_level == 0.05
    for role in (d0.HOLD, d0.CAL, d0.NORM):
        seals[role] = access.seal(sources, replace(PLAN, first={**FIRST, role: 1}), {}).fields
    assert seals[d0.HOLD] == sealed.fields
    for name, kept in sealed.fields.items():
        for field, role in (("boundary", d0.CAL), ("score_reference_sha256", d0.NORM)):
            assert seals[role][name][field] != kept[field]
        assert seals[d0.CAL][name]["score_reference_sha256"] == kept["score_reference_sha256"]


def test_first_hits_prealarms_and_paired_outcomes():
    """A prealarm costs the cap, and each contrast is one difference per base."""
    fitted, true = JEPA_ARMS
    hold, early = np.array([-1, 70, -1, -1]), np.array([125, 130, 251, -1])
    hits = {**dict.fromkeys(access.ARMS, np.array([126, 130, -1, 250])), fitted: early}
    described = {name: {"score_arm": name} for name in access.ARMS}
    sets = {role: {"role": role} for role in access.FINALS}
    failed, gate = {role: {} for role in access.FINALS}, {"gate": y2.GATE_VALID}

    def table():
        """ALT rows by arm, and the metric rows of the first contrast."""
        monitors = {name: r0.Monitor(COMPLETE, None, {d0.HOLD: hold, d0.ALT: part})
                    for name, part in hits.items()}
        rows = access.outcome_rows(described, monitors, sets, failed, gate)
        pairs = access.contrast_rows(described, monitors, sets, gate)
        return ({row["score_arm"]: row for row in rows if row["role"] == d0.ALT},
                {row["metric"]: row for row in pairs if row["reference_score_arm"] == fitted})

    arms, pair = table()
    row = arms[fitted]
    assert [row[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm")] == [1] * 4
    assert (row["useful_recall"], row["prealarm_rate"], row["mean_loss"]) == (0.25, 0.25, 95.0)
    assert (row["mean_delay"], row["hold_risk"]) == (5.0, 0.25)
    loss = pair[r0.LOSS]
    assert (loss["delta"], loss["se"], loss["deff"]) == (-31.0, pytest.approx(31.0), 1.0)
    assert (loss["score_arm"], loss["hold_risk"], loss["reference_hold_risk"]) == (
        true, 0.25, 0.25)
    assert (pair[r0.USEFUL]["delta"], pair[r0.PREALARM]["delta"]) == (0.5, -0.25)
    hits[fitted] = np.array([0, 130, 251, -1])
    arms, pair = table()
    assert arms[fitted]["status"] == y2.WITHHELD and arms[SCALAR]["status"] == COMPLETE
    assert pair[r0.LOSS]["status"] == r0.PAIR_INVALID and "delta" not in pair[r0.LOSS]


@pytest.mark.parametrize("fault, status", (
    ("constant", r0.NORM_CONSTANT), ("nan", r0.NORM_NONFINITE), ("cal", r0.CAL_INVALID)))
def test_unusable_view_keeps_explicit_rows(monkeypatch, families, sources, fault, status):
    """A failed view empties its own arms and contrasts, and RAW64 and the scalar stay usable."""
    real = families[0].encode
    path, _ = y0.sample_labeled(sources.concept, d0.CAL, d0.TICKS, replicate=FIRST[d0.CAL])

    def encode(rows):
        """Constant tokens, or NaN on every row or on one CAL tick."""
        if fault == "constant":
            return np.zeros_like(real(rows))
        return np.where((fault == "nan") | (rows[:, :1] == path[200, 0]), np.nan, real(rows))

    table = run_stub(monkeypatch, [families[0]._replace(encode=encode), families[1]])
    contrast = table["record"] == r0.CONTRAST
    broken = table["score_arm"].isin(JEPA_ARMS) | table["reference_score_arm"].isin(JEPA_ARMS)
    usable = table["score_arm"].notna() & ~broken
    assert set(table.loc[broken & ~contrast, "status"]) == {status}
    assert set(table.loc[broken & contrast, "status"]) == {r0.PAIR_UNUSABLE}
    assert set(table.loc[usable, "status"]) == {COMPLETE}
    measured = ["useful_recall", "n_alarm", "delta"]
    assert table.loc[broken, measured].isna().all().all()


def test_incomplete_head_blocks_the_fitted_arms_only(monkeypatch, families):
    """Without a head the fitted arms keep its status, and the privileged arms still run."""
    real = access.fit_head

    def incomplete(*args, **options):
        """The real result after a failed solver."""
        return replace(real(*args, **options), status=h1.INCOMPLETE_SOLVER, selected=None,
                       head=None, train_score=None, dev_score=None)

    monkeypatch.setattr(access, "fit_head", incomplete)
    table = run_stub(monkeypatch, families)
    arms, pairs = (table[table["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    fitted, swapped = arms["p0_access"] == access.FITTED, pairs["contrast"] == access.PAIRS[0][0]
    assert set(arms.loc[fitted, "status"]) == {h1.INCOMPLETE_SOLVER}
    assert set(pairs.loc[swapped, "status"]) == {r0.PAIR_UNUSABLE}
    assert set(arms.loc[~fitted, "status"]) == set(pairs.loc[~swapped, "status"]) == {COMPLETE}


def test_offline_probes_cannot_change_a_sequential_row(monkeypatch, published, families):
    """Other DIAG rows with flipped labels move the proxy and leave every other row equal."""
    real = l15.draw_split

    def other(concept, replicate, n):
        """A different split with reversed labels."""
        split = real(concept, replicate + 7, n)
        return replace(split, y=1 - split.y)

    monkeypatch.setattr(l15, "draw_split", other)
    table = run_stub(monkeypatch, families)
    offline = table["record"].isin(OFFLINE)
    pd.testing.assert_frame_equal(table[~offline], published.table[~offline])
    moved = table["explained_score"] != published.table["explained_score"]
    assert offline.sum() == 3 and moved[offline].all()


def test_published_table_tracks_access_labels_and_lineage(published, sources):
    """One head serves both fitted arms, label use is explicit and every cohort is identified."""
    table = published.table
    assert list(published.csv) == list(access.COLUMNS) and len(published.csv) == len(table) == 37
    assert published.digest in published.printed and "peak_rss_kib" in published.printed
    assert table["record"].value_counts().to_dict() == {
        "FIT": 2, y2.HEAD: 1, access.CUT: 5, r0.ARM: 10, r0.CONTRAST: 16, l15.PROBE: 2,
        i0.CONTROL: 1}
    assert set(table["offered_head_train_labels"]) == {8192}
    assert set(table["offered_head_dev_labels"]) == {2048}
    cuts = table[table["record"] == access.CUT].set_index("score_arm")
    assert cuts["used_head_train_labels"].tolist() == [8192, 0, 8192, 0, 0]
    assert cuts["used_head_dev_labels"].tolist() == [2048, 0, 2048, 0, 0]
    assert cuts["privileged"].tolist() == [False, True, False, True, True]
    fitted = cuts.loc[[JEPA_ARMS[0], RAW_ARMS[0]]]
    for name in ("head_sha256", "norm_p0_sha256"):
        assert fitted[name].notna().all() and fitted[name].nunique() == 1
    assert cuts.drop(fitted.index)["head_sha256"].isna().all()
    x, y = y2._stack(y0.sample_labeled(sources.concept, d0.HOLD, d0.TICKS, replicate=base)
                     for base in range(FIRST[d0.HOLD], FIRST[d0.HOLD] + PLAN.n[d0.HOLD]))
    hold = table[table["role"] == d0.HOLD]
    assert set(hold["x_sha256"]) == {array_sha256(x)} and set(hold["y_sha256"]) == {array_sha256(y)}
    alt = table[table["role"] == d0.ALT]
    assert (alt["x_sha256"] == alt["null_x_sha256"]).all()
    assert (alt["y_sha256"] != alt["null_y_sha256"]).all()


def test_offline_rows_are_signed_linear_proxies_on_held_out_scores(published, sources):
    """Each value is the mean of 2 s m - m^2 on assessment rows, and m = s is the anchor."""
    first, concept = FIRST[d0.DIAG], sources.concept
    fit, held = (l15.draw_split(concept, first + at, PLAN.n[d0.DIAG]) for at in (0, 1))
    rows = published.table[published.table["record"].isin(OFFLINE)].set_index("arm")
    assert list(rows.index) == [i0.XY_IDENTITY, JEPA, RAW] and rows["score_arm"].isna().all()
    expected = {i0.XY_IDENTITY: held.score}
    for key, encode in sources.encoders.items():
        probe = l15.fit_probe(encode(fit.x), fit.y, fit.score, l15.LINEAR)
        expected[key[1]] = l15.predict(probe, encode(held.x), held.y)[1]
    for arm, m in expected.items():
        value = (2.0 * held.score * m - m ** 2).mean()
        assert rows.loc[arm, "explained_score"] == pytest.approx(value)
        assert rows.loc[arm, "normalized"] == pytest.approx(value / held.information.mean())
    assert set(rows["probe_evaluation"]) == {access.TRUE_SCORE}

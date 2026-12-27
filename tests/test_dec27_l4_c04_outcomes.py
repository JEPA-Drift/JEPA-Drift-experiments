"""Focused C04 outcome checks on one reduced toy study; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_c04_outcomes as c04r
from experiments import dec27_l4_c04_reference as ref
from experiments import dec27_l4_c04_scores as c04
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

WORLD, COMMIT = d0.make_world(e0.SEED, e0.SMOKE.world_id), "0123456789" * 4
SIZES = {d0.NORM: 4, d0.CAL: 40, d0.HOLD: 6, d0.ALT: 4}
STAGES = (("cache", d0.HOLD), ("hold", d0.HOLD), ("cache", d0.ALT), ("alt", d0.ALT))
LOAD, SCORE, CELL = b01.load_arrays, c04.score_arm, ["grid", "view", "arm", "condition"]
CHECKED = ("norm", "norm arrays", "HOLD reservoir", "hold-clean", "hold-x2")
FIRST, LAST = "REFERENCE_ACCESS JEPA", "MATCHED_MEMORY PCA CLEAN COMMON_MINUS_ORIGINAL_CLOCK"


def change(name, row, value):
    """Edit of one cell of a table."""
    def edit(table):
        table.loc[row, name] = value
        return table
    return edit


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="n_active"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD seal_sha256 agreement": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD first_score_tick agreement": lambda table: table.assign(first_score_tick=65),
    "HOLD boundary agreement": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    f"HOLD {FIRST} ADJACENT CLEAN risk link": change("hold_risk_base_any", 0, 0.123),
    f"HOLD {FIRST} ADJACENT PRIVATE_SCALE_X2 risk link": change("hold_n_invalid_pos", 1, 1),
    f"HOLD {FIRST} CLEAN INDEPENDENT_MINUS_ADJACENT ALARM risk links": change(
        "baseline_hold_risk_sign_mean", 39, 0.123),
    f"HOLD {LAST} ALARM_BASE_ANY contrast": change("delta", 94, 0.51)}
# Change of a seal whose digest is then renewed and published, by the start of its refusal.
SEALS = {
    "seal alpha": lambda seal: seal["design"].update(alpha=0.025),
    "seal grids": lambda seal: seal["design"]["grids"]["MATCHED_MEMORY"]["strata"].append("X2"),
    "seal arms": lambda seal: seal["design"]["arms"]["ADJACENT"].update(first_score_tick=65),
    "seal sources": lambda seal: seal["design"].update(sources={}),
    "seal CAL identities": lambda seal: seal["reservoir"].update(role=d0.HOLD),
    "seal cutoffs": lambda seal: seal["cuts"].pop(),
    "seal thresholds": lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9),
    "sealed norm": lambda seal: seal["norm"].update(input_sha256="other")}


def codes(index, rows):
    """Toy codes of one view, which are not odd, so each sign has its own codes."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * np.abs(rows[:, 56:])


def toy_views():
    """Four distinct toy views with the fields that B01 and L24 check."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": WORLD.seed,
              "world_id": WORLD.world_id, "init_id": 0, "cell": WORLD.kind}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        role = d0.PRETRAIN if readout == l12.TOKEN else l24.l03.NOT_FITTED
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN, "readout_fit_role": role,
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(codes, index), np.asarray)
    return views


def watch(patch):
    """List that receives every manifest, array directory, reservoir and view load."""
    opened = []

    def spy(module, name, label):
        """Record the label of every call of one function."""
        original = getattr(module, name)

        def call(*args, **named):
            opened.append(label(*args))
            return original(*args, **named)
        patch.setattr(module, name, call)

    spy(b03, "read_manifest", lambda root, name: name)
    spy(b01, "load_arrays", lambda path: f"{path.name} arrays")
    spy(ref, "read_manifest", lambda path, role, root: f"{role} reservoir")
    spy(ref, "write_reservoir", lambda views, role, path: f"new {role} reservoir")
    spy(l24, "load_views", lambda *args: "views")
    return opened


def run(study, stage, role):
    """Exit status of one stage of a final role on the files of study."""
    found = [stage, "--cache-root", study.root, "--seal", study.seal,
             "--seal-sha256", study.seal_sha256]
    if role == d0.ALT:
        found += ["--hold-table", study.hold, "--hold-sha256", study.hold_sha256,
                  "--hold-reservoir", study.reservoirs / d0.HOLD]
    if stage == "cache":
        found += ["--role", role, "--reservoir", study.target / role, "--source-csv", "l05.csv",
                  "--checkpoint-dir", "l13", "--device", "cuda:0", "--code-commit", COMMIT]
    else:
        found += ["--reservoir", study.reservoirs / role, "--output", study.out / f"{role}.csv",
                  "--base-output", study.out / f"{role}-hits.csv"]
    return c04r.main(list(map(str, found)))


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All stages of one reduced study in the smoke world, with everything that each opened."""
    path, chunks = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(
        root=path / "b03", reservoirs=path / "reservoirs", target=path / "reservoirs",
        out=path / "out", seal=path / "seal.json", hold=path / "out" / "HOLD.csv", opened={})

    def score(arm, fit, block, reference=None):
        """Record the number of bases of one block and score it."""
        chunks.append(len(block))
        return SCORE(arm, fit, block, reference)

    with pytest.MonkeyPatch.context() as patch:
        for role, n_base in SIZES.items():
            patch.setitem(b01.KEYS, role, b01.KEYS[role]._replace(n_base=n_base))
        patch.setattr(b01, "UNIT", SimpleNamespace(world_id=WORLD.world_id, init_id=0))
        patch.setattr(l24, "load_views", lambda *args, device: toy_views())
        for directory in (found.root, found.reservoirs, found.out):
            directory.mkdir()
        for name in ("norm", *(name for pair in b03.PAIRS.values() for name in pair)):
            b01.write_cohort(toy_views(), b03.COHORTS[name], found.root / name, world=WORLD,
                             code_commit=COMMIT)
        ref.write_reservoir(toy_views(), d0.CAL, found.reservoirs / d0.CAL,
                            cache_root=found.root, code_commit=COMMIT)
        patch.setattr(c04, "score_arm", score)
        opened = watch(patch)
        assert c04r.main(["seal", "--cache-root", str(found.root), "--reservoir", str(
            found.reservoirs / d0.CAL), "--output", str(found.seal)]) == 0
        found.opened["seal"], found.chunks = list(opened), list(chunks)
        found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
        for stage, role in STAGES:
            opened.clear()
            assert run(found, stage, role) == 0
            found.opened[stage, role] = list(opened)
            if stage == "hold":
                found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        yield found


def scores(study, role, fits, view, arm, stratum):
    """(base, sign, tick) scores of one cell, all bases at once."""
    name = dict(zip(b01.STRATA, b03.PAIRS[role]))[stratum]
    extra = None
    if arm == c04.INDEPENDENT:
        extra = np.load(study.reservoirs / role / f"{view}.npy")
    return SCORE(arm, fits[view], LOAD(study.root / name)[view], extra).path


def material(study, role):
    """(Sealed, {stratum: manifest}, reservoir manifest) of one role."""
    places = zip(b01.STRATA, b03.PAIRS[role])
    manifests = {stratum: json.loads((study.root / name / b01.READY_FILE).read_text())
                 for stratum, name in places}
    reservoir = json.loads((study.reservoirs / role / b01.READY_FILE).read_text())
    return c04r.read_seal(study.seal, study.seal_sha256), manifests, reservoir


def toy_hits(role):
    """Arbitrary first hits of every cell, on both sides of every outcome limit."""
    rng, ticks = np.random.default_rng(20261227), [-1, 125, 126, 180, 250, 251]
    return {cell: rng.choice(ticks, size=(SIZES[role], 2)) for cell in c04r.CELLS}


def test_the_locked_grids():
    """Exact arms, views, conditions, starts, reference rows and contrasts, and nothing else."""
    windows = "ADJACENT", "INDEPENDENT_REFERENCE", "PREFIX_REFERENCE"
    pages = "PAGE_HISTORICAL", "PAGE_MATCHED", "PAGE_MATCHED_COMMON", "PAGE_BOUNDED_COMMON"
    assert c04r.CELLS == (
        *product(["REFERENCE_ACCESS"], b03.VIEWS, windows, ("CLEAN", "PRIVATE_SCALE_X2")),
        *product(["MATCHED_MEMORY"], ("JEPA", "RECONSTRUCTION", "PCA"), ("ADJACENT", *pages),
                 ("CLEAN",)))
    sizes = [len(part) for part in (c04r.CUTS, c04r.CELLS, c04r.SCANS, c04r.PLACES)]
    assert (sizes, len(b03.VIEWS), c04r.ALPHA) == ([27, 39, 36, 28], 4, 0.05)
    bank = "16 32 64"
    assert {arm: tuple(c04r.budget(arm).values()) for arm in (*windows, *pages)} == {
        "ADJACENT": (bank, 128, 248, None, 0, 0),
        "INDEPENDENT_REFERENCE": (bank, 128, 248, None, 64, 0),
        "PREFIX_REFERENCE": (bank, 128, 248, None, 0, 64),
        "PAGE_HISTORICAL": (f"{bank} 128", 65, 311, None, 0, 0),
        "PAGE_MATCHED": (bank, 65, 311, None, 0, 0),
        "PAGE_MATCHED_COMMON": (bank, 128, 248, None, 0, 0),
        "PAGE_BOUNDED_COMMON": (bank, 128, 248, 64, 0, 0)}
    assert [list(grid.contrasts.values()) for grid in c04r.GRIDS.values()] == [
        [(windows[1], windows[0]), (windows[2], windows[0])],
        [(pages[1], pages[0]), (pages[2], windows[0]), (pages[3], pages[2]),
         (pages[2], pages[1])]]


def test_one_maximum_per_base_and_strict_crossing():
    """Both profiles keep the historical rank, ties do not alarm and a late failure is kept."""
    ranks = np.arange(40.0)
    maxima = {d0.CLEAN: np.stack([np.full(40, -1.0), np.minimum(ranks, 37.0)], axis=1),
              d0.PRIVATE_SCALE_X2: np.stack([ranks, -ranks], axis=1)}
    reduced = {stratum: values.max(axis=1) for stratum, values in maxima.items()}
    composite = c04r.calibrate(maxima)
    assert composite == monitor.calibrate(reduced, np.arange(40), role=d0.CAL, alpha=0.05)
    clean = c04r.calibrate({d0.CLEAN: maxima[d0.CLEAN]})
    assert (composite.boundary, clean.boundary, clean.rank_level) == (38.0, 37.0, 2 / 41)
    assert (clean.binding, clean.stratum_boundaries) == ((d0.CLEAN,), {d0.CLEAN: 37.0})
    paths = np.full((1, 2, 375), -np.inf)
    paths[0, :, 127:] = 37.0
    paths[0, 0, 139], paths[0, 1, 200:] = 37.5, np.nan
    assert c04r.first_hits([clean, composite], paths).tolist() == [[[140, -1], [0, 0]]]


def test_the_seal_reads_norm_and_cal_only(study):
    """Sealed cutoffs equal a direct ranking, from bounded blocks and one scoring per cell."""
    names = "norm", "cal-clean", "cal-x2"
    assert set(study.opened["seal"]) == {
        "CAL reservoir", *names, *(f"{name} arrays" for name in names)}
    assert (max(study.chunks), sum(study.chunks)) == (32, 36 * 40)
    sealed = c04r.read_seal(study.seal, study.seal_sha256)
    fits = b03.refit(study.root, sealed)
    assert list(sealed.cuts) == list(c04r.CUTS)
    for (grid, view, arm), cut in sealed.cuts.items():
        expected = {stratum: np.sort(scores(
            study, d0.CAL, fits, view, arm, stratum).max(axis=(1, 2)))[38]
            for stratum in c04r.GRIDS[grid].strata}
        assert cut.stratum_boundaries == pytest.approx(expected)
        assert cut.boundary == max(cut.stratum_boundaries.values())
        assert (cut.rank_level, cut.n_base, cut.ticks) == (2 / 41, 40, 375)


def test_tables_agree_with_direct_first_hits(study):
    """Every arm and private hit follows from the scores, and ALT carries the HOLD links."""
    tables = {role: read(study.out / f"{role}.csv") for role in (d0.HOLD, d0.ALT)}
    sealed = c04r.read_seal(study.seal, study.seal_sha256)
    fits = b03.refit(study.root, sealed)
    for (role, table), n_metric in zip(tables.items(), (2, 3)):
        path = study.out / f"{role}-hits.csv"
        arms, private = table[table["record"] == r0.ARM].set_index(CELL), read(path)
        assert tuple(arms.index) == c04r.CELLS and len(table) == 39 + 28 * n_metric
        assert set(table["base_csv_sha256"]) == {e0._sha256(path.read_bytes())}
        assert path.stat().st_mode & 0o777 == 0o400 and len(private) == 39 * 2 * SIZES[role]
        groups = private.groupby(CELL)["first_hit"]
        for cell in c04r.CELLS:
            crossed = scores(study, role, fits, *cell[1:]) > sealed.cuts[cell[:3]].boundary
            first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
            hits, row = groups.get_group(cell).fillna(-1).to_numpy(), arms.loc[cell]
            np.testing.assert_array_equal(hits, first.reshape(-1))
            if role == d0.HOLD:
                found = row["hold_risk_base_any"], row["hold_risk_sign_mean"]
                expected = (first > 0).any(axis=1).mean(), (first > 0).mean()
            else:
                useful = (first >= 126) & (first <= 250)
                found = row["useful_recall"], row["mean_loss"]
                expected = useful.mean(), np.where(useful, first - 125, 125).mean()
            assert found == pytest.approx(expected)
    links = [table.loc[table["record"] == r0.ARM, list(c04r.LINK)] for table in tables.values()]
    pd.testing.assert_frame_equal(*links)
    assert set(tables[d0.ALT]["hold_csv_sha256"]) == {study.hold_sha256}
    assert set(tables[d0.HOLD]["claim"]) == {"EXPLORATORY_OBSERVED_OPERATING_POINTS"}


def test_each_role_opens_after_its_checks(study):
    """HOLD stages open no ALT file, and ALT stages check the HOLD files first."""
    for place in STAGES[:2]:
        assert not [name for name in study.opened[place] if "alt" in name.lower()]
    for place in STAGES[2:]:
        names = study.opened[place]
        first = min(index for index, name in enumerate(names) if "alt" in name.lower())
        assert set(CHECKED) <= set(names[:first])
    names = study.opened["cache", d0.ALT]
    assert names.index("HOLD reservoir") < names.index("views")
    for stage, role in STAGES:
        with pytest.raises(FileExistsError):
            run(study, stage, role)
    for stage, role in (("hold", d0.ALT), ("alt", d0.HOLD)):
        with pytest.raises(SystemExit):
            run(study, stage, role)


def test_contrasts_pair_the_bases(study):
    """Each delta is arm minus baseline with one difference per base, beside both HOLD sides."""
    sealed, *held = material(study, d0.HOLD)
    holds = c04r.build_table(d0.HOLD, sealed, *held, toy_hits(d0.HOLD))
    links = {cell: {name: row[name] for name in c04r.LINK}
             for cell, row in zip(c04r.CELLS, holds.to_dict("records"))}
    hits = toy_hits(d0.ALT)
    table = c04r.build_table(d0.ALT, *material(study, d0.ALT), hits, links=links)
    useful = {cell: (found >= 126) & (found <= 250) for cell, found in hits.items()}
    values = {
        r0.LOSS: {cell: np.where(useful[cell], hits[cell] - 125, 125) for cell in hits},
        r0.USEFUL: useful, r0.PREALARM: {cell: found == 125 for cell, found in hits.items()}}
    rows = table[table["record"] == r0.CONTRAST].to_dict("records")
    assert len(rows) == 28 * 3
    for (place, metric), row in zip(product(c04r.PLACES, values), rows):
        left, right = c04r.cells_of(place)
        gap = values[metric][left].mean(axis=1) - values[metric][right].mean(axis=1)
        assert (row["arm"], row["baseline_arm"], row["metric"]) == (left[2], right[2], metric)
        assert (row["delta"], row["n_pairs"]) == (pytest.approx(gap.mean(), abs=1e-12), 4)
        if gap.std() > 0:
            assert row["se"] == pytest.approx(gap.std(ddof=1) / 2)
        for prefix, cell in (("", left), ("baseline_", right)):
            assert {name: row[prefix + name] for name in c04r.LINK} == links[cell]
            assert row[f"{prefix}first_score_tick"] == c04.ARMS[cell[2]].first_tick
            assert row[f"{prefix}extra_reference_rows"] == c04.ARMS[cell[2]].extra_rows


def test_invalid_hold_paths_stay_in_the_tables(study, tmp_path):
    """A failed path withholds its readings only, and ALT still links to the complete table."""
    (sealed, *held), hits = material(study, d0.HOLD), toy_hits(d0.HOLD)
    cell, path = c04r.CELLS[0], tmp_path / "hold.csv"
    hits[cell][0] = monitor.INVALID, monitor.NO_ALARM
    table = c04r.build_table(d0.HOLD, sealed, *held, hits).assign(base_csv_sha256="a" * 64)
    digest = e0.publish(table, path)
    assert (table["status"] == r0.PAIR_INVALID).sum() == 2 * 2
    links = c04r.read_hold(path, digest, study.root, sealed, held[1])
    found = links[cell]
    assert (found["hold_status"], found["hold_n_invalid_any"]) == (risk.WITHHELD, 1)
    assert [found[name] for name in b03.RISK] == [None, None]
    alt = c04r.build_table(d0.ALT, *material(study, d0.ALT), toy_hits(d0.ALT), links=links)
    row = alt.iloc[0]
    assert pd.isna(row["hold_risk_base_any"]) and np.isfinite(row["useful_recall"])


def refuse(study, opened, stages, message, allowed):
    """Every stage raises the message, opens nothing that is not allowed and writes nothing."""
    for stage, role in stages:
        with pytest.raises(ValueError, match=message):
            run(study, stage, role)
    assert set(opened) <= set(allowed)
    assert not [*study.target.iterdir(), *study.out.iterdir()]


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The files of study with empty output directories, and a record of what is opened."""
    for name in ("target", "out"):
        (tmp_path / name).mkdir()
    found = {**vars(study), "target": tmp_path / "target", "out": tmp_path / "out"}
    return SimpleNamespace(**found), watch(monkeypatch)


def test_unpublished_digests_open_no_final_role(closed):
    """The seal digest comes before NORM, and the HOLD file digest before any ALT file."""
    study, opened = closed
    published, study.seal_sha256 = study.seal_sha256, "f" * 64
    refuse(study, opened, STAGES, "published seal sha256 is", ())
    study.seal_sha256, study.hold_sha256 = published, "f" * 64
    refuse(study, opened, STAGES[2:], "HOLD file sha256 is", CHECKED)


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(closed, tmp_path, message):
    """Another choice, identity, cutoff or NORM is refused even with a renewed digest."""
    study, opened = closed
    seal = json.loads(study.seal.read_text())
    del seal["seal_sha256"]
    SEALS[message](seal)
    study.seal, study.seal_sha256 = tmp_path / "seal.json", risk._json_sha256(seal)
    study.seal.write_text(json.dumps({**seal, "seal_sha256": study.seal_sha256}))
    refuse(study, opened, STAGES, f"{message} is", ("norm", "norm arrays"))


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, tmp_path, message):
    """A missing column or row, another start, risk, link or delta fails with a renewed digest."""
    study, opened = closed
    table, study.hold = read(study.hold), tmp_path / "hold.csv"
    EDITS[message](table).to_csv(study.hold, index=False)
    study.hold_sha256 = e0._sha256(study.hold.read_bytes())
    refuse(study, opened, STAGES[2:], f"{message} is", CHECKED)


def test_a_reservoir_belongs_to_its_seal(closed, tmp_path):
    """A HOLD reservoir that was written under another seal is refused before any HOLD array."""
    study, opened = closed
    shutil.copytree(study.reservoirs / d0.HOLD, tmp_path / d0.HOLD)
    path, study.reservoirs = tmp_path / d0.HOLD / b01.READY_FILE, tmp_path
    manifest = json.loads(path.read_text())
    manifest["gates"]["cal_seal_sha256"] = "c" * 64
    path.write_text(json.dumps(manifest))
    refuse(study, opened, STAGES[1:3], "HOLD reservoir gates is", CHECKED)

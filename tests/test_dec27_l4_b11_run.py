"""Focused B11-R checks on one reduced toy study; run `python -m pytest` from the root."""
import json
import shutil
from functools import partial
from itertools import product
from types import MappingProxyType, SimpleNamespace

import numpy as np
import pytest

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b05_run as b05r
from experiments import dec27_l4_b11 as b11
from experiments import dec27_l4_b11_run as run
from experiments import masked_night_data as d0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0

WORLD, COMMIT, LOAD = d0.make_world(e0.SEED, 101), "0123456789" * 4, b01.load_arrays
SIZES = {d0.NORM: 4, b01.DEV: 3, d0.CAL: 40, d0.HOLD: 6, d0.ALT: 4}
# Locked values and old seal digests, read before the toy study replaces them.
LOCKED = run.N_CAL, run.RANK, run.ALPHA, run.WORLD, run.WIDTH
PUBLISHED = {arm: study.seal_sha256 for arm, study in run.STUDIES.items()}
JOINT, PAGE, BANK = run.JOINT, run.LOCATION, run.SPREAD
CELL, CLEAN, SCALED = ["target", "view", "condition", "arm"], *b01.STRATA
NULLS = {"norm", "norm arrays", "dev-null", "dev-null arrays"}
HELD = {*NULLS, "hold-clean", "hold-x2"}
COHORTS = {**{name: cohort for name, cohort in b03.COHORTS.items() if name != "dev-mean"},
           **b05r.CHANGED}
DIRECTORIES = {d0.HOLD: {b01.NO_TARGET: b03.PAIRS[d0.HOLD]}, d0.ALT: {
    d0.MEAN: b03.PAIRS[d0.ALT], d0.COVARIANCE: tuple(b05r.CHANGED)}}
NAMES = {"seal": "SEAL.json", "hold": "HOLD.csv", "alt": "ALT.csv"}
OPTIONS = {f"--{study}-{kind}-file-sha256": (arm, NAMES[kind])
           for (arm, study), kind in product(((PAGE, "b03"), (BANK, "b05")), ("seal", "hold"))}


def change(name, row, value):
    """Edit of one float cell of a table."""
    def edit(table):
        table[name] = table[name].astype(float)
        table.loc[row, name] = value
        return table
    return edit


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="old_hold_risk_base_any"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD seal_sha256 agreement": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD code_commit agreement": lambda table: table.assign(code_commit=COMMIT.lstrip("0")),
    "HOLD boundary agreement": change("boundary", 0, 1e9),
    "HOLD old_hold_risk_base_any agreement": change("old_hold_risk_base_any", 1, 0.123),
    f"HOLD JEPA CLEAN {JOINT} risk link": change("hold_risk_base_any", 0, 0.123),
    f"HOLD JEPA CLEAN {PAGE} {r0.ALARM} risk links": change(
        "reference_hold_risk_sign_mean", 24, 0.123),
    f"HOLD PCA {SCALED} {BANK} {b03.ALARM_ANY} contrast": change("delta", 55, 0.51)}
# Change of a seal whose digest is then renewed and published, by the start of its refusal.
SEALS = {
    "seal alpha": lambda seal: seal["design"].update(alpha=0.025),
    "seal sources": lambda seal: seal["design"].update(sources={}),
    "seal joint cutoffs": lambda seal: seal["cuts"].append(seal["cuts"][0]),
    f"seal JEPA {JOINT} cutoff": lambda seal: seal["cuts"][0]["cut"].update(boundary=1e9),
    f"seal {PAGE} CAL identities": lambda seal: seal["references"][PAGE].update(cal={}),
    "sealed scales agreement": lambda seal: seal["scales"]["JEPA"].update({PAGE: 1.0}),
    "sealed references agreement": lambda seal: seal["references"][BANK].update(study="other")}
# Changed manifest field of an ALT cache, by the start of its refusal.
FOREIGN = {
    f"ALT {d0.COVARIANCE} {CLEAN} common prefix": ("alt-cov-clean", "prefix_sha256"),
    f"ALT {d0.MEAN} {SCALED} target_sha256": ("alt-mean-x2", "target_sha256")}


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
    """List that receives every manifest and every array directory that is opened."""
    opened = []

    def spy(module, name, label):
        """Record the label of every call of one function."""
        original = getattr(module, name)

        def call(*args):
            opened.append(label(*args))
            return original(*args)
        patch.setattr(module, name, call)

    spy(b03, "read_manifest", lambda root, name: name)
    spy(b05r, "read_changed", lambda root, name, norm, target: name)
    spy(b01, "load_arrays", lambda path: f"{path.name} arrays")
    return opened


def execute(study, stage):
    """Exit status of one stage on the files of study."""
    found = [stage, "--cache-root", study.root, "--scales", study.scales,
             "--results-root", study.results, "--output", study.out / NAMES[stage]]
    if stage == "seal":
        found += ["--scales-sha256", study.scales_sha256]
        for name, (arm, file) in OPTIONS.items():
            found += [name, study.files[arm][file]]
    else:
        found += ["--seal", study.seal, "--seal-sha256", study.seal_sha256,
                  "--private-output", study.private / NAMES[stage]]
    if stage == "alt":
        found += ["--hold-table", study.hold, "--hold-sha256", study.hold_sha256]
    return run.main(list(map(str, found)))


def read(path):
    """Table of one published file."""
    return run.read_table(path.read_bytes())


def cohort_manifests(study, role):
    """{target: {condition: manifest}} of one role."""
    return {target: {
        stratum: json.loads((study.root / name / b01.READY_FILE).read_text())
        for stratum, name in zip(b01.STRATA, names)}
        for target, names in DIRECTORIES[role].items()}


def private_hits(study, role):
    """{cell: (base, sign) first hits} of one private file, -1 without an alarm."""
    table, cells = read(study.private / NAMES[role.lower()]), run.CELLS[role]
    found = table["first_hit"].fillna(-1).astype(int).to_numpy()
    return dict(zip(cells, found.reshape(len(cells), -1, 2)))


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """All stages of one reduced study after both old studies, with what each stage opened."""
    path = tmp_path_factory.mktemp("study")
    found = SimpleNamespace(
        root=path / "caches", results=path / "results", out=path / "out",
        private=path / "private", scales=path / "scales.json", seal=path / "out" / "SEAL.json",
        hold=path / "out" / "HOLD.csv", files={}, opened={})
    studies = {}
    with pytest.MonkeyPatch.context() as patch:
        for role, n_base in SIZES.items():
            patch.setitem(b01.KEYS, role, b01.KEYS[role]._replace(n_base=n_base))
        for directory in (found.root, found.results, found.out, found.private):
            directory.mkdir()
        for name, cohort in COHORTS.items():
            b01.write_cohort(toy_views(), cohort, found.root / name, world=WORLD,
                             code_commit=COMMIT)
        common = ["--cache-root", str(found.root), "--output"]
        for arm, old in run.STUDIES.items():
            folder = found.results / old.name
            folder.mkdir()
            seal, hold = folder / "SEAL.json", folder / "HOLD.csv"
            assert old.module.main(["seal", *common, str(seal)]) == 0
            assert old.module.main(["hold", *common, str(hold), "--seal", str(seal)]) == 0
            found.files[arm] = {
                file.name: e0._sha256(file.read_bytes()) for file in (seal, hold)}
            digest = json.loads(seal.read_text())["seal_sha256"]
            studies[arm] = old._replace(seal_sha256=digest)
        assert b11.main(["freeze", *common, str(found.scales)]) == 0
        found.scales_sha256 = json.loads(found.scales.read_text())["scales_sha256"]
        for name, value in (("STUDIES", studies), ("N_CAL", 40), ("RANK", 2)):
            patch.setattr(run, name, value)
        for stage in NAMES:
            with pytest.MonkeyPatch.context() as inner:
                found.opened[stage] = watch(inner)
                assert execute(found, stage) == 0
            if stage == "seal":
                found.seal_sha256 = json.loads(found.seal.read_text())["seal_sha256"]
            if stage == "hold":
                found.hold_sha256 = e0._sha256(found.hold.read_bytes())
        yield found


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The files of study with empty output directories, and a record of what is opened."""
    for name in ("out", "private"):
        (tmp_path / name).mkdir()
    found = {**vars(study), "out": tmp_path / "out", "private": tmp_path / "private"}
    return SimpleNamespace(**found), watch(monkeypatch)


def refuse(closed, stage, message, allowed):
    """The stage raises the message, opens nothing that is not allowed and writes nothing."""
    study, opened = closed
    with pytest.raises(ValueError, match=f"{message} is"):
        execute(study, stage)
    assert set(opened) <= set(allowed)
    assert not [*study.out.iterdir(), *study.private.iterdir()]


def test_the_locked_design():
    """World, views, rank, clock, old seals and the exact grid of each role."""
    assert LOCKED == (512, 25, 0.05, 101, 8) and int(0.05 * 513) == 25
    assert run.VIEWS == tuple(arm for _, arm, _ in risk.VIEWS) and len(run.VIEWS) == 4
    assert list(run.CLOCK.values()) == [375, 65, 125, 126, 250, 125]
    assert PUBLISHED == {
        PAGE: "5b333fcb7afecd0eeefe62ad3e6dce6872480f7b98d273ad6c8944a87eaa26fe",
        BANK: "ff73bfe50d5cf6043fc8440766d49dc5a22a5e3dd544d9a3b4b0eef1107829c7"}
    sizes = [(len(run.CELLS[role]), len(run.PAIRS[role]) * len(run.METRICS[role]))
             for role in (d0.HOLD, d0.ALT)]
    assert sizes == [(24, 32), (32, 48)]
    assert {(cell[0], cell[3]) for cell in run.CELLS[d0.ALT]} == {
        (d0.MEAN, JOINT), (d0.MEAN, PAGE), (d0.COVARIANCE, JOINT), (d0.COVARIANCE, BANK)}


def test_one_strict_rank_of_base_maxima(monkeypatch):
    """The cutoff is the 25th largest of 512 base maxima, in the condition where it is larger."""
    monkeypatch.setattr(run, "N_CAL", 512)
    monkeypatch.setattr(run, "RANK", 25)
    ranks = np.random.default_rng(20261227).permutation(512).astype(float)
    maxima = {CLEAN: np.stack([ranks, np.full(512, -1.0)], axis=1),
              SCALED: np.stack([-ranks, ranks + 0.5], axis=1)}
    cut = run.calibrate(maxima, np.arange(512))
    assert cut.stratum_boundaries == {CLEAN: 487.0, SCALED: 487.5}
    assert (cut.boundary, cut.binding, cut.rank_level) == (487.5, (SCALED,), 25 / 513)
    assert (maxima[SCALED].max(axis=1) > cut.boundary).sum() == 24
    path = np.full((1, 2, 375), -np.inf)
    path[0, :, 64:], path[0, 1, 200] = 487.5, 487.6
    hits = run.first_hits({("JEPA", JOINT): cut}, "JEPA", JOINT, path)
    assert hits.tolist() == [[-1, 201]]
    with pytest.raises(ValueError, match="joint cutoff is"):
        run.calibrate({name: part[:511] for name, part in maxima.items()}, np.arange(511))
    maxima[CLEAN][3, 1] = np.nan
    with pytest.raises(ValueError, match="finite numeric vector"):
        run.calibrate(maxima, np.arange(512))


def test_no_member_cutoff_enters_the_joint(study, monkeypatch):
    """One cutoff per view is the rank of scaled joint maxima, whatever the old cutoffs are."""
    seal, original = json.loads(study.seal.read_text()), run.read_references
    locked = b11.load_scales(study.root, study.scales)
    places = [(row["view"], row["arm"]) for row in seal["cuts"]]
    assert places == [(view, JOINT) for view in run.VIEWS]
    for row in seal["cuts"]:
        (view, cut), parts = (row["view"], row["cut"]), {}
        for stratum, name in zip(b01.STRATA, b03.PAIRS[d0.CAL]):
            members = b11.member_scores(locked.fits[view], LOAD(study.root / name)[view])
            scaled = [members[arm].path[..., 64:] / locked.scales[view][arm] for arm in b11.MEMBERS]
            parts[stratum] = np.sort(np.max(scaled, axis=(0, 2, 3)))[38]
        assert cut["stratum_boundaries"] == pytest.approx(parts)
        assert cut["boundary"] == max(cut["stratum_boundaries"].values())

    def moved(*args):
        """Both old studies with ten times their cutoffs."""
        found, seals = original(*args)
        for cut in (cut for part in found.values() for cut in part["cuts"].values()):
            cut["boundary"] *= 10.0
        return found, seals

    monkeypatch.setattr(run, "read_references", moved)
    again = run.make_seal(
        study.root, study.scales, study.scales_sha256, study.results, study.files)
    assert again["cuts"] == seal["cuts"] and again["references"] != seal["references"]


def test_tables_follow_from_direct_first_hits(study):
    """Every private hit and arm reading follows from the B11 scores at the sealed cutoffs."""
    sealed = run.read_seal(study.seal, study.seal_sha256)
    locked = b11.load_scales(study.root, study.scales)
    for role, targets in DIRECTORIES.items():
        path, hits = study.private / NAMES[role.lower()], private_hits(study, role)
        table = read(study.out / path.name)
        arms = table[table["record"] == r0.ARM].set_index(CELL)
        assert tuple(arms.index) == run.CELLS[role] and set(table["status"]) == {r0.COMPLETE}
        assert set(table["base_csv_sha256"]) == {e0._sha256(path.read_bytes())}
        assert path.stat().st_mode & 0o777 == 0o400
        for cell, found in hits.items():
            target, view, stratum, arm = cell
            name = dict(zip(b01.STRATA, targets[target]))[stratum]
            scored = b11.score(
                locked.fits[view], LOAD(study.root / name)[view], locked.scales[view])
            crossed = scored[arm].path > sealed.cuts[view, arm].boundary
            first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
            np.testing.assert_array_equal(found, first)
            alarm, row = first > 0, arms.loc[cell]
            if role == d0.HOLD:
                measured = row["hold_risk_base_any"], row["hold_risk_sign_mean"]
                expected = alarm.any(axis=1).mean(), alarm.mean()
            else:
                useful = (first >= 126) & (first <= 250)
                measured = row["useful_recall"], row["prealarm_rate"], row["mean_loss"]
                expected = (useful.mean(), (alarm & (first < 126)).mean(),
                            np.where(useful, first - 125, 125).mean())
            assert measured == pytest.approx(expected)


def test_references_keep_their_exact_old_risks(study):
    """HOLD members repeat the old tables, ALT carries the HOLD links, and a change raises."""
    hold, alt = (read(study.out / NAMES[name]) for name in ("hold", "alt"))
    hold, alt = (part[part["record"] == r0.ARM].set_index(CELL) for part in (hold, alt))
    for arm, column in ((PAGE, "detector"), (BANK, "arm")):
        old = read(study.results / run.STUDIES[arm].name / "HOLD.csv")
        own = (old["record"] == r0.ARM) & (old[column] == arm) & (old["alpha"] == 0.05)
        assert own.sum() == 8
        for row in old[own].to_dict("records"):
            found = hold.loc[(b01.NO_TARGET, row["view"], row["condition"], arm)]
            assert (found["boundary"], found["cut_seal_sha256"]) == (
                row["boundary"], row["seal_sha256"])
            for name in b03.RISK:
                assert found[name] == found[f"old_{name}"] == row[name]
    for cell in run.CELLS[d0.ALT]:
        held = hold.loc[(b01.NO_TARGET, *cell[1:])]
        assert alt.loc[cell][list(run.LINK)].tolist() == held[list(run.LINK)].tolist()
    sealed, hits = run.read_seal(study.seal, study.seal_sha256), private_hits(study, d0.HOLD)
    cell = b01.NO_TARGET, "JEPA", CLEAN, PAGE
    hits[cell] = np.full((6, 2), 70)
    with pytest.raises(ValueError, match=f"JEPA CLEAN {PAGE} old risk link is"):
        run.build_table(d0.HOLD, sealed, cohort_manifests(study, d0.HOLD), hits)


def test_digests_and_commits_stay_text():
    """A digest that looks like a number keeps every character, and empty cells stay missing."""
    digest = "12e" + "0" * 61
    data = f"seal_sha256,code_commit,count,risk\n{digest},{COMMIT},3,0.1\n,,4,\n"
    table = run.read_table(data.encode())
    assert table.loc[0].tolist() == [digest, COMMIT, 3, 0.1]
    assert table.loc[1].isna().tolist() == [True, True, False, True]
    assert [table[name].dtype.kind for name in ("count", "risk")] == ["i", "f"]


def test_a_changed_old_commit_is_refused(study):
    """The exact commit passes from cache to tables, and one without its zero is refused."""
    sealed = run.read_seal(study.seal, study.seal_sha256)
    held = cohort_manifests(study, d0.HOLD)[b01.NO_TARGET]
    assert run.hold_manifests(study.root, sealed) == held
    for path in (study.hold, study.out / "ALT.csv"):
        assert set(read(path)["code_commit"]) == {COMMIT}
    for arm, reference in sealed.body["references"].items():
        identity = reference["hold"]["JEPA"][CLEAN]
        assert identity["code_commit"] == COMMIT
        identity["code_commit"] = COMMIT.lstrip("0")
        with pytest.raises(ValueError, match=f"{arm} HOLD JEPA CLEAN identity is"):
            run.hold_manifests(study.root, sealed)
        identity["code_commit"] = COMMIT


def test_contrasts_pair_the_bases(study):
    """Each delta is joint minus its reference, with one difference per base of two signs."""
    sealed = run.read_seal(study.seal, study.seal_sha256)
    held = cohort_manifests(study, d0.HOLD)[b01.NO_TARGET]
    links = run.read_hold(study.hold, study.hold_sha256, sealed, held)
    rng, ticks = np.random.default_rng(20261227), [-1, 125, 126, 180, 250, 251]
    hits = {cell: rng.choice(ticks, size=(4, 2)) for cell in run.CELLS[d0.ALT]}
    table = run.build_table(
        d0.ALT, sealed, cohort_manifests(study, d0.ALT), hits, links=links)
    useful = {cell: (found >= 126) & (found <= 250) for cell, found in hits.items()}
    values = {
        r0.LOSS: {cell: np.where(useful[cell], hits[cell] - 125, 125) for cell in hits},
        r0.USEFUL: useful, r0.PREALARM: {cell: found == 125 for cell, found in hits.items()}}
    rows = table[table["record"] == r0.CONTRAST].to_dict("records")
    assert len(rows) == 48
    for (cell, metric), row in zip(product(run.PAIRS[d0.ALT], values), rows):
        left, right = values[metric][(*cell[:3], JOINT)], values[metric][cell]
        gap = left.mean(axis=1) - right.mean(axis=1)
        assert (row["arm"], row["reference_arm"], row["metric"]) == (JOINT, cell[3], metric)
        assert (row["delta"], row["n_pairs"]) == (pytest.approx(gap.mean(), abs=1e-12), 4)
        if gap.std() > 0:
            assert row["se"] == pytest.approx(gap.std(ddof=1) / 2)
    rows, hits = read(study.hold).to_dict("records")[24:], private_hits(study, d0.HOLD)
    for cell, mean, either in zip(run.PAIRS[d0.HOLD], rows[::2], rows[1::2]):
        left, right = hits[(*cell[:3], JOINT)] > 0, hits[cell] > 0
        assert mean["delta"] == pytest.approx(left.mean() - right.mean(), abs=1e-12)
        left, right = left.any(axis=1), right.any(axis=1)
        up, down = (left & ~right).sum(), (right & ~left).sum()
        assert (either["discordant_up"], either["discordant_down"]) == (up, down)
        assert either["delta"] == pytest.approx((up - down) / 6, abs=1e-12)


def test_invalid_hold_paths_stay_in_the_tables(study, tmp_path):
    """A failed joint path keeps its count, withholds its risks and still gives exact links."""
    sealed, held = run.read_seal(study.seal, study.seal_sha256), cohort_manifests(study, d0.HOLD)
    hits, cell, path = private_hits(study, d0.HOLD), run.CELLS[d0.HOLD][0], tmp_path / "hold.csv"
    hits[cell] = np.array([[70, 0], [0, -1], *[[-1, -1]] * 4])
    table = run.build_table(d0.HOLD, sealed, held, hits).assign(base_csv_sha256="a" * 64)
    digest = e0.publish(table, path)
    assert cell[3] == JOINT and (table["status"] == r0.PAIR_INVALID).sum() == 4
    link = run.read_hold(path, digest, sealed, held[b01.NO_TARGET])[cell[1:]]
    counts = [link[f"hold_n_{name}"] for name in ("alarm_any", "invalid_pos", "invalid_any")]
    assert (link["hold_status"], counts) == (risk.WITHHELD, [1, 1, 1])
    assert [link[name] for name in b03.RISK] == [None, None]
    assert run.recount({**link, "hold_n_alarm_any": 5}, 6) is None


def test_each_stage_opens_its_roles_in_order(study):
    """Scales come before CAL, HOLD opens no ALT, and all ALT manifests precede ALT arrays."""
    seal, hold, alt = (study.opened[stage] for stage in NAMES)
    assert {name.split("-")[0] for name in seal} == {"norm", "norm arrays", "dev", "cal"}
    assert NULLS <= set(seal[:seal.index("cal-clean")])
    assert not [name for name in hold if name.startswith(("cal", "alt"))]
    finals = [index for index, name in enumerate(alt) if name.startswith("alt")]
    arrays = [index for index in finals if alt[index].endswith("arrays")]
    assert HELD <= set(alt[:finals[0]]) and not {"hold-clean arrays", "cal-clean"} & set(alt)
    assert {*DIRECTORIES[d0.ALT][d0.MEAN], *b05r.CHANGED} <= set(alt[:arrays[0]])
    for stage in NAMES:
        with pytest.raises(FileExistsError):
            execute(study, stage)


def test_an_unpublished_digest_opens_no_later_role(closed):
    """Old files are checked before CAL, the seal before HOLD and the HOLD file before ALT."""
    (study, opened), other = closed, "f" * 64
    files = study.files
    for arm, name in OPTIONS.values():
        study.files = {**files, arm: {**files[arm], name: other}}
        refuse(closed, "seal", f"{run.STUDIES[arm].name} {name} sha256", NULLS)
    study.hold_sha256 = other
    refuse(closed, "alt", "HOLD file sha256", HELD)
    opened.clear()
    study.scales_sha256 = study.seal_sha256 = other
    refuse(closed, "seal", "published scales sha256", ())
    for stage in ("hold", "alt"):
        refuse(closed, stage, "published seal sha256", ())
    study.private = study.out
    with pytest.raises(SystemExit):
        execute(study, "hold")


@pytest.mark.parametrize("message", SEALS)
def test_a_changed_seal_opens_no_final_role(closed, tmp_path, message):
    """Another choice, cutoff, scale or reference is refused even with a renewed digest."""
    study, seal = closed[0], json.loads(closed[0].seal.read_text())
    del seal["seal_sha256"]
    SEALS[message](seal)
    study.seal, study.seal_sha256 = tmp_path / "seal.json", risk._json_sha256(seal)
    study.seal.write_text(json.dumps({**seal, "seal_sha256": study.seal_sha256}))
    refuse(closed, "hold", message, NULLS)


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, tmp_path, message):
    """A missing row or column, another cutoff, risk, link or delta fails with a new digest."""
    study = closed[0]
    table, study.hold = read(study.hold), tmp_path / "hold.csv"
    EDITS[message](table).to_csv(study.hold, index=False)
    study.hold_sha256 = e0._sha256(study.hold.read_bytes())
    refuse(closed, "alt", message, HELD)


@pytest.mark.parametrize("message", FOREIGN)
def test_a_foreign_alt_cache_opens_no_array(closed, tmp_path, message):
    """Another prefix across the targets, or another target, is refused on the manifests."""
    (study, opened), (edited, field) = closed, FOREIGN[message]
    for name in ("norm", *b03.PAIRS[d0.ALT], *b05r.CHANGED):
        (tmp_path / name).mkdir()
        shutil.copy(study.root / name / b01.READY_FILE, tmp_path / name)
    path = tmp_path / edited / b01.READY_FILE
    path.write_text(json.dumps({**json.loads(path.read_text()), field: "other"}))
    sealed = run.read_seal(study.seal, study.seal_sha256)
    covariance = b05r.read_seal(study.results / run.STUDIES[BANK].name / "SEAL.json")
    with pytest.raises(ValueError, match=f"{message} is"):
        run.load_alt(tmp_path, sealed, covariance)
    assert not [name for name in opened if name.endswith("arrays")]

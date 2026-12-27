"""Focused F28-L02-R checks on one toy study; run `python -m pytest` from the root."""
import json
import shutil
from itertools import product
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b06 as b06
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_transfer as pt
from experiments import dec28_l4_center_outcomes as out
from experiments import dec28_l4_center_risk as cr
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2

COMMIT, SMOKE, OTHER, PINNED = "0123456789" * 4, cr.SMOKE, "f" * 64, out.APPROVED
RESULTS = cr.PUBLISHED.parents[1] / "dec28_l4_f28_l02"
NAMES = {role: [name for name, cohort in cr.COHORTS[SMOKE].items() if cohort.role == role]
         for role in (NORM, CAL, HOLD, ALT)}
PUBLIC = {"HOLD.csv", "HOLD_RECEIPT.json", "ALT.csv", "ALT_DECISION.csv", "ALT_RECEIPT.json"}


def change(name, row, value):
    """Edit of one cell of a table."""
    def edit(table):
        table[name] = table[name].astype(object)
        table.loc[row, name] = value
        return table
    return edit


# Edit of a HOLD table whose digests are then renewed in its receipt, by the start of its refusal.
EDITS = {
    "HOLD rows is": lambda table: table.drop(index=5),
    "HOLD seal_sha256 agreement is": lambda table: table.assign(seal_sha256=OTHER),
    "HOLD boundary agreement is": change("boundary", 0, 1e9),
    "HOLD a-hold-clean JEPA RAW BASE_ANY KNOWN_REGIME counts is": change("n_alarm_base", 0, 9),
    "HOLD a-hold-clean JEPA RAW BASE_ANY KNOWN_REGIME risk agreement is": change(
        "hold_risk", 0, 0.123),
    "HOLD a-hold-clean JEPA ODD_KNOWN BASE_ANY KNOWN_REGIME minus RAW KNOWN_REGIME contrast is":
        change("hi95", 504, 0.77)}


def sha(path):
    """SHA-256 of one file."""
    return e0._sha256(path.read_bytes())


def watch(patch):
    """List of every drawn role and every opened cohort, which has ' arrays' for its codes."""
    seen = []

    def spy(module, name, label):
        """Record the label of every call of one function."""
        original = getattr(module, name)

        def call(*args, **options):
            seen.append(label(*args))
            return original(*args, **options)
        patch.setattr(module, name, call)

    for module in (d0, b01):
        spy(module, "sample_rows", lambda world, role, n: role)
    spy(b01, "sample_pair", lambda world, target: ALT)
    spy(cr, "read_manifest", lambda root, name, study: name)
    spy(cr, "load", lambda root, name, study: f"{name} arrays")
    return seen


def argv(study, stage, **edits):
    """Command line of one stage on the files of study."""
    options = {
        "lineage_root": study.path / "lineage", "cache_root": study.root, "lock": study.lock,
        "seal": study.seal, "seal_sha256": out.APPROVED.seal_sha256, "decision": study.decision,
        "decision_sha256": sha(study.decision), "code_commit": COMMIT}
    for role in (HOLD, ALT):
        if stage == "replay-alt" or (role == HOLD and stage != "hold"):
            files = study.out / f"{role}.csv", study.out / f"{role}_RECEIPT.json"
            for name, file in zip(("table", "receipt"), files):
                options[f"{role.lower()}_{name}"] = file
            for name, file in zip(("sha256", "receipt_sha256"), files):
                options[f"{role.lower()}_{name}"] = sha(file)
    if stage in ("hold", "alt"):
        options.update(output_dir=study.out, private_dir=study.private)
    elif stage == "cache-alt":
        options.update(cohort="a-alt-clean", source_csv="L05.csv", checkpoint_dir="L13",
                       device="cpu")
    else:
        options["output"] = study.path / f"{stage}.json"
    options.update(edits)
    return [stage, *(text for name, value in options.items()
                     for text in (f"--{name.replace('_', '-')}", str(value)))]


def read(study, role):
    """(ARM rows, CONTRAST rows) of one published table."""
    table = out.read_table((study.out / f"{role}.csv").read_bytes())
    return [table[table["record"] == record] for record in (r0.ARM, r0.CONTRAST)]


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Every stage of one toy study from the command line, with what each stage opened."""
    path = tmp_path_factory.mktemp("study")
    found = SimpleNamespace(
        path=path, root=path / "cache", out=path / "out", private=path / "private",
        lock=path / "LOCK.json", seal=path / "SEAL.json", decision=path / "DECISION.md", seen={})
    for directory in (found.root, found.out, found.private):
        directory.mkdir()
    found.decision.write_text("toy rule\n")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pt, "read_lineage", lambda root: None)
        patch.setattr(pt, "check_views", lambda views, lineage: None)
        patch.setattr(cr, "check_parent", lambda study, lineage: None)
        patch.setattr(l24, "load_views", lambda *args, **options: cr.toy_views())
        core = found.core = cr.make_study(SMOKE, None)
        b03.write_seal({**core.body, "lock_sha256": core.sha256}, found.lock)
        for name in (*NAMES[NORM], *NAMES[CAL]):
            cr.write_cohort(cr.toy_views(), name, found.root, core, code_commit=COMMIT)
        seal = cr.make_seal(found.root, core)
        b03.write_seal(seal, found.seal)
        patch.setattr(out, "APPROVED", out.Approved(
            SMOKE, core.sha256, sha(found.lock), seal["seal_sha256"], sha(found.seal)))
        for name in NAMES[HOLD]:
            cr.authorize(name, found.root, core, found.seal, seal["seal_sha256"])
            cr.write_cohort(cr.toy_views(), name, found.root, core, code_commit=COMMIT)
        for stage in ("hold", *NAMES[ALT], "alt", "replay-hold", "replay-alt"):
            command = "cache-alt" if stage in NAMES[ALT] else stage
            edits = {"cohort": stage} if stage in NAMES[ALT] else {}
            with pytest.MonkeyPatch.context() as inner:
                found.seen[stage] = watch(inner)
                assert out.main(argv(found, command, **edits)) == 0
        found.opened = out.open_seal(out._parser().parse_args(argv(found, "hold")))
        yield found


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """(files of study without any ALT cohort or output, record of what is opened)."""
    found = SimpleNamespace(**{**vars(study), "path": tmp_path, "root": tmp_path / "cache",
                               "out": tmp_path / "out", "private": tmp_path / "private"})
    for directory in (found.root, found.out, found.private):
        directory.mkdir()
    for name in (*NAMES[NORM], *NAMES[CAL], *NAMES[HOLD]):
        (found.root / name).symlink_to(study.root / name, target_is_directory=True)
    for name in ("HOLD.csv", "HOLD_RECEIPT.json"):
        shutil.copy(study.out / name, found.out / name)
    return found, watch(monkeypatch)


def refuse(closed, stage, message, roles, **edits):
    """The stage raises the message after it opened these roles only, and writes nothing."""
    study, seen = closed
    before = {path.name for path in study.out.iterdir()}
    with pytest.raises(ValueError, match=f"^{message}"):
        out.main(argv(study, stage, **edits))
    owners = {name: role for role, names in NAMES.items() for name in names}
    opened = {owners.get(label.split()[0], label) for label in seen}
    assert opened <= {"DIAG", *roles}
    assert {path.name for path in study.out.iterdir()} == before
    assert not [*study.private.iterdir()]
    assert not [name for name in NAMES[ALT] if (study.root / name).exists()]


def test_the_pins_are_the_published_lock_and_seal():
    """The approved record is the published one, with complete cohorts and the whole grid."""
    lock, seal = RESULTS / "LOCK.json", RESULTS / "SEAL.json"
    assert (PINNED.lock_file_sha256, PINNED.seal_file_sha256) == (sha(lock), sha(seal))
    encoders = json.loads(lock.read_text())["encoders"]
    core = cr.open_study(lock, PINNED.lock_sha256, cr.PRIMARY, encoders)
    sealed = cr.read_seal(seal, PINNED.seal_sha256, core)
    assert sorted(sealed.body["cohorts"]) == sorted((*NAMES[NORM], *NAMES[CAL]))
    keys = {name: tuple(cr.COHORTS[cr.PRIMARY][name].key) for name in (*NAMES[HOLD], *NAMES[ALT])}
    assert keys == {
        "a-hold-clean": (HOLD, 4320000, 1024), "a-hold-x2": (HOLD, 4320000, 1024),
        "a-skew-hold": (HOLD, 4390000, 1024), "b-hold-clean": (HOLD, 4360000, 1024),
        "b-hold-x2": (HOLD, 4360000, 1024), "b-skew-hold": (HOLD, 4390000, 1024),
        "a-alt-clean": (ALT, 4330000, 128), "a-alt-x2": (ALT, 4330000, 128),
        "b-alt-clean": (ALT, 4370000, 128), "b-alt-x2": (ALT, 4370000, 128)}
    sizes = [(len(out.cells(role, core)), len(out.pairs(role, core)) * len(r0.METRICS[role]))
             for role in (HOLD, ALT)]
    assert sizes == [(504, 656), (384, 1728)]


def test_each_stage_opens_its_roles_in_order(study):
    """The seal precedes HOLD, the HOLD gate precedes ALT, and manifests precede arrays."""
    def places(seen, role, end=""):
        """Positions of the draws and cohorts of one role, or of its arrays alone."""
        return [index for index, label in enumerate(seen) if label.endswith(end)
                and (label == role or label.split()[0] in NAMES[role])]

    hold = study.seen["hold"]
    assert not places(hold, ALT)
    assert max(places(hold, NORM) + places(hold, CAL)) < min(places(hold, HOLD))
    assert {*NAMES[NORM], *NAMES[CAL]} <= set(hold[:min(places(hold, HOLD))])
    assert set(NAMES[HOLD]) <= set(hold[:places(hold, HOLD, "arrays")[0]])
    for stage in (*NAMES[ALT], "alt"):
        seen = study.seen[stage]
        assert set(NAMES[HOLD]) <= set(seen[:min(places(seen, ALT))])
        assert max(places(seen, HOLD)) < min(places(seen, ALT))
        assert not places(seen, HOLD, "arrays")
    assert set(NAMES[ALT]) <= set(seen[:places(seen, ALT, "arrays")[0]])


def test_the_published_files_are_aggregate_and_linked(study):
    """Five files without a first hit, receipts of every locked cohort, and two clean replays."""
    assert {path.name for path in study.out.iterdir()} == PUBLIC
    for role, sizes in ((HOLD, [504, 656]), (ALT, [384, 1728])):
        parts, private = read(study, role), study.private / f"{role}_HITS.npz"
        receipt = json.loads((study.out / f"{role}_RECEIPT.json").read_text())
        assert [len(part) for part in parts] == sizes
        assert list(parts[0]) == list(out.COLUMNS) and set(parts[0]["panel"]) == {"A", "B"}
        assert list(receipt["cohorts"]) == NAMES[role]
        for name, identity in receipt["cohorts"].items():
            key = cr.COHORTS[SMOKE][name].key
            assert identity["generator"]["base_range"] == [key.first, key.first + key.n_base]
        hits = {tuple(key.split("/")): part for key, part in np.load(private).items()}
        assert receipt["first_hits_sha256"] == out.hits_sha256(hits)
        assert private.stat().st_mode & 0o777 == 0o400
        record = json.loads((study.path / f"replay-{role.lower()}.json").read_text())
        assert (record["status"], record["csv_sha256"]) == ("REPLAYED", receipt["csv_sha256"])
    held = read(study, HOLD)[0].set_index(["panel", "condition", *out.Cell._fields[1:]])
    held = held[held["null_law"] == out.SYMMETRIC]["hold_risk"].to_dict()
    for row in parts[0].to_dict("records"):
        place = tuple(row[name] for name in ("panel", "condition", *out.Cell._fields[1:]))
        assert row["hold_risk"] == held[place]


def test_skewed_rows_have_their_own_labels(study):
    """Sign +1 and three cutoffs on one shared draw, at the symmetric transforms, without ALT."""
    arms, contrasts = read(study, HOLD)
    skewed = arms[arms["null_law"] == cr.SKEWED]
    assert set(skewed["arm"]) == set(cr.DEPLOYED) and set(skewed["endpoint"]) == {pc.PLUS}
    assert dict(zip(skewed["policy"], skewed["cutoff_access"])) == cr.SKEW_POLICIES
    assert skewed["input_sha256"].nunique() == 1 and skewed["n_alarm_neg"].isna().all()
    place = ["panel", "view", "arm"]
    symmetric = arms[arms["null_law"] == out.SYMMETRIC]
    transforms = symmetric.set_index(place)["transform_sha256"].to_dict()
    for row in skewed.to_dict("records"):
        assert row["transform_sha256"] == transforms[tuple(row[name] for name in place)]
    found = contrasts[contrasts["null_law"] == cr.SKEWED]
    assert (found["arm"] == found["reference_arm"]).all()
    assert set(zip(found["policy"], found["reference_policy"])) == {
        (cr.MATCHED, cr.TRANSPORTED), (cr.MATCHED, cr.TRANSPORTED_COMPOSITE)}
    assert dict(zip(symmetric["policy"], symmetric["cutoff_access"])) == b06.POLICIES
    assert set(read(study, ALT)[0]["null_law"]) == {out.SYMMETRIC}
    with pytest.raises(SystemExit):
        out.main(argv(study, "cache-alt", cohort="a-skew-hold"))
    with pytest.raises(ValueError, match="ALT is closed"):
        cr.authorize("a-alt-clean", study.root, study.core, study.seal, study.core.sha256)


def test_each_sign_is_scored_from_its_own_reflection(study):
    """The hits follow from phi(s x) and phi(2c - s x), which no sign change of a code gives."""
    name, arm, view = "b-hold-x2", "ODD_FIT128", cr.toy_views()["JEPA"]
    center, fit = study.core.centers["B"]["FIT128"], study.opened.fits["B"]["JEPA", arm]
    (_, rows), = cr.raw_blocks(cr.COHORTS[SMOKE][name], study.core)
    np.testing.assert_array_equal(rows[:, 1], -rows[:, 0])

    def phi(part):
        """Codes of observed rows (base, sign, tick, 64)."""
        return view(part.reshape(-1, 64)).reshape(*part.shape[:-1], 8)

    own = (phi(rows) - phi(2.0 * center - rows)) / 2.0
    assert np.abs(own[:, 0] + own[:, 1]).max() > 1e-3
    scores = b03.score(kernels.DIAGONAL, fit, b03.map_paths(fit, own)).reshape(-1, 2, 375)
    hits = np.load(study.private / "HOLD_HITS.npz")[f"{name}/JEPA/{arm}"]
    for column, cut in enumerate(out.pr.CUTS):
        level = out.cut_of(study.opened, out.Cell(name, "JEPA", arm, *cut)).boundary
        crossed = scores > level
        first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
        np.testing.assert_array_equal(hits[:, :, column], first)


def test_first_hits_are_strict_and_partition_the_paths():
    """A score at the cutoff is no alarm, ticks 126 to 250 are useful, and a failure counts."""
    cut, scores = cr.threshold({CLEAN: 5.0}, 40), np.zeros((7, 375))
    for path, tick in ((0, 125), (1, 126), (2, 250), (3, 251), (6, 100)):
        scores[path, tick - 1] = 5.5
    scores[4], scores[5, 10:], scores[6, 200:] = 5.0, np.nan, np.nan
    for read_hits in (monitor.first_alarms, out.direct_alarms):
        hits = read_hits(scores, cut)
        assert hits.tolist() == [125, 126, 250, 251, -1, 0, 100]
    parts = monitor.alarm_outcomes(hits)
    found = [parts[name] for name in ("prealarm", "useful", "late", "no_alarm", "invalid")]
    assert np.sum(found, axis=0).tolist() == [1] * 7
    assert [part.nonzero()[0].tolist() for part in found] == [[0, 6], [1, 2], [3], [4], [5]]
    np.testing.assert_array_equal(parts["loss"], [125, 1, 125, 125, 125, np.nan, 125])


def test_a_failed_score_is_a_counted_path(study):
    """An overflow after a quiet start is INVALID and no silent no-alarm."""
    fit = study.opened.fits["A"]["JEPA", cr.RAW]
    codes = np.broadcast_to(fit.reference.center, (1, 1, 4, 375, 8)).copy()
    codes[:, :, :, 70:] = 1e200
    cut = out.cut_of(study.opened, out.Cell("a-hold-clean", "JEPA", cr.RAW, *out.pr.CUTS[0]))
    for read_hits in (monitor.first_alarms, out.direct_alarms):
        assert out.scan(cr.RAW, fit, codes, ic.CENTERS, [cut], read_hits).tolist() == [[[0]]]


def test_contrasts_pair_the_bases(study):
    """Each interval uses one difference per base: sign +1, both signs in ALT, or either alarm."""
    rng, ticks = np.random.default_rng(20261227), [-1, 125, 126, 180, 250, 251]
    manifests = out.read_cohorts(study.root, ALT, study.core)
    hits = {(name, view, arm): rng.choice(ticks, size=(2, 2, 4))
            for name, view, arm in product(NAMES[ALT], b03.VIEWS, ic.ARMS)}
    risks = dict.fromkeys(out.cells(ALT, study.core), 0.25)
    table = out.build_table(ALT, study.opened, manifests, hits, risks)
    values = {}
    for cell, part in out.read_cells(ALT, study.core, hits).items():
        part = part if cell.endpoint == pc.BASE_ANY else part[:, :1]
        useful = (part >= 126) & (part <= 250)
        values[cell] = {r0.LOSS: np.where(useful, part - 125, 125).mean(axis=1),
                        r0.USEFUL: useful.mean(axis=1), r0.PREALARM: (part == 125).mean(axis=1)}
    rows = table[table["record"] == r0.CONTRAST].to_dict("records")
    for ((left, right), metric), row in zip(
            product(out.pairs(ALT, study.core), r0.METRICS[ALT]), rows):
        gap = values[left][metric] - values[right][metric]
        assert (row["arm"], row["reference_arm"], row["metric"]) == (left.arm, right.arm, metric)
        assert (row["n_pairs"], row["delta"]) == (2, pytest.approx(gap.mean(), abs=1e-12))
        if gap.std() > 0:
            assert row["se"] == pytest.approx(gap.std(ddof=1) / np.sqrt(2))
    private = np.load(study.private / "HOLD_HITS.npz")
    held = {tuple(key.split("/")): part for key, part in private.items()}
    either = {cell: (part > 0)[:, :None if cell.endpoint == pc.BASE_ANY else 1].any(axis=1)
              for cell, part in out.read_cells(HOLD, study.core, held).items()}
    rows = read(study, HOLD)[1].to_dict("records")
    for (left, right), row in zip(out.pairs(HOLD, study.core), rows):
        up, down = (either[one] & ~either[two] for one, two in ((left, right), (right, left)))
        assert (row["discordant_up"], row["discordant_down"]) == (up.sum(), down.sum())


def test_failed_paths_stay_in_the_tables(study):
    """A failed path keeps its count, withholds its readings and leaves the rule inconclusive."""
    manifests = out.read_cohorts(study.root, HOLD, study.core)
    private = np.load(study.private / "HOLD_HITS.npz")
    hits = {tuple(key.split("/")): part.copy() for key, part in private.items()}
    hits["a-hold-clean", "JEPA", "ODD_FIT128"][0] = monitor.INVALID
    table = out.round_trip(out.build_table(HOLD, study.opened, manifests, hits))
    risks = out.check_counts(table, study.opened)
    cell = out.Cell("a-hold-clean", "JEPA", "ODD_FIT128", pc.PLUS, b06.COMPOSITE)
    row = table.loc[out.cells(HOLD, study.core).index(cell)]
    assert (row["status"], row["n_invalid_pos"], row["n_invalid_base"]) == (risk.WITHHELD, 1, 1)
    assert np.isnan(risks[cell]) and np.isnan(row["hold_risk"])
    rule = out.decide(table, out.read_table((study.out / "ALT.csv").read_bytes()), {})
    own = rule[(rule["view"] == "JEPA") & (rule["arm"] == "ODD_FIT128")]
    place = (own["metric"] == r0.ALARM) & (own["panel"] == "A") & (own["condition"] == CLEAN)
    assert own[place][["status", "state", "observed"]].values.tolist() == [
        [r0.PAIR_INVALID, out.INCONCLUSIVE, "NOT_AVAILABLE"]]
    assert out.ADVANCES not in set(own["verdict"]) and len(rule) == 4 * 4 * 12


@pytest.mark.parametrize("metric, stratum, lo95, hi95, state", (
    (r0.ALARM, CLEAN, -0.02, 0.01, out.MET), (r0.ALARM, CLEAN, -0.02, 0.0101, out.INCONCLUSIVE),
    (r0.ALARM, CLEAN, 0.0101, 0.03, out.NOT_MET),
    (r0.ALARM, PRIVATE_SCALE_X2, np.nan, np.nan, out.INCONCLUSIVE),
    (r0.USEFUL, PRIVATE_SCALE_X2, 0.001, 0.2, out.MET),
    (r0.USEFUL, PRIVATE_SCALE_X2, 0.0, 0.2, out.INCONCLUSIVE),
    (r0.USEFUL, PRIVATE_SCALE_X2, -0.2, 0.0, out.NOT_MET),
    (r0.USEFUL, CLEAN, 0.1, 0.2, out.REPORTED), (r0.LOSS, CLEAN, -9.0, -1.0, out.REPORTED)))
def test_the_decision_rule_has_exact_bounds(metric, stratum, lo95, hi95, state):
    """One point of risk is allowed, recall must gain, and a missing interval resolves nothing."""
    assert out.criterion(metric, stratum, {"lo95": lo95, "hi95": hi95}) == state
    assert out.verdict([out.MET, state]) == {
        out.MET: out.ADVANCES, out.REPORTED: out.ADVANCES, out.NOT_MET: out.REJECTED,
        out.INCONCLUSIVE: out.INCONCLUSIVE}[state]
    assert out.observe(r0.ALARM, 0.002) == out.observe(r0.USEFUL, -0.1) == "ADVERSE"


def test_an_unapproved_digest_opens_no_later_role(closed):
    """The seal and the rule come before any cohort, and both HOLD files before ALT."""
    study, seen = closed
    for stage in ("cache-alt", "alt"):
        for name, label in (("hold_sha256", "HOLD table"), ("hold_receipt_sha256", "HOLD receipt")):
            refuse(closed, stage, f"{label} file sha256 is", (NORM, CAL), **{name: OTHER})
    seen.clear()
    for path in list(study.out.iterdir()):
        path.unlink()
    refuse(closed, "hold", "approved seal sha256 is", (), seal_sha256=OTHER)
    refuse(closed, "hold", "DECISION file sha256 is", (), decision_sha256=OTHER)
    changed = study.path / "SEAL.json"
    changed.write_text(study.seal.read_text() + "\n")
    refuse(closed, "hold", "SEAL file sha256 is", (), seal=changed)
    assert not seen


def renew(study, **fields):
    """Write new fields and the digest of the HOLD table into its receipt."""
    path = study.out / "HOLD_RECEIPT.json"
    receipt = json.loads(path.read_text())
    receipt.update(csv_sha256=sha(study.out / "HOLD.csv"), **fields)
    path.write_text(json.dumps(receipt))


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, message):
    """A changed row, cutoff, count, risk or interval fails even with two renewed digests."""
    path = closed[0].out / "HOLD.csv"
    EDITS[message](out.read_table(path.read_bytes())).to_csv(path, index=False)
    renew(closed[0])
    refuse(closed, "cache-alt", message, (NORM, CAL, HOLD))


def test_a_foreign_hold_link_opens_no_alt(closed):
    """The receipt must name this seal, this rule and the HOLD caches that are present."""
    study, path = closed[0], closed[0].out / "HOLD_RECEIPT.json"
    original = path.read_text()
    for field in ("seal_sha256", "decision_sha256", "stage"):
        renew(study, **{field: OTHER})
        refuse(closed, "alt", f"HOLD receipt {field} is", (NORM, CAL))
        path.write_text(original)
    name = study.root / "b-skew-hold"
    source = name.resolve()
    name.unlink()
    with pytest.raises(FileNotFoundError):
        out.main(argv(study, "alt"))
    name.mkdir()
    manifest = json.loads((source / b01.READY_FILE).read_text())
    manifest["code_commit"] = "a" * 40
    (name / b01.READY_FILE).write_text(json.dumps(manifest))
    refuse(closed, "alt", "HOLD receipt cohorts is", (NORM, CAL, HOLD))


def test_hold_is_refused_once_alt_exists(study, tmp_path):
    """The HOLD table cannot be written again beside an ALT cohort, nor hits beside a table."""
    edits = {"output_dir": tmp_path / "out", "private_dir": tmp_path / "private"}
    for directory in edits.values():
        directory.mkdir()
    with pytest.raises(ValueError, match="^list of ALT cohorts before the HOLD table is"):
        out.main(argv(study, "hold", **edits))
    with pytest.raises(SystemExit):
        out.main(argv(study, "hold", output_dir=tmp_path, private_dir=tmp_path / "private"))


def test_a_replay_finds_a_changed_reading(study, tmp_path):
    """A moved ALT rate with renewed digests passes the links, and the new measurement fails it."""
    copied = SimpleNamespace(**{**vars(study), "path": tmp_path, "out": tmp_path / "out"})
    shutil.copytree(study.out, copied.out)
    path, receipt = copied.out / "ALT.csv", copied.out / "ALT_RECEIPT.json"
    table = out.read_table(path.read_bytes())
    change("mean_loss", 0, 7.5)(table).to_csv(path, index=False)
    body = json.loads(receipt.read_text())
    body["csv_sha256"] = sha(path)
    receipt.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="^replayed ALT.csv mean_loss agreement is"):
        out.main(argv(copied, "replay-alt"))
    assert not (tmp_path / "replay-alt.json").exists()
    private = np.load(study.private / "ALT_HITS.npz")
    hits = {tuple(key.split("/")): part for key, part in private.items()}
    with pytest.raises(ValueError, match="^direct a-alt-clean JEPA RAW BASE_ANY KNOWN_REGIME LOSS"):
        out.check_direct(ALT, study.core, hits, out.round_trip(table))
    rule = out.read_table((study.out / out.DECISION_CSV).read_bytes())
    floats = rule.astype({"n_pairs": float})
    out.same_table(out.DECISION_CSV, rule, floats)
    with pytest.raises(ValueError, match="^replayed ALT_DECISION.csv n_pairs agreement is"):
        out.same_table(out.DECISION_CSV, rule, change("n_pairs", 0, 3)(floats))


def two_writings():
    """One table as read from whole numbers like 2, and the same values held as floats."""
    written = (
        b"n_pairs,hold_risk,mean_loss,delta,status\n"
        b"2,0,125,0.1,COMPLETE\n4,1,8,,PAIR_INVALID\n")
    values = {"n_pairs": [2.0, 4.0], "hold_risk": [0.0, 1.0], "mean_loss": [125.0, 8.0],
              "delta": [0.1, None], "status": ["COMPLETE", "PAIR_INVALID"]}
    return out.read_table(written), pd.DataFrame(values)


def test_a_replay_compares_numbers_by_value():
    """2 and 2.0 are one number, in either file, and a reading keeps its rounding tolerance."""
    found, expected = two_writings()
    for table, kind in ((found, "i"), (out.round_trip(expected), "f")):
        kinds = [table[name].dtype.kind for name in ("n_pairs", "hold_risk", "mean_loss")]
        assert kinds == [kind] * 3
    out.same_table("T.csv", found, expected)
    out.same_table("T.csv", out.round_trip(expected), found)
    out.same_table("T.csv", found, change("mean_loss", 0, 125.0 + 1e-10)(expected))


@pytest.mark.parametrize("name, value", (
    ("n_pairs", 3), ("n_pairs", 2.0 + 1e-10), ("n_pairs", None), ("hold_risk", 0.001),
    ("hold_risk", None), ("mean_loss", 126), ("delta", 0.2), ("delta", None),
    ("status", "COMPLETE "), ("status", 2)))
def test_a_replay_refuses_a_changed_value(name, value):
    """A count has no tolerance, a missing value is no number, and text stays exact."""
    found, expected = two_writings()
    with pytest.raises(ValueError, match=f"^replayed T.csv {name} agreement is"):
        out.same_table("T.csv", found, change(name, 0, value)(expected))

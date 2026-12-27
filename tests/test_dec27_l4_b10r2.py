"""Focused B10-R2 checks on the smoke keys; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_b07 as b07
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b10r1 as r1
from experiments import dec27_l4_b10r2 as r2
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA

WORLD_ID, COMMIT, FIT = b10k.SMOKE_PROFILE.world_id, "0123456789" * 4, b"toy fit\n"
SCORE, LOAD, Z95 = b03.score, b01.load_arrays, 1.959963984540054
PAGE, BANK, SCALED = kernels.DIAGONAL, monitor.MEAN_BANK, d0.PRIVATE_SCALE_X2
WRITER = ("--checkpoint-dir", "private", "--device", "cpu", "--code-commit", COMMIT)
FIRST_ARM = "HOLD JEPA MEAN_BANK CLEAN KNOWN_REGIME"
READ = {
    r0.LOSS: lambda hits: np.where((hits >= 126) & (hits <= 250), hits - 125.0, 125.0),
    r0.USEFUL: lambda hits: (hits >= 126) & (hits <= 250),
    r0.PREALARM: lambda hits: (hits > 0) & (hits < 126)}
# First hits of three bases and two signs: JEPA and R with PAGE, then JEPA and R with BANK.
FOUR = (
    np.array([[130, 140], [65, 132], [251, -1]]), np.array([[135, 135], [185, 185], [-1, 238]]),
    np.array([[126, 126], [129, 129], [134, 134]]), np.array([[128, 128], [127, 127], [134, 134]]))


def change(name, value):
    """Edit of one cell in the first row of a table."""
    def edit(table):
        table.loc[0, name] = value
        return table
    return edit


def swap(name):
    """Edit that reverses one column, which swaps the two conditions."""
    return lambda table: table.assign(**{name: table[name].to_numpy()[::-1]})


# Edit of a HOLD table whose file digest is then renewed, by the start of its refusal.
EDITS = {
    "HOLD columns": lambda table: table.drop(columns="n_active"),
    "HOLD rows": lambda table: table.drop(index=5),
    "HOLD world_id": lambda table: table.assign(world_id=111),
    "HOLD role": lambda table: table.assign(role=d0.ALT),
    "HOLD seal_sha256": lambda table: table.assign(seal_sha256="f" * 64),
    "HOLD condition": swap("condition"),
    "HOLD input_sha256": swap("input_sha256"),
    "HOLD boundary": lambda table: table.assign(boundary=table["boundary"] + 1.0),
    "HOLD hits_csv_sha256": lambda table: table.assign(hits_csv_sha256=None),
    "HOLD count types": lambda table: table.assign(n_alarm_any=table["n_alarm_any"] + 0.5),
    f"{FIRST_ARM} status": change("status", risk.WITHHELD),
    f"{FIRST_ARM} invalid first hits": change("n_invalid_any", 1),
    f"{FIRST_ARM} paths by sign": change("n_no_alarm_neg", 9),
    f"{FIRST_ARM} base-any count in range": change("n_alarm_any", 5),
    f"{FIRST_ARM} risks": change("hold_risk_base_any", 0.123)}


def toy_codes(index, rows):
    """Codes of one toy view, which read shared and private columns."""
    return rows[:, 8 * index:8 * index + 8] + (index + 1) * rows[:, 56:]


def toy_views(world_id=WORLD_ID):
    """Four distinct toy views with the fields that B01 checks and the DEV table holds."""
    source = {**dict.fromkeys(b01.SOURCE, "toy"), "seed": e0.SEED, "world_id": world_id,
              "init_id": 0, "cell": d0.LINEAR_SHARED, "source_csv_sha256": e0._sha256(FIT)}
    views = {}
    for index, (readout, arm, width) in enumerate(risk.VIEWS):
        neural = readout == l12.TOKEN
        fields = {**source, "readout": readout, "arm": arm, "width": width, "rank": width,
                  "encoder_fit_role": d0.PRETRAIN,
                  "readout_fit_role": d0.PRETRAIN if neural else l24.l03.NOT_FITTED,
                  **({"checkpoint_epoch": 2} if neural else {}),
                  **{name: f"{arm} {name}" for name in l24.DIGESTS[readout]}}
        views[arm] = l24.FrozenView(
            MappingProxyType(fields), partial(toy_codes, index), np.asarray)
    return views


def publish(path, world_id=WORLD_ID):
    """Digest of the stage.json of a toy B10-K publication in the reviewed file layout."""
    path.mkdir()
    (path / b10k.FIT_CSV).write_bytes(FIT)
    rows = [dict(view.fields) for view in toy_views(world_id).values()]
    pd.DataFrame(rows, columns=list(b10k.DEV_COLUMNS)).to_csv(path / b10k.DEV_CSV, index=False)
    names = b10k.FIT_CSV, b10k.DEV_CSV
    stage = {
        "schema": b10k.SCHEMA, "status": b10k.QUALIFIED, "seed": e0.SEED, "world_id": world_id,
        "scope": b10k.SCOPE if world_id in b10k.WORLD_IDS else r1.SMOKE, "init_id": 0,
        "files": {name: e0._sha256((path / name).read_bytes()) for name in names},
        "manifest_sha256": "toy", "code_commit": COMMIT, "locked_keys_drawn": False,
        "locked_keys": {role: key._asdict() for role, key in b10k.LOCKED_KEYS.items()}}
    (path / b10k.STAGE_JSON).write_text(json.dumps(stage))
    return e0._sha256((path / b10k.STAGE_JSON).read_bytes())


def run(module, study, stage, *extra, unit=("--smoke",)):
    """Exit status of one stage of B10-R1 or B10-R2; a later option replaces an earlier one."""
    return module.main([
        stage, *unit, "--publication-dir", str(study.publication), "--stage-sha256", study.stage,
        "--cache-root", str(study.cache), *map(str, extra)])


def outcome(study, stage, *extra, **options):
    """Exit status of one B10-R2 stage on the files of study."""
    found = ["--seal", study.seal, "--seal-sha256", study.digest]
    if stage != "hold":
        found += ["--hold-table", study.hold, "--hold-sha256", study.held]
    if stage == "cache-alt":
        found += ["--cohort", "alt-mean-clean", *WRITER]
    else:
        found += ["--output", study.hold if stage == "hold" else study.alt]
    return run(r2, study, stage, *found, *extra, **options)


def read(path):
    """Table of one published file."""
    return pd.read_csv(path, float_precision="round_trip")


def arms_of(path):
    """{key: row} of the ARM rows of one table, in table order."""
    table = read(path)
    rows = table[table["record"] == r0.ARM].to_dict("records")
    return {tuple(row[name] for name in r2.KEY): row for row in rows}


def local_hits(study, role):
    """{key: (base, sign) first hits} of the local file of one role."""
    table = read(study.cache / r2.HITS[role])
    table["first_hit"] = table["first_hit"].fillna(-1)
    return {key: part["first_hit"].to_numpy().reshape(-1, 2)
            for key, part in table.groupby(list(r2.KEY), sort=False)}


def opened(study):
    """Checked (study, seal) of the smoke files."""
    smoke = r1.open_study(None, study.cache, study.publication, study.stage)
    return smoke, r1.read_seal(study.seal, smoke, study.digest)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """Every stage of one toy smoke study, with the number of scored paths of HOLD and ALT."""
    path, scored = tmp_path_factory.mktemp("study"), []
    found = SimpleNamespace(
        publication=path / "published", cache=path / "caches", seal=path / "seal.json",
        hold=path / "hold.csv", alt=path / "alt.csv", scored={})

    def score(detector, fit, paths):
        """Count the paths and score them."""
        scored.append(len(paths))
        return SCORE(detector, fit, paths)

    found.stage = publish(found.publication)
    found.cache.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(b10k, "load_frozen", lambda *args, **options: toy_views())
        patch.setattr(b03, "score", score)
        for name in ("norm", *b03.PAIRS[d0.CAL]):
            assert run(r1, found, "cache", "--cohort", name, *WRITER) == 0
        assert run(r1, found, "seal", "--output", found.seal) == 0
        found.digest = json.loads(found.seal.read_text())["seal_sha256"]
        sealed = ("--seal", found.seal, "--seal-sha256", found.digest)
        for name in b03.PAIRS[d0.HOLD]:
            assert run(r1, found, "cache", "--cohort", name, *WRITER, *sealed) == 0
        scored.clear()
        assert outcome(found, "hold") == 0
        found.scored[d0.HOLD], found.held = sum(scored), e0._sha256(found.hold.read_bytes())
        for name in b03.PAIRS[d0.ALT]:
            assert outcome(found, "cache-alt", "--cohort", name) == 0
        scored.clear()
        assert outcome(found, "alt") == 0
        found.scored[d0.ALT] = sum(scored)
        yield found


def test_complete_grids_at_the_declared_keys(study):
    """32 arms in each table, the reduced cohorts, the policy labels and the linked files."""
    assert r1.COHORTS[r1.PRIMARY]["hold-x2"].key == b01.Key(d0.HOLD, 3920000, 1024)
    assert r1.COHORTS[r1.PRIMARY]["alt-mean-x2"].key == b01.Key(d0.ALT, 3930000, 128)
    assert study.scored == {d0.HOLD: 4 * 2 * 2 * 8, d0.ALT: 4 * 2 * 2 * 4}
    hold, alt = read(study.hold), read(study.alt)
    assert [len(hold), len(alt)] == [32, 32 + 12 * 3]
    for role, path, table, cohort in (
            (d0.HOLD, study.hold, hold, (3952000, 4)), (d0.ALT, study.alt, alt, (3953000, 2))):
        assert list(table) == list(r2.COLUMNS[role])
        assert list(arms_of(path)) == list(product(
            b03.VIEWS, (BANK, PAGE), b01.STRATA, b06.POLICIES))
        assert set(zip(table["first_replicate"], table["n_base"])) == {cohort}
        assert set(zip(table["role"], table["world_id"])) == {(role, WORLD_ID)}
        assert dict(zip(table["policy"], table["regime_input"])) == b06.POLICIES
        assert set(table["seal_sha256"]) == {study.digest}
        local = study.cache / r2.HITS[role]
        assert set(table["hits_csv_sha256"]) == {e0._sha256(local.read_bytes())}
        assert "base_id" not in table and str(study.cache.parent) not in path.read_text()
    assert set(alt["hold_csv_sha256"]) == {study.held} and hold["hold_csv_sha256"].isna().all()
    assert set(zip(alt["target"], alt["kl_alt_null"])) == {(d0.MEAN, b01.KL)}
    for stage in ("hold", "cache-alt", "alt"):
        with pytest.raises(FileExistsError):
            outcome(study, stage)


def test_counts_and_risks_follow_from_the_scores(study):
    """Each arm agrees with a direct strict reading of its own scores, without an onset reset."""
    smoke, sealed = opened(study)
    fits, _ = r1.load_norm(smoke)
    for role, path in ((d0.HOLD, study.hold), (d0.ALT, study.alt)):
        arms, local = arms_of(path), local_hits(study, role)
        places = tuple(zip(b01.STRATA, b03.PAIRS[role]))
        for view, detector, (stratum, name) in product(b03.VIEWS, r1.DETECTORS, places):
            paths = b03.map_paths(fits[view], LOAD(study.cache / name)[view])
            scores = SCORE(detector, fits[view], paths).reshape(-1, 2, 375)
            for policy, regime in ((b06.KNOWN, stratum), (b06.COMPOSITE, None)):
                key = view, detector, stratum, policy
                boundary = sealed.cuts[view, detector, policy, regime].boundary
                crossed = scores > boundary
                first = np.where(crossed.any(axis=2), crossed.argmax(axis=2) + 1, -1)
                np.testing.assert_array_equal(local[key], first)
                expected = {"boundary": boundary, "n_alarm_pos": (first[:, 0] > 0).sum()}
                if role == d0.HOLD:
                    either = (first > 0).any(axis=1)
                    expected.update(n_alarm_any=either.sum(), n_invalid_any=0,
                                    hold_risk_base_any=either.mean(),
                                    hold_risk_sign_mean=(first > 0).mean())
                else:
                    expected.update(
                        mean_loss=READ[r0.LOSS](first).mean(),
                        useful_recall=READ[r0.USEFUL](first).mean(),
                        prealarm_rate=READ[r0.PREALARM](first).mean(),
                        n_late_neg=(first[:, 1] > 250).sum())
                row = arms[key]
                assert {name: row[name] for name in expected} == pytest.approx(expected)


def test_interactions_keep_every_place_and_four_hold_risks(study):
    """Every D comes from the local first hits, one value per base, beside exact HOLD risks."""
    table, held, local = read(study.alt), arms_of(study.hold), local_hits(study, d0.ALT)
    table = table[table["record"] == r2.INTERACTION]
    assert list(zip(*(table[name] for name in (
        "reference_view", "condition", "policy", "metric")))) == list(product(
            (RECONSTRUCTION, risk.PCA, SHUFFLED_JEPA), (SCALED, d0.CLEAN),
            (b06.COMPOSITE, b06.KNOWN), READ))
    assert table["tier"].value_counts().to_dict() == {
        r2.DIAGNOSTIC: 24, r2.PRIMARY: 6, r2.SECONDARY: 6}
    primary = table[table["tier"] == r2.PRIMARY]
    assert set(zip(primary["condition"], primary["policy"])) == {(SCALED, b06.COMPOSITE)}
    assert set(primary["reference_view"]) == {RECONSTRUCTION, risk.PCA}
    for row in table.to_dict("records"):
        four, sides = [], product((PAGE, BANK), (JEPA, row["reference_view"]))
        for arm, (detector, view) in zip(b07.ARMS, sides):
            key = view, detector, row["condition"], row["policy"]
            four.append(READ[row["metric"]](local[key]).mean(axis=1))
            found = [row[f"{arm}_{name}"] for name in ("hold_n_alarm_any", *b03.RISK, "boundary")]
            assert found == [held[key][name] for name in ("n_alarm_any", *b03.RISK, "boundary")]
            assert row[f"{arm}_mean"] == pytest.approx(four[-1].mean())
        paired = (four[0] - four[1]) - (four[2] - four[3])
        assert (row["n_pairs"], row["delta"]) == (2, paired.mean())
        spread = paired.std(ddof=1) / 2 ** 0.5
        if spread:
            assert [row["se"], row["hi95"]] == pytest.approx(
                [spread, paired.mean() + Z95 * spread])
        else:
            assert np.isnan(row["se"]) and row["interval"] == "DEGENERATE_NO_INTERVAL"


def loss_rows(study, arms):
    """{comparator: primary LOSS row} of the first hits given for each view and detector."""
    smoke, sealed = opened(study)
    held = r2.read_hold(study.hold, study.held, smoke, sealed)
    manifests = r2.by_stratum(r1.read_role(smoke, d0.ALT))
    table = r2.alt_table(smoke, sealed, manifests, {key: arms[key[:2]] for key in r2.KEYS},
                         held, study.held)
    rows = table[(table["tier"] == r2.PRIMARY) & (table["metric"] == r0.LOSS)]
    return rows.set_index("reference_view").to_dict("index")


def test_null_and_reversed_interactions_with_dependent_signs(study):
    """D is 2, 4 and 6 on three bases; the two signs of a base never count as two units."""
    fields = ("delta", "se", "lo95", "hi95", "n_pairs")
    jepa, other = {PAGE: FOUR[0], BANK: FOUR[2]}, {PAGE: FOUR[1], BANK: FOUR[3]}

    def arms(left, right):
        """First hits with right for RECONSTRUCTION and left for every other view."""
        return {(view, detector): (right if view == RECONSTRUCTION else left)[detector]
                for view, detector in product(b03.VIEWS, r1.DETECTORS)}

    rows = loss_rows(study, arms(jepa, other))
    found, null = (rows[view] for view in (RECONSTRUCTION, risk.PCA))
    half = Z95 * 2 / 3 ** 0.5
    assert [found[name] for name in fields] == pytest.approx(
        [4.0, 2 / 3 ** 0.5, 4.0 - half, 4.0 + half, 3])
    assert (found["sign_favoring_jepa"], found["n_positive"]) == ("NEGATIVE", 3)
    assert (null["delta"], null["n_zero"]) == (0.0, 3) and pd.isna(null["se"])
    assert null["interval"] == "DEGENERATE_NO_INTERVAL"
    reverse = loss_rows(study, arms(other, jepa))[RECONSTRUCTION]
    assert [reverse[name] for name in fields] == pytest.approx(
        [-4.0, 2 / 3 ** 0.5, -4.0 - half, -4.0 + half, 3])
    flipped = {**jepa, PAGE: FOUR[0][:, ::-1]}
    again = loss_rows(study, arms(flipped, other))[RECONSTRUCTION]
    assert [again[name] for name in fields] == [found[name] for name in fields]
    level = dict.fromkeys(r1.DETECTORS, np.full((3, 2), 140))
    opposite = {**level, PAGE: np.array([[130, 150]] * 3)}
    cancelled = loss_rows(study, arms(opposite, level))[RECONSTRUCTION]
    assert (cancelled["delta"], cancelled["n_zero"]) == (0.0, 3) and pd.isna(cancelled["se"])


@pytest.fixture
def closed(study, tmp_path, monkeypatch):
    """The study before ALT, with a record of what is opened and one unreadable ALT cohort."""
    found = SimpleNamespace(**{
        **vars(study), "cache": tmp_path / "caches", "hold": tmp_path / "hold.csv",
        "alt": tmp_path / "alt.csv", "opened": []})
    shutil.copytree(study.cache / "norm", found.cache / "norm")
    for name in (*b03.PAIRS[d0.CAL], *b03.PAIRS[d0.HOLD]):
        (found.cache / name).mkdir()
        shutil.copy(study.cache / name / b01.READY_FILE, found.cache / name)
    (found.cache / "alt-mean-x2").mkdir()
    shutil.copy(study.hold, found.hold)
    monkeypatch.setattr(
        b01, "load_arrays", lambda path: found.opened.append(path.name) or LOAD(path))
    monkeypatch.setattr(
        b10k, "load_frozen", lambda *args, **options: found.opened.append("views"))
    return found


def refuse(closed, message, *extra, error=ValueError, **options):
    """Neither ALT stage loads a state, opens an ALT file or writes anything."""
    before = sorted(closed.cache.iterdir())
    for stage in ("cache-alt", "alt"):
        with pytest.raises(error, match=message):
            outcome(closed, stage, *extra, **options)
    assert set(closed.opened) <= {"norm"} and not closed.alt.exists()
    assert sorted(closed.cache.iterdir()) == before


def test_alt_needs_the_published_seal_and_hold_digests(closed):
    """Only the exact external digests reach ALT, whose unreadable cohort then stops the stage."""
    refuse(closed, "published seal sha256 is", "--seal-sha256", "0" * 64)
    refuse(closed, "HOLD file sha256 is", "--hold-sha256", "0" * 64)
    refuse(closed, "missing.csv", "--hold-table", closed.hold.with_name("missing.csv"),
           error=FileNotFoundError)
    refuse(closed, "alt-mean-x2", error=FileNotFoundError)
    with pytest.raises(SystemExit):
        outcome(closed, "cache-alt", "--cohort", "hold-clean")


@pytest.mark.parametrize("message", EDITS)
def test_an_edited_hold_table_opens_no_alt(closed, message):
    """A missing arm, foreign identity or wrong count or risk fails even with a renewed digest."""
    EDITS[message](read(closed.hold)).to_csv(closed.hold, index=False)
    closed.held = e0._sha256(closed.hold.read_bytes())
    refuse(closed, f"^{message} ")


def test_a_foreign_world_or_role_is_refused(closed, study, tmp_path):
    """Another world, publication or role stops every stage, and ALT must not precede HOLD."""
    published = tmp_path / "published"
    place = "--publication-dir", published, "--stage-sha256", publish(published, 111)
    new, first = ("--output", tmp_path / "new.csv"), ("--world-id", "111")
    refuse(closed, "stage world_id is", *place, unit=("--world-id", "112"))
    refuse(closed, "stage scope is", unit=first)
    refuse(closed, "seal world is", *place, unit=first)
    with pytest.raises(ValueError, match="list of later cohorts is"):
        outcome(closed, "hold", *new)
    (closed.cache / "alt-mean-x2").rmdir()
    with pytest.raises(ValueError, match="norm generator is"):
        outcome(closed, "hold", *new, *place, unit=first)
    with pytest.raises(ValueError, match="published seal sha256 is"):
        outcome(closed, "hold", *new, "--seal-sha256", "0" * 64)
    shutil.copy(study.cache / "cal-clean" / b01.READY_FILE, closed.cache / "hold-clean")
    refuse(closed, "hold-clean role is")
    assert not new[1].exists()


def test_alt_rows_must_be_the_fixed_mean_change(study, tmp_path):
    """Another magnitude or raw digest than the declared one publishes nothing."""
    root, output = tmp_path / "root", tmp_path / "alt.csv"
    shutil.copytree(study.cache, root)
    (root / r2.HITS[d0.ALT]).unlink()
    ready = root / "alt-mean-clean" / b01.READY_FILE
    manifest = json.loads(ready.read_text())
    for fields, message in (({"kl_alt_null": 0.05}, "alt-mean-clean kl_alt_null is"),
                            ({"input_sha256": "other"}, "alt-mean-clean raw input_sha256 is")):
        ready.write_text(json.dumps({**manifest, **fields}))
        with pytest.raises(ValueError, match=message):
            outcome(study, "alt", "--cache-root", root, "--output", output)
    assert not output.exists() and not (root / r2.HITS[d0.ALT]).exists()

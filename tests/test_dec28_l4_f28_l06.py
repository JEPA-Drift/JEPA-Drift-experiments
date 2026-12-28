"""Focused F28-L06 checks on toy codes and the audited aggregates; run `python -m pytest`."""
import inspect
import json
import math
import shutil
from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_parity as parity
from experiments import dec28_l4_f28_l05 as l05
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments.masked_night_data import DIAG, NORM, PRETRAIN

CLEAN, SCALED = b01.STRATA
COMMIT, PLAN = "0123456789" * 4, l06.PLANS[l06.TOY]
JEPA, JOINT = "ODD_JEPA8", "ODD_JEPA8_PLUS_SKETCH8"
OTHER = "ODD_RECONSTRUCTION8_PLUS_SKETCH8"
LINEAR = {"ODD_SKETCH8": "SKETCH8", "ODD_PCA16": "PCA16", "ODD_RANDOM16": "RANDOM16"}


def record_draws(patch, sealed=lambda: False):
    """List that receives (role, replicate, rows, sealed()) of every generator draw."""
    draws, real = [], d0._draw_source

    def draw(world, role, n, replicate):
        """Record one draw of source rows."""
        draws.append((role, replicate, n, sealed()))
        return real(world, role, n, replicate)

    patch.setattr(d0, "_draw_source", draw)
    return draws


def folders(path):
    """New public and private directories under one path."""
    files = SimpleNamespace(public=path / "public", private=path / "private")
    for folder in (files.public, files.private):
        folder.mkdir(mode=0o700)
    return files


def stage_args(files, digest=None):
    """Arguments of one toy stage on these directories, at the digest of their FIT.json."""
    return SimpleNamespace(
        output_dir=files.public, private_dir=files.private, code_commit=None,
        fit_sha256=digest or e0._sha256((files.public / "FIT.json").read_bytes()))


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """The smoke from the command line, with its draws, its files and the toy channels."""
    files = folders(tmp_path_factory.mktemp("l06"))
    with pytest.MonkeyPatch.context() as patch:
        files.draws = record_draws(patch, (files.public / "FIT.json").exists)
        assert l06.main(["smoke", "--output-dir", str(files.public),
                         "--private-dir", str(files.private)]) == 0
    files.table = out.read_table((files.public / "RECOVERY.csv").read_bytes())
    files.record, files.weights = l06.read_fit(stage_args(files), l06.TOY)
    files.study = l05.toy_study()
    files.fits = l05.fit_channels(files.study)[0]
    return files


def test_the_splits_are_fresh_bounded_and_disjoint(tmp_path):
    """Four replicates lie in the reserved region, which no coordinate of L05 touches."""
    assert l06.PLANS[l06.PRODUCTION] == {"FIT": (7300000, 4096), "TEST": (7310000, 4096)}
    for key in l05.KEYS.values():
        assert key.first + key.n_base <= l06.REGION[0]
    for wrong in ((7310000, 4096), (7400000, 64), (7320000, 4097)):
        with pytest.raises(ValueError, match="distinct replicates"):
            l06.check_plans({**l06.PLANS, "wrong": {"FIT": l06.Split(*wrong)}})
    assert l06.main(["contract", "--output", str(tmp_path / "contract.json")]) == 0
    fixed = json.loads((tmp_path / "contract.json").read_text())
    assert fixed["operational_change"] == "NONE" and len(fixed["directions"]) == 17


def test_the_test_split_opens_after_the_seal(run, tmp_path, monkeypatch):
    """TEST is drawn once, after FIT.json, and never for a changed seal or changed probes."""
    assert [draw for draw in run.draws if draw[0] == DIAG] == [
        (DIAG, 7390000, 256, False), (DIAG, 7391000, 256, True)]
    assert {draw[0] for draw in run.draws} == {PRETRAIN, NORM, DIAG}
    with pytest.raises(ValueError, match="TEST is closed for drawing"):
        l06.draw_split(run.study.source, l06.TEST, PLAN, (l06.FIT,))
    files, draws = folders(tmp_path), record_draws(monkeypatch)
    shutil.copy(run.public / "FIT.json", files.public)
    probes = files.private / "PROBES.npz"
    probes.write_bytes((run.private / "PROBES.npz").read_bytes() + b"0")
    for digest, message in (("f" * 64, "FIT.json sha256 is"), (None, "PROBES.npz sha256 is")):
        with pytest.raises(ValueError, match=message):
            l06.run_test(stage_args(files, digest), l06.TOY)
    assert not draws and not (files.public / "RECOVERY.csv").exists()
    with pytest.raises(FileExistsError):
        l06.run_fit(stage_args(run), l06.TOY)


def test_the_score_is_the_gradient_of_the_log_density(run):
    """Both conditions share raw rows and scores, and each score is a Gaussian derivative."""
    source = run.study.source
    rows = l06.draw_split(source, l06.FIT, PLAN, (l06.FIT,))
    np.testing.assert_array_equal(rows[SCALED][:, :48], rows[CLEAN][:, :48])
    np.testing.assert_array_equal(rows[SCALED][:, 48:], 2.0 * rows[CLEAN][:, 48:])
    scores = {}
    for stratum, scale in ((CLEAN, 1.0), (SCALED, 2.0)):
        gain = np.repeat([1.0, scale], [48, 16])
        precision = np.linalg.inv(d0.source_covariance(source.world) * np.outer(gain, gain))
        weights = l06.score_weights(source, stratum)
        known = parity.location_score(source.world, source.target, stratum).weights
        np.testing.assert_allclose(weights[:, 0], known, rtol=1e-9, atol=1e-12)
        scores[stratum] = rows[stratum] @ weights
        for column in (0, 1, 16):
            shift = source.shift if column == 0 else l05.private_shift(column - 1)
            sides = [rows[stratum] - sign * gain * shift for sign in (1, -1)]
            plus, minus = (-0.5 * np.sum(part @ precision * part, axis=1) for part in sides)
            np.testing.assert_allclose(scores[stratum][:, column], (plus - minus) / 2, atol=1e-9)
    np.testing.assert_allclose(scores[SCALED], scores[CLEAN], atol=1e-9)
    private = math.sqrt(2.0 * b01.KL) * rows[CLEAN][:, 48:]
    np.testing.assert_allclose(scores[CLEAN][:, 1:], private, atol=1e-9)


def test_the_table_follows_from_the_local_rows(run):
    """Every estimate and interval repeats in plain arithmetic from scores and predictions."""
    with np.load(run.private / "TEST_ROWS.npz") as stored:
        kept = {name: stored[name].tolist() for name in stored.files}
    names = (*l06.CHANNELS, l06.RAW_SCORE)
    terms = {(stratum, name): [
        [(2.0 * s * p - p * p) / (2.0 * b01.KL) for s, p in zip(*both)]
        for both in zip(kept[f"{stratum} {l06.RAW_SCORE}"], kept[f"{stratum} {name}"])]
        for stratum, name in product(b01.STRATA, names)}

    def read(stratum, name, target):
        """Value of every row for one direction, or its mean over the 16 axes."""
        if target == l06.FAMILY:
            return [math.fsum(row[1:]) / 16 for row in terms[stratum, name]]
        column = l06.DIRECTIONS.index(target)
        return [row[column] for row in terms[stratum, name]]

    def interval(values, z=1.959963984540054):
        """(mean, lower, upper) over rows."""
        mean, n = math.fsum(values) / len(values), len(values)
        se = math.sqrt(math.fsum((value - mean) ** 2 for value in values) / (n - 1) / n)
        return mean, mean - z * se, mean + z * se

    assert run.table["record"].value_counts().to_dict() == {
        "PROBE": 306, "PRIVATE_AXIS_FAMILY": 54, "CONTRAST": 54}
    assert 2.95 < l06.Z_FAMILY < 2.96
    for row in run.table.to_dict("records"):
        name, target = row["representation"], row["target"]
        if row["status"] != "COMPLETE":
            assert (name, target) == (l06.KNOWN_AXIS, l06.SHARED)
            continue
        if row["record"] == "CONTRAST":
            paired = row["condition"] == "PAIRED"
            strata = (SCALED, CLEAN) if paired else (row["condition"],) * 2
            sides = zip(read(strata[0], name, target),
                        read(strata[1], row["reference_representation"], target))
            expected = interval([left - right for left, right in sides])
        elif row["statistic"] in ("MINIMUM", "MAXIMUM"):
            axes = [interval(read(row["condition"], name, axis), l06.Z_FAMILY)
                    for axis in l06.DIRECTIONS[1:]]
            expected = map(min if row["statistic"] == "MINIMUM" else max, zip(*axes))
        else:
            expected = interval(read(row["condition"], name, target))
        found = row["estimate"], row["lo95"], row["hi95"]
        assert found == pytest.approx(tuple(expected), rel=1e-9, abs=1e-12)


def test_recovery_agrees_with_its_exact_expectation(run):
    """For linear maps, each estimate is near the known expectation of its sealed probe."""
    source, information = run.study.source, 2.0 * b01.KL
    maps = l06.encode_rows(run.study, run.fits, np.eye(64))
    shifts = np.stack([source.shift, *map(l05.private_shift, range(16))], axis=1)
    table = run.table[run.table["record"] == "PROBE"]
    for (stratum, scale), (name, channel) in product(
            ((CLEAN, 1.0), (SCALED, 2.0)), LINEAR.items()):
        gain, basis = np.repeat([1.0, scale], [48, 16]), maps[channel]
        covariance = d0.source_covariance(source.world) * np.outer(gain, gain)
        inner, cross = basis.T @ covariance @ basis, basis.T @ (gain[:, None] * shifts)
        probe = run.weights[f"{stratum} {name}"]
        expected = np.sum(2.0 * cross * probe - probe * (inner @ probe), axis=0) / information
        best = np.sum(cross * np.linalg.solve(inner, cross), axis=0) / information
        assert (expected <= best + 1e-9).all() and (best <= 1.0 + 1e-9).all()
        rows = table[(table["condition"] == stratum) & (table["representation"] == name)]
        assert list(rows["target"]) == list(l06.DIRECTIONS)
        assert (np.abs(rows["estimate"] - expected) <= 6.0 * rows["se"]).all()


def test_privileged_labels_stay_in_the_probes(run, monkeypatch):
    """Codes never read a score or an axis, and a probe without signal keeps its loss."""
    assert set(inspect.signature(l06.encode_rows).parameters) == {"study", "fits", "rows"}
    before = l06.observe(run.study, run.fits, l06.FIT, PLAN, (l06.FIT,))[0]
    real = l06.score_weights
    monkeypatch.setattr(l06, "score_weights", lambda *place: -real(*place))
    after = l06.observe(run.study, run.fits, l06.FIT, PLAN, (l06.FIT,))[0]
    for stratum, (codes, scores) in before.items():
        np.testing.assert_array_equal(after[stratum][1], -scores)
        for channel, part in codes.items():
            np.testing.assert_array_equal(after[stratum][0][channel], part)
    table = run.table
    known = table[table["access"] == l05.ACCESS[True]]
    assert set(known["representation"]) == {l06.KNOWN_AXIS, l06.RAW_SCORE}
    sizes = dict(zip(table["representation"], table["n_coefficients"]))
    assert [sizes[name] for name in (JEPA, JOINT, "ODD_PCA16", l06.KNOWN_AXIS)] == [8, 16, 16, 1]
    average = table[table["statistic"] == "AVERAGE"].set_index(
        ["representation", "condition"])["estimate"]
    # The toy code reads shared columns alone, so its private probes fit noise.
    assert average[JEPA, CLEAN] < 0.0 and average[JEPA, CLEAN] < average[JOINT, CLEAN]


def attribute(published, output):
    """Exit status of the attribution of one directory of published files."""
    return l06.main(["attribute", "--published", str(published), "--output-dir", str(output),
                     "--code-commit", COMMIT])


def test_the_attribution_reads_frozen_aggregates(tmp_path, monkeypatch):
    """Nothing is drawn, scored or ranked, and both targets keep their published components."""
    def refuse(*args, **kwargs):
        """Fail on any use of a cohort or a cutoff rule."""
        raise AssertionError("the attribution may not score or rank")

    draws = record_draws(monkeypatch)
    for module, name in ((monitor, "calibrate"), (monitor, "first_alarms"), (l05, "audit"),
                         (l05, "rank_arms")):
        monkeypatch.setattr(module, name, refuse)
    assert attribute(l06.PUBLISHED_DIR, tmp_path) == 0 and not draws
    table = out.read_table((tmp_path / "ATTRIBUTION.csv").read_bytes())
    assert table["record"].value_counts().to_dict() == {
        "CONTRAST": 208, "ARM": 44, "RISK_CONTRAST": 26, "RISK": 22, "UNAVAILABLE": 4}
    cuts = json.loads((l06.PUBLISHED_DIR / "CAL.json").read_text())["cuts"]
    sealed = {arm: cut["boundary"] for arm, cut in cuts.items()}
    assert json.loads((tmp_path / "ATTRIBUTION.json").read_text())["cutoffs"] == sealed
    read = table[table["cutoff_arm"].notna()]
    assert (read["boundary"] == read["cutoff_arm"].map(sealed)).all()
    recall = table[(table["metric"] == "BEFORE_OFFSET") & (table["condition"] == SCALED)]
    recall = recall.set_index(["question", "target", "cutoff_arm"])
    # Useful hits of 256 signed paths, from the published table of the L05 report.
    for joint, target, hybrid, code in (
            (JOINT, l05.SHARED_MEAN, 140, 194), (JOINT, l05.PRIVATE_MEAN, 60, 0),
            (OTHER, l05.SHARED_MEAN, 30, 70), (OTHER, l05.PRIVATE_MEAN, 76, 46)):
        row = recall.loc[("RESCUE", target, joint)]
        assert row["delta"] == pytest.approx((hybrid - code) / 256)
        assert row["effect"] == ("BENEFIT" if hybrid > code else "HARM")
        parts = [recall.loc[(name, target, joint), "delta"]
                 for name in ("HIGHER_CUTOFF", "ADDED_CHANNEL")]
        assert sum(parts) == pytest.approx(row["delta"])
    for joint, added in ((JOINT, 2), (OTHER, 4)):
        found = recall.loc[("ADDED_CHANNEL", l05.SHARED_MEAN, joint), "delta"]
        assert found == pytest.approx(added / 256)


def test_an_edited_or_foreign_input_opens_nothing(tmp_path, monkeypatch):
    """A changed L05 table stops the attribution, and a foreign channel stops before DIAG."""
    edited, files = tmp_path / "l05", folders(tmp_path)
    shutil.copytree(l06.PUBLISHED_DIR, edited)
    path = edited / "ALT.csv"
    path.chmod(0o600)
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="ALT.csv sha256 is"):
        attribute(edited, files.public)
    versions = json.loads((edited / "CAL.json").read_text())["versions"]
    monkeypatch.setattr(out, "versions", lambda: versions)
    monkeypatch.setattr(l05, "load_study", lambda *args, device: l05.toy_study())
    draws = record_draws(monkeypatch)
    with pytest.raises(ValueError, match="frozen study agreement"):
        l06.main(["fit", "--published", str(l06.PUBLISHED_DIR), "--output-dir", str(files.public),
                  "--private-dir", str(files.private), "--source-csv", "L05.csv",
                  "--checkpoint-dir", "L13", "--lineage-root", "B03", "--device", "cuda:0",
                  "--code-commit", COMMIT])
    assert {draw[0] for draw in draws} == {PRETRAIN}
    assert not any(files.public.iterdir()) and not any(files.private.iterdir())

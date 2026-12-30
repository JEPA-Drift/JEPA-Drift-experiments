"""Focused checks of the known-centre covariance ablation."""
import hashlib
import json
import math

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi02_cross as cross
from experiments import mechanism30_ia_mi02_mi07_covariance as study
from experiments import mechanism30_ia_mi07 as mi07
from jepadrift.monitors import bridge_scores as kernel
from jepadrift.stats.covariance import ledoit_wolf


def normal(seed, *shape):
    """Standard normal values outside every study stream."""
    return np.random.default_rng(seed).standard_normal(shape)


def scalar_scores(path, precision):
    """Literal one-path recursion from the written score definition."""
    width, capital, scores = path.shape[1], [0.0] * 4, np.full(len(path), -np.inf)
    for t in range(65, len(path) + 1):
        for slot, window in enumerate((16, 32, 64, 128)):
            m = min(window, t - 1)
            mean = path[t - 1 - m:t - 1].mean(axis=0)
            energy = m * mean @ precision @ mean
            theta = mean * (max(0.0, 1.0 - (width - 2) / energy) if width > 2 else 1.0)
            theta = theta / max(1.0, math.sqrt(theta @ precision @ theta))
            capital[slot] = max(0.0, capital[slot] + theta @ precision @ (path[t - 1] - theta / 2.0))
        scores[t - 1] = max(capital)
    return scores


@pytest.fixture
def recorded(monkeypatch):
    """Tables written and roles drawn, with the real writer and streams."""
    tables, roles, save, generator = {}, set(), mi02.save, study.generator

    def keep(output, name, table):
        tables[name] = table
        save(output, name, table)

    def watch(role, index, base):
        roles.add(role)
        return generator(role, index, base)

    monkeypatch.setattr(mi02, "save", keep)
    monkeypatch.setattr(study, "generator", watch)
    return tables, roles


def test_known_centre_shrinkage_matches_per_row_definition_and_reflected_helper():
    mixing = np.array([[3.0, 1.0, 0.0, 0.2], [0.0, 1.0, 0.5, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 0.5]])
    rows = normal(1, 60, 4) @ mixing + 0.3
    second = sum(np.outer(row, row) for row in rows) / 60
    target = np.trace(second) / 4 * np.eye(4)
    noise = sum(np.sum((np.outer(row, row) - second) ** 2) for row in rows) / 60 ** 2
    expected = noise / np.sum((second - target) ** 2)
    sigma, share = study.known_centre_covariance(rows, "LEDOIT_WOLF")
    assert 0.0 < expected < 0.5
    assert share == pytest.approx(expected, rel=1e-10)
    np.testing.assert_allclose(sigma, (1.0 - expected) * second + expected * target, rtol=1e-10, atol=1e-12)
    assert share == pytest.approx(2.0 * ledoit_wolf(np.vstack([rows, -rows]))[1], rel=1e-10)
    assert abs(share - ledoit_wolf(rows)[1]) > 1e-6


def test_constant_scale_and_singular_fits():
    scaled = 4.0 * np.vstack([np.eye(4), -np.eye(4)])
    sigma, share = study.known_centre_covariance(scaled, "LEDOIT_WOLF")
    assert share == 0.0
    np.testing.assert_array_equal(sigma, 4.0 * np.eye(4))
    precision, _, status = study.invert(sigma)
    assert status == "OK"
    rows = normal(2, 3, 180, 4)
    one = study.static_scores(2.0 * rows, [precision])
    np.testing.assert_allclose(one, study.static_scores(rows, [np.eye(4)]), rtol=1e-10, atol=1e-10)
    duplicated = np.array([[1.0, 1.0], [2.0, 2.0], [-1.0, -1.0]])
    precision, eigenvalues, status = study.invert(study.known_centre_covariance(duplicated, "EMPIRICAL")[0])
    assert status == "SINGULAR" and np.isnan(precision).all()
    assert eigenvalues[-1] == pytest.approx(4.0)
    sigma, share = study.known_centre_covariance(duplicated, "LEDOIT_WOLF")
    assert share == pytest.approx(1.0 / 3.0) and study.invert(sigma)[2] == "OK"


@pytest.mark.parametrize("width", (2, 5))
def test_static_recursion_matches_kernel_identity_and_literal_definition(width):
    rows, mixing = normal(3, 3, 180, width), np.eye(width) + 0.4 * np.tri(width, k=-1)
    rows[:, 80:144, 0] += 0.5
    precision = study.invert(mixing @ mixing.T)[0]
    assert abs(precision[0, 1]) > 0.1
    scores = study.static_scores(rows, [np.eye(width), precision])
    accepted, valid = kernel.lr_js_scores(rows, centre=np.zeros(width), scale=np.ones(width), metric="identity")
    np.testing.assert_allclose(scores[0], np.where(valid, accepted, -np.inf), rtol=1e-10, atol=1e-10)
    literal = np.stack([scalar_scores(row, precision) for row in rows])
    np.testing.assert_allclose(scores[1], literal, rtol=1e-9, atol=1e-9)
    changed = rows.copy()
    changed[:, 120:] += 3.0
    past = study.static_scores(changed, [precision])[0, :, :120]
    np.testing.assert_allclose(past, scores[1, :, :120], rtol=1e-10, atol=1e-10)


def test_fits_use_train_prefixes_and_scores_follow_arm_order():
    precisions, fits, spectrum = study.fit_precisions("TRAIN")
    assert len(study.ARMS) == 100 and len(fits) == 96
    assert {row["status"] for row in fits} == {"OK"} and len(spectrum) == 48 * (8 + 20)
    rows = normal(4, 2, 180, 26)
    scores = dict(zip(study.ARMS, study.score_paths(rows, precisions)))
    training = study.generator("TRAIN", 3, 0).standard_normal((256, 26))
    for width in study.WIDTHS:
        own, fitted = rows[..., :width], training[:, :width]
        statics = study.static_scores(own, [np.eye(width), np.linalg.inv(fitted.T @ fitted / 256)])
        np.testing.assert_array_equal(scores[f"PCA{width}_ADAPTIVE"], mi02.score_paths(own))
        np.testing.assert_allclose(scores[f"PCA{width}_ORACLE"], statics[0], rtol=1e-8, atol=1e-8)
        np.testing.assert_allclose(scores[f"PCA{width}_EMPIRICAL_N256_D3"], statics[1], rtol=1e-8, atol=1e-8)


def test_streams_are_isolated_by_role_and_study():
    assert study.SEED_ROOT not in (mi02.SEED_ROOT, cross.SEED_ROOT, mi07.SEED_ROOT)
    first = {study.generator(role, 0, 0).standard_normal() for role in study.ROLE_CODES}
    assert len(first) == len(study.ROLE_CODES) == 6


def test_invalid_path_is_invalid_in_every_arm_only():
    rows = normal(5, 2, 180, 26)
    rows[0, 100, 19] = np.nan
    scores = study.score_paths(rows, {width: np.eye(width)[None] for width in study.WIDTHS})
    assert np.isnan(scores[:, 0]).all() and not np.isnan(scores[:, 1]).any()


def test_endpoints_keep_the_first_alarm_partition():
    values = study.endpoints(np.array([80.0, 81.0, 144.0, 145.0, np.inf, np.nan]))
    np.testing.assert_array_equal(values["L64"], [64.0, 1.0, 64.0, 64.0, 64.0, np.nan])
    np.testing.assert_array_equal(values["L125"], [125.0, 1.0, 64.0, 125.0, 125.0, np.nan])
    np.testing.assert_array_equal(values["USEFUL"], [0.0, 1.0, 1.0, 0.0, 0.0, np.nan])


def test_contrasts_and_spread_are_declared_per_fit():
    pairs = {(one, two) for _, one, two in study.CONTRASTS}
    assert len(study.CONTRASTS) == len(pairs) == 292 and study.SCHEDULE[0] == (0, 769)
    assert ("PCA20_LEDOIT_WOLF_N769_D0", "PCA8_LEDOIT_WOLF_N769_D0") in pairs
    common = dict(width=8, standard_error=0.01)
    rows = [dict(common, covariance="EMPIRICAL", train_size=256, attained_risk=risk) for risk in (0.04, 0.06)]
    rows.append(dict(common, covariance="ORACLE", train_size=0, attained_risk=0.9))
    (row,) = study.spread_table(rows, ["width", "covariance", "train_size"], "attained_risk")
    assert row["train_draws"] == 2 and row["mean"] == pytest.approx(0.05)
    assert row["within_fit_se_rms"] == pytest.approx(0.01)
    assert row["between_fit_sd"] == pytest.approx(math.sqrt(2.0) * 0.01)


def test_pilot_uses_excluded_roles_and_writes_only_costs(tmp_path, recorded):
    tables, roles = recorded
    study.main(["pilot", "--bases", "4", "--output", str(tmp_path / "pilot")])
    assert roles == {"PILOT", "PILOT_TRAIN"} and set(tables) == {"PILOT_COST", "PILOT_TIERS"}
    assert (tmp_path / "pilot" / "PILOT_TIERS.csv").is_file()
    for row in tables["PILOT_TIERS"]:
        assert list(row) == ["tier", "cal", "hold", "alt", "projected_seconds"]
        assert (row["cal"], row["hold"], row["alt"]) == study.TIERS[row["tier"]]
    assert [row["tier"] for row in tables["PILOT_TIERS"]] == ["PREFERRED", "INTERMEDIATE", "REDUCED"]


def test_final_writes_complete_tables_and_digests(tmp_path, recorded, monkeypatch):
    tables, roles = recorded
    monkeypatch.setitem(study.TIERS, "REDUCED", (40, 40, 4))
    arguments = ["final", "--tier", "REDUCED", "--output", str(tmp_path / "final")]
    study.main(arguments)
    assert roles == {"TRAIN", "CAL", "HOLD", "ALT"}
    for row in tables["HOLD_CONTRASTS"]:
        assert row["both"] + row["a_only"] + row["b_only"] + row["neither"] == row["n"] == 40
    for row in tables["ALT_PARTITION"]:
        assert sum(row[key] for key in ("prealarm", "useful", "late", "miss", "invalid")) == 4
    assert len(tables["ALT_CONTRASTS"]) == 3 * 292
    assert {row["train_draws"] for row in tables["HOLD_CONTRAST_SPREAD"]} == {8}
    files = {path.name: path for path in (tmp_path / "final").iterdir() if path.is_file()}
    manifest = json.loads(files.pop("MANIFEST.json").read_text())
    assert manifest == {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    assert json.loads(files["DESIGN.json"].read_text())["tier"] == "REDUCED"
    with pytest.raises(SystemExit):
        study.main(arguments)

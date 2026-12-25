"""Prior mismatch runner: declared laws, separate matched and mismatched cells, access labels and paired contrasts."""
import json

import numpy as np
import pytest

from experiments import ia_day_information_run as ladder
from experiments import ia_day_prior_lr as kernel
from experiments import ia_day_prior_mismatch as run
from experiments.ia_day_design import K20, K97, STRONG_J

SIZES = dict(n_cal=20, n_hold=8, n_alt=8)


@pytest.fixture(scope="module")
def priors():
    """The declared laws at K97."""
    return run.make_priors()


@pytest.fixture(scope="module")
def tables():
    """Saved tables, in order, of one tiny K20 run."""
    saved = {}
    run.run_study(run.SEED, saved.__setitem__, **SIZES, width=K20)
    return saved


def alt_scores(priors, truth, n):
    """Known-onset statistics of n ALT bases under one true law, without the scans."""
    index = ladder.draw_index(run.SEED, priors[truth], "ALT", range(n))
    rows = ladder.draw_rows(run.SEED, priors[truth], "ALT", index, range(n))
    return run.one_look_scores(rows, priors[truth].shifts[index, None], priors)


def test_priors_change_entropy_or_weights_at_equal_j(priors):
    """Entropies are explicit in nats, J is common, and CONCENTRATED changes the weights on unchanged atoms."""
    small, large, concentrated, held_out = (priors[name] for name in run.TRUTHS)
    assert all(prior.j == pytest.approx(STRONG_J) and prior.shifts.shape[1] == K97 for prior in priors.values())
    assert run.entropy(small) == pytest.approx(np.log(64)) and run.entropy(large) == pytest.approx(np.log(256))
    assert run.entropy(small) < run.entropy(concentrated) < run.entropy(large)
    np.testing.assert_array_equal(concentrated.shifts, large.shifts)
    np.testing.assert_array_equal(small.shifts, large.shifts[:64])
    assert concentrated.weights[:64].sum() == pytest.approx(run.CORE_MASS) and len(held_out.weights) == 64
    assert run.PRIMARY_HORIZON == next(n for n in run.HORIZONS if n * STRONG_J > np.log(256))


def test_held_out_directions_are_outside_every_bank(priors, monkeypatch):
    """The reported alignment equals the direct cosines, stays below one up to sign, and a shared atom is refused."""
    rows = {row["law"]: row for row in run.prior_rows(priors)}
    unit = {name: prior.shifts / np.linalg.norm(prior.shifts, axis=1, keepdims=True) for name, prior in priors.items()}
    for bank in run.BANKS:
        cosine, row = unit[run.HELD_OUT] @ unit[bank].T, rows[bank]
        assert row["held_out_max_abs_alignment"] == pytest.approx(np.abs(cosine).max())
        assert row["held_out_max_abs_alignment"] < 1.0 - run.DISTINCT
        assert row["held_out_mean_best_signed_alignment"] == pytest.approx(cosine.max(axis=1).mean())
    assert "held_out_max_abs_alignment" not in rows[run.HELD_OUT]
    monkeypatch.setattr(run, "HELD_OUT_SEED", kernel.SEED)
    with pytest.raises(ValueError, match="up to sign"):
        run.make_priors()


def test_matched_and_mismatched_cells_are_separate(tables):
    """Matched and mismatched evidence have separate tables and columns, and every outcome names its relation."""
    matched, mismatched = tables["MATCHED_EVIDENCE"], tables["MISMATCHED_EVIDENCE"]
    assert {(row["arm"], row["truth"]) for row in matched} == {(bank, bank) for bank in run.BANKS}
    assert all(row["relation"] == run.MATCHED and "working_gain_estimate" not in row for row in matched)
    assert {row["relation"] for row in mismatched} == {run.WRONG_WEIGHTS, run.WRONG_SUPPORT}
    for row in mismatched:
        assert row["arm"] != row["truth"] and "working_gain_estimate" in row
        assert "mixture_kl_estimate" not in row and "index_information_estimate" not in row
    for row in tables["KNOWN_ONSET"] + tables["SCANNED"]:
        assert (row["relation"] == run.MATCHED) == (row["arm"] == row["truth"])
    held_out = [row for row in tables["SCANNED"] if row["truth"] == run.HELD_OUT]
    assert len(held_out) == 2 * len(run.ALPHAS) and all(row["relation"] == run.WRONG_SUPPORT for row in held_out)


def test_evidence_identities(priors):
    """Matched terms sum to n J within Monte Carlo error; a held-out law has less gain and a positive KL to the bank."""
    bank, n = run.UNIFORM_64, 400
    matched, _ = run.evidence_rows(bank, bank, alt_scores(priors, bank, n), priors)
    held_out, _ = run.evidence_rows(bank, run.HELD_OUT, alt_scores(priors, run.HELD_OUT, n), priors)
    for row, other in zip(matched, held_out):
        for total in (row["mixture_kl_estimate"] + row["index_information_estimate"],
                      other["working_gain_estimate"] + other["direction_kl_to_bank_estimate"]):
            assert abs(total - row["n_j"]) < 4.0 * np.sqrt(2.0 * row["n_j"] / n)
        assert row["index_information_estimate"] <= row["bank_entropy_nats"] + 1e-9
    row, other = (next(item for item in rows if item["primary"]) for rows in (matched, held_out))
    assert other["working_gain_upper"] < row["mixture_kl_lower"] and other["law_kl_to_bank_lower"] > 0.0


def test_oracles_are_labelled_by_access(tables, priors):
    """Oracles have their own table and access label, and only KNOWN_DIRECTION reacts to the realized shift."""
    assert {(row["arm"], row["truth"]) for row in tables["ORACLES"]} == set(run.ORACLES)
    assert all(row["access"].startswith("ORACLE") and row["relation"] == "ORACLE" for row in tables["ORACLES"])
    for row in tables["KNOWN_ONSET"] + tables["SCANNED"]:
        assert row["arm"] in (*run.BANKS, run.ENERGY) and "ORACLE" not in row["access"]
    rows = np.random.default_rng(5).standard_normal((2, ladder.LENGTH, K97))
    first, second = (run.one_look_scores(rows, priors[run.HELD_OUT].shifts[[i, i + 1], None], priors) for i in (0, 2))
    changed = {arm for (kind, arm), values in first.items() if not np.array_equal(values, second[kind, arm])}
    assert changed == {run.DIRECTION}


def test_no_minimax_claim(tables):
    """The plan disclaims minimax and unknown-support guarantees, and no table column or label suggests one."""
    record = json.loads(json.dumps(run.design_record(run.SEED, run.SIZES)))
    assert "NO MINIMAX CLAIM" in record["scope"] and "NO UNKNOWN-SUPPORT GUARANTEE" in record["scope"]
    words = ("minimax", "envelope", "bound", "optimal")
    for rows in tables.values():
        for row in rows:
            text = " ".join([*row, *(value for value in row.values() if isinstance(value, str))]).lower()
            assert not any(word in text for word in words)


def test_contrasts_are_paired_and_declared(tables):
    """Each contrast equals the difference of its two cells, and a change of the true law keeps the cutoff."""
    detection = {(row["arm"], row["truth"], row["horizon"], row["nominal_alpha"]): row for row in tables["KNOWN_ONSET"]}
    assert {row["contrast"] for row in tables["CONTRASTS"]} == set(run.CONTRASTS)
    for row in tables["CONTRASTS"]:
        if row["onset"] != run.ONE_LOOK or row["outcome"] != "DETECTION":
            continue
        key = (row["horizon"], row["nominal_alpha"])
        a = detection[(row["arm"], row["truth"], *key)]
        b = detection[(row["reference_arm"], row["reference_truth"], *key)]
        assert row["estimate"] == pytest.approx(a["detection"] - b["detection"])
        assert row["varies"] != run.LAW or a["cutoff"] == b["cutoff"]


def test_calibration_comes_first_and_inputs_are_checked(tables, tmp_path):
    """Laws and cutoffs are saved before evaluation; an existing output and the I1 seed are refused."""
    assert list(tables)[:2] == ["PRIORS", "CALIBRATION"]
    with pytest.raises(SystemExit):
        run.main(["--output", str(tmp_path)])
    with pytest.raises(SystemExit):
        run.main(["--output", str(tmp_path / "new"), "--seed", str(ladder.SEED)])

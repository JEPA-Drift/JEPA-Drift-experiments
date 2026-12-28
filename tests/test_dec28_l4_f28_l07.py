"""Focused F28-L07 checks on the toy plan; run `python -m pytest` from the root."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b04 as b04
from experiments import dec28_l4_f28_l07 as l07
from experiments import masked_night_conditional_data as y0
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from jepadrift.monitors import bernoulli_tilt as c03

START = l07.FIRST_TICK - 1


@pytest.fixture(scope="module")
def study():
    """Toy inputs on the accepted concept."""
    return l07.toy_study()


@pytest.fixture(scope="module")
def seal(study):
    """Head and bases of the toy plan."""
    return l07.fit_seal(study, l07.TOY)[0]


@pytest.fixture(scope="module")
def twins(study):
    """Two DEV episodes as (null, alt), each (x, y)."""
    key = l07.PLANS[l07.TOY][l07.DEV_EPISODE]
    pairs = [y0.sample_pair(study.concept, replicate=key.first + i) for i in range(key.n_base)]
    return tuple(tuple(map(np.stack, zip(*side))) for side in zip(*pairs))


def inputs(study, seal, x):
    """Operational and privileged inputs of raw rows or paths."""
    codes = l07.encode(study.views, x)
    return l07.operational_inputs(seal, codes, x), l07.privileged_inputs(seal, study.concept, x)


def test_design_fixes_disjoint_keys_and_the_published_c03_bytes():
    """Roles, sizes, grids and the kernel are the declared ones, and no B04 key is reused."""
    fixed, plan = l07.design(), l07.PLANS[l07.PRODUCTION]
    assert fixed["c03"]["sha256"] == e0._sha256(Path(c03.__file__).read_bytes())
    assert (l07.WORLD_ID, l07.KL_TARGET, l07.ALPHA) == (101, 0.02, 0.05)
    assert [plan[role].n_base for role in (d0.CAL, d0.HOLD, d0.ALT)] == [512, 1024, 128]
    assert l07.ETAS == tuple(-eta for eta in reversed(l07.ETAS)) and len(l07.STARTS) == 13
    assert l07.STARTS[0] == 65 and 126 not in l07.STARTS and len(l07.ARMS) == 18
    for old in (b04.FINAL, b04.SMOKE):
        assert not any(first + i in l07.REGION for role, first in old.first.items()
                       for i in (0, old.n[role] - 1))
    operational = [row for row in fixed["cells"] if row["access"] == "OPERATIONAL"]
    assert len(operational) == 16 and not any(
        c03.GENERATOR_TRUTH in (row["p0_access"], row["h_access"]) for row in operational)


@pytest.mark.parametrize("stage", (l07.FIT, l07.DEV))
@pytest.mark.parametrize("role", (d0.CAL, d0.HOLD, d0.ALT))
def test_final_roles_are_closed(stage, role):
    """No stage of this delivery can open a calibration or outcome role."""
    with pytest.raises(ValueError, match="closed"):
        l07.open_cohort(l07.PRODUCTION, role, stage)


def test_basis_is_bounded_nested_and_scaled_on_fit_rows(study, seal):
    """Directions have mean 0 and SD 1 on the fit rows and never pass their bound."""
    key = l07.PLANS[l07.TOY][d0.HEAD_TRAIN]
    x, _ = y0.sample_labeled(study.concept, d0.HEAD_TRAIN, key.n_rows, replicate=key.first)
    for name, codes in l07.encode(study.views, x).items():
        basis = seal.bases[name]
        found = l07.directions(basis, codes)
        assert found.shape == (key.n_rows, 17) and (found[:, 0] == 1.0).all()
        np.testing.assert_allclose(found[:, 1:].mean(axis=0), 0.0, atol=1e-10)
        np.testing.assert_allclose(found[:, 1:].std(axis=0), 1.0, rtol=1e-10)
        extreme = l07.directions(basis, codes * 1e6)
        assert np.abs(extreme).max() <= l07.direction_bound(basis) * (1.0 + 1e-12)
    with pytest.raises(ValueError, match="HEAD_TRAIN"):
        l07.fit_basis(codes, d0.CAL)


def test_joint_scores_match_direct_page_and_capital_sums():
    """Both joint searches equal explicit recursions over directions, tilts and starts."""
    rng, shape = np.random.default_rng(7), (2, d0.TICKS)
    y, p0 = rng.integers(0, 2, shape), rng.uniform(0.1, 0.9, shape)
    bank = rng.normal(size=(*shape, 3))
    found = l07.path_scores(y, p0, bank, {"A": 2, "B": 3}, c03.PREDICTABLE, c03.PREDICTABLE)
    for rung, size in (("A", 2), ("B", 3)):
        steps = [b04.tilt_increments(y, p0, eta * bank[..., k])
                 for k in range(size) for eta in l07.ETAS]
        pages = np.max([b04.page_scores(step) for step in steps], axis=0)
        np.testing.assert_allclose(found[rung, l07.PAGE], pages, atol=1e-9)
        capital = []
        for step in steps:
            for start in l07.STARTS:
                opened = np.where(np.arange(1, d0.TICKS + 1) >= start, step, 0.0)
                capital.append(np.exp(opened.cumsum(axis=1)))
        direct = np.log(np.mean(capital, axis=0))
        np.testing.assert_allclose(
            found[rung, l07.MIXTURE][:, START:], direct[:, START:], atol=1e-9)
        assert np.isneginf(found[rung, l07.MIXTURE][:, :START]).all()


def test_scores_are_causal_and_use_a_label_in_its_own_tick(study, seal, twins):
    """A label moves scores from its own tick on, and labels before tick 65 move nothing."""
    _, (x, y) = twins
    operational, privileged = inputs(study, seal, x)
    scores = l07.arm_scores(operational, privileged, y)
    changed, early = y.copy(), y.copy()
    changed[:, 199] ^= 1
    early[:, :START] ^= 1
    later, same = (l07.arm_scores(operational, privileged, part) for part in (changed, early))
    assert set(scores) == set(l07.CELLS)
    for cell, part in scores.items():
        assert np.array_equal(part[:, :199], later[cell][:, :199])
        assert np.array_equal(part, same[cell])
        if cell[1] == l07.MIXTURE:
            assert (part[:, 199] != later[cell][:, 199]).all()
    moved = x.copy()
    moved[:, 200:] = x[:, 200:][:, ::-1]
    again = l07.arm_scores(*inputs(study, seal, moved), y)
    cell = l07.Arm(l07.FITTED, l07.JEPA8, "SQUARED17"), l07.PAGE
    np.testing.assert_allclose(again[cell][:, :200], scores[cell][:, :200], rtol=0, atol=1e-10)


def test_only_the_true_probability_has_unit_factor_means(study, seal):
    """The null factor is one for p0 and moves for a wrong p0, and no null drift is positive."""
    x = d0.sample_rows(study.concept.world, d0.NORM, 512, replicate=7490002)
    p0, p1 = y0.oracle_probabilities(study.concept, x)
    (banks, _), (true_h, truth) = inputs(study, seal, x)
    assert np.array_equal(p0, truth)
    for bank in (*banks.values(), true_h):
        _, null, factor = l07.tilt_moments(bank, p0, p0, p1)
        np.testing.assert_allclose(factor, 1.0, rtol=1e-12)
        assert (null < 0.0).all()
    wrong = l07.tilt_moments(banks[l07.RAW8], np.clip(p0 + 0.1, 0.0, 0.95), p0, p1)[2]
    assert np.abs(wrong - 1.0).max() > 1e-3
    assert l07.span_share(true_h, true_h, p0) == pytest.approx(1.0)
    assert all(-1e-9 <= l07.span_share(bank, true_h, p0) < 1.0 for bank in banks.values())


def test_operational_inputs_never_touch_the_generator(monkeypatch, study, seal, twins):
    """Codes, directions and the fitted p0 exist without the law, its direction or a label."""
    (x, _), _ = twins
    for name in ("oracle_probabilities", "_features", "_uniforms"):
        monkeypatch.setattr(y0, name, lambda *args: pytest.fail("read the generator"))
    banks, p0 = l07.operational_inputs(seal, l07.encode(study.views, x), x)
    assert set(banks) == set(l07.INPUTS) and p0.shape == (2, d0.TICKS)
    assert {bank.shape for bank in banks.values()} == {(2, d0.TICKS, 17)}


@pytest.mark.parametrize("part", (None, "x", "y"))
def test_twins_share_x_and_every_prefix_or_the_gate_fails(study, seal, twins, part):
    """Valid twins differ only in later labels; one moved X value or early label raises."""
    (x_null, y_null), rows = twins
    assert np.array_equal(x_null, rows[0]) and (y_null != rows[1]).any()
    twin = x_null.copy(), y_null.copy()
    if part == "x":
        twin[0][1, 300, 5] = np.nextafter(twin[0][1, 300, 5], np.inf)
    elif part == "y":
        twin[1][1, 100] ^= 1
    norm = d0.sample_rows(study.concept.world, d0.NORM, 512, replicate=7490002)
    kernel = l07.fit_kernel(l07.X_ONLY, d0.NORM, representation=norm)
    both = inputs(study, seal, rows[0])
    scores = l07.arm_scores(*both, rows[1])
    scores[l07.X_CELL], _ = l07.conditional_scores(kernel, representation=rows[0])
    if part is None:
        l07.check_twins(kernel, *both, rows, twin, scores)
    else:
        with pytest.raises(ValueError, match="twins fail"):
            l07.check_twins(kernel, *both, rows, twin, scores)


def test_smoke_runs_both_stages_and_opens_no_final_role(monkeypatch, tmp_path):
    """The seal, the table and both records agree, and nothing is overwritten."""
    public, private, drawn = tmp_path / "public", tmp_path / "private", []
    public.mkdir()
    private.mkdir(mode=0o700)

    def logged(world, role, n, replicate, real=d0._draw_source):
        """The real row source after its (role, replicate) log entry."""
        drawn.append((role, replicate))
        return real(world, role, n, replicate)

    monkeypatch.setattr(d0, "_draw_source", logged)
    command = ["smoke", "--output-dir", str(public), "--private-dir", str(private)]
    assert l07.main(command) == 0
    plan = l07.PLANS[l07.TOY]
    declared = {(key.role, key.first + i) for key in plan.values() for i in range(key.n_base)}
    assert {place for place in drawn if place[1] > 1} == declared
    assert not {d0.CAL, d0.HOLD} & {role for role, _ in drawn}
    fit, dev = (json.loads((public / f"{stage}.json").read_text()) for stage in ("FIT", "DEV"))
    assert dev["fit_sha256"] == e0._sha256((public / "FIT.json").read_bytes())
    assert fit["seal_sha256"] == e0._sha256((private / "SEAL.npz").read_bytes())
    assert fit["head"]["status"] == "COMPLETE" and dev["closed_roles"] == ["CAL", "HOLD", "ALT"]
    table = pd.read_csv(public / "DEV.csv", float_precision="round_trip")
    assert table["record"].value_counts().to_dict() == {"WITNESS": 37, "MOMENT": 18}
    assert set(table["scope"]) == {l07.TOY}
    outcomes = table.loc[table["record"] == "WITNESS",
                         ["n_prealarm", "n_useful", "n_late", "n_no_alarm"]]
    assert (outcomes.sum(axis=1) == 2).all()
    oracle = table[(table["direction"] == l07.TRUE_H) & (table["p0"] == l07.TRUE)]
    assert oracle["best_drift_share"].max() > 0.5
    with pytest.raises(FileExistsError):
        l07.main(command)
    args = SimpleNamespace(output_dir=public, private_dir=private, fit_sha256="0" * 64,
                           code_commit=None, device="cpu")
    with pytest.raises(ValueError, match="sha256"):
        l07.run_dev(args, None, l07.TOY, 0.0)

"""Focused tests for the L4-G2 rolling accumulation screen (synthetic only)."""
import json

import numpy as np
import pytest

from experiments import audit_c10dr_detectors as D
from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S
from experiments import conditional_l4_accumulation as A
from experiments import conditional_l4_geometry as G


NS = 'l4-g2-unit-test'
COUNTS = dict(fit=80, cal=20, hold=4, alt=2)


@pytest.fixture(scope='module')
def fitted():
    fit = S.draw_path(NS, 'GAUSSIAN', 0, 'FIT', 0, 120)
    arm = next(a for a in G.fit_arms(fit) if a.name == 'FIT_DIAGONAL')
    paths = np.stack([S.draw_path(NS, 'GAUSSIAN', 0, 'HOLD', b) for b in range(3)])
    return fit, arm, A.fit_model(fit, arm), paths


def test_only_covariance_scores_are_orthogonally_invariant(fitted):
    fit, arm, model, paths = fitted
    q = np.linalg.qr(np.random.default_rng(1).standard_normal((19, 19)))[0]
    rotated = A.fit_model(fit, arm, q)
    np.testing.assert_allclose(rotated.reference, q.T @ model.reference @ q, atol=1e-12)
    gaps = A.agreement(model, rotated, paths)
    assert all(gaps[p][1] < 1e-10 for p in A.INVARIANT)
    assert all(gaps[p][1] > 1e-3 for p in ('CORR_FROBENIUS', 'CORR_MAX', 'MAX_PRODUCT'))


def test_negative_diagonal_break_is_visible(fitted):
    model = fitted[2]
    s = model.reference.copy()
    s[4, 4] -= .5
    for p in A.INVARIANT:
        assert A.METHODS[p](s[None, None], 64, model)[0, 0] == pytest.approx(4.)


def test_scores_are_causal_and_start_on_day_65(fitted):
    model, paths = fitted[2:]
    full, cut = A.score(model, paths), 200
    changed = paths.copy()
    changed[:, cut:] *= 7
    for other in (A.score(model, changed), A.score(model, paths[:, :cut])):
        for p in A.METHODS:
            np.testing.assert_allclose(other[p][:, :cut], full[p][:, :cut], rtol=1e-9, atol=1e-9)
    for v in full.values():
        assert np.isneginf(v[:, :64]).all() and np.isfinite(v[:, 64:]).all()


def test_joint_bank_matches_direct_windows(fitted):
    model, paths = fitted[2:]
    z = ((paths[0] - model.centre) @ model.w)[:100]
    products, frobenius, lr = [], [], []
    for w in A.WINDOWS:
        y = z[-w:]
        u = (y[:, A.I] * y[:, A.J] - model.product[0]) / model.product[1]
        products.append(np.abs(u.sum(0)).max() / np.sqrt(w))
        frobenius.append(np.sqrt(w) * np.linalg.norm(y.T @ y / w - model.reference))
        for i, j in zip(A.I, A.J):
            c0 = model.reference[np.ix_([i, j], [i, j])]
            scale = np.sqrt(c0[0, 0] * c0[1, 1])
            for g in D.LR_RHOS:
                c1 = c0.copy()
                c1[0, 1] = c1[1, 0] = np.clip(c0[0, 1] / scale + g, -A.RHO_CLIP, A.RHO_CLIP) * scale
                excess = np.linalg.inv(c1) - np.linalg.inv(c0)
                quad = ((y[:, [i, j]] @ excess) * y[:, [i, j]]).sum()
                lr.append(-.5 * (w * np.log(np.linalg.det(c1) / np.linalg.det(c0)) + quad))
    got = A.score(model, paths[:1])
    for p, direct in (('MAX_PRODUCT', products), ('COV_FROBENIUS', frobenius), ('GAUSSIAN_PAIR_WINDOW_LR', lr)):
        assert got[p][0, 99] == pytest.approx(max(direct))


def test_zero_variance_windows_stay_finite(fitted):
    model = fitted[2]
    scores = A.score(model, np.broadcast_to(model.centre, (1, S.DAYS, S.WIDTH)))
    assert all(np.isfinite(v[:, 64:]).all() for v in scores.values())


def test_strong_cells_have_matched_joint_kl():
    one, eight = (S.target_kl(S.draw_support(NS, 'GAUSSIAN', 0, 'ALT', 0, f), a) for f, a in A.CELLS)
    assert one == pytest.approx(eight)


@pytest.mark.parametrize('policy', A.POLICIES)
def test_cli_smoke(policy, tmp_path):
    saved = {}
    out = tmp_path / f'{policy}.csv'
    argv = ['--policy', policy, '--output', str(out), '--namespace', NS]
    argv += [v for k, n in COUNTS.items() for v in (f'--{k}', str(n))]
    assert A.main(argv, saver=lambda path, rows: saved.update({path: rows})) == 0
    rows = saved[str(out)]
    tables = {t: [r for r in rows if r['table'] == t] for t in ('RISK', 'ALT', 'INVARIANCE', 'COST')}
    strata = G.POLICIES[policy]
    n_points = 2 * len(A.METHODS) * len(strata)
    assert len(tables['RISK']) == n_points and len(tables['ALT']) == n_points * len(A.CELLS)
    assert {r['alpha'] for r in tables['RISK']} == {.05, .075}
    assert {r['label'] for r in rows} == {'COMMON_NOMINAL_ONLY'}
    assert {r['procedure'] for r in tables['COST']} >= set(A.METHODS)
    assert len(tables['INVARIANCE']) == len(A.METHODS) * len(strata)
    for p in A.METHODS:
        cell = [r for r in tables['RISK'] if r['procedure'] == p and r['alpha'] == .05]
        assert {r['stratum'] for r in cell} == set(strata)
        assert {r['threshold'] for r in cell} == {max(r['stratum_cutoff'] for r in cell)}
    for r in tables['ALT']:
        assert r['n_useful'] + r['n_prealarm'] + r['n_late'] + r['n_miss'] == r['n_paths'] == 4


def test_cutoffs_ignore_hold_and_existing_output_is_refused(tmp_path):
    few, more = (A.run('clean', dict(COUNTS, hold=n), NS) for n in (2, 5))
    cuts = [[r['threshold'] for r in rows if r['table'] == 'RISK'] for rows in (few, more)]
    assert cuts[0] == cuts[1]
    old = tmp_path / 'old.csv'
    old.write_text('keep')
    assert A.main(['--output', str(old)], saver=lambda *_: pytest.fail('saver reached')) == 2
    assert old.read_text() == 'keep'


def test_default_streams_are_source_specific(monkeypatch, tmp_path):
    keys = []

    def stop(*key):
        keys.append(key)
        raise RuntimeError('before any draw')

    monkeypatch.setattr(R, 'Draws', stop)
    out = ['--output', str(tmp_path / 'new.csv')]
    for extra in ([], ['--source', 'GARCH11_T7']):
        with pytest.raises(RuntimeError, match='before any draw'):
            A.main(out + extra, saver=lambda *_: None)
    base = 'l4-conditional-20261224T184815Z-g2'
    assert keys == [(base, 'GAUSSIAN', 0), (f'{base}-garch', 'GARCH11_T7', 0)]
    for bad in (['--historical'], ['--namespace', base]):
        assert A.main([*out, '--source', 'GARCH11_T7', *bad], saver=lambda *_: None) == 2


def test_method_selection_preserves_scores(fitted):
    model, paths = fitted[2:]
    chosen = {p: A.METHODS[p] for p in A.GARCH_METHODS}
    full, some = A.score(model, paths), A.score(model, paths, methods=chosen)
    assert tuple(some) == A.GARCH_METHODS
    for p, v in some.items():
        np.testing.assert_array_equal(v, full[p])


def test_gaussian_rows_keep_schema_methods_and_exact_kl():
    rows = A.run('clean', COUNTS, NS)
    assert all(tuple(r) == A.FIELDS for r in rows) and 'covariance_proxy_kl_nats' not in A.FIELDS
    assert {(r['schema'], r['source']) for r in rows} == {('l4-g2-v1', 'GAUSSIAN')}
    assert {r['procedure'] for r in rows if r['table'] == 'RISK'} == set(A.METHODS)
    assert all(r['joint_kl_nats'] == pytest.approx(-.5 * np.log(.64)) for r in rows if r['table'] == 'ALT')


def test_garch_pairs_policies_and_labels_the_proxy(monkeypatch):
    log = []

    class Spy(R.Draws):
        def path(self, role, base, rows=S.DAYS):
            log.append((*self.key, role, base))
            return super().path(role, base, rows)

    monkeypatch.setattr(R, 'Draws', Spy)
    seen, tables = {}, {}
    for policy in A.POLICIES:
        log.clear()
        rows = A.run(policy, COUNTS, NS, source=A.GARCH)
        seen[policy] = list(log)
        tables[policy] = {t: [r for r in rows if r['table'] == t] for t in ('DESIGN', 'RISK', 'ALT', 'INVARIANCE')}
    roles = (('FIT', 1), ('CAL', COUNTS['cal']), ('HOLD', COUNTS['hold']), ('ALT', COUNTS['alt']))
    expected = [(NS, 'GARCH11_T7', 0, role, b) for role, n in roles for b in range(n)]
    assert seen == dict.fromkeys(A.POLICIES, expected)
    for t in tables.values():
        assert not t['INVARIANCE']
        assert {r['procedure'] for r in t['RISK']} == {*A.GARCH_METHODS, 'G1_ANGULAR_LR_CUSUM'}
        assert all(tuple(r) == A.GARCH_FIELDS and r['schema'] == 'l4-g2-garch-v1' for v in t.values() for r in v)
        assert {(r['family'], r['amplitude']) for r in t['ALT']} == set(A.CELLS)
        for r in t['ALT']:
            assert r['joint_kl_nats'] is None and r['joint_kl_type'] == 'GAUSSIAN_COVARIANCE_PROXY_NOT_GARCH_KL'
            assert r['covariance_proxy_kl_nats'] == pytest.approx(-.5 * np.log(.64))
        design = {r['item']: json.loads(r['value']) for r in t['DESIGN']}
        assert design['joint_kl']['exact_garch_kl_nats'] is None
    clean, composite = (
        {(r['procedure'], r['alpha']): r['stratum_cutoff'] for r in tables[p]['RISK'] if r['stratum'] == 'CLEAN'}
        for p in A.POLICIES)
    assert clean == composite
    for r in tables['composite']['RISK']:
        assert (r['stratum'] in r['binding'].split(',')) == (r['stratum_cutoff'] == r['threshold'])

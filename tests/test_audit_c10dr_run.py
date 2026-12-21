"""Deterministic integration tests for the L4-2C runner on small genuine synthetic runs."""
import json

import pandas as pd
import pytest

from experiments import audit_c10dr_run as R
from experiments import audit_c10dr_sim as S

DEV = ['--phase', 'dev', '--source', 'GAUSSIAN', '--namespace', 'dev-ns', '--fit-id', '0', '--fit', '60', '--dev', '40']
SMALL = ['--fit', '60', '--cal', '20', '--hold', '20', '--alt', '3']


def args(phase, namespace, selection, output=None, source='GAUSSIAN', local=None):
    out = ['--phase', phase, '--source', source, '--namespace', namespace, '--fit-id', '0',
           '--selection', str(selection)] + SMALL
    out += ['--output', str(output)] if output else []
    return out + (['--local-output', str(local)] if local else [])


def sealed(dev, path, eligible=True):
    body = json.loads(json.dumps(dev['doc']['body']))
    body['decision']['eligible'] = eligible
    R.write_selection(path, body)
    return path


def read(path):
    """Read a production-written CSV back losslessly."""
    return pd.read_csv(path, float_precision='round_trip').to_dict('records')


@pytest.fixture(scope='module')
def dev(tmp_path_factory):
    path, roles, real = tmp_path_factory.mktemp('dev') / 'sel.json', set(), S.stream
    S.stream = lambda ns, src, rep, role, base, purpose: (roles.add(role), real(ns, src, rep, role, base, purpose))[1]
    try:
        rc = R.main(DEV + ['--selection', str(path)])
    finally:
        S.stream = real
    again = path.with_name('again.json')
    assert R.main(DEV + ['--selection', str(again)]) == 0
    return dict(path=path, rc=rc, roles=roles, doc=json.loads(path.read_text()), again=json.loads(again.read_text()))


def test_describe_consumes_no_rng(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError('describe drew data')

    for name in ('stream', 'draw_path', 'draw_support'):
        monkeypatch.setattr(S, name, boom)
    assert R.main(['--describe']) == 0
    info = json.loads(capsys.readouterr().out)
    assert info['defaults']['pilot'] == dict(fit=600, cal=256, hold=512, alt=128)
    assert (info['clock']['last_useful_day'], info['clock']['cap']) == (250, 125)
    assert set(info['tables']) == set(R.COLUMNS)


def test_dev_reads_only_fit_and_dev_and_is_sealed(dev):
    body, rg = dev['doc']['body'], dev['doc']['body']['ranges']
    assert dev['rc'] == 0 and dev['roles'] == {'FIT', 'DEV'} and body['access'] == ['DEV', 'FIT']
    assert R.digest(body) == dev['doc']['digest'] == dev['again']['digest']
    assert set(body) == set(R.SELECTION_KEYS) and body['training_initiated'] is False
    assert body['cell']['arms'] == [R.TEST, R.REF] and isinstance(body['decision']['eligible'], bool)
    assert set(body['effects']) == set(body['shifts']) == set(R.GEOMS)
    assert all(s != 0 for g in R.GEOMS for s in body['shifts'][g])
    assert rg['grid'][1] == rg['null_calibration'][0] and rg['null_calibration'][1] == rg['null_risk'][0]
    assert rg['null_risk'][1] == rg['alternative'][0]
    rows = [r for g in R.GEOMS for r in body['report'][g]]
    assert {r['table'] for r in rows} == {'RISK', 'OUTCOMES', 'PAIRED'}
    assert all(set(r) == {'table', *R.COLUMNS[r['table']]} for r in rows)


def test_evaluate_refuses_absent_ineligible_tampered_reused_and_mismatched(dev, tmp_path):
    store, out = {}, tmp_path / 'agg.csv'
    save = lambda path, rows: store.update({path: rows})
    good = sealed(dev, tmp_path / 'good.json')
    doc = json.loads(good.read_text())
    doc['body']['counts']['fit'] += 1
    tampered = tmp_path / 'tampered.json'
    tampered.write_text(json.dumps(doc))
    inelig = sealed(dev, tmp_path / 'inelig.json', eligible=False)
    run = lambda sel, ns='eval-ns', source='GAUSSIAN': R.main(args('evaluate', ns, sel, out, source), save)
    assert [run(tmp_path / 'absent.json'), run(inelig), run(tampered)] == [2, 2, 2]
    assert run(good, ns='dev-ns') == 2 and run(good, source='GARCH11_T7') == 2
    assert store == {} and not out.exists()


def test_pilot_then_fresh_evaluate_with_matched_signs_and_strata(dev, tmp_path):
    sel, out, loc = tmp_path / 'sel.json', str(tmp_path / 'pilot.csv'), str(tmp_path / 'pilot_local.csv')
    sealed(dev, sel, eligible=False)
    assert R.main(args('pilot', 'pilot-ns', sel, out, local=loc)) == 0
    rows, local = read(out), read(loc)
    table = lambda t: [r for r in rows if r['table'] == t]
    assert {r['table'] for r in rows} == set(R.COLUMNS) and all(set(r) == set(R.FIELDS) for r in rows)
    assert all(set(r) == set(R.LOCAL) for r in local) and len(table('RISK')) == 2 * 4 * (4 + 2 * 2) * 2
    assert {(r['geometry'], r['family'], r['amplitude']) for r in table('COST')} == {
        (g, f, a) for g in R.GEOMS for f, a in R.CELLS}
    assert all(r['oracle_paths'] == (40 * len(S.STRATA) + 3 * len(S.STRATA)) * 2 for r in table('COST'))
    for r in table('OUTCOMES'):
        assert r['n_paths'] == 2 * r['n_base'] == 6
        assert r['n_useful'] + r['n_prealarm'] + r['n_late'] + r['n_miss'] == r['n_paths']
    for r in table('RISK'):
        assert r['n_cal'] == r['n_hold'] == 20 and set(r['binding'].split(',')) <= set(S.STRATA)
        assert (r['flag'] == 'RISK_ALERT') == (r['attained_risk'] > .07)
        assert r['attained_risk'] == round(r['attained_risk'] * 20) / 20
    assert all(r['label'].startswith('INFORMATIONAL_') for r in table('PAIRED') if r['metric'] == 'HOLD_RISK')
    oracle = [r for r in table('RISK') if r['procedure'] in R.D.ORACLES]
    assert len(oracle) == 2 * 4 * 2 * 2 * 2 and {r['sign'] for r in oracle} == {-1, 1}
    assert {r['access'] for r in oracle} == {R.ORACLE_ACCESS} and {r['n_cal'] for r in oracle} == {20}
    assert all(r['access'] == 'DEPLOYED_BLINDED' and pd.isna(r['sign']) for r in table('RISK') if r['procedure'] in R.D.PROCEDURES)
    held = [r for r in local if r['role'] == 'HOLD' and r['procedure'] in R.D.ORACLES]
    assert len(held) == len(oracle) * 20 and {r['sign'] for r in held} == {-1, 1}
    signs, hold = {}, {}
    for r in local:
        if r['role'] == 'ALT':
            key = (r['geometry'], r['family'], r['amplitude'], r['base'], r['stratum'], r['procedure'])
            signs.setdefault(key, []).append((r['sign'], r['support']))
        else:
            hold.setdefault((r['geometry'], r['family'], r['amplitude'], r['base'], r['procedure']), set()).add(r['stratum'])
    assert all(sorted(s for s, _ in v) == [-1, 1] and len({u for _, u in v}) == 1 for v in signs.values())
    assert signs and hold and all(v == set(S.STRATA) for v in hold.values())
    shared = {}
    for k, v in signs.items():
        shared.setdefault(k[:4], set()).update(u for _, u in v)
    assert all(len(v) == 1 for v in shared.values())
    sel.unlink()
    sealed(dev, sel)
    ev = str(tmp_path / 'eval.csv')
    assert R.main(args('evaluate', 'pilot-ns', sel, ev)) == 2
    assert R.main(args('evaluate', 'eval-ns', sel, ev)) == 0
    rows = read(ev)
    assert {r['procedure'] for r in rows if r['table'] in ('RISK', 'OUTCOMES')} == {R.TEST, R.REF}
    assert {(r['family'], r['amplitude'], r['stratum']) for r in rows if r['table'] == 'OUTCOMES'} == {('ONE', .3, 'CLEAN')}
    access = next(r['value'] for r in rows if r['table'] == 'DESIGN' and r['item'] == 'access')
    assert json.loads(access) == ['ALT', 'CAL', 'FIT', 'HOLD']
    both = tmp_path / 'overlap.csv'
    assert R.main(args('evaluate', 'eval-ns-2', sel, both, local=both)) == 2 and not both.exists()
    assert R.main(args('evaluate', 'eval-ns', sel, tmp_path / 'again.csv')) == 2
    assert not (tmp_path / 'again.csv').exists()

import numpy as np
import pytest

from experiments import jr_gaussian_state as state


def test_refuses_science_at_cli_without_registered_go(tmp_path, monkeypatch, capsys):
    from experiments import jr04_runner as runner

    registry = tmp_path / 'coordination'
    registry.mkdir()
    (registry / 'coordination.json').write_bytes(state.dumps({'threads': {'jr': 'fixture'}, 'scientific_gos': {}}))
    (tmp_path / 'prompts').mkdir()
    (tmp_path / runner.DESCRIPTOR).write_bytes(state.dumps({'schema': 'jr04-test'}))
    monkeypatch.setattr(runner, 'ROOT', tmp_path)
    monkeypatch.setattr(runner, 'COORD', registry)
    monkeypatch.setenv('CODEX_THREAD_ID', 'fixture')
    paths = sorted(tmp_path.rglob('*'))
    assert runner.main(['run', '--job', str(tmp_path / 'absent'), '--reservation-sha256', '1' * 64]) == 78
    assert capsys.readouterr().err.startswith('NOT_GRANTED:')
    assert sorted(tmp_path.rglob('*')) == paths


def test_seed_address_is_pinned_and_refuses_jr05_roles():
    from experiments import jr04_training as train

    address = ('SCREEN', 'REP_TRAIN', 100, 0, 'NONE', 0, 'rows')
    words = train.seed_words(*address)
    assert words[:2] == [0x4A523031, 2026121003]
    assert len(words) == 10 and words == train.seed_words(*address)
    for role in ('CAL', 'NULL_PLAN', 'HOLD_NULL', 'ALT'):
        with pytest.raises(state.AuthorityRefused):
            train.seed_words('DEV_READOUT', role, 200, 21, 'NONE', 0, 'rows')
    assert train.seed_words('SCREEN', 'REP_VALID', 100, 0, 'NONE', 0, 'rows') != words


def test_stage_chain_checks_boundaries_and_negative_stop(tmp_path):
    from experiments import jr04_runner as runner

    stage = tmp_path / 'campaign'
    stage.mkdir()
    with runner.directory(stage) as fd:
        assert runner.sequence(fd, 'design') == ['PRE_SCREEN']
        with pytest.raises(state.StageGap):
            runner.seal(fd, 'design', 'SCREEN', 'seeds', {'status': 'PASS'}, {})
        for phase in ('PRE_SCREEN', 'SCREEN', 'ABLACTIONS'):
            assert runner.sequence(fd, 'design') == [phase]
            runner.seal(fd, 'design', phase, 'seeds', {'status': 'PASS'}, {})
        runner.seal(fd, 'design', 'FREEZE_RECIPE', 'seeds', {'status': 'NO_HEALTHY_MODEL'}, {})
        assert runner.sequence(fd, 'design') == ['EXPORT']
        with pytest.raises(state.StageGap):
            runner.seal(fd, 'design', 'REPLICATION', 'seeds', {'status': 'PASS'}, {})


def test_complete_stage_chain_and_tamper(tmp_path):
    from experiments import jr04_runner as runner

    with runner.directory(tmp_path) as fd:
        expected = ['PRE_SCREEN', 'SCREEN', 'ABLACTIONS', 'FREEZE_RECIPE', 'REPLICATION',
                    'DEV_READOUT', 'FROZEN_JR_EVAL', 'EXPORT']
        for phase in expected:
            assert runner.sequence(fd, 'design') == [phase]
            runner.seal(fd, 'design', phase, 'seeds', {'status': 'PASS'}, {})
        assert runner.sequence(fd, 'design') == []
        (tmp_path / 'SCREEN/report.json').write_bytes(b'{}\n')
        with pytest.raises(state.StageCorrupt):
            runner.sequence(fd, 'design')


def outcome(recipe, count, score):
    return [{'recipe': recipe, 'fit_id': 100, 'network_seed': seed, 'status': 'PASS' if i < count else 'FAIL',
             'score': score, 'cpu_ns': 5}
            for i, seed in enumerate(range(11, 16))]


def test_freeze_prefers_eligible_recipe_and_uses_fixed_tie_order():
    from experiments import jr04_runner as runner

    runs = outcome('L0', 5, 1.) + outcome('T1', 3, .9) + outcome('G1', 4, .2) + outcome('G2', 4, .2)
    assert runner.select_recipe(runs)['recipe'] == 'G1'
    assert runner.select_recipe(outcome('L0', 5, 1.) + outcome('T1', 3, .9) +
                                outcome('G1', 3, .2) + outcome('G2', 3, .2))['status'] == 'NO_HEALTHY_MODEL'


@pytest.mark.parametrize('recipe', ['L0', 'T1', 'G1', 'G2'])
def test_real_fixture_epoch_and_moments(tmp_path, recipe):
    from experiments import jr04_training as train
    from experiments import jr04_runner as runner

    train_rows, valid = train.fixture_rows(32, 32, 16, 0)
    options = train.fixture_spec(recipe, 0, epochs=1)
    with runner.directory(tmp_path) as fd:
        ckpt = train.EpochStore(fd, 'fixture-coordinate')
        fitted, result = train.fit(train_rows, valid, options, ckpt)
        checkpoint = ckpt.load()
    assert checkpoint['epoch'] == 1 and checkpoint['step'] == 1
    assert set(checkpoint['rng']) == {'batches', 'train_masks', 'eval_masks'}
    assert checkpoint['optimizer']['state'] and any(k.startswith('target.') for k in checkpoint['model'])
    assert result['recipe'] == recipe
    assert result['moments']['n'] == len(valid)
    assert result['anchor_sha256'] is None if recipe == 'L0' else len(result['anchor_sha256']) == 64
    assert fitted is not None or result['status'] == 'NO_ELIGIBLE_CHECKPOINT'


def test_sealed_disk_epoch_replays_identical_next_epoch(tmp_path):
    from experiments import jr04_training as train
    from experiments import jr04_runner as runner

    class Interrupted(train.EpochStore):
        def save(self, payload):
            super().save(payload)
            if payload['epoch'] == 1:
                raise InterruptedError('fixture cutoff after fsync')

    rows, valid = train.fixture_rows(32, 32, 16, 1)
    options = train.fixture_spec('G1', 1, epochs=2)
    reference, resumed = (tmp_path / name for name in ('reference', 'resumed'))
    reference.mkdir()
    resumed.mkdir()
    with runner.directory(reference) as fd:
        store = train.EpochStore(fd, 'coordinate')
        train.fit(rows, valid, options, store)
        expected = store.load()
    with runner.directory(resumed) as fd:
        with pytest.raises(InterruptedError, match='after fsync'):
            train.fit(rows, valid, options, Interrupted(fd, 'coordinate'))
    with runner.directory(resumed) as fd:
        store = train.EpochStore(fd, 'coordinate')
        assert store.load()['epoch'] == 1
        train.fit(rows, valid, options, store)
        actual = store.load()
        with pytest.raises(state.StageCorrupt):
            train.EpochStore(fd, 'foreign').load()
    assert actual['step'] == expected['step'] == 2 and actual['rng'] == expected['rng']
    assert actual['model'].keys() == expected['model'].keys()
    for key in actual['model']:
        np.testing.assert_array_equal(actual['model'][key].numpy(), expected['model'][key].numpy())
    for index, values in actual['optimizer']['state'].items():
        for key, tensor in values.items():
            np.testing.assert_array_equal(tensor.numpy(), expected['optimizer']['state'][index][key].numpy())


def test_repeatability_requires_nine_healthy_replicates():
    from experiments import jr04_runner as runner

    selected = {'recipe': 'G1', 'screen_pass': 4}
    rows = [{'fit_id': fit, 'network_seed': seed, 'recipe': 'G1', 'status': 'PASS', 'readout_check': 'PASS'}
            for fit in range(200, 203) for seed in range(21, 24)]
    assert runner.replication_gate(selected, rows) == 'PASS'
    assert runner.replication_gate(selected, rows[:-1]) == 'NOT_EVALUABLE'
    rows[0]['readout_check'] = 'FAIL'
    assert runner.replication_gate(selected, rows) == 'FAIL'

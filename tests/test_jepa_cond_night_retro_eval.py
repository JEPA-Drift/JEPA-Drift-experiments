import json
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from experiments.jepa_cond import fast_v2
from experiments.jepa_cond import night_retro_eval as retro
from experiments.jepa_cond import night_run as nr
from experiments.jepa_cond import night_train as nt
from experiments.jepa_cond.night_geometry import SPREAD8
from experiments.jepa_cond.p3 import JEPA, TEMP, TrainingData
from experiments.jepa_cond.sources import F2


class _Recorder:
    generator, panel, namespace = F2, 1, fast_v2.NAMESPACE

    def __init__(self):
        self.calls = []

    def draw(self, role, n, days, block=0, cell=0):
        self.calls.append((role, n, days, block, cell))
        return np.zeros((n, days, 4))

    def delta(self, intensity, support):
        return np.full(4, intensity)


def _data(source):
    common = SimpleNamespace(basis=np.eye(4)[:, :2], covariance=np.eye(4))
    return TrainingData(source, common, None, 'STATIC', torch.device('cuda'), np.zeros((16, 256, 4)))


def test_night_roles_draw_new_legacy_p3_cells_on_the_v2_source():
    source = _Recorder()
    panel = retro.RetroPanel(_data(source), 'cpu')
    assert (panel.source.generator, panel.source.panel, panel.source.namespace) == (F2, 1, fast_v2.NAMESPACE)
    assert panel.data.source is source and panel.data.device == torch.device('cpu')
    assert list(panel.bases) == [SPREAD8] and panel.static.dtype == torch.float64
    panel.draw('CAL', 0, 0)
    panel.draw('HOLD', 31, 0)
    panel.draw('ALT', 7, nr.CELLS['TAIL_125'])
    assert source.calls == [('P3_CAL', 64, 375, 0, 100), ('P3_HOLD', 64, 375, 31, 100), ('P3_ALT', 64, 375, 7, 101)]
    assert not {call[-1] for call in source.calls} & {0, 1, 2, 3, 4, 91}
    with pytest.raises(ValueError):
        panel.draw('VOL', 0, nr.CELLS['VOL'])
    cell = retro.detection_cell(panel)
    assert (cell['block'], cell['cohort'], cell['seed'], cell['namespace']) == (
        'N1A_DETECTION', 'RETROSPECTIVE_NEW_PATHS', 101, fast_v2.NAMESPACE)


def test_jepa_pairs_every_named_schedule_static_and_direct_restart():
    arms = [nr.Arm(name, nr.FIXED, (SPREAD8,)) for name in (*retro.V2_ARMS, *retro.N1A_ARMS)]
    arms.append(nr.Arm(nr.STATIC, nr.NONE, (SPREAD8,)))
    pairs = nr.resolve_pairs(arms, retro.pair_specs())
    jepa = (JEPA, nr.FIXED, SPREAD8)
    references = {right[0] for left, right in pairs if left == jepa}
    assert references == {TEMP, fast_v2.TEMP_MATCHED, nt.TEMP_800, nt.TEMP_RESTART, nt.SHUFFLED, nr.STATIC}
    assert ((TEMP, nr.FIXED, SPREAD8), (nt.TEMP_RESTART, nr.FIXED, SPREAD8)) in pairs
    assert len(pairs) == len(set(pairs)) == 7


def test_archives_use_the_fixed_manifest_snapshot_and_fail_clearly(tmp_path, monkeypatch):
    monkeypatch.setattr(fast_v2, 'checkpoint', lambda generator, panel, seed, arm: tmp_path / 'v2' / f'{arm}.pt')
    store = nr.Store(tmp_path / 'public', tmp_path / 'private')
    panel = retro.RetroPanel(_data(_Recorder()), 'cpu')
    with pytest.raises(FileNotFoundError) as error:
        retro.archived_arms(panel, store)
    assert all(arm in str(error.value) for arm in (*retro.V2_ARMS, *retro.N1A_ARMS))
    directory = store.checkpoints('N1A')
    directory.mkdir(parents=True)
    base = dict(arm=nt.TEMP_RESTART, seed=101, generator=F2, panel=1, n_train_paths=16, n_train_days=256,
                selectable=True, updates=1600, valid_qml=.5)
    rows = [dict(base, qml_step=800, fixed=False), dict(base, qml_step=1600, fixed=True)]
    nt.manifest_path(directory, panel.data, nt.TEMP_RESTART, 101, panel.data.raw).write_text(json.dumps(rows))
    with pytest.raises(FileNotFoundError, match='qml1600'):
        retro.n1a_snapshot(directory, panel.data, nt.TEMP_RESTART)
    expected = nt.checkpoint_path(directory, panel.data, nt.TEMP_RESTART, 101, panel.data.raw, 1600)
    expected.touch()
    path, row = retro.n1a_snapshot(directory, panel.data, nt.TEMP_RESTART)
    assert path == expected and row['qml_step'] == 1600

import argparse
import json
import time
from pathlib import Path

import torch

from .p1 import _configure_device
from .p3 import JEPA, NEURAL, TEMP, TrainingData, _fit_arm, _phase
from .sources import GENERATORS, SyntheticSource


CAMPAIGN = 'JEPA_COND_FAST_V2'
NAMESPACE = 2026121822
OUTPUT = Path('results/jepa_cond') / CAMPAIGN
TEMP_MATCHED = 'TEMP_QML_TIME_MATCHED'


def checkpoint(generator, panel, seed, arm):
    """Locate a completed V2 fit without consulting previous campaigns."""
    return OUTPUT / 'checkpoints' / f'{generator}_panel{panel}_seed{seed}_{arm}.pt'


def fit_data(generator, panel):
    """Fit the common STATIC anchor and mean on the fresh V2 TRAIN paths."""
    return TrainingData.fit(SyntheticSource(generator, panel, NAMESPACE), 'STATIC', 'cuda')


def train(generator, seed, *, profile, matched=False):
    """Train the registered matched schedules and save each completed arm immediately."""
    _configure_device('cuda')
    (OUTPUT / 'checkpoints').mkdir(parents=True, exist_ok=True)
    qml_steps = 1600
    if matched:
        seconds = {
            name: sum(torch.load(checkpoint(generator, panel, seed, name), map_location='cpu', weights_only=True)
                      ['metrics']['train_gpu_seconds'] for panel in (0, 1))
            for name in NEURAL
        }
        qml_steps = max(1, round(1600 * seconds[JEPA] / seconds[TEMP]))
        print(json.dumps(dict(profile_time_seconds=seconds, matched_qml_steps=qml_steps)), flush=True)
    for panel in (0, 1):
        data = fit_data(generator, panel)
        arrays = data.batch_tensors(data.raw)
        if profile and panel == 0:
            for arm in NEURAL:
                _, phases = _fit_arm(data, arrays, arm, seed, profile=True)
                print(json.dumps(dict(profile=True, generator=generator, panel=panel, arm=arm, phases=phases)), flush=True)
        for arm in (TEMP_MATCHED,) if matched else NEURAL:
            path = checkpoint(generator, panel, seed, arm)
            if path.exists():
                continue
            cpu_start = time.process_time()
            if matched:
                model = data.model(seed)
                phases = [_phase(model, arrays, data.source, seed, 'qml', qml_steps)]
            else:
                model, phases = _fit_arm(data, arrays, arm, seed)
            fit_cpu = time.process_time() - cpu_start
            metrics = dict(generator=generator, panel=panel, seed=seed, arm=arm, status='COMPLETE', train_cpu_seconds=fit_cpu,
                           train_gpu_seconds=sum(p['synchronized_wall_seconds'] for p in phases),
                           train_examples=sum(p['examples'] for p in phases), phases=phases)
            tmp = path.with_suffix('.tmp')
            torch.save(dict(state=model.state_dict(), metrics=metrics), tmp)
            tmp.replace(path)
            print(json.dumps(metrics), flush=True)


def main():
    parser = argparse.ArgumentParser(description='Train the exploratory V2 temporal covariance comparison')
    parser.add_argument('--generator', choices=GENERATORS, required=True)
    parser.add_argument('--seed', choices=(101, 102), type=int, default=101)
    parser.add_argument('--profile', action='store_true')
    parser.add_argument('--time-match', action='store_true')
    args = parser.parse_args()
    if args.profile and args.time_match:
        parser.error('use the recorded primary fit times for the additional comparison')
    train(args.generator, args.seed, profile=args.profile, matched=args.time_match)


if __name__ == '__main__':
    main()

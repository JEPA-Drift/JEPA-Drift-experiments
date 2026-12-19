import argparse
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from time import perf_counter

import numpy as np

from experiments.jepa_fast.financial_core import reference, shift
from jepadrift.sim import gaussian_latent, t_innov

from . import night_run as night
from . import night_train as training
from .next_a import SCENARIOS, _warmup, publish
from .next_b import SpectralTemporal, _b_arm
from .next_c2 import COUNTS
from .night_forecasts import GROUPED
from .night_source import F1, P, ROLE_IDS, _is_index, fit_common


NAMESPACE, BLOCK = 2026121926, 'E_IID_STRESS'
GENERATORS = (training.GAUSSIAN_IID, training.STUDENT_IID)
METHODS = {'TEMP': training.TEMP_800, 'ALIGNED': training.ALIGNED, 'SHUFFLED': training.SHUFFLED}
TABLES = {'METRICS': ('E_IID', 150), 'PAIRED': ('E_IID_PAIRED', 336), 'E_TRAINING': ('E_IID_TRAINING', 6)}


@cache
def _loading():
    rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, 1]))
    axes, _ = np.linalg.qr(rng.standard_normal((P, P)))
    return axes * np.sqrt(np.geomspace(4., .25, P))


@dataclass(frozen=True)
class StressSource:
    generator: str
    panel: int = 0
    namespace: int = NAMESPACE

    def draw(self, role, n, days, block=0, cell=0):
        """Draw independent Gaussian or covariance-standardized multivariate Student-t7 rows."""
        if (self.generator not in GENERATORS or role not in ROLE_IDS or not all(_is_index(v) for v in (n, days, block, cell))
                or min(n, days) < 1 or min(block, cell) < 0):
            raise ValueError('invalid i.i.d. stress trajectory design')
        key = (self.namespace, 2, GENERATORS.index(self.generator), self.panel, ROLE_IDS[role], block, cell, n, days)
        rng = np.random.default_rng(np.random.SeedSequence(key))
        if self.generator == training.GAUSSIAN_IID:
            draws = gaussian_latent(n * days, P, rng)
        else:
            draws = t_innov(rng, (n * days, P))
        return (draws @ _loading().T).reshape(n, days, P)

    @cache
    def delta(self, intensity, support):
        """Draw shift geometry from the independent synthetic REF cohort only."""
        axes, spectrum = reference(self.draw('REF', 32, 512).reshape(-1, P))
        return shift(axes, spectrum, intensity, support)


def run(generator, seed, steps, device, store):
    """Compare fixed-update conditioning against STATIC on two temporally independent nulls."""
    night._configure(device)
    source = StressSource(generator)
    train, valid = source.draw('TRAIN', *night.TRAIN_FULL), source.draw('VALID', *night.VALID)
    common = fit_common(train, F1)
    panel = night.Panel(source, train, valid, device, historical=False, fallback_geometry=True, common=common)
    basis = night.FULL_INPUT
    static = night.Arm(night.STATIC, night.NONE, (basis,), night.static_forecast(panel))
    grouped, = night.tuned_arms(panel, (GROUPED,))
    arms = [static, replace(_warmup(panel, grouped), bases=(basis,))]
    block = night.Block(BLOCK, (generator,), (source.panel,), (seed,))
    cell = night._cell(block, 'PILOT_512', panel, seed)
    for method, schedule in METHODS.items():
        started = perf_counter()
        model = SpectralTemporal(common.covariance, seed=seed)
        directory = store.checkpoints(f'E_{method}')
        model, rows = training.train_arm(panel.data, train, valid, schedule, seed, directory, steps=steps, model=model)
        final = next(row for row in rows if row['fixed'])
        elapsed = perf_counter() - started
        arm = _b_arm(panel, method, model, final['qml_step'], final['valid_qml'], elapsed)
        arms.append(replace(arm, bases=(basis,)))
        store.upsert('E_TRAINING.csv', [dict(cell, method=method, updates=final['qml_step'], valid_qml=final['valid_qml'],
                                             pretext_updates=final['pretext_updates'], fit_wall_seconds=elapsed)],
                     ('block', 'namespace', 'generator', 'panel', 'seed', 'method'))
    comparisons = [(a, basis, b, basis) for a, b in
                   (('ALIGNED', 'TEMP'), ('ALIGNED', 'SHUFFLED'), ('ALIGNED', night.STATIC),
                    ('ALIGNED', GROUPED), ('TEMP', night.STATIC), (GROUPED, night.STATIC))]
    night.evaluate(panel, cell, arms, SCENARIOS, night.resolve_pairs(arms, comparisons), COUNTS, store, sub_batch=16)


def main(argv=None):
    """Run targeted Gaussian and multivariate Student-t7 i.i.d. stress checks."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--generator', choices=GENERATORS)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cuda')
    parser.add_argument('--root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--publish-run', type=Path)
    args = parser.parse_args(argv)
    if args.publish_run is not None:
        publish(args.publish_run, args.output, block=BLOCK, design=TABLES, dimension=P)
        return
    if args.root is None:
        parser.error('evaluation requires --root')
    store = night.Store(args.output, args.root)
    for generator in GENERATORS if args.generator is None else (args.generator,):
        run(generator, 101, 400, args.device, store)


if __name__ == '__main__':
    main()

import argparse
from pathlib import Path
from time import perf_counter

import pandas as pd

from jepadrift.pipelines import save_fair_csv

from .audit_metrics import paired_contrast
from .next_a import NAMESPACE
from .night_forecasts import _qml_terms
from .night_run import TRAIN_FULL, VALID
from .night_source import F3, NightSource, fit_common
from .temporal import CONTEXT


def history_qml(panel):
    """Compare privileged full and matched histories on the same normal VALID paths."""
    source = NightSource(F3, panel, NAMESPACE)
    common = fit_common(source.draw('TRAIN', *TRAIN_FULL), F3)
    valid = source.draw('VALID', *VALID)
    innovation = common.residual(valid)[:, CONTEXT:]
    rows, values = [], []
    for method, length in (('KNOWN_FILTER_FULL', None), ('KNOWN_FILTER_32', CONTEXT)):
        started = perf_counter()
        _, covariance = source.oracle_filter(valid, common.scale, history=length)
        per_path = _qml_terms(innovation, covariance[:, CONTEXT:]).mean(axis=1)
        values.append(per_path)
        rows.append(dict(block='A5', method=method, generator=F3, panel=panel, namespace=NAMESPACE,
                         input='observed history', head='known F3 mixture', base='known F3 parameters',
                         pretext='NONE', dimension=valid.shape[-1], state_dimension=2, history_days=length,
                         train_paths=TRAIN_FULL[0], fit_updates=0, valid_paths=VALID[0],
                         scored_days=VALID[1] - CONTEXT, valid_qml=per_path.mean(), fpr=None, recall=None,
                         capped_loss=None, elapsed_seconds=perf_counter() - started,
                         cohort='NORMAL_VALID', access='PRIVILEGED_KNOWN_PARAMETERS', status='COMPLETE'))
    contrast = paired_contrast(values[1], values[0])
    if contrast['se'] is not None:
        contrast['interval'] = 'ASYMPTOTIC_WALD_CONDITIONAL_ON_TRAIN_AND_PANEL'
    rows[-1].update(reference=rows[0]['method'], **contrast)
    return rows


def main(argv=None):
    """Measure the normal F3 QML difference from limiting the known filter to 32 observations."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame([row for panel in (0, 1) for row in history_qml(panel)]), args.output)


if __name__ == '__main__':
    main()

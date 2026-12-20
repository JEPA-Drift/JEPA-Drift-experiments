import json

import numpy as np
import pytest

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_eegmmidb import (
    CHANNELS, DIMENSIONS, ENERGY_FLOOR, RESOLUTIONS, STATISTICS, Annotations, assess, calibrate,
    load_run, log_energy, movement_cues, quiet_blocks, read_manifest, rest_intervals, score_run,
)
from experiments.pca_ia_real_next import fit_pca
from experiments.pca_ia_robust_next import EEGMMIDB_RUNS, EEGMMIDB_SPLITS


def _write_cache(root, mutate=lambda rows, manifest: None):
    rows = [dict(subject=s, role=role, run=r, edf=f"S{s:03d}/S{s:03d}R{r:02d}.edf",
                 samples=f"converted/S{s:03d}/S{s:03d}R{r:02d}.npz",
                 events=f"converted/S{s:03d}/S{s:03d}R{r:02d}.events.json",
                 rows=480, sfreq=160, sha256=f"{s:032x}{r:032x}")
            for role, ids in EEGMMIDB_SPLITS.items() for s in ids for r in EEGMMIDB_RUNS]
    manifest = dict(status="READY", expected=72, accepted=rows, failures=[],
                    channels=[f"EEG{i:02d}" for i in range(CHANNELS)])
    mutate(rows, manifest)
    root.mkdir(parents=True, exist_ok=True)
    (root / "READY.json").write_text(json.dumps(dict(manifest="manifest.json", records=72)))
    (root / "manifest.json").write_text(json.dumps(manifest))
    return manifest["channels"]


def test_log_energy_and_scores_are_causal_prefixes_stamped_at_last_sample():
    rng = np.random.default_rng(np.random.SeedSequence(41))
    x = rng.normal(scale=2e-5, size=(1600, CHANNELS))
    changed = x.copy()
    changed[1000:] *= 50
    for p in RESOLUTIONS:
        step, n = round(p * 160), 1000 // round(p * 160)
        t, f = log_energy(x, p)
        np.testing.assert_array_equal(t, (np.arange(1, 1600 // step + 1) * step - 1) / 160)
        np.testing.assert_allclose(f[0], np.log((x[:step] ** 2).mean(axis=0) + ENERGY_FLOOR))
        np.testing.assert_allclose(log_energy(x[:1000], p)[1], f[:n], rtol=1e-12)
        np.testing.assert_allclose(log_energy(changed, p)[1][:n], f[:n], rtol=1e-12)
    fit = rng.normal(scale=2e-5, size=(16000, CHANNELS))
    frames = {p: fit_pca(log_energy(fit, p)[1]) for p in RESOLUTIONS}
    full = dict(score_run({p: log_energy(changed, p) for p in RESOLUTIONS}, frames))
    prefix = dict(score_run({p: log_energy(x[:1000], p) for p in RESOLUTIONS}, frames))
    assert set(full) == {(p, s, d) for p in RESOLUTIONS for s in STATISTICS for d in DIMENSIONS}
    for key, stream in prefix.items():
        n = len(stream.times)
        np.testing.assert_array_equal(full[key].times[:n], stream.times)
        np.testing.assert_allclose(full[key].score[:n], stream.score, rtol=1e-12, atol=1e-12)
        assert (full[key].run == 0).all()
        assert (~full[key].supported).sum() == (3 if key[0] == 0.5 else 1)


def test_manifest_roles_paths_and_run_payloads(tmp_path):
    channels = _write_cache(tmp_path)
    entries, names = read_manifest(tmp_path)
    assert len(entries) == 72 and names == tuple(channels)
    for role, ids in EEGMMIDB_SPLITS.items():
        expected = {(s, r) for s in ids for r in EEGMMIDB_RUNS}
        assert {(e.subject, e.run) for e in entries if e.role == role} == expected
    bad = (lambda rows, m: rows[0].update(role="CAL"), lambda rows, m: rows[1].update(run=3),
           lambda rows, m: rows[2].update(samples="../S001R11.npz"),
           lambda rows, m: rows[2].update(events="/tmp/S001R11.json"),
           lambda rows, m: rows[3].update(edf="S002/S001R03.edf"), lambda rows, m: rows[4].update(sfreq=128),
           lambda rows, m: rows.pop(), lambda rows, m: m.update(failures=[{"subject": 1}]),
           lambda rows, m: rows[0].update(samples="converted/S021/S021R06.npz"))
    for i, mutate in enumerate(bad):
        _write_cache(tmp_path / f"bad{i}", mutate)
        with pytest.raises(ValueError):
            read_manifest(tmp_path / f"bad{i}")
    entry = entries[0]
    entry.samples.parent.mkdir(parents=True)
    values = np.random.default_rng(np.random.SeedSequence(42)).normal(scale=1e-5, size=(480, CHANNELS))
    notes = [dict(onset_s=0.0, duration_s=2.5, description="T0"),
             dict(onset_s=2.5, duration_s=0.5, description="T2")]
    entry.events.write_text(json.dumps(dict(time_reference="seconds from first sample", annotations=notes)))
    np.savez(entry.samples, samples=values, channels=np.array(channels), sfreq=np.float64(160))
    record, ann = load_run(entry, names)
    assert (record.unit_id, record.subject_id, record.role, record.rate_hz) == ("S001R03", 1, "FIT", 160)
    np.testing.assert_array_equal(record.values, values)
    assert record.timestamps[-1] == 479 / 160
    np.testing.assert_array_equal(record.intervals, [[0, 0, 400], [2, 400, 480]])
    np.testing.assert_array_equal(ann.onset_s, [0.0, 2.5])
    broken = ((values[:-1], channels, 160), (values, channels[::-1], 160), (values, channels, 128))
    for samples, order, rate in broken:
        np.savez(entry.samples, samples=samples, channels=np.array(order), sfreq=np.float64(rate))
        with pytest.raises(ValueError):
            load_run(entry, names)


def test_rest_blocks_cues_frozen_policy_and_rank_labels():
    ann = Annotations(np.array([0.0, 4.2, 8.3, 12.5]), np.array([4.2, 4.1, 4.2, 4.1]), np.array([0, 1, 0, 2]))
    quiet = rest_intervals(ann)
    np.testing.assert_allclose(quiet, [[0.5, 3.7], [8.8, 12.0]])
    np.testing.assert_array_equal(movement_cues(ann), [4.2, 12.5])
    rows = 2639
    np.testing.assert_array_equal(quiet_blocks(rows, 0.5, quiet), [[1679 / 160, 1919 / 160]])
    np.testing.assert_array_equal(quiet_blocks(rows, 1.0, quiet), [[1759 / 160, 1919 / 160]])
    times = (np.arange(1, rows // 80 + 1) * 80 - 1) / 160
    supported = np.arange(len(times)) >= 3
    score = np.where(supported, 0.0, -np.inf)
    score[[8, 22]] = 5.0
    stream = ScoredStream(times, score, supported, np.zeros(len(times), dtype=int), np.arange(len(times)))
    risk, events = assess(stream, 1.0, ann, rows, 0.5)
    assert risk == dict(runs=1, alarms=2, quiet_alarms=1, quiet_blocks=1, quiet_blocks_above=1,
                        quiet_blocks_with_alarms=1, quiet_rows=11, quiet_rows_above=1)
    one, two = events[1.0], events[2.0]
    assert (one["covered"], one["matched_covered"], one["unmatched"], one["early"]) == (2, 1, 1, 0)
    assert one["capped_delay_sum"] == pytest.approx(719 / 160 - 4.2 + 1.0)
    assert (two["early"], one["quiet_alarms"]) == (1, 1)
    rest_only = Annotations(np.array([0.0]), np.array([16.0]), np.array([0]))
    assert assess(stream, 1.0, rest_only, rows, 0.5)[0]["alarms"] == 2
    items = [(g, float(i)) for i, g in enumerate([13, 14, 15, 16] * 25)]
    label = calibrate(items)
    assert (label["rank"], label["cutoff"], label["rank_admissible"], label["group_rank"]) == (96, 95.0, True, 5)
    assert label["risk_label"] == "DESCRIPTIVE" and not label["independent_block_claim"]
    small = calibrate(items[:10])
    assert small["cutoff"] == np.inf and not small["rank_admissible"]

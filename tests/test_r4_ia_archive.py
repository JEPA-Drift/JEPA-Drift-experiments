import contextlib
import copy
import csv
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np

SOURCE = Path(__file__).resolve().parents[1] / 'experiments' / 'r4_ia_archive.py'
LOADER = importlib.util.spec_from_file_location('r4_ia_archive', SOURCE)
V = importlib.util.module_from_spec(LOADER)
LOADER.loader.exec_module(V)


def alt_times():
    """Match the published ALT sums, with ten misses and ten day-250 hits per arm."""
    columns = []
    for i, total in enumerate(V.ALT_TOTALS):
        q, r = divmod(total - 20 * 250, 1980)
        body = np.r_[np.full(r, q + 1), np.full(1980 - r, q)]
        columns.append(np.r_[np.full(10, -1), np.full(10, 250), np.roll(body, 47 * i)])
    return np.stack(columns, axis=1)


def hold_times():
    """Match the published HOLD counts, with half of the hits on day 250."""
    day = np.where(np.arange(20000) % 2, 250, 1)
    x = np.full((20000, 6), -1)
    for i, j, gained, lost in V.HOLD_DISCORDANCES:
        n = V.HOLD_TOTALS[i]
        both = n - gained
        x[:n, i] = day[:n]
        x[:both, j] = day[:both]
        x[n:n + lost, j] = day[n:n + lost]
    return x


def arrays_for(times, start=0, joint=False):
    n = len(times)
    out = {'path_index': np.arange(start, start + n, dtype=np.int64)}
    for i, arm in enumerate(V.ARMS):
        out['first_' + arm] = times[:, i].astype(np.int64)
    for arm in V.ARMS:
        out['mask_' + arm] = np.ones((n, 250), dtype=np.uint32)
    if joint:
        out['I_joint'] = np.zeros(n)
    return out


def pack(arrays):
    buffer = io.BytesIO()
    np.savez(buffer, **arrays)
    return buffer.getvalue()


def csv_bytes(rows):
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


class PayloadTest(unittest.TestCase):
    def setUp(self):
        self.arrays = arrays_for(np.tile([-1, 1, 250, 7, 8, 9], (4, 1)), joint=True)

    def refuse(self, text, raw=None, start=0, joint=True):
        raw = pack(self.arrays) if raw is None else raw
        with self.assertRaisesRegex(V.Refusal, text):
            V.decode_payload(raw, start, 4, joint)

    def test_valid_payload_keeps_misses_and_day_250(self):
        times, ordered = V.decode_payload(pack(self.arrays), 0, 4, True)
        self.assertEqual(times[3].tolist(), [-1, 1, 250, 7, 8, 9])
        self.assertTrue(ordered)

    def test_event_days(self):
        for bad in (-2, 0, 251):
            self.arrays['first_' + V.ARMS[0]][0] = bad
            self.refuse('event days')

    def test_base_ids(self):
        self.refuse('base IDs', start=1)
        self.arrays['path_index'][:2] = [1, 0]
        self.refuse('base IDs')

    def test_masks(self):
        left, right = (self.arrays['mask_' + V.ARMS[i]] for i in (0, 2))
        right[0, 0] = 2
        self.refuse('masks differ')
        for bad in (0, 2**20):
            left[0, 0] = right[0, 0] = bad
            self.refuse('mask range')

    def test_schema(self):
        first, mask = 'first_' + V.ARMS[0], 'mask_' + V.ARMS[0]
        cases = [
            ('member names', 'extra', np.zeros(4)),
            ('dtype', first, np.ones(4, dtype=np.int32)),
            ('dtype', first, np.ones(4, dtype='>i8')),
            ('dtype', first, np.array([None] * 4, dtype=object)),
            ('dtype', mask, np.ones((4, 250), dtype=np.int32)),
            ('shape', first, np.ones(5, dtype=np.int64)),
            ('shape', mask, np.ones((4, 249), dtype=np.uint32)),
            ('nonfinite I_joint', 'I_joint', np.array([0, 1, 2, np.nan])),
        ]
        for text, name, value in cases:
            with self.subTest(text=text, name=name):
                self.refuse(text, pack({**self.arrays, name: value}))
        self.refuse('member names', joint=False)
        del self.arrays[first]
        self.refuse('member names')

    def test_damaged_zip(self):
        raw = pack(self.arrays)
        buffer = io.BytesIO(raw)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with zipfile.ZipFile(buffer, 'a') as archive:
                archive.writestr('path_index.npy', b'x')
        self.refuse('duplicate member', buffer.getvalue())
        buffer = io.BytesIO()
        np.savez_compressed(buffer, **self.arrays)
        self.refuse('member storage', buffer.getvalue())
        buffer = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(buffer, 'w') as new:
            for name in old.namelist():
                new.writestr(name, old.read(name)[:-1])
        self.refuse('array length', buffer.getvalue())
        with self.assertRaises(zipfile.BadZipFile):
            V.decode_payload(raw[:-30], 0, 4, True)


class SummaryTest(unittest.TestCase):
    def test_alt_replaces_misses_and_bootstraps_in_order(self):
        x = alt_times()
        out = V.summarize('ALT', x)
        self.assertEqual(out['interaction_total'], 11369)
        self.assertAlmostEqual(out['mean'], 5.6845)
        y = np.where(x == -1, 250, x)
        target = y[:, 2] - y[:, 3] - y[:, 0] + y[:, 1]
        rng = np.random.default_rng(3012202601)
        means = []
        for _ in range(100):
            means.extend(target[rng.integers(0, 2000, (100, 2000))].mean(axis=1))
        expected = np.quantile(means, [0.025, 0.975])
        np.testing.assert_allclose(out['paired_percentile95'], expected)

    def test_alt_marginals_do_not_fix_the_uncertainty(self):
        x = alt_times()
        changed = x.copy()
        changed[:, 1] = np.roll(changed[:, 1], 500)
        a, b = V.summarize('ALT', x), V.summarize('ALT', changed)
        self.assertEqual(a['mean'], b['mean'])
        self.assertNotAlmostEqual(a['se'], b['se'])

    def test_hold_counts_day_250_and_checks_pairing(self):
        x = hold_times()
        out = V.summarize('HOLD', x)
        self.assertEqual(out['interaction_total'], 54)
        self.assertAlmostEqual(out['mean'], 0.0027)
        self.assertNotIn('paired_percentile95', out)
        changed = x.copy()
        changed[:, 1] = np.roll(changed[:, 1], 5000)
        self.assertEqual((changed != -1).sum(axis=0).tolist(), V.HOLD_TOTALS)
        with self.assertRaisesRegex(V.Refusal, 'published discordances'):
            V.summarize('HOLD', changed)

    def test_changed_marginals_are_refused(self):
        for role, x in (('ALT', alt_times()), ('HOLD', hold_times())):
            self.assertEqual(x[1, 0], -1 if role == 'ALT' else 250)
            x[1, 0] = 1 if role == 'ALT' else -1
            with self.assertRaisesRegex(V.Refusal, 'published marginals'):
                V.summarize(role, x)


class ArchiveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.staging = Path(folder.name) / 'staging'
        cls.history = Path(folder.name) / 'history'
        (cls.staging / 'partitions').mkdir(parents=True)
        (cls.history / 'inputs').mkdir(parents=True)
        descriptor = {'fixture': 'synthetic'}
        design = V.digest(descriptor)
        cls.design = {'descriptor': descriptor, 'design_id': design}
        (cls.staging / 'design.json').write_text(json.dumps(cls.design))
        phases = {'CAL': 'c' * 64, 'HOLD': 'd' * 64, 'ALT': 'e' * 64}
        cls.paths, cls.table, cls.required = {'ALT': [], 'HOLD': []}, [], []
        payloads, specs = {}, {}
        for role, times in (('ALT', alt_times()), ('HOLD', hold_times())):
            spec = V.GROUPS[role]
            hidden = ('ALT',) if role == 'ALT' else ('HOLD', 'ALT')
            upstream = {k: v for k, v in phases.items() if k not in hidden}
            pairs = []
            for start in range(0, len(times), spec.rows):
                key = [role, start]
                raw = pack(arrays_for(times[start:start + spec.rows], start, role == 'ALT'))
                sha = hashlib.sha256(raw).hexdigest()
                stem = V.digest({'design_id': design, 'key': key, 'upstream': upstream})
                path = cls.staging / 'partitions' / f'{stem}.npz'
                path.write_bytes(raw)
                path.with_suffix('.json').write_text(json.dumps({
                    'design_id': design, 'fingerprint': stem, 'key': key,
                    'n_rows': spec.rows, 'payload_sha256': sha, 'upstream': upstream,
                }))
                cls.paths[role].append(path)
                pairs.append([key, sha])
                name = f'partitions/{stem}.npz'
                payloads[name] = {'sha256': sha, 'status': 'LOCAL_HASHED_ONLY'}
                cls.required.append({
                    'role': role, 'relative_path': name, 'sha256': sha,
                    'first_index': start, 'count': spec.rows,
                })
            specs[role] = spec._replace(size=len(raw))
            keys = [k for k, _ in pairs]
            for arm in V.ARMS:
                cls.table.append({
                    'family': V.ALT_FAMILY if role == 'ALT' else 'NULL',
                    'role': 'ALT' if role == 'ALT' else 'HOLD_NULL',
                    'calibration_id': arm, 'design_id': design,
                    'partition_key': json.dumps(keys[0] if role == 'ALT' else keys),
                    'partition_sha256': pairs[0][1] if role == 'ALT' else V.digest(pairs),
                })
        cls.manifest = {
            'design_id': design, 'status': 'COMPLETE', 'payloads': payloads,
            'realization_descriptor': {'phase_digests': phases},
        }
        for patch in (mock.patch.object(V, 'DESIGN_ID', design), mock.patch.dict(V.GROUPS, specs)):
            patch.start()
            cls.addClassCleanup(patch.stop)

    def setUp(self):
        self.publish()

    def publish(self, table=None, required=None, entry=None):
        """Write the history directory, optionally with one altered part."""
        raw = csv_bytes(table or self.table)
        manifest = copy.deepcopy(self.manifest)
        manifest['payloads']['trials_summary.csv'] = {'sha256': hashlib.sha256(raw).hexdigest()}
        manifest['payloads'][f'partitions/{self.paths["ALT"][0].name}'].update(entry or {})
        (self.history / 'inputs' / '424').write_bytes(raw)
        (self.history / 'inputs' / '751').write_text(json.dumps(manifest))
        (self.history / 'REQUIRED.csv').write_bytes(csv_bytes(required or self.required))

    def refuse(self, text, role='ALT'):
        with self.assertRaisesRegex(V.Refusal, text):
            V.verify_group(role, self.staging, V.load_history(self.history))

    @contextlib.contextmanager
    def replaced(self, path, data):
        saved = path.read_bytes()
        path.write_bytes(data)
        try:
            yield
        finally:
            path.write_bytes(saved)

    @contextlib.contextmanager
    def moved(self, path):
        aside = path.with_name(path.name + '.aside')
        path.rename(aside)
        try:
            yield aside
        finally:
            if path.is_symlink():
                path.unlink()
            aside.rename(path)

    def test_both_groups_verify(self):
        groups = V.verify(self.staging, self.history)['groups']
        for role, total in (('ALT', 11369), ('HOLD', 54)):
            self.assertEqual(groups[role]['status'], 'VERIFIED')
            self.assertEqual(groups[role]['interaction_total'], total)
            self.assertFalse(groups[role]['length_in_manifest'])

    def test_groups_are_all_or_nothing_and_independent(self):
        for role, other, ordinal in (('HOLD', 'ALT', 19), ('ALT', 'HOLD', 0)):
            with self.moved(self.paths[role][-1]):
                groups = V.verify(self.staging, self.history)['groups']
            expected = {'status': 'BLOCKED', 'reason': f'block {ordinal}: FileNotFoundError'}
            self.assertEqual(groups[role], expected)
            self.assertEqual(groups[other]['status'], 'VERIFIED')

    def test_payload_bytes(self):
        path = self.paths['ALT'][0]
        raw = path.read_bytes()
        cases = ((raw[:-1] + b'\x01', 'file hash'), (raw[:-1], 'file size'), (raw + b'x', 'file size'))
        for data, text in cases:
            with self.replaced(path, data):
                self.refuse('block 0: ' + text)

    def test_sidecar(self):
        path = self.paths['ALT'][0].with_suffix('.json')
        good = json.loads(path.read_text())
        changes = {
            'design_id': '0' * 64, 'fingerprint': '0' * 64, 'key': ['ALT', 0.0],
            'n_rows': 1999, 'payload_sha256': '0' * 64, 'upstream': {},
        }
        for field, value in changes.items():
            with self.replaced(path, json.dumps({**good, field: value}).encode()):
                self.refuse('sidecar ' + field)
        with self.replaced(path, json.dumps({**good, 'extra': 1}).encode()):
            self.refuse('sidecar fields')
        with self.moved(path):
            self.refuse('sidecar missing')

    def test_unsafe_paths(self):
        for part in ('', '.', '..', 'a/b'):
            with self.assertRaisesRegex(V.Refusal, 'unsafe path'):
                V.read_file(self.staging, (part,))
        for path in (self.paths['ALT'][0], self.staging / 'partitions'):
            with self.moved(path) as aside:
                path.symlink_to(aside)
                self.refuse('block 0: (OSError|NotADirectoryError)')
        required = [dict(r) for r in self.required]
        required[0]['relative_path'] = '../' + required[0]['relative_path']
        self.publish(required=required)
        self.refuse('REQUIRED.csv paths')

    def test_inventories(self):
        for field, value, text in (('sha256', '0' * 64, 'digest'), ('count', 1999, 'range')):
            self.publish(required=[{**self.required[0], field: value}] + self.required[1:])
            self.refuse('REQUIRED.csv ' + text)
        self.publish(required=self.required + self.required[:1])
        self.refuse('REQUIRED.csv paths')
        table = [dict(r, partition_sha256='0' * 64) for r in self.table]
        self.publish(table=table)
        for role in ('ALT', 'HOLD'):
            self.refuse('aggregate digest', role)
        self.publish(entry={'bytes': 1})
        self.refuse('inventory length')
        self.publish(entry={'bytes': V.GROUPS['ALT'].size})
        out = V.verify_group('ALT', self.staging, V.load_history(self.history))
        self.assertTrue(out['length_in_manifest'])

    def test_shared_history_failure_blocks_both(self):
        with (self.history / 'inputs' / '424').open('ab') as handle:
            handle.write(b'\n')
        groups = V.verify(self.staging, self.history)['groups']
        for role in ('ALT', 'HOLD'):
            self.assertEqual(groups[role], {'status': 'BLOCKED', 'reason': 'history: table digest'})

    def test_design_identity(self):
        path = self.staging / 'design.json'
        for field, value in (('design_id', '0' * 64), ('descriptor', {'fixture': 'other'})):
            with self.replaced(path, json.dumps({**self.design, field: value}).encode()):
                self.refuse('design.json ' + field)


if __name__ == '__main__':
    unittest.main()

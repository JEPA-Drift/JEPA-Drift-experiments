import argparse
import csv
import hashlib
import io
import json
import os
import re
import stat
import sys
import zipfile
from pathlib import Path
from typing import NamedTuple

import numpy as np
from scipy.stats import t as student_t

DESIGN_ID = 'f80be9468647530d3875c2cf0cd76db4f8db6c7f500906d9ec7c0520fae44c8e'
ARMS = (
    'c6020f9440d195ad', 'daf839f890abb664', '7025918684d4b259',
    'd73a1b11ee6a1787', '2eb68a6577079752', 'e4a5aec013bed007',
)
MASK_PAIRS = ((0, 2), (1, 3), (4, 5))
ALT_FAMILY = 'F2_STRUCTURED_RESIDUAL'
DAYS = 250
MASK_LIMIT = 2**20
ALT_TOTALS = [184008, 187302, 159413, 151338, 195141, 163551]
HOLD_TOTALS = [1038, 933, 1115, 956, 970, 931]
HOLD_DISCORDANCES = ((0, 1, 571, 466), (2, 3, 717, 558), (0, 4, 548, 480), (2, 5, 682, 498))
INTERACTION_TOTALS = {'ALT': 11369, 'HOLD': 54}
BOOTSTRAP_SEED = 3012202601
FILE_LIMIT = 100_000_000
NPY_HEADER_LIMIT = 4096
LENGTH_FIELDS = ('bytes', 'size', 'size_bytes', 'n_bytes')
REQUIRED_FIELDS = ('role', 'relative_path', 'sha256', 'first_index', 'count')
HEX64 = re.compile(r'[0-9a-f]{64}')


class Spec(NamedTuple):
    blocks: int
    rows: int
    size: int


GROUPS = {'ALT': Spec(1, 2000, 12131820), 'HOLD': Spec(20, 1000, 6059574)}


class Block(NamedTuple):
    name: str
    fingerprint: str
    sha256: str
    key: object
    upstream: dict
    start: int
    length_listed: bool


class History(NamedTuple):
    manifest: dict
    table: list
    required: list
    unchecked_columns: list
    sha256: dict


class Refusal(ValueError):
    """A failed check. Messages are fixed text and never quote file contents."""


def need(ok, reason):
    if not ok:
        raise Refusal(reason)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


def digest(value):
    return sha256(canonical(value).encode())


def strict_json(data):
    def unique(pairs):
        need(len({k for k, _ in pairs}) == len(pairs), 'duplicate JSON key')
        return dict(pairs)

    def constant(_):
        raise Refusal('nonfinite JSON number')

    return json.loads(data, object_pairs_hook=unique, parse_constant=constant)


def strict_csv(data):
    reader = csv.DictReader(io.StringIO(data.decode('utf-8'), newline=''), strict=True)
    rows = list(reader)
    names = reader.fieldnames or []
    need(len(set(names)) == len(names), 'duplicate CSV column')
    need(all(None not in r and None not in r.values() for r in rows), 'ragged CSV row')
    return names, rows


def read_file(root, parts, exact=None):
    """Read one regular file below root without following any symlink there."""
    for part in parts:
        need(part not in ('', '.', '..') and '/' not in part and '\0' not in part, 'unsafe path')
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    opened = []
    try:
        opened.append(os.open(Path(root), flags | os.O_DIRECTORY))
        for part in parts[:-1]:
            opened.append(os.open(part, flags | os.O_DIRECTORY, dir_fd=opened[-1]))
        fd = os.open(parts[-1], flags | os.O_NONBLOCK, dir_fd=opened[-1])
        opened.append(fd)
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode), 'not a regular file')
        need(before.st_size <= FILE_LIMIT, 'file too large')
        need(exact is None or before.st_size == exact, 'file size')
        with open(fd, 'rb', closefd=False) as handle:
            data = handle.read(before.st_size + 1)
        after = os.fstat(fd)
        fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
        need(all(getattr(before, f) == getattr(after, f) for f in fields), 'file changed')
        need(len(data) == before.st_size, 'file changed')
        return data
    finally:
        for fd in reversed(opened):
            os.close(fd)


def length_listed(entry, actual):
    """Check any listed length. Return False when the inventory has none."""
    found = [entry[f] for f in LENGTH_FIELDS if f in entry]
    need(all(str(v) == str(actual) for v in found), 'inventory length')
    return bool(found)


def load_history(root):
    raw = {
        'REQUIRED.csv': read_file(root, ('REQUIRED.csv',)),
        'inputs/751': read_file(root, ('inputs', '751')),
        'inputs/424': read_file(root, ('inputs', '424')),
    }
    manifest = strict_json(raw['inputs/751'])
    need(manifest['design_id'] == DESIGN_ID, 'manifest design')
    need(manifest['status'] == 'COMPLETE', 'manifest status')
    entry = manifest['payloads']['trials_summary.csv']
    need(sha256(raw['inputs/424']) == entry['sha256'], 'table digest')
    length_listed(entry, len(raw['inputs/424']))
    _, table = strict_csv(raw['inputs/424'])
    names, required = strict_csv(raw['REQUIRED.csv'])
    need(set(REQUIRED_FIELDS) <= set(names), 'REQUIRED.csv columns')
    need({r['role'] for r in required} <= set(GROUPS), 'REQUIRED.csv role')
    checked = {*REQUIRED_FIELDS, *LENGTH_FIELDS, 'design_id'}
    unchecked = [n for n in names if n not in checked]
    return History(manifest, table, required, unchecked, {k: sha256(v) for k, v in raw.items()})


def derive_blocks(role, history):
    """Rebuild the historical keys and filenames, then match both inventories."""
    spec = GROUPS[role]
    column, value = ('family', ALT_FAMILY) if role == 'ALT' else ('role', 'HOLD_NULL')
    rows = [r for r in history.table if r[column] == value]
    need(len(rows) == 6 and {r['calibration_id'] for r in rows} == set(ARMS), 'calibration IDs')
    need(all(r['design_id'] == DESIGN_ID for r in rows), 'table design')
    for field in ('partition_key', 'partition_sha256'):
        need(len({r[field] for r in rows}) == 1, 'table pairing')
    keys = strict_json(rows[0]['partition_key'])
    keys = [keys] if role == 'ALT' else keys
    need(isinstance(keys, list) and len(keys) == spec.blocks, 'block count')
    dropped = ('ALT',) if role == 'ALT' else ('HOLD', 'ALT')
    phases = history.manifest['realization_descriptor']['phase_digests']
    upstream = {k: v for k, v in phases.items() if k not in dropped}
    blocks = []
    for ordinal, key in enumerate(keys):
        start = 0 if role == 'ALT' else key[-1]
        need(type(start) is int and start == ordinal * spec.rows, 'block start')
        fingerprint = digest({'design_id': DESIGN_ID, 'key': key, 'upstream': upstream})
        name = f'partitions/{fingerprint}.npz'
        need(name in history.manifest['payloads'], 'filename not in manifest')
        entry = history.manifest['payloads'][name]
        need(entry['status'] == 'LOCAL_HASHED_ONLY', 'source status')
        need(HEX64.fullmatch(entry['sha256']), 'source digest')
        listed = length_listed(entry, spec.size)
        blocks.append(Block(name, fingerprint, entry['sha256'], key, upstream, start, listed))
    pairs = [[b.key, b.sha256] for b in blocks]
    public = blocks[0].sha256 if role == 'ALT' else digest(pairs)
    need(public == rows[0]['partition_sha256'], 'aggregate digest')
    required = {r['relative_path']: r for r in history.required if r['role'] == role}
    count = sum(r['role'] == role for r in history.required)
    need(count == spec.blocks and set(required) == {b.name for b in blocks}, 'REQUIRED.csv paths')
    for b in blocks:
        r = required[b.name]
        need(r['sha256'] == b.sha256, 'REQUIRED.csv digest')
        need((r['first_index'], r['count']) == (str(b.start), str(spec.rows)), 'REQUIRED.csv range')
        need(r.get('design_id', DESIGN_ID) == DESIGN_ID, 'REQUIRED.csv design')
        length_listed(r, spec.size)
    order = [r['calibration_id'] for r in rows] == list(ARMS)
    return blocks, order


def check_sidecar(root, block, rows):
    found = []
    for suffix in ('.json', '.npz.json'):
        try:
            found.append(read_file(root, ('partitions', block.fingerprint + suffix)))
        except FileNotFoundError:
            pass
    need(len(found) == 1, 'sidecar missing or ambiguous')
    sidecar = strict_json(found[0])
    expected = {
        'design_id': DESIGN_ID, 'fingerprint': block.fingerprint, 'key': block.key,
        'n_rows': rows, 'payload_sha256': block.sha256, 'upstream': block.upstream,
    }
    need(set(sidecar) == set(expected), 'sidecar fields')
    for field, value in expected.items():
        need(canonical(sidecar[field]) == canonical(value), f'sidecar {field}')


def parse_npy(raw, dtype, shape):
    stream = io.BytesIO(raw)
    need(np.lib.format.read_magic(stream) == (1, 0), 'npy version')
    found, fortran, kind = np.lib.format.read_array_header_1_0(stream)
    need(kind == dtype, 'dtype')
    need(found == shape, 'shape')
    offset = stream.tell()
    need(len(raw) - offset == dtype.itemsize * int(np.prod(shape)), 'array length')
    return np.frombuffer(raw, dtype, offset=offset).reshape(shape, order='F' if fortran else 'C')


def decode_payload(raw, start, rows, joint):
    """Return first-alarm days in ARMS order and whether members use that order."""
    expected = {'path_index': (np.dtype(np.int64), (rows,))}
    for arm in ARMS:
        expected['first_' + arm] = (np.dtype(np.int64), (rows,))
        expected['mask_' + arm] = (np.dtype(np.uint32), (rows, DAYS))
    if joint:
        expected['I_joint'] = (np.dtype(np.float64), (rows,))
    arrays = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        names = [i.filename for i in infos]
        need(len(set(names)) == len(names), 'duplicate member')
        need(set(names) == {k + '.npy' for k in expected}, 'member names')
        for info in infos:
            need(info.orig_filename == info.filename, 'member names')
            plain = info.compress_type == zipfile.ZIP_STORED and not info.flag_bits & 1
            need(plain and info.compress_size == info.file_size, 'member storage')
            name = info.filename[:-4]
            dtype, shape = expected[name]
            limit = dtype.itemsize * int(np.prod(shape)) + NPY_HEADER_LIMIT
            need(info.file_size <= limit, 'member size')
            arrays[name] = parse_npy(archive.read(info), dtype, shape)
    index = np.arange(start, start + rows)
    need(np.array_equal(arrays['path_index'], index), 'base IDs')
    times = np.stack([arrays['first_' + a] for a in ARMS], axis=1)
    need(np.all((times == -1) | ((times >= 1) & (times <= DAYS))), 'event days')
    for left, right in MASK_PAIRS:
        a, b = arrays['mask_' + ARMS[left]], arrays['mask_' + ARMS[right]]
        need(np.array_equal(a, b), 'masks differ across priors')
        need(np.all((a > 0) & (a < MASK_LIMIT)), 'mask range')
    need(not joint or np.isfinite(arrays['I_joint']).all(), 'nonfinite I_joint')
    ordered = all(
        [n for n in names if n.startswith(p)] == [f'{p}{a}.npy' for a in ARMS]
        for p in ('first_', 'mask_')
    )
    return times, ordered


def estimate(x):
    need(x.ndim == 1 and x.size > 1 and np.isfinite(x).all(), 'sample')
    mean = float(x.mean())
    se = float(x.std(ddof=1) / np.sqrt(x.size))
    need(np.isfinite(se) and se > 0, 'degenerate uncertainty')
    radius = float(student_t.ppf(0.975, x.size - 1)) * se
    return {'n': int(x.size), 'mean': mean, 'se': se, 'pointwise_t95': [mean - radius, mean + radius]}


def summarize(role, times):
    """Reproduce every published total before computing any uncertainty."""
    spec = GROUPS[role]
    need(times.shape == (spec.blocks * spec.rows, 6), 'sample size')
    if role == 'ALT':
        y = np.where(times == -1, DAYS, times)
        need(y.sum(axis=0).tolist() == ALT_TOTALS, 'published marginals')
    else:
        y = (times != -1).astype(np.int64)
        need(y.sum(axis=0).tolist() == HOLD_TOTALS, 'published marginals')
        for i, j, gained, lost in HOLD_DISCORDANCES:
            d = y[:, i] - y[:, j]
            counts = (int((d == 1).sum()), int((d == -1).sum()))
            need(counts == (gained, lost), 'published discordances')
    target = (y[:, 2] - y[:, 3]) - (y[:, 0] - y[:, 1])
    total = int(target.sum())
    need(total == INTERACTION_TOTALS[role], 'interaction total')
    out = {'interaction_total': total, **estimate(target)}
    if role == 'ALT':
        rng = np.random.default_rng(BOOTSTRAP_SEED)
        n = target.size
        draws = [target[rng.integers(0, n, (100, n))].mean(axis=1) for _ in range(100)]
        out['paired_percentile95'] = np.quantile(np.concatenate(draws), [0.025, 0.975]).tolist()
    out['units'] = 'days' if role == 'ALT' else 'probability'
    out['standing'] = 'POST_HOC_CONDITIONAL_NO_EQUIVALENCE_TEST'
    return out


def reason(error):
    return str(error) if isinstance(error, Refusal) else type(error).__name__


def verify_group(role, staging, history):
    spec = GROUPS[role]
    design = strict_json(read_file(staging, ('design.json',)))
    need(set(design) == {'descriptor', 'design_id'}, 'design.json fields')
    need(design['design_id'] == DESIGN_ID, 'design.json design_id')
    need(digest(design['descriptor']) == DESIGN_ID, 'design.json descriptor digest')
    blocks, table_order = derive_blocks(role, history)
    times, orders = [], []
    for ordinal, block in enumerate(blocks):
        try:
            check_sidecar(staging, block, spec.rows)
            raw = read_file(staging, tuple(block.name.split('/')), exact=spec.size)
            need(sha256(raw) == block.sha256, 'file hash')
            found, ordered = decode_payload(raw, block.start, spec.rows, role == 'ALT')
        except Exception as error:
            raise Refusal(f'block {ordinal}: {reason(error)}') from None
        times.append(found)
        orders.append(ordered)
    out = summarize(role, np.concatenate(times))
    out.update(
        status='VERIFIED',
        blocks=len(blocks),
        observed_bytes_per_block=spec.size,
        length_in_manifest=all(b.length_listed for b in blocks),
        table_in_arm_order=table_order,
        members_in_arm_order=all(orders),
    )
    return out


def verify(staging, history_dir):
    out = {'design_id': DESIGN_ID, 'groups': {}}
    try:
        history = load_history(history_dir)
    except Exception as error:
        blocked = {'status': 'BLOCKED', 'reason': f'history: {reason(error)}'}
        out['groups'] = {role: dict(blocked) for role in GROUPS}
        return out
    out['history_sha256'] = history.sha256
    out['unchecked_required_columns'] = history.unchecked_columns
    for role in GROUPS:
        try:
            out['groups'][role] = verify_group(role, staging, history)
        except Exception as error:
            out['groups'][role] = {'status': 'BLOCKED', 'reason': reason(error)}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description='Verify the historical Student interaction.')
    parser.add_argument('staging', help='local staging directory of the fixed design')
    parser.add_argument('history', help='directory with REQUIRED.csv, inputs/751 and inputs/424')
    args = parser.parse_args(argv)
    out = verify(args.staging, args.history)
    print(json.dumps(out, sort_keys=True, allow_nan=False))
    return 0 if all(g['status'] == 'VERIFIED' for g in out['groups'].values()) else 1


if __name__ == '__main__':
    sys.exit(main())

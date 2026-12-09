import json
import os
import subprocess
import sys

import pytest

from experiments import jepa_gaussian as cli
from experiments import jepa_gaussian_eval as ev
from experiments import jepa_gaussian_run as run
from experiments import jepa_gaussian_state as state

READ, COMMIT = state.read_phase, state.commit_phase
H = 32
COORD = {"schema": "jepa-coordination/1", "status": "COORD_READY", "base_commit": state.BASE,
         "j_worktree": str(cli.WORKTREE), "j_branch": cli.BRANCH}


def _coord(entry=None):
    return json.dumps({**COORD, "data_permissions": {"J_real_inputs": False, "scientific_go_j": entry}}).encode()


def _child(*lines):
    out = subprocess.run([sys.executable, "-B", "-c", "\n".join(lines)], cwd=cli.ROOT, capture_output=True, text=True,
                         timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.splitlines()[-1])


def _boom(*a, **k):
    raise AssertionError("must not be reached")


def _desc(cal, mode="qualification"):
    cfg = state.load_config(cli.CONFIG.read_bytes())
    sizes = cfg["modes"]["qualification"]
    sizes["paths"]["CAL"] = cal
    rank = state.calibration_rank(cal, ev.ALPHA)
    return {"schema": state.DESIGN, "mode": mode, "config": cfg, "sizes": sizes,
            "calibration": {"n": cal, "alpha": ev.ALPHA, "rank": rank,
                            "status": "insufficient_calibration" if rank is None else "ranked"}}


class Fake:
    def __init__(self, mp, null="NULL_VALIDATED", hits=1, degenerate=False, stop=None):
        self.events, self.published = [], []
        self.null, self.hits, self.degenerate, self.stop = null, hits, degenerate, stop
        for name in ("fit_model", "check_fit", "fit_readouts", "check_readout", "score_role"):
            mp.setattr(run, name, getattr(self, name))
        mp.setattr(cli, "_save", self.save)
        mp.setattr(cli, "_load", self.load)
        mp.setattr(ev, "null_check", lambda first, horizon: {"status": self.null})
        mp.setattr(state, "read_phase", lambda r, d, p, n: self.log("read", p) or READ(r, d, p, n))
        mp.setattr(state, "commit_phase", lambda r, d, p, f, meta: self.log("commit", p) or COMMIT(r, d, p, f, meta=meta))

    def log(self, *event):
        self.events.append(event)

    def go(self, desc, root, resume=False):
        return cli.execute(desc, root, resume=resume, budget=self.budget,
                           publish=lambda r, d, s: self.published.append(s))

    def budget(self, phase):
        if phase == self.stop:
            raise RuntimeError("stop")

    def fit_model(self, cfg, mode, *, arm):
        self.log("fit", arm)
        return arm, {"run": {"arm": arm}}

    def check_fit(self, cfg, mode, record, arm="primary"):
        assert record["run"]["arm"] == arm
        return record["run"]

    def save(self, net, record, scratch):
        conf = state.canon(record).encode()
        return state.sha256(conf + net.encode()), conf, net.encode()

    def load(self, digest, conf, weights, scratch):
        assert state.sha256(conf + weights) == digest
        return weights.decode(), json.loads(conf)

    def fit_readouts(self, cfg, mode, net, record):
        if self.degenerate:
            raise ev.ModelDegenerate("flat readout")
        return {"readout_sha256": "c" * 64}

    def check_readout(self, cfg, mode, record, readout):
        return record["run"]

    def score_role(self, cfg, mode, role, net, record, readout, *, thresholds=None, guard=None):
        assert net == "primary"
        self.log("score", role)
        guard()
        fams = run.data.FAMILIES if role in state.ALT_ROLES else (None,)
        hit = lambda i, k: 1 + (i + k) % H if (i + k) % 3 < self.hits else -1
        paths = [{"family": f, "path_id": i, "max": {c: i + k / 8 for k, c in enumerate(ev.CELLS)},
                  "first": None if thresholds is None else {c: hit(i, k) for k, c in enumerate(ev.CELLS)}}
                 for f in fams for i in range(cfg["modes"][mode]["paths"][role])]
        return {"role": role, "horizon": H, "thresholds": thresholds, "calibration_id": None, "paths": paths}


def test_describe_is_stable_path_free_and_torch_free():
    probe = _child("import sys, io, json, contextlib", "from experiments import jepa_gaussian as cli",
                   "buf = io.StringIO()", "with contextlib.redirect_stdout(buf):",
                   "    codes = [cli.main(['--describe', '--mode', 'qualification']) for _ in range(2)]",
                   "mods = [m for m in ('torch', 'experiments.jepa_gaussian_run') if m in sys.modules]",
                   "print(json.dumps({'codes': codes, 'out': buf.getvalue().splitlines(), 'mods': mods}))")
    first, second = (json.loads(line) for line in probe["out"])
    assert probe["codes"] == [0, 0] and probe["mods"] == [] and first == second
    assert first["design_id"] == state.design_id(first["descriptor"])
    assert set(first["descriptor"]["environment"]["packages"]) == set(cli.PACKAGES)
    assert str(cli.ROOT) not in json.dumps(first) and not (cli.QUALIFICATION / first["design_id"]).exists()


def test_pilot_refuses_before_torch_or_output(tmp_path):
    go = tmp_path / "go.json"
    go.write_bytes(b'{"decision":"GO"}\n')
    probe = _child("import sys, json", "from experiments import jepa_gaussian as cli",
                   f"cli.read_coordination = lambda: {_coord()!r}",
                   "for name in ('execute', 'require_lock', 'runtime', 'destination'):",
                   "    setattr(cli, name, lambda *a, **k: sys.exit(9))",
                   f"argv = [[], ['--go', {str(go)!r}], ['--go', {str(go)!r}, '--resume']]",
                   "codes = [cli.main(['--mode', 'pilot'] + extra) for extra in argv]",
                   "print(json.dumps({'codes': codes, 'torch': 'torch' in sys.modules}))")
    assert probe == {"codes": [cli.REFUSED] * 3, "torch": False}
    assert not (cli.RESULTS / state.design_id(cli.describe("pilot"))).exists()


def test_registered_go_parses_c00_fixture_and_refuses_forgeries(monkeypatch, tmp_path):
    with pytest.raises(state.AuthorizationRefused):
        state.registered_go(_coord(), worktree=str(cli.WORKTREE), branch=cli.BRANCH)
    entry = {"design_id": "a" * 64, "sha256": "b" * 64}
    assert state.registered_go(_coord(entry), worktree=str(cli.WORKTREE), branch=cli.BRANCH) == entry
    with pytest.raises(state.AuthorizationRefused):
        state.registered_go(_coord(entry), worktree=str(cli.WORKTREE), branch="main")
    desc, go = cli.describe("pilot"), tmp_path / "go.json"
    go.write_bytes(b'{"decision":"GO"}\n')
    entry = {"design_id": state.design_id(desc), "sha256": state.sha256(go.read_bytes())}
    monkeypatch.setattr(cli, "read_coordination", lambda: _coord(entry))
    with pytest.raises(state.AuthorizationRefused, match="regular JSON file under the J worktree prompts"):
        cli.authorize(desc, go)

    def unreadable_coordination():
        raise FileNotFoundError("coordination fixture")

    monkeypatch.setattr(cli, "read_coordination", unreadable_coordination)
    with pytest.raises(state.AuthorizationRefused, match="pilot authority could not be verified"):
        cli.authorize(desc, go)

    monkeypatch.setattr(cli, "read_coordination", lambda: _boom())
    unbudgeted = {**desc, "config": {**desc["config"], "pilot_budget": None}}
    with pytest.raises(state.AuthorizationRefused, match="measured and bounded resource envelope"):
        cli.authorize(unbudgeted, go)


def test_qualification_rejects_go_and_foreign_output(monkeypatch, tmp_path):
    for name in ("execute", "require_lock", "runtime"):
        monkeypatch.setattr(cli, name, _boom)
    for extra in (["--go", str(tmp_path / "go")], ["--output-dir", str(tmp_path)],
                  ["--output-dir", str(cli.QUALIFICATION / ".." / "x")]):
        assert cli.main(["--mode", "qualification", *extra]) == cli.REFUSED


def test_parent_lock_must_be_exclusive_flock_on_exact_inode(monkeypatch, tmp_path):
    lock, other = tmp_path / "lock", tmp_path / "other"
    lock.write_bytes(b"")
    other.write_bytes(b"")
    st = os.stat(lock)
    tag = f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}"

    def proc(name, target, kind):
        root = tmp_path / name
        (root / "7" / "fd").mkdir(parents=True)
        (root / "7" / "fdinfo").mkdir()
        (root / "7" / "fd" / "9").symlink_to(target)
        (root / "7" / "fdinfo" / "9").write_text(f"pos:\t0\nlock:\t1: {kind}  ADVISORY  WRITE 42 {tag} 0 EOF\n")
        return root

    good = proc("good", lock, "FLOCK")
    assert cli.holds_lock(7, lock, proc=good) and not cli.holds_lock(8, lock, proc=good)
    assert not cli.holds_lock(7, lock, proc=proc("posix", lock, "POSIX"))
    assert not cli.holds_lock(7, lock, proc=proc("inode", other, "FLOCK"))
    monkeypatch.setattr(cli, "LOCK", None)
    with pytest.raises(state.AuthorizationRefused):
        cli.require_lock()


def test_insufficient_calibration_keeps_alpha_and_skips_hold_alt(monkeypatch, tmp_path):
    fake = Fake(monkeypatch)
    monkeypatch.setattr(ev, "calibrate", _boom)
    out = fake.go(_desc(8), tmp_path / "q")
    assert [p["status"] for p in out["phases"]] == ["COMPLETE"] * 3 + ["INSUFFICIENT_CALIBRATION", "SKIPPED", "SKIPPED"]
    assert out["terminal"]["phase"] == "CAL" and ev.ALPHA == 0.05
    assert not {("score", "HOLD_NULL"), ("score", "ALT")} & set(fake.events)
    ranked, alpha = _desc(8), _desc(8)
    ranked["calibration"].update(rank=0, status="ranked")
    alpha["config"]["detector"]["alpha"] = 0.1
    for bad in (ranked, alpha):
        with pytest.raises(state.ConfigError):
            fake.go(bad, tmp_path / "drift")
    assert not (tmp_path / "drift").exists()


def test_successful_alt_binds_fixed_calibration_ids_in_phase_order(monkeypatch, tmp_path):
    fake, desc, root = Fake(monkeypatch), _desc(19), tmp_path / "s"
    out = fake.go(desc, root)
    assert [p["phase"] for p in out["phases"]] == list(cli.RUN_PHASES) and out["terminal"] is None
    assert fake.published == [out] and out == cli.summary(root, desc)
    cal, hold, alt = (cli.phase_json(root, desc, p) for p in ("CAL", "HOLD", "ALT"))
    assert (cal["status"], hold["status"], alt["status"]) == ("RANKED", "NULL_VALIDATED", "COMPLETE")
    assert hold["record"]["calibration_id"] == alt["record"]["calibration_id"] == cal["calibration_ids"]
    cell = "JEPA_ODD8_FULL"
    maxima = [p["max"][cell] for p in cal["record"]["paths"]]
    assert cal["calibration_ids"][cell] == cli.calibration_id(state.design_id(desc), cell, cal["calibration"][cell], maxima)
    e = fake.events
    assert [x[1] for x in e if x[0] == "commit"] == list(cli.RUN_PHASES)
    assert [x[1] for x in e if x[0] == "score"] == ["DEV_NULL", "DEV_ALT", "CAL", "HOLD_NULL", "ALT"]
    assert e.index(("commit", "CAL")) < e.index(("score", "HOLD_NULL")) < e.index(("read", "HOLD"))


def test_thresholds_and_ids_ignore_later_roles(monkeypatch, tmp_path):
    desc = _desc(19)
    a = Fake(monkeypatch, hits=1).go(desc, tmp_path / "a")
    b = Fake(monkeypatch, hits=3, null="NULL_INCONCLUSIVE").go(desc, tmp_path / "b")
    assert a["phases"][:4] == b["phases"][:4] and a["phases"][4:] != b["phases"][4:]
    assert READ(tmp_path / "a", desc, "CAL", ["phase.json"])[2] == READ(tmp_path / "b", desc, "CAL", ["phase.json"])[2]


@pytest.mark.parametrize("null, alt", [("NULL_FAILED", "BLOCKED_NULL_FAILED"), ("NULL_INCONCLUSIVE", "DESCRIPTIVE_ONLY")])
def test_null_gate_blocks_or_restricts_alt(monkeypatch, tmp_path, null, alt):
    fake = Fake(monkeypatch, null=null)
    out = fake.go(_desc(19), tmp_path / "g")
    assert [p["status"] for p in out["phases"]][-2:] == [null, alt]
    assert (("score", "ALT") in fake.events) is (null != "NULL_FAILED")


def test_degenerate_readout_is_terminal(monkeypatch, tmp_path):
    fake = Fake(monkeypatch, degenerate=True)
    out = fake.go(_desc(19), tmp_path / "d")
    assert out["terminal"] == {"phase": "READOUT", "status": "MODEL_DEGENERATE", "reason": "flat readout"}
    assert [p["status"] for p in out["phases"]][2:] == ["SKIPPED"] * 4 and not [x for x in fake.events if x[0] == "score"]


def test_partial_resume_is_deterministic_and_corruption_blocks(monkeypatch, tmp_path):
    desc, root = _desc(19), tmp_path / "r"
    with pytest.raises(RuntimeError, match="stop"):
        Fake(monkeypatch, stop="HOLD").go(desc, root)
    assert sorted(p.name for p in root.iterdir()) == ["CAL", "DEV", "READOUT", "TRAIN", "design.json"]
    with pytest.raises(state.StageCollision):
        Fake(monkeypatch).go(desc, root)
    again = Fake(monkeypatch)
    out = again.go(desc, root, resume=True)
    assert ("fit", "primary") not in again.events and [x[1] for x in again.events if x[0] == "commit"] == ["HOLD", "ALT"]
    assert out == Fake(monkeypatch).go(desc, tmp_path / "fresh")
    manifest = root / "TRAIN" / "manifest.json"
    manifest.write_bytes(manifest.read_bytes().replace(b'"COMPLETE"', b'"COMPLETF"'))
    with pytest.raises(state.StageCorrupt):
        Fake(monkeypatch).go(desc, root, resume=True)


def test_pilot_execute_refuses_before_any_stage(monkeypatch, tmp_path):
    for name in ("fit_model", "score_role"):
        monkeypatch.setattr(run, name, _boom)
    monkeypatch.setattr(cli, "require_lock", _boom)
    desc = _desc(19, "pilot")
    grant = {"design_id": state.design_id(desc), "resume": False, "alt_on_null_failed": False}
    for kw in ({}, {"grant": grant}, {"grant": grant, "budget": lambda phase: None},
               {"grant": grant, "budget": lambda phase: None, "resume": True}):
        with pytest.raises(state.AuthorizationRefused):
            cli.execute(desc, tmp_path / "p", **kw)
    assert not (tmp_path / "p").exists()


def test_n32_qualification_integration(tmp_path):
    desc, root = cli.describe("qualification"), tmp_path / "n32"
    cli.runtime(desc)
    out = cli.execute(desc, root, publish=cli._publish)
    assert [p["status"] for p in out["phases"]][-3:] == ["SKIPPED", "SKIPPED", "EXPORTED"]
    assert out["terminal"]["status"] == "INSUFFICIENT_CALIBRATION"
    assert set(cli.phase_json(root, desc, "TRAIN")["checkpoints"]) == set(cli.ARMS)
    assert cli.execute(desc, root, resume=True, publish=cli._publish) == out

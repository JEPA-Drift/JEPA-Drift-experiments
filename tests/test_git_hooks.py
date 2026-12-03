"""Tests of tools/pre-commit and tools/pre-push: synchronization guard and EUROFIDAI path block."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ZERO = "0" * 40
GUARD_DIAGNOSTIC = "behind or diverged from origin/main"
UNKNOWN_REF_DIAGNOSTIC = "refs/remotes/origin/main is unknown or invalid"
PROTECTED_DIAGNOSTIC = "protected EUROFIDAI path"


def _env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update({
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_AUTHOR_NAME": "tester",
        "GIT_AUTHOR_EMAIL": "tester@example.invalid",
        "GIT_COMMITTER_NAME": "tester",
        "GIT_COMMITTER_EMAIL": "tester@example.invalid",
        "GIT_TERMINAL_PROMPT": "0",
    })
    return env


def _git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=str(cwd), env=_env(), capture_output=True, text=True, check=check)


def _install(work):
    hooks = work / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in ("pre-commit", "pre-push"):
        target = hooks / name
        shutil.copyfile(REPO / "tools" / name, target)
        target.chmod(0o755)


def _write(work, relative, payload=b"payload\n"):
    path = work / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path


def _commit(work, message="commit", *, allow_empty=False, no_verify=False):
    args = ["commit", "-q", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    if no_verify:
        args.append("--no-verify")
    return _git(work, *args, check=False)


def _push(work, *args, no_verify=False):
    return _git(work, "push", *(["--no-verify"] if no_verify else []), "origin", *args, check=False)


def _stage_all(work):
    _git(work, "add", "-A")


def _sandbox(tmp_path):
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    work = tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "--initial-branch=main", str(origin))
    _git(tmp_path, "init", "-q", "--initial-branch=main", str(seed))
    _write(seed, "base.txt", b"base\n")
    _stage_all(seed)
    _git(seed, "commit", "-q", "-m", "base")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-q", "origin", "main")
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _install(work)
    return origin, seed, work


def _advance_remote(seed, name="remote.txt"):
    _write(seed, name)
    _stage_all(seed)
    _git(seed, "commit", "-q", "-m", f"remote {name}")
    _git(seed, "push", "-q", "origin", "main")


def _diverge(seed, work):
    _write(work, "local.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0
    _advance_remote(seed)
    _git(work, "fetch", "-q", "origin")


@pytest.mark.parametrize("name", ["panel.bin", "panneau-é.bin", 'pan"neau.bin', "panneau\\name.bin"])
def test_precommit_blocks_protected_path(tmp_path, name):
    _, _, work = _sandbox(tmp_path)
    _write(work, f"data/raw/eurofidai/{name}")
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert "protected path 'data/raw/eurofidai/'" in result.stderr


@pytest.mark.parametrize("path", ["data/derived/d4_eurofidai/panel.bin", "data/derived/d4_eurofidai/panneau-é.bin"])
def test_precommit_blocks_derived_protected_path(tmp_path, path):
    _, _, work = _sandbox(tmp_path)
    _write(work, path)
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert "BLOCKED:" in result.stderr


def test_precommit_does_not_check_unprotected_paths(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _write(work, "data/raw/other/panel.bin")
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_precommit_allows_a_large_file(tmp_path):
    _, _, work = _sandbox(tmp_path)
    with open(work / "big.bin", "wb") as handle:
        handle.truncate(51 * 1024 * 1024)
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_guard_allows_aligned_main(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _write(work, "a.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_guard_allows_main_ahead(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _write(work, "a.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0
    _write(work, "b.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_guard_refuses_main_behind(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _advance_remote(seed)
    _git(work, "fetch", "-q", "origin")
    _write(work, "a.txt")
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert GUARD_DIAGNOSTIC in result.stderr
    assert "inspect the state first" in result.stderr


def test_guard_refuses_diverged_main(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _diverge(seed, work)
    _write(work, "b.txt")
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert GUARD_DIAGNOSTIC in result.stderr


def test_guard_refuses_empty_commit_on_diverged_main(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _diverge(seed, work)
    result = _commit(work, allow_empty=True)
    assert result.returncode != 0
    assert GUARD_DIAGNOSTIC in result.stderr


def test_guard_ignores_stream_branches(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _diverge(seed, work)
    _git(work, "checkout", "-q", "-b", "stream-99")
    _write(work, "b.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_guard_ignores_detached_head(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _diverge(seed, work)
    _git(work, "checkout", "-q", "--detach")
    _write(work, "b.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0


def test_guard_refuses_missing_remote_ref(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _git(work, "update-ref", "-d", "refs/remotes/origin/main")
    _write(work, "a.txt")
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert UNKNOWN_REF_DIAGNOSTIC in result.stderr


def test_guard_refuses_invalid_remote_ref(tmp_path):
    _, _, work = _sandbox(tmp_path)
    reference = work / ".git" / "refs" / "remotes" / "origin" / "main"
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_text("0123456789012345678901234567890123456789\n")
    _write(work, "a.txt")
    _stage_all(work)
    result = _commit(work)
    assert result.returncode != 0
    assert UNKNOWN_REF_DIAGNOSTIC in result.stderr


@pytest.mark.parametrize("name", ["panel.bin", "panneau-é.bin"])
def test_prepush_blocks_protected_path_on_a_new_remote_branch(tmp_path, name):
    _, _, work = _sandbox(tmp_path)
    _write(work, f"data/raw/eurofidai/{name}")
    _stage_all(work)
    assert _commit(work, no_verify=True).returncode == 0
    result = _push(work, "HEAD:refs/heads/blocked")
    assert result.returncode != 0
    assert PROTECTED_DIAGNOSTIC in result.stdout + result.stderr


def test_prepush_blocks_protected_path_in_a_root_commit(tmp_path):
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "--initial-branch=main", str(origin))
    _git(tmp_path, "init", "-q", "--initial-branch=main", str(work))
    _install(work)
    _write(work, "data/raw/eurofidai/root.bin")
    _stage_all(work)
    assert _commit(work, no_verify=True).returncode == 0
    _git(work, "remote", "add", "origin", str(origin))
    result = _push(work, "HEAD:refs/heads/main")
    assert result.returncode != 0
    assert PROTECTED_DIAGNOSTIC in result.stdout + result.stderr


def test_prepush_blocks_protected_path_introduced_by_a_merge(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _git(work, "checkout", "-q", "-b", "side")
    _write(work, "data/raw/eurofidai/merge.bin")
    _stage_all(work)
    assert _commit(work, no_verify=True).returncode == 0
    _git(work, "checkout", "-q", "main")
    _write(work, "ordinary.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0
    _git(work, "merge", "-q", "--no-ff", "--no-commit", "side")
    assert _commit(work, message="merge", no_verify=True).returncode == 0
    assert _push(work, "side:refs/heads/main", no_verify=True).returncode == 0
    result = _push(work, "HEAD:refs/heads/main")
    assert result.returncode != 0
    assert PROTECTED_DIAGNOSTIC in result.stdout + result.stderr


def test_prepush_checks_local_history_when_the_remote_tip_is_unknown(tmp_path):
    _, seed, work = _sandbox(tmp_path)
    _advance_remote(seed)
    _write(work, "data/raw/eurofidai/local.bin")
    _stage_all(work)
    assert _commit(work, no_verify=True).returncode == 0
    result = _push(work, "HEAD:refs/heads/main")
    assert result.returncode != 0
    assert PROTECTED_DIAGNOSTIC in result.stdout + result.stderr


def test_prepush_ignores_stale_tracking_refs_after_a_remote_url_change(tmp_path):
    _, _, work = _sandbox(tmp_path)
    elsewhere = tmp_path / "elsewhere.git"
    _git(tmp_path, "init", "-q", "--bare", "--initial-branch=main", str(elsewhere))
    _write(work, "data/raw/eurofidai/secret.bin")
    _stage_all(work)
    assert _commit(work, no_verify=True).returncode == 0
    assert _git(work, "push", "-q", "--no-verify", "origin", "main", check=False).returncode == 0
    _git(work, "fetch", "-q", "origin")
    _git(work, "remote", "set-url", "origin", str(elsewhere))
    result = _push(work, "main")
    assert result.returncode != 0
    assert PROTECTED_DIAGNOSTIC in result.stdout + result.stderr
    assert _git(elsewhere, "rev-parse", "--verify", "-q", "refs/heads/main", check=False).returncode != 0


def test_prepush_aborts_when_commit_paths_cannot_be_read(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _write(work, "ordinary.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0
    tree = _git(work, "rev-parse", "HEAD^{tree}").stdout.strip()
    loose = work / ".git" / "objects" / tree[:2] / tree[2:]
    if not loose.exists():
        pytest.skip("commit objects are packed")
    loose.unlink()
    result = _push(work, "HEAD:refs/heads/broken")
    assert result.returncode != 0
    assert "cannot read the paths" in result.stdout + result.stderr


def test_prepush_allows_a_clean_range(tmp_path):
    _, _, work = _sandbox(tmp_path)
    _write(work, "ordinary.txt")
    _stage_all(work)
    assert _commit(work).returncode == 0
    result = _push(work, "HEAD:refs/heads/clean")
    assert result.returncode == 0
    output = result.stdout + result.stderr
    assert "[pre-push] path check OK" in output
    assert "REMINDER" not in output
    assert "shared publicly" not in output


def test_hooks_keep_no_removed_restriction():
    pre_commit = (REPO / "tools" / "pre-commit").read_text(encoding="utf-8")
    pre_push = (REPO / "tools" / "pre-push").read_text(encoding="utf-8")
    assert "make check" not in pre_commit
    assert "MAX_SIZE" not in pre_commit
    assert "REMINDER" not in pre_push
    assert "shared publicly" not in pre_push

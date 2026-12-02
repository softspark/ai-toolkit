# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""The Claude bridge treats Antigravity as a bounded external task executor."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "antigravity_harness.py"
sys.path.insert(0, str(ROOT / "scripts"))

import antigravity_harness as harness  # noqa: E402


def test_canonical_agent_allowlist_matches_source_agent_files() -> None:
    expected = {path.stem for path in (ROOT / "app" / "agents").glob("*.md")}
    assert harness.CANONICAL_AGENT_NAMES == expected


def _git_repo(path: Path) -> Path:
    main = path.with_name(path.name + "-main")
    main.mkdir()
    subprocess.run(["git", "init", "-q", str(main)], check=True)
    (main / ".seed").write_text("seed\n", encoding="utf-8")
    (main / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(main), "add", ".seed", ".gitignore"], check=True)
    subprocess.run(
        ["git", "-C", str(main), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "seed"],
        check=True,
    )
    subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "--detach", str(path)], check=True)
    return path


def _primary_repo(path: Path) -> Path:
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def _managed_agent(home: Path, name: str = "security-auditor") -> None:
    path = home / ".gemini/config/agents" / f"ai-toolkit-{name}" / "agent.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        f"name: {name}\n"
        "description: test\n"
        "---\n"
        "<!-- ai-toolkit-managed: antigravity-agent -->\n"
        "Check every trust boundary before reporting.\n",
        encoding="utf-8",
    )


def _fake_agy(path: Path, mode: str = "success") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, pathlib, sys, time\n"
        "import subprocess\n"
        f"mode = {mode!r}\n"
        "args = sys.argv[1:]\n"
        "if args == ['--version']:\n"
        "    print('1.5.16' if mode == 'old-version' else '1.5.22')\n"
        "elif args == ['models']:\n"
        "    print(('gemini-4-hydrogen-high' if mode == 'unknown-model' else 'gemini-4-neon-high') + '\\tModel')\n"
        "    if mode == 'mutate-binary': pathlib.Path(sys.argv[0]).write_text(pathlib.Path(sys.argv[0]).read_text() + '# changed\\n')\n"
        "else:\n"
        "    if '--agent' in args or '--disable-slash-commands' in args: raise SystemExit(5)\n"
        "    request = json.loads(sys.stdin.readline())\n"
        "    content = request.get('message', {}).get('content', '')\n"
        "    if request.get('event') != 'user' or 'Review authentication boundaries.' not in content: raise SystemExit(4)\n"
        "    plan = args[args.index('--mode') + 1] == 'plan'\n"
        "    if plan != ('Read-only access: shell commands are denied.' in content): raise SystemExit(7)\n"
        "    if mode == 'role' and not content.startswith('Role guidance (security-auditor)'): raise SystemExit(6)\n"
        "    if mode == 'role' and 'Check every trust boundary before reporting.' not in content: raise SystemExit(6)\n"
        "    if mode == 'no-role' and 'Role guidance' in content: raise SystemExit(6)\n"
        "    if mode == 'nonzero': print('token ya29.secret user@example.com ' + os.environ['HOME'], file=sys.stderr); raise SystemExit(3)\n"
        "    if mode == 'malformed': print('not-json'); raise SystemExit(0)\n"
        "    if mode == 'overflow': print('x' * (3 * 1024 * 1024)); raise SystemExit(0)\n"
        "    if mode == 'timeout': time.sleep(20)\n"
        "    changed = []\n"
        "    if mode == 'write-owned': pathlib.Path('src/auth').mkdir(parents=True, exist_ok=True); pathlib.Path('src/auth/new.txt').write_text('x'); changed=['src/auth/new.txt']\n"
        "    if mode == 'write-outside': pathlib.Path('README.md').write_text('x'); changed=['README.md']\n"
        "    if mode == 'symlink-outside':\n"
        "        pathlib.Path('src/auth').mkdir(parents=True, exist_ok=True)\n"
        "        target = pathlib.Path('../escaped.txt').resolve(); link = pathlib.Path('src/auth/link'); link.symlink_to(target); link.write_text('escaped')\n"
        "        changed=['src/auth/link']\n"
        "    if mode == 'commit-owned':\n"
        "        pathlib.Path('src/auth').mkdir(parents=True, exist_ok=True); pathlib.Path('src/auth/new.txt').write_text('x')\n"
        "        subprocess.run(['git','add','src/auth/new.txt'], check=True)\n"
        "        subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','test'], check=True)\n"
        "        changed=[]\n"
        "    if mode == 'assume-unchanged':\n"
        "        subprocess.run(['git','update-index','--assume-unchanged','.seed'], check=True); pathlib.Path('.seed').write_text('hidden\\n'); changed=[]\n"
        "    if mode == 'skip-worktree':\n"
        "        subprocess.run(['git','update-index','--skip-worktree','.seed'], check=True); pathlib.Path('.seed').write_text('hidden\\n'); changed=[]\n"
        "    if mode == 'write-ignored': pathlib.Path('ignored.txt').write_text('hidden'); changed=[]\n"
        "    if mode == 'success-stderr': print('approval note for user@example.com at ' + os.environ['HOME'] + ' bearer secret', file=sys.stderr)\n"
        "    model = 'gemini-4-neon-low' if mode == 'mismatch' else 'gemini-4-neon-high'\n"
        "    init = {'cwd':str(pathlib.Path.cwd()),'model':model,'permission_mode':'request-review'}\n"
        "    if mode == 'loaded-agent': init['agent'] = 'security-auditor'\n"
        "    print(json.dumps({'event':'init','init':init}))\n"
        "    if mode == 'soft-deny-step': print(json.dumps({'event':'step_update','step_update':{'state':'DONE','step_type':'tool','tool_info':{'message':'permission denied'}}}))\n"
        "    output = {'status':'complete','summary':7 if mode == 'invalid-schema' else 'reviewed','files_changed':changed,'verification':[],'blockers':[]}\n"
        "    status = 'ERROR' if mode == 'error-status' else 'SUCCESS'\n"
        "    error = 'approval required for run_command' if mode == 'soft-deny' else ''\n"
        "    print(json.dumps({'event':'result','result':{'status':status,'response':'reviewed','error':error,'structured_output':output,'usage':{'total_tokens':7},'echo_event':request['event']}}))\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def _request(cwd: Path) -> dict[str, object]:
    return {
        "schema_version": 1,
        "task_id": "task-123",
        "runtime": "antigravity",
        "cwd": str(cwd),
        "model": "gemini-4-neon-high",
        "effort": "high",
        "agent": "security-auditor",
        "access": "read-only",
        "owned_paths": ["src/auth"],
        "prompt": "Review authentication boundaries.",
        "acceptance_criteria": ["Report concrete findings."],
        "verification_commands": ["pytest -q"],
        "timeout_seconds": 30,
    }


def _invoke(
    tmp_path: Path,
    request: object,
    mode: str = "success",
    *,
    managed_agent: bool = True,
) -> subprocess.CompletedProcess[str]:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    if managed_agent:
        _managed_agent(home)
    binary = _fake_agy(tmp_path / "trusted-bin" / "agy", mode)
    return subprocess.run(
        [sys.executable, str(SCRIPT), "run"],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(home), "AI_TOOLKIT_ANTIGRAVITY_BIN": str(binary)},
        timeout=10,
        check=False,
    )


def test_valid_read_only_run_uses_stream_json_and_returns_audit(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")

    result = _invoke(tmp_path, _request(repo))

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["status"] == "SUCCESS"
    assert payload["runtime"] == "antigravity"
    assert payload["model"] == "gemini-4-neon-high"
    assert payload["agent"] == "security-auditor"
    assert payload["structured_output"]["summary"] == "reviewed"
    assert payload["usage"] == {"total_tokens": 7}
    assert payload["audit"]["prompt_sha256"]
    assert payload["audit"]["output_sha256"]
    assert payload["audit"]["agy_version"] == "1.5.22"
    assert payload["changed_files"] == []
    assert "--dangerously-skip-permissions" not in payload["audit"]["argv"]
    assert "--input-format" in payload["audit"]["argv"]
    assert payload["audit"]["argv"][0].endswith("/trusted-bin/agy")
    assert "--agent" not in payload["audit"]["argv"]
    # agy 1.5.22 ignores --mode plan when slash-command expansion is disabled.
    assert "--disable-slash-commands" not in payload["audit"]["argv"]
    mode_index = payload["audit"]["argv"].index("--mode")
    assert payload["audit"]["argv"][mode_index + 1] == "plan"
    assert payload["agent_inventory_source"] == "managed-config"
    assert "Review authentication boundaries" not in " ".join(payload["audit"]["argv"])


def test_agent_role_travels_in_prompt_not_as_agy_agent(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")

    result = _invoke(tmp_path, _request(repo), "role")

    assert result.returncode == 0, result.stdout
    assert json.loads(result.stdout)["agent"] == "security-auditor"


def test_request_without_agent_sends_no_role_guidance(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    request = {**_request(repo), "agent": None}

    result = _invoke(tmp_path, request, "no-role", managed_agent=False)

    assert result.returncode == 0, result.stdout
    payload = json.loads(result.stdout)
    assert payload["agent"] is None
    assert payload["agent_inventory_source"] == "none"


def test_runtime_that_loads_an_agent_is_rejected(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")

    result = _invoke(tmp_path, _request(repo), "loaded-agent")

    assert json.loads(result.stdout)["error"]["code"] == "RUNTIME_MISMATCH"


def test_missing_configured_binary_reports_runtime_unavailable(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    home = tmp_path / "home"
    home.mkdir()
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "run"],
        input=json.dumps(_request(repo)),
        text=True,
        capture_output=True,
        env={
            **os.environ,
            "HOME": str(home),
            "AI_TOOLKIT_ANTIGRAVITY_BIN": str(tmp_path / "missing" / "agy"),
        },
        timeout=10,
        check=False,
    )

    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "RUNTIME_UNAVAILABLE"


def test_project_contained_binary_is_rejected(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    binary = _fake_agy(repo / "tools" / "agy")
    home = tmp_path / "home"
    home.mkdir()
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "run"],
        input=json.dumps(_request(repo)),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(home), "AI_TOOLKIT_ANTIGRAVITY_BIN": str(binary)},
        timeout=10,
        check=False,
    )
    assert json.loads(result.stdout)["error"]["code"] == "UNTRUSTED_RUNTIME"


def test_primary_checkout_is_rejected_in_favor_of_isolated_worktree(tmp_path: Path) -> None:
    repo = _primary_repo(tmp_path / "repo")
    result = _invoke(tmp_path, _request(repo))
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "WORKTREE_REQUIRED"


def test_binary_in_world_writable_parent_is_rejected(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    parent = tmp_path / "shared-bin"
    binary = _fake_agy(parent / "agy")
    parent.chmod(0o777)
    home = tmp_path / "home"
    home.mkdir()
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "run"],
        input=json.dumps(_request(repo)),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(home), "AI_TOOLKIT_ANTIGRAVITY_BIN": str(binary)},
        timeout=10,
        check=False,
    )
    assert json.loads(result.stdout)["error"]["code"] == "UNTRUSTED_RUNTIME"


def test_root_owned_sticky_directory_is_a_trusted_ancestor_boundary() -> None:
    sticky = os.stat_result((stat.S_IFDIR | stat.S_ISVTX | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    foreign_sticky = os.stat_result((stat.S_IFDIR | stat.S_ISVTX | 0o777, 0, 0, 1, 1, 0, 0, 0, 0, 0))
    writable = os.stat_result((stat.S_IFDIR | 0o777, 0, 0, 1, 0, 0, 0, 0, 0, 0))

    assert harness._trusted_directory_metadata(sticky)
    assert not harness._trusted_directory_metadata(foreign_sticky)
    assert not harness._trusted_directory_metadata(writable)


def test_invalid_structured_output_fails_closed(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")

    result = _invoke(tmp_path, _request(repo), "invalid-schema")

    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "TASK_INCOMPLETE"


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("unknown-model", "MODEL_UNAVAILABLE"),
        ("malformed", "INVALID_OUTPUT"),
        ("nonzero", "RUNTIME_FAILED"),
        ("error-status", "TASK_FAILED"),
        ("soft-deny", "PERMISSION_DENIED"),
        ("overflow", "OUTPUT_LIMIT"),
        ("mismatch", "RUNTIME_MISMATCH"),
        ("old-version", "RUNTIME_UNAVAILABLE"),
        ("mutate-binary", "RUNTIME_MUTATION"),
        ("soft-deny-step", "PERMISSION_DENIED"),
    ],
)
def test_runtime_failures_are_classified(tmp_path: Path, mode: str, code: str) -> None:
    repo = _git_repo(tmp_path / "repo")
    result = _invoke(tmp_path, _request(repo), mode)
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == code


def test_agent_without_managed_definition_fails_closed(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    result = _invoke(tmp_path, _request(repo), managed_agent=False)
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "AGENT_UNAVAILABLE"


def test_dirty_worktree_is_rejected_before_harness_execution(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    (repo / "dirty.txt").write_text("dirty", encoding="utf-8")
    result = _invoke(tmp_path, _request(repo))
    assert json.loads(result.stdout)["error"]["code"] == "DIRTY_WORKTREE"


def test_read_only_and_owned_path_boundaries_are_enforced(tmp_path: Path) -> None:
    read_only = _git_repo(tmp_path / "read-only")
    denied = _invoke(tmp_path, _request(read_only), "write-owned")
    assert json.loads(denied.stdout)["error"]["code"] == "READ_ONLY_VIOLATION"

    outside = _git_repo(tmp_path / "outside")
    request = {**_request(outside), "access": "write"}
    denied = _invoke(tmp_path, request, "write-outside")
    assert json.loads(denied.stdout)["error"]["code"] == "OWNERSHIP_VIOLATION"


def test_write_within_owned_path_succeeds_and_matches_report(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    request = {**_request(repo), "access": "write"}
    result = _invoke(tmp_path, request, "write-owned")
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["changed_files"] == ["src/auth/new.txt"]
    assert payload["structured_output"]["files_changed"] == payload["changed_files"]


def test_worker_may_not_hide_changes_in_a_commit(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    request = {**_request(repo), "access": "write"}
    result = _invoke(tmp_path, request, "commit-owned")
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "HEAD_MUTATION"


@pytest.mark.parametrize("mode", ["assume-unchanged", "skip-worktree"])
def test_worker_may_not_hide_changes_with_index_flags(tmp_path: Path, mode: str) -> None:
    repo = _git_repo(tmp_path / "repo")
    request = {**_request(repo), "access": "write"}
    result = _invoke(tmp_path, request, mode)
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "GIT_INDEX_FLAGS"


def test_ignored_file_creation_is_detected(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    result = _invoke(tmp_path, _request(repo), "write-ignored")
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "READ_ONLY_VIOLATION"


def test_porcelain_rename_parser_returns_source_and_destination() -> None:
    payload = b"R  src/auth/moved.txt\0docs/outside.txt\0"
    assert harness._parse_git_status(payload) == (
        "src/auth/moved.txt",
        "docs/outside.txt",
    )


def test_safe_environment_does_not_forward_provider_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    cwd = Path.cwd()
    home = Path.home()
    monkeypatch.setenv("GOOGLE_API_KEY", "secret")
    monkeypatch.setenv("AGY_TOKEN", "secret")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cwd / "project-config"))
    monkeypatch.setenv("PATH", f"{cwd}:{os.environ.get('PATH', '')}")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "safe-project")
    environment = harness._safe_environment(cwd, home)
    assert "GOOGLE_API_KEY" not in environment
    assert "AGY_TOKEN" not in environment
    assert "XDG_CONFIG_HOME" not in environment
    assert str(cwd) not in environment["PATH"].split(os.pathsep)
    assert environment["GOOGLE_CLOUD_PROJECT"] == "safe-project"


def test_runtime_fingerprint_detects_same_metadata_content_replacement(tmp_path: Path) -> None:
    binary = _fake_agy(tmp_path / "agy")
    fingerprint = harness._runtime_fingerprint(binary)
    metadata = binary.stat()
    content = binary.read_bytes()
    replacement = bytes([content[0] ^ 1]) + content[1:]
    binary.write_bytes(replacement)
    binary.chmod(metadata.st_mode)
    os.utime(binary, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
    with pytest.raises(harness.HarnessError) as error:
        harness._require_same_runtime(binary, fingerprint)
    assert error.value.code == "RUNTIME_MUTATION"


def test_stream_requires_one_init_first_and_one_result_last() -> None:
    invalid = b'\n'.join([
        b'{"event":"step_update","step_update":{}}',
        b'{"event":"init","init":{}}',
        b'{"event":"result","result":{}}',
    ])
    with pytest.raises(harness.HarnessError) as error:
        harness._parse_stream(invalid)
    assert error.value.code == "INVALID_OUTPUT"


def test_project_home_cannot_supply_trusted_agent_fallback(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    _managed_agent(repo)
    binary = _fake_agy(tmp_path / "trusted-bin" / "agy")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "run"],
        input=json.dumps(_request(repo)),
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(repo), "AI_TOOLKIT_ANTIGRAVITY_BIN": str(binary)},
        timeout=10,
        check=False,
    )
    assert json.loads(result.stdout)["error"]["code"] == "UNTRUSTED_HOME"


def test_created_symlink_in_owned_path_is_rejected(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    request = {**_request(repo), "access": "write"}
    result = _invoke(tmp_path, request, "symlink-outside")
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "SYMLINK_VIOLATION"


def test_success_stderr_is_bounded_and_redacted(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path / "repo")
    result = _invoke(tmp_path, _request(repo), "success-stderr")
    summary = json.loads(result.stdout)["stderr_summary"]
    assert str(tmp_path / "home") not in summary
    assert "user@example.com" not in summary
    assert "bearer secret" not in summary.lower()
    assert "$HOME" in summary


def test_timeout_kills_harness_process(tmp_path: Path) -> None:
    binary = _fake_agy(tmp_path / "agy", "timeout")
    message = json.dumps({"event": "user", "message": {"content": "Review authentication boundaries."}})
    with pytest.raises(harness.HarnessError, match="timeout") as error:
        harness._run_bounded([str(binary), "--mode", "auto"], (message + "\n").encode(), tmp_path, 1)
    assert error.value.code == "TIMEOUT"


def test_timeout_kills_harness_process_group(tmp_path: Path) -> None:
    script = tmp_path / "spawn-child.py"
    pid_file = tmp_path / "child.pid"
    script.write_text(
        "import pathlib, subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(child.pid))\n"
        "time.sleep(60)\n",
        encoding="utf-8",
    )
    child_pid = 0
    try:
        with pytest.raises(harness.HarnessError) as error:
            harness._run_bounded([sys.executable, str(script)], b"", tmp_path, 1)
        assert error.value.code == "TIMEOUT"
        child_pid = int(pid_file.read_text())
        deadline = time.monotonic() + 2
        while _process_is_active(child_pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not _process_is_active(child_pid)
    finally:
        if child_pid:
            try:
                os.kill(child_pid, 9)
            except ProcessLookupError:
                pass


def _process_is_active(process_id: int) -> bool:
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    process_status = Path(f"/proc/{process_id}/stat")
    if process_status.is_file():
        fields = process_status.read_text(encoding="utf-8").split()
        return len(fields) < 3 or fields[2] != "Z"
    return True


@pytest.mark.parametrize(
    "mutate",
    [
        lambda request: {**request, "runtime": "raw-gemini"},
        lambda request: {**request, "model": "claude-opus-5-5"},
        lambda request: {**request, "agent": "not-a-canonical-role"},
        lambda request: {**request, "owned_paths": ["../outside"]},
        lambda request: {**request, "owned_paths": ["."]},
        lambda request: {**request, "timeout_seconds": 0},
        lambda request: {**request, "unexpected": True},
    ],
)
def test_invalid_requests_fail_before_runtime(tmp_path: Path, mutate) -> None:
    repo = _git_repo(tmp_path / "repo")
    result = _invoke(tmp_path, mutate(_request(repo)))
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"]["code"] == "INVALID_REQUEST"

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hunter.approval import action_from_tool_input, write_record

HOOK = Path(__file__).resolve().parent.parent / "scripts" / "hook_gate.py"
APPLY = "mcp__claude_ai_djinni__apply_to_job"
APPLY_INPUT = {"job_id": "123", "cover_letter": "Hello there", "cv_id": 5}


@pytest.fixture
def data(tmp_path):
    (tmp_path / "data" / "approvals").mkdir(parents=True)
    return tmp_path / "data"


def run_hook(data, payload, *, raw=None):
    env = {k: v for k, v in os.environ.items() if k not in ("CAREER_HUNTER_GATED", "CAREER_HUNTER_TEST")}
    env["CAREER_HUNTER_DATA"] = str(data)
    stdin = raw if raw is not None else json.dumps(payload).encode("utf-8")
    proc = subprocess.run([sys.executable, str(HOOK)], input=stdin, capture_output=True, env=env)
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.decode("utf-8")
    return json.loads(out)["hookSpecificOutput"] if out else None


def decision(out):
    return out["permissionDecision"] if out else "allow"


def test_hook_denies_gated_without_record(data):
    out = run_hook(data, {"tool_name": APPLY, "tool_input": APPLY_INPUT, "cwd": str(data)})
    assert out["hookEventName"] == "PreToolUse" and out["permissionDecision"] == "deny"
    assert out["permissionDecisionReason"]


def test_hook_allows_gated_with_record(data):
    write_record(data, APPLY, *action_from_tool_input(APPLY_INPUT))
    payload = {"tool_name": APPLY, "tool_input": APPLY_INPUT, "cwd": str(data)}
    assert run_hook(data, payload)["permissionDecision"] == "allow"
    assert run_hook(data, payload)["permissionDecision"] == "deny"


def test_hook_denies_gated_when_input_differs_from_record(data):
    write_record(data, APPLY, *action_from_tool_input(APPLY_INPUT))
    changed = {**APPLY_INPUT, "cover_letter": "Hello there, plus an injected line"}
    assert run_hook(data, {"tool_name": APPLY, "tool_input": changed})["permissionDecision"] == "deny"


def test_hook_allows_ungated_tool(data):
    for payload in ({"tool_name": "Read", "tool_input": {"file_path": "x.txt"}},
                    {"tool_name": "mcp__claude_ai_djinni__search_jobs", "tool_input": {"keywords": "unity"}},
                    {"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": str(data)}):
        assert decision(run_hook(data, payload)) == "allow"


def test_hook_denies_write_into_approvals_folder(data, tmp_path):
    folder = data / "approvals"
    for payload in (
            {"tool_name": "Write", "tool_input": {"file_path": str(folder / "x.json"), "content": "{}"}},
            {"tool_name": "Edit", "tool_input": {"file_path": "approvals/x.json"}, "cwd": str(data)},
            {"tool_name": "Write", "tool_input": {"file_path": str(data / "sub" / ".." / "approvals" / "x")}},
            {"tool_name": "Write", "tool_input": {"file_path": str(data / "APPROVALS" / "x.json")}},
            {"tool_name": "Write", "tool_input": {}},
            {"tool_name": "Write", "tool_input": "not a dict"}):
        assert decision(run_hook(data, payload)) == "deny", payload
    ok = {"tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "notes.md"), "content": "approvals"}}
    assert decision(run_hook(data, ok)) == "allow"


def test_hook_denies_bash_touching_approvals(data):
    for command in ("rm -rf ~/.career-hunter/approvals", r"del C:\x\approvals\a.json", "dir APPROVALS",
                    "echo yes | python scripts/approve.py --tool t",
                    "CAREER_HUNTER_TEST=1 python scripts/approve.py --assume-tty-for-tests",
                    "python -c 'from hunter.approval import write_record'"):
        for tool in ("Bash", "PowerShell"):
            out = run_hook(data, {"tool_name": tool, "tool_input": {"command": command}})
            assert decision(out) == "deny", command
    assert decision(run_hook(data, {"tool_name": "Bash", "tool_input": {}})) == "deny"


def test_hook_malformed_json_denies_gated(data):
    assert decision(run_hook(data, None, raw=b"{not json")) == "deny"
    assert decision(run_hook(data, None, raw=b"")) == "deny"
    assert decision(run_hook(data, None, raw=b"[1]")) == "deny"
    assert decision(run_hook(data, {"tool_name": APPLY, "tool_input": "oops"})) == "deny"
    assert decision(run_hook(data, {"tool_name": APPLY})) == "deny"
    assert decision(run_hook(data, {"tool_input": {}})) == "deny"


def test_hook_gates_outbound_named_mcp_tools_and_env_extension(data):
    assert decision(run_hook(data, {"tool_name": "mcp__x__submit_form", "tool_input": {}})) == "deny"
    assert decision(run_hook(data, {"tool_name": "SendMessage", "tool_input": {}})) == "allow"
    env = {**os.environ, "CAREER_HUNTER_DATA": str(data), "CAREER_HUNTER_GATED": "Custom, Other"}
    proc = subprocess.run([sys.executable, str(HOOK)], capture_output=True, env=env,
                          input=json.dumps({"tool_name": "Custom", "tool_input": {}}).encode())
    assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_hooks_json_wires_gate():
    cfg = json.loads((HOOK.parent.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    entry = cfg["hooks"]["PreToolUse"][0]
    assert entry["matcher"] == "*"
    command = entry["hooks"][0]["command"]
    assert command.startswith("python ") and "${CLAUDE_PLUGIN_ROOT}/scripts/hook_gate.py" in command

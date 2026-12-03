import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.approval import action_from_tool_input, check_and_consume  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402

GATED_TOOLS = frozenset({
    "mcp__claude_ai_djinni__apply_to_job",
    "mcp__claude_ai_djinni__reply_in_conversation",
    "mcp__claude_ai_djinni__upload_cv",
    "mcp__claude_ai_Gmail__send_message",
    "mcp__claude_ai_Gmail__reply",
    "mcp__claude_ai_Gmail__forward",
})
OUTBOUND_NAME = re.compile(r"apply|send|submit|upload", re.IGNORECASE)
FILE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
PATH_KEYS = ("file_path", "notebook_path", "path")
SHELL_TOKENS = ("approvals", "approve.py", "career_hunter_test", "hunter.approval", "hunter/approval")


def _is_gated(tool: str, env) -> bool:
    extra = {n.strip() for n in env.get("CAREER_HUNTER_GATED", "").split(",") if n.strip()}
    return tool in GATED_TOOLS or tool in extra or (tool.startswith("mcp__") and bool(OUTBOUND_NAME.search(tool)))


def _touches_approvals(tool: str, tool_input: dict, cwd: str, env) -> bool:
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return True
        text = command.lower().replace("\\", "/")
        return any(t in text for t in SHELL_TOKENS)
    paths = [tool_input[k] for k in PATH_KEYS if k in tool_input]
    if not paths or not all(isinstance(p, str) and p for p in paths):
        return True
    protected = (resolve_data_dir(env) / "approvals").resolve()
    for p in paths:
        path = Path(p)
        if not path.is_absolute():
            path = Path(cwd) / path
        if any(part.lower() == "approvals" for part in path.parts):
            return True
        if path.resolve().is_relative_to(protected):
            return True
    return False


def decide(raw: bytes, env=None, now: float | None = None) -> dict | None:
    env = os.environ if env is None else env
    try:
        event = json.loads(raw.decode("utf-8"))
        tool = event["tool_name"]
        tool_input = event.get("tool_input", {})
        cwd = event.get("cwd") or os.getcwd()
        if not isinstance(tool, str) or not tool or not isinstance(cwd, str):
            return _deny("malformed hook input")
        if tool in FILE_TOOLS or tool in SHELL_TOOLS:
            if not isinstance(tool_input, dict) or _touches_approvals(tool, tool_input, cwd, env):
                return _deny("the approvals folder and approval tooling are owner-only")
            return None
        if not _is_gated(tool, env):
            return None
        if not isinstance(tool_input, dict):
            return _deny("malformed tool_input for a gated tool")
        recipient, attachments, content = action_from_tool_input(tool_input)
        ok, reason = check_and_consume(resolve_data_dir(env), tool, recipient, attachments, content, now=now)
        if ok:
            return _decision("allow", reason)
        return _deny(f"{reason}. The owner must run scripts/approve.py in a terminal for this exact action.")
    except Exception as e:  # fail closed on anything unexpected
        return _deny(f"gate error ({type(e).__name__}); denied")


def _decision(kind: str, reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind,
                                   "permissionDecisionReason": reason}}


def _deny(reason: str) -> dict:
    return _decision("deny", reason)


def main() -> int:
    try:
        raw = sys.stdin.buffer.read()
    except Exception:
        raw = b""
    result = decide(raw)
    if result is not None:
        sys.stdout.write(json.dumps(result))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

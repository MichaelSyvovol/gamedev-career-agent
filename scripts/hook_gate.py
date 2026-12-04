import fnmatch
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

GATED_TOOLS = frozenset({
    "mcp__claude_ai_djinni__apply_to_job",
    "mcp__claude_ai_djinni__reply_in_conversation",
    "mcp__claude_ai_djinni__upload_cv",
    "mcp__claude_ai_djinni__update_profile",
    "mcp__claude_ai_djinni__create_subscription",
    "mcp__claude_ai_djinni__update_subscription",
    "mcp__claude_ai_djinni__delete_subscription",
    "mcp__claude_ai_djinni__archive_conversation",
    "mcp__djinni__apply_to_job",
    "mcp__djinni__reply_in_conversation",
    "mcp__djinni__upload_cv",
    "mcp__djinni__update_profile",
    "mcp__djinni__create_subscription",
    "mcp__djinni__update_subscription",
    "mcp__djinni__delete_subscription",
    "mcp__djinni__archive_conversation",
    "mcp__claude_ai_Gmail__send_message",
    "mcp__claude_ai_Gmail__reply",
    "mcp__claude_ai_Gmail__forward",
    "mcp__claude_ai_Upwork__upwork__manage_proposals",
    "mcp__claude_ai_Upwork__upwork__respond_to_offer",
    "mcp__claude_ai_Upwork__upwork__send_message",
    "mcp__claude_ai_Upwork__upwork__submit_milestones",
    "mcp__claude_ai_Google_Calendar__create_event",
    "mcp__claude_ai_Google_Calendar__update_event",
    "mcp__claude_ai_Google_Drive__share_file",
    "mcp__claude_ai_Google_Drive__update_file",
    "mcp__claude_ai_Google_Drive__copy_file",
    "mcp__claude_ai_Google_Drive__create_file",
    "mcp__ide__executeCode",
})
DRAFT_TOOL = re.compile(r"mcp__[\w-]*gmail[\w-]*__(?:create|update)_draft", re.IGNORECASE)
OUTBOUND_NAME = re.compile(r"apply|send|submit|upload|share|forward|invite", re.IGNORECASE)
# Ask (not approval) only as the leading word of the action name, so read tools such as list_comments stay silent.
OUTBOUND_LEAD = re.compile(r"(?:reply|post|publish|comment|respond|propos(?:e|al)|accept|rsvp)(?![a-z])", re.IGNORECASE)
# Owner-facing: Telegram replies go only to the owner's allowlisted chat; artifacts start private to the owner.
OWNER_FACING_SERVERS = ("mcp__plugin_telegram_telegram__", "mcp__claude-artifacts__")
_FLAGS = r"(?:\s+-\S+(?:\s+[^\s-]\S*)?)*?"
OUTBOUND_SHELL = re.compile(
    r"(?<![\w.-])(?:curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm|ssh|scp|sftp|rclone|socat|rsync"
    r"|aria2c|sendmail|bitsadmin|send-mailmessage|start-bitstransfer|certutil(?=[^\n;&|]*-urlcache)"
    rf"|git{_FLAGS}\s+(?:push|send-email)|gh{_FLAGS}\s+(?:api|pr|issue|release|gist))(?:\.exe)?(?![\w.-])"
    r"|(?:^|[|;&\n])\s*(?:nc|ncat|ftp|tftp|telnet)(?:\.exe)?(?![\w.-])",  # common words: command position only
    re.IGNORECASE)
INLINE_RUNTIME = re.compile(
    r"(?<![\w.-])(?:python[0-9.]*|py|node|ruby|perl|pwsh|powershell)(?:\.exe)?(?:\s+-[\w.]+)*?\s+-(?:[a-z]*[cei]|command)?(?=\s)",
    re.IGNORECASE)
NET_WORDS = re.compile(r"urllib|http\.client|requests|socket|smtplib|fetch\(|net\.webclient|net/http|invoke-webrequest"
                       r"|invoke-restmethod|\biwr\b|\birm\b", re.IGNORECASE)
BROWSER_PREFIXES = ("mcp__claude-in-chrome__", "mcp__plugin_browser-use", "mcp__plugin_chrome-devtools", "mcp__puppeteer__",
                    "mcp__chrome-devtools__", "mcp__browser-use__", "mcp__playwright__")
BROWSER_ACTION = re.compile(
    r"computer|exec|run_code|evaluate|type|fill|select|click|press_key|form_input|javascript|drag|drop", re.IGNORECASE)
FILE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
PATH_KEYS = ("file_path", "notebook_path", "path")
GATE_LOG = "gate-log.jsonl"
OPTIN_FILE = "browse-optin.json"
SHELL_TOKENS = ("approvals", "approve.py", "career_hunter_test", "hunter.approval", "hunter/approval")
PROTECTED_SHELL_TOKENS = ("hook_gate", "hooks.json", "gate-log")
PROTECTED_SHELL_WRITE = re.compile(
    r"\.claude[\w-]*/(?:settings|hooks|[^/\s]*[*?\[{])|\.claude[\w-]*/?(?=[\s\"']|$)")
SHELL_MUTATION = re.compile(
    r">|\b(rm|del|mv|move|cp|copy|tee|ni|si|sc|ln|chmod|patch|truncate|rename|install|tar|unzip|expand-archive)\b|"
    r"sed\s+-i|set-content|add-content|out-file|remove-item|new-item|move-item|copy-item|rename-item|open\(|write|"
    r"git\s+(checkout|apply|restore)", re.IGNORECASE)
OWN_SCRIPTS = ("pipeline", "tracker", "queries", "plaintext", "setup_profile", "doctor", "factcheck", "render", "voice", "research", "telegram_import", "pdf", "browse_budget", "store", "board", "accounts", "telegram_jobs_import", "linkedin_import", "gmail_alerts", "watchlist", "market", "backfill")
UNSAFE_ARG_CHARS = re.compile(r"[;&|`$()<>%^\r\n]")


def _hunter():
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    from hunter import approval, datadir
    return approval, datadir


def _is_gated(tool: str, env) -> bool:
    extra = {n.strip() for n in env.get("CAREER_HUNTER_GATED", "").split(",") if n.strip()}
    return tool in GATED_TOOLS or tool in extra or (tool.startswith("mcp__") and bool(OUTBOUND_NAME.search(tool)))


def _is_browser_submit(tool: str) -> bool:
    low = tool.lower()
    browser = (low.startswith("mcp__") and "playwright" in low) or low.startswith(BROWSER_PREFIXES)
    return browser and bool(BROWSER_ACTION.search(low.rsplit("__", 1)[-1]))


def _plugin_root(env) -> Path:
    override = env.get("CLAUDE_PLUGIN_ROOT")
    return Path(override) if override else Path(__file__).resolve().parents[1]


def _homes(env) -> list[Path]:
    homes = [Path.home()]
    homes += [Path(h) for h in (env.get("USERPROFILE"), env.get("HOME")) if h]
    return homes


def _norm(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def _under(path: Path, base: Path) -> bool:
    p, b = _norm(path), _norm(base)
    return p == b or p.startswith(b.rstrip(os.sep) + os.sep)


def _bare(part: str) -> str:
    return part.split(":", 1)[0].lower()  # drops an NTFS ":stream" suffix


def _protected_path(path: Path, env) -> bool:
    return _protected_one(path, env) or _protected_one(path.resolve(), env)


def _protected_one(path: Path, env) -> bool:
    name = _bare(path.name)
    if _under(path, _plugin_root(env)) or name in (GATE_LOG, OPTIN_FILE):
        return True
    for home in _homes(env):
        for folder in (".claude", ".claude-personal"):
            base = home / folder
            if _under(path, base / "hooks"):
                return True
            if _norm(path.parent) == _norm(base) and fnmatch.fnmatch(name, "settings*.json"):
                return True
            if _under(path, base / "plugins") and (
                    name in ("hooks.json", "hook_gate.py") or any(p.lower() == "hooks" for p in path.parts)):
                return True
    parts = [_bare(p) for p in path.parts]
    return any(p in (".claude", ".claude-personal") and i + 1 < len(parts)
               and (parts[i + 1] == "hooks" or fnmatch.fnmatch(parts[i + 1], "settings*.json"))
               for i, p in enumerate(parts))


def _shell_text(command: str) -> str:
    return command.lower().replace("\\", "/")


def _is_own_script(command, env) -> bool:
    if not isinstance(command, str) or "\n" in command or "\r" in command:
        return False
    text = _shell_text(command)
    root = _shell_text(str(_plugin_root(env))).rstrip("/")
    names = "|".join(OWN_SCRIPTS)
    m = re.fullmatch(rf"[ \t]*(?:python(?:3(?:\.\d+)?)?|py -3(?:\.\d+)?)[ \t]+([\"']?){re.escape(root)}/scripts/({names})\.py\1"
                     r"(?:[ \t]+(.*))?", text)
    if not m or (not m.group(1) and re.search(r"\s", root)):
        return False
    args = m.group(3) or ""
    if UNSAFE_ARG_CHARS.search(args) or root in args or re.search(r"(?:^|[\s/\"'=])\.\.(?:[/\s\"']|$)", args):
        return False
    return not (any(t in args for t in SHELL_TOKENS + PROTECTED_SHELL_TOKENS + (OPTIN_FILE,))
                or PROTECTED_SHELL_WRITE.search(args))


def _flatten(text: str) -> str:
    """Undo quote splitting and collapse //, /./ and dir/../ so path checks see the target."""
    text = re.sub(r"/(?:\.?/)+", "/", re.sub(r"[\"'`]", "", text))
    while True:
        new = re.sub(r"(?<![^/\s])(?!\.\./)[^/\s]+/\.\./", "", text)
        if new == text:
            return text
        text = new


def _mutates(text: str) -> bool:
    return bool(SHELL_MUTATION.search(text) or INLINE_RUNTIME.search(text))


def _names_protected_shell(text: str, cwd: str, env) -> bool:
    if any(t in text for t in PROTECTED_SHELL_TOKENS):
        return True
    if not _mutates(text):
        return False
    root = _shell_text(str(_plugin_root(env))).rstrip("/")
    return (root in text or "claude_plugin_root" in text or OPTIN_FILE in text
            or bool(PROTECTED_SHELL_WRITE.search(_flatten(text))) or _under(Path(cwd), _plugin_root(env)))


def _touches_protected(tool: str, tool_input: dict, cwd: str, env, datadir) -> bool:
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return True
        if _is_own_script(command, env):
            return False
        text = _shell_text(command)
        return any(t in text for t in SHELL_TOKENS) or _names_protected_shell(text, cwd, env)
    paths = [tool_input[k] for k in PATH_KEYS if k in tool_input]
    if not paths or not all(isinstance(p, str) and p for p in paths):
        return True
    protected = (datadir.resolve_data_dir(env) / "approvals").resolve()
    for p in paths:
        path = Path(p)
        if path.drive and not path.root:  # "C:x" resolves against a per-drive cwd the hook cannot see
            return True
        if not path.is_absolute():
            path = Path(cwd) / path
        if any(part.lower() == "approvals" for part in path.parts):
            return True
        if path.resolve().is_relative_to(protected) or _protected_path(path, env):
            return True
    return False


def _evaluate(raw: bytes, env, now):
    """Return (result, tool, tool_input, pass_note); pass_note marks a logged passthrough (no decision returned)."""
    approval, datadir = _hunter()
    try:
        event = json.loads(raw.decode("utf-8"))
        tool = event["tool_name"]
        tool_input = event.get("tool_input", {})
        cwd = event.get("cwd") or os.getcwd()
    except (ValueError, KeyError, TypeError, AttributeError):
        return _deny("malformed hook input"), None, None, None
    if not isinstance(tool, str) or not tool or not isinstance(cwd, str):
        return _deny("malformed hook input"), None, None, None
    if tool in FILE_TOOLS or tool in SHELL_TOOLS:
        if not isinstance(tool_input, dict) or _touches_protected(tool, tool_input, cwd, env, datadir):
            return (_deny("the approvals folder, approval tooling, plugin files and Claude settings are owner-only"),
                    tool, tool_input, None)
        if tool in SHELL_TOOLS and _is_own_script(tool_input.get("command"), env):
            return None, tool, tool_input, "plugin script run by its exact installed path"
        if tool in SHELL_TOOLS and _outbound_shell(str(tool_input.get("command", ""))):
            return (_decision("ask", "this command can send data off this machine; the owner must confirm it"),
                    tool, tool_input, None)
        return None, tool, tool_input, None
    if _is_gated(tool, env):  # before the ask-only branches, so a gated tool always needs an approval
        return _gated(approval, datadir, tool, tool_input, env, now), tool, tool_input, None
    if _is_browser_submit(tool):
        return (_decision("ask", "browser click, typing, script and form tools can submit; the owner must confirm each call"),
                tool, tool_input, None)
    if DRAFT_TOOL.fullmatch(tool):
        return (_decision("ask", "creating an email draft puts text in the owner's mailbox; the owner must confirm"),
                tool, tool_input, None)
    if (tool.startswith("mcp__") and not tool.startswith(OWNER_FACING_SERVERS)
            and OUTBOUND_LEAD.match(tool.rsplit("__", 1)[-1])):
        return (_decision("ask", "this tool can reply, post or publish to other people; the owner must confirm it"),
                tool, tool_input, None)
    return None, tool, tool_input, None


def _outbound_shell(command: str) -> bool:
    return bool(OUTBOUND_SHELL.search(command) or INLINE_RUNTIME.search(command) and NET_WORDS.search(command))


def _gated(approval, datadir, tool: str, tool_input, env, now) -> dict:
    if not isinstance(tool_input, dict):
        return _deny("malformed tool_input for a gated tool")
    root = datadir.resolve_data_dir(env)
    hit = approval.board_job_for_call(root, tool, tool_input)
    if hit:
        return _decision("ask", f"job {hit[0]}: {hit[1]} match the board-approved drafts; "
                                "the owner must confirm the action in the prompt.")
    recipient, attachments, content = approval.action_from_tool_input(tool_input)
    ok, reason = approval.check_and_consume(root, tool, recipient, attachments, content,
                                            now=now, fields=tool_input)
    if ok:
        return _decision("ask", f"{reason}. Approval record consumed; confirm this exact action in the prompt.")
    return _deny(f"{reason}. The owner must run scripts/approve.py in a terminal for this exact action.")


def _log(raw: bytes, env, now, result, tool, tool_input, pass_note) -> None:
    try:
        approval, datadir = _hunter()
        if result is not None:
            out = result["hookSpecificOutput"]
            kind, reason = out["permissionDecision"], out["permissionDecisionReason"]
        elif pass_note:
            kind, reason = "passthrough", pass_note
        else:
            return
        try:
            digest = approval.action_hash(tool, *approval.action_from_tool_input(tool_input), fields=tool_input)
        except Exception:
            digest = hashlib.sha256(raw).hexdigest()
        stamp = datetime.fromtimestamp(time.time() if now is None else now, timezone.utc).isoformat(timespec="seconds")
        root = datadir.resolve_data_dir(env)
        root.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"ts": stamp, "tool": tool or "(unparsed)", "decision": kind, "hash": digest,
                           "reason": reason}, ensure_ascii=False)
        fd = os.open(root / GATE_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            os.write(fd, (line + "\n").encode("utf-8"))  # one write per line, so parallel hooks do not interleave
        finally:
            os.close(fd)
    except Exception:  # a logging failure must never change the decision
        pass


def _decide(raw: bytes, env, now):
    result, tool, tool_input, pass_note = _evaluate(raw, env, now)
    _log(raw, env, now, result, tool, tool_input, pass_note)
    return result


def decide(raw: bytes, env=None, now: float | None = None) -> dict | None:
    env = os.environ if env is None else env
    try:
        return _decide(raw, env, now)
    except Exception as e:  # fail closed on anything unexpected
        return _deny(f"gate error ({type(e).__name__}); denied")


def _decision(kind: str, reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind,
                                   "permissionDecisionReason": reason}}


def _deny(reason: str) -> dict:
    return _decision("deny", reason)


def main() -> int:
    try:
        try:
            raw = sys.stdin.buffer.read()
        except Exception:
            raw = b""
        result = _decide(raw, os.environ, None)
    except BaseException as e:  # a crashed gate must block, not silently pass
        reason = f"gate crashed ({type(e).__name__}); denied"
        sys.stdout.write(json.dumps(_deny(reason)))
        sys.stdout.flush()
        print(reason, file=sys.stderr)
        return 2
    if result is not None:
        sys.stdout.write(json.dumps(result))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

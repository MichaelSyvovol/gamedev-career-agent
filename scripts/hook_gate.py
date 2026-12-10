import contextlib
import fnmatch
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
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
    "mcp__claude_ai_Gmail__reply_all",
    "mcp__claude_ai_Gmail__forward",
    "mcp__claude_ai_Upwork__upwork__manage_proposals",
    "mcp__claude_ai_Upwork__upwork__respond_to_offer",
    "mcp__claude_ai_Upwork__upwork__send_message",
    "mcp__claude_ai_Upwork__upwork__submit_milestones",
    "mcp__claude_ai_Google_Calendar__update_event",
    "mcp__claude_ai_Google_Drive__share_file",
    "mcp__ide__executeCode",
})
MARK_READ_TOOL = re.compile(r"mcp__[\w-]*djinni[\w-]*__get_conversation", re.IGNORECASE)
DRAFT_TOOL = re.compile(r"mcp__[\w-]*gmail[\w-]*__(?:create|update)_draft", re.IGNORECASE)
# The same djinni and Gmail outbound tools under any server name.
GATED_PATTERN = re.compile(
    r"mcp__[\w-]*djinni[\w-]*__(?:apply_to_job|reply_in_conversation|upload_cv|update_profile|create_subscription"
    r"|update_subscription|delete_subscription|archive_conversation)|mcp__[\w-]*gmail[\w-]*__(?:send_message|reply(?:_all)?|forward)",
    re.IGNORECASE)
# Words of an MCP action name (after a server-name prefix, split on "_" and other separators). Any word counts, unless
# the first word is a read verb (get_upload_status, list_shared_drives, get_file_permissions stay silent).
# OUTBOUND_NAME needs an approval; OUTBOUND_LEAD only asks.
READ_VERBS = frozenset({"get", "list", "search", "read", "find", "download", "fetch", "query", "view", "describe"})
OUTBOUND_NAME = frozenset({"apply", "send", "submit", "upload", "share", "forward", "invite", "boost", "profile",
                           "permission", "permissions"})
OUTBOUND_LEAD = frozenset({"reply", "post", "publish", "comment", "respond", "propose", "proposal", "proposals", "accept",
                           "rsvp", "update", "append", "clear", "insert", "copy", "create", "delete", "edit", "write",
                           "set", "add", "remove", "modify", "patch", "put", "move", "rename", "trash", "archive",
                           "manage", "confirm", "save"})
# Owner-facing: Telegram replies go only to the owner's allowlisted chat; artifacts start private to the owner.
OWNER_FACING_SERVERS = ("mcp__plugin_telegram_telegram__", "mcp__claude-artifacts__")
_FLAGS = r"(?:\s+-[\w.-]+(?:[ \t=]+[^\s-]\S*)?)*?"
_GH_WRITE = (r"pr\s+(?:create|merge|comment|review|edit|close|reopen|ready)|issue\s+(?:create|comment|edit|close|reopen"
             r"|delete|transfer)|release\s+(?:create|upload|edit|delete)|gist\s+(?:create|edit|delete)"
             r"|repo\s+(?:create|delete|edit|fork|rename|archive)"
             r"|api\b(?=[^\n;&|]*\s(?:-x\s*(?:post|put|patch|delete)|--method[\s=]+(?:post|put|patch|delete)|-f\b"
             r"|--field|--raw-field|--input))")
_CMD_POS = r"(?:^|[|;&\n(`{]|\$\()\s*(?:(?:sudo|xargs|env|exec|nohup|time|command|stdbuf)\s+(?:-\S+\s+)*|\w+=\S*\s+)*"
OUTBOUND_SHELL = re.compile(
    r"(?<![\w.-])(?:curl|wget|invoke-webrequest|iwr|invoke-restmethod|irm|ssh|scp|sftp|rclone|socat|aria2c|sendmail"
    r"|bitsadmin|send-mailmessage|start-bitstransfer|certutil(?=[^\n;&|]*-urlcache)"
    r"|rsync(?=[^\n;&|]*(?:\s[^\s:/-][^\s:/]+:|rsync://))"  # only with a remote host
    rf"|git{_FLAGS}\s+(?:push|send-email)|gh{_FLAGS}\s+(?:{_GH_WRITE}))(?:\.exe)?(?![\w.-])"
    rf"|{_CMD_POS}(?:nc|ncat|ftp|tftp|telnet)(?:\.exe)?(?![\w.-])",  # common words: command position only
    re.IGNORECASE)
INLINE_RUNTIME = re.compile(
    rf"(?<![\w.-])(?:(?:python[0-9.]*|py|node|ruby|perl)(?:\.exe)?{_FLAGS}\s+-(?:-eval|-print|[a-z]*[ceip])?"
    rf"|(?:pwsh|powershell)(?:\.exe)?{_FLAGS}\s+-(?:c(?:ommand)?|e(?:c|n\w*)?))(?=[\s\"']|$)", re.IGNORECASE)
ENCODED_SHELL = re.compile(rf"(?<![\w.-])(?:pwsh|powershell)(?:\.exe)?{_FLAGS}\s+-e(?:c|n\w*)?(?=\s|$)", re.IGNORECASE)
NET_WORDS = re.compile(r"urllib|urlopen|http\.client|https?\.(?:get|request)|\bhttps?\b|requests|socket|smtplib|httpx"
                       r"|aiohttp|fetch\(|webclient|httpclient|tcpclient|uploadstring|uploadfile|net/http"
                       r"|invoke-webrequest|invoke-restmethod|\biwr\b|\birm\b", re.IGNORECASE)
# Every operating-system scheduler change. No left boundary on the names, so cmd's "/cschtasks" and module-qualified
# "ScheduledTasks\Register-ScheduledTask" still match; CIM classes and the COM object cover the cmdlet-free routes.
SCHEDULER_SHELL = re.compile(
    r"(?:schtasks|(?:register|unregister|set|enable|disable)-scheduled(?:task|job)|(?:add|set|enable|disable|remove)-jobtrigger"
    r"|crontab|launchctl|systemd-run)(?:\.exe)?(?![\w.-])"
    r"|(?<![\w.-])systemctl(?=[^\n;&|]*\s--user\b)[^\n;&|]*?\s(?:enable|disable|start|stop|daemon-reload)(?![\w-])"
    r"|(?:msft|ps)_scheduledtask\b|schedule\.service\b"
    rf"|{_CMD_POS}at(?:\.exe)?\s", re.IGNORECASE)
# The PowerShell tool without an inline runtime: only web cmdlets and .NET network classes, not words like https.
PS_NET = re.compile(r"invoke-webrequest|invoke-restmethod|\biwr\b|\birm\b|webclient|httpclient|webrequest|net\.sockets"
                    r"|tcpclient|udpclient|start-bitstransfer|send-mailmessage", re.IGNORECASE)
BROWSER_PREFIXES = ("mcp__claude-in-chrome__", "mcp__plugin_browser-use", "mcp__plugin_chrome-devtools", "mcp__puppeteer__", "mcp__plugin_puppeteer",
                    "mcp__chrome-devtools__", "mcp__browser-use__", "mcp__playwright__")
BROWSER_ACTION = re.compile(
    r"computer|exec|run_code|evaluate|type|fill|select|click|press_key|form_input|javascript|drag|drop|batch|dialog"
    r"|close_page|browser_close|browser_tabs|switch_browser", re.IGNORECASE)
SCRIPT_URL = re.compile(r"(?:javascript|data):", re.IGNORECASE)
FILE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
SHELL_TOOLS = frozenset({"Bash", "PowerShell"})
PATH_KEYS = ("file_path", "notebook_path", "path")
GATE_LOG = "gate-log.jsonl"
OPTIN_FILE = "browse-optin.json"
STATE_FILE = "browse-state.json"
BROWSE_LOG = "browse-log.jsonl"
READ_TTL_S = 900
EXEC_TOKENS = ("approve.py", "career_hunter_test", "hunter.approval", "hunter/approval.py",  # denied in any command
               "import approval", "applied_hook", "confirm_applied", "_to_applied", "owner_move",
               "tracker.revert", "apply_moves")
WRITE_TOKENS = ("approvals", "hook_gate", "hooks.json", "gate-log", OPTIN_FILE, STATE_FILE, BROWSE_LOG, "plugins/cache",
                "claude_plugin_root")
GLOB_NAMES = ("approvals", OPTIN_FILE, STATE_FILE, BROWSE_LOG, GATE_LOG, "hook_gate.py", "hooks.json", "hooks", ".claude",
              ".claude-personal", "settings.json")
PROTECTED_SHELL_WRITE = re.compile(
    r"\.claude[\w-]*/(?:settings|hooks|plugins|[^/\s]*[*?\[{])|\.claude[\w-]*/?(?=[\s\"']|$)")
# Not writes: fd duplication (2>&1, >&2) and redirects to the null device.
BENIGN_REDIRECT = re.compile(r"\d*>>?\s*&\s*\d+|\d*>>?\s*(?:/dev/null|nul|\$null)(?![\w./-])", re.IGNORECASE)
_Q = r"\"(?:[^\"\\]|\\.)*\"|'[^']*'"
GIT_COMMIT = re.compile(rf"\bgit\b(?:[^\n;&|\"']|{_Q})*?\bcommit\b(?:[^\n;&|\"']|{_Q})*", re.IGNORECASE)
COMMIT_MESSAGE = re.compile(rf"(\s(?:-m|--message)(?:=|\s+))({_Q})", re.IGNORECASE)
COMMIT_HEREDOC = re.compile(r"(\bgit\b[^\n]*\bcommit\b[^\n]*<<-?\s*(['\"])(\w+)\2[^\n]*\n).*?\n(\3[ \t]*(?:\n|$))",
                            re.IGNORECASE | re.DOTALL)
SHELL_MUTATION = re.compile(
    r">|\b(rm|del|mv|move|cp|copy|tee|ni|si|sc|ln|chmod|patch|truncate|rename|install|tar|unzip|expand-archive|ren"
    r"|erase|unlink|shred|clear-content|clc)\b|\bdd\b[^\n;&|]*\bof=|[.:]delete\(|"
    r"sed\s+-i|set-content|add-content|out-file|remove-item|new-item|move-item|copy-item|rename-item|open\(|write|"
    r"git\s+(checkout|apply|restore)", re.IGNORECASE)
OWN_SCRIPTS = ("pipeline", "tracker", "queries", "plaintext", "setup_profile", "doctor", "factcheck", "render", "voice", "research", "telegram_import", "pdf", "browse_budget", "store", "board", "accounts", "telegram_jobs_import", "linkedin_import", "gmail_alerts", "watchlist", "market", "backfill", "cv_template", "settings", "routines", "followup", "summary")
# Owner-only subcommands: the owner runs them in a separate terminal, so no tool call may run them.
OWNER_ONLY_CLI = re.compile(r"\bbrowse_budget(?:\.py)?\b[^\n;&|]*\soptin(?![\w.-])"
                            r"|\bsettings(?:\.py)?\b[^\n;&|]*\sset-chat(?![\w.-])")
UNSAFE_ARG_CHARS = re.compile(r"[;&|`$()<>%^\r\n]")
# Claude Code reads these under ~/.claude*/ (CLAUDE.md, agents, skills, commands, channel access, hooks, settings).
HOME_CLAUDE_NAMES = ("claude.md", "agents", "skills", "commands", "channels", "hooks", "rules", "output-styles", "plugins")
# Files in the data folder that would configure a session started there, the routine runner's own folder, and the
# validated settings (changed only through settings.py and board.py pull).
DATA_PROTECTED = (".claude", ".mcp.json", "claude.md", "routines", "settings.json")
DATA_FLAGS = ("--root", "--data-dir")  # headless: the data folder is fixed by the runner
URL_ARG = re.compile(r"[a-z][a-z0-9+.-]*://", re.IGNORECASE)
WEB_URL_ARG = re.compile(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:[/?#][A-Za-z0-9._~:/?#=&+@,%-]*)?")
HEADLESS_ENV = "CAREER_HUNTER_HEADLESS"
# Own-script arguments are an allowlist: a plain token, or one fully quoted token that may also hold spaces.
PLAIN_ARG = re.compile(r"[A-Za-z0-9._:/=+@,-]+")
PLAIN_QUOTED_ARG = re.compile(r"[A-Za-z0-9._:/=+@, -]+")
ARG_TOKEN = re.compile(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+""")
DEVICE_PREFIX = re.compile(r"(?:[\\/]{2}[?.]|[\\/]\?\?)[\\/](unc[\\/])?", re.IGNORECASE)  # \\?\ \\.\ \??\
CONSENT_URL = re.compile(r"https?://([A-Za-z0-9.-]+)(?::[0-9]{1,5})?(?:[/?#]|$)", re.IGNORECASE)


def _hunter():
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    from hunter import approval, datadir
    return approval, datadir


def _action(tool: str) -> str:
    """The tool's action name, without a leading copy of the server name (mcp__slack__slack_post -> post)."""
    parts = tool.lower().split("__")
    action, server = parts[-1], parts[1] if len(parts) > 2 else ""
    for name in (server, server.rsplit("_", 1)[-1]):
        if name and action.startswith(name + "_"):
            return action[len(name) + 1:]
    return action


def _mcp_verb(tool: str, verbs) -> bool:
    if not tool.startswith("mcp__") or tool.startswith(OWNER_FACING_SERVERS):
        return False
    if verbs is OUTBOUND_LEAD and _is_browser(tool):
        return False  # browser actions ask by their own rule; tab and page creation is navigation, checked for consent
    words = [w for w in re.split(r"[^a-z0-9]+", _action(tool)) if w]
    return bool(words) and words[0] not in READ_VERBS and any(w in verbs for w in words)


def _is_gated(tool: str, env) -> bool:
    extra = {n.strip() for n in env.get("CAREER_HUNTER_GATED", "").split(",") if n.strip()}
    return (tool in GATED_TOOLS or tool in extra or bool(GATED_PATTERN.fullmatch(tool))
            or _mcp_verb(tool, OUTBOUND_NAME)
            or _is_browser(tool) and "upload" in tool.lower().rsplit("__", 1)[-1])  # a browser upload can send the CV


INVITE_KEYS = frozenset({"attendees", "attendeeemails", "guests", "invitees"})


def _invites(tool: str, tool_input) -> bool:
    """An MCP call that names people to invite: the calendar then emails them, so it needs an approval."""
    return (tool.startswith("mcp__") and not tool.startswith(OWNER_FACING_SERVERS) and isinstance(tool_input, dict)
            and any(str(k).lower() in INVITE_KEYS and v not in (None, "", [], {}) for k, v in tool_input.items()))


def _is_browser(tool: str) -> bool:
    low = tool.lower()
    return (low.startswith("mcp__") and "playwright" in low) or low.startswith(BROWSER_PREFIXES)


def _is_browser_submit(tool: str) -> bool:
    return _is_browser(tool) and bool(BROWSER_ACTION.search(tool.lower().rsplit("__", 1)[-1]))


# Exact server names (the third part of mcp__<server>__<action>) whose calls can be an application's final Submit.
BROWSER_SERVERS = frozenset({"claude-in-chrome", "playwright", "plugin_playwright_playwright", "puppeteer",
                             "chrome-devtools", "plugin_chrome-devtools-mcp_chrome-devtools", "browser-use",
                             "plugin_browser-use_browser-use", "plugin_puppeteer_puppeteer"})
COMPUTER_CLICKS = ("left_click", "double_click", "triple_click")
# Browser actions that load the address in their `url` key; only these reserve a page load and bind page reads.
NAVIGATION_ACTIONS = ("__navigate", "__tabs_create_mcp", "__new_page", "__navigate_page", "__browser_navigate",
                      "__puppeteer_navigate")
OUTPUT_FILE_KEYS = frozenset({"filepath", "filename", "path", "outputpath", "savepath", "file_path", "outputfile",
                              "downloadpath"})


def _output_paths(obj, named: bool = False):
    """Non-empty strings under keys that name an output file, at any depth below such a key."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _output_paths(v, named or str(k).lower() in OUTPUT_FILE_KEYS)
    elif isinstance(obj, list):
        for v in obj:
            yield from _output_paths(v, named)
    elif named and isinstance(obj, str) and obj:
        yield obj


def _final_submit_call(tool: str, tool_input) -> bool:
    """A call that can be the final Submit on a known browser server: a click, or an Enter/Return key press. Typing,
    filling, selecting, dragging and scripts (evaluate, javascript, exec) never count: a script submit moves no card."""
    parts = tool.lower().split("__")
    if len(parts) != 3 or parts[0] != "mcp" or parts[1] not in BROWSER_SERVERS:
        return False
    ti = tool_input if isinstance(tool_input, dict) else {}
    name, key = _action(tool), ti.get("key")
    name = name[len("browser_"):] if name.startswith("browser_") else name
    if name == "computer":
        name, key = ("click" if ti.get("action") in COMPUTER_CLICKS else ti.get("action")), ti.get("text", key)
    return name == "click" or (name in ("press_key", "key") and isinstance(key, str)
                               and key.strip().lower() in ("enter", "return"))


def _plugin_root(env) -> Path:
    override = env.get("CLAUDE_PLUGIN_ROOT")
    return Path(override) if override else Path(__file__).resolve().parents[1]


def _homes(env) -> list[Path]:
    homes = [Path.home()]
    homes += [Path(h) for h in (env.get("USERPROFILE"), env.get("HOME")) if h]
    return homes


def _undevice(text: str) -> str:
    """Drop a Windows device prefix (\\\\?\\, \\\\.\\, //?/, //./; \\\\?\\UNC\\x -> //x) so prefix compares see the path."""
    m = DEVICE_PREFIX.match(text)
    if not m:
        return text
    return ("//" if m.group(1) else "") + text[m.end():]


def _norm(path: Path) -> str:
    text = os.path.normcase(_undevice(str(Path(_undevice(str(path))).resolve())))
    if os.name != "nt":
        return text
    head, *rest = text.split(os.sep)  # each name as Windows opens it: no ":stream", no trailing dots or spaces
    return os.sep.join([head, *(c.split(":", 1)[0].rstrip(". ") for c in rest)])


def _under(path: Path, base: Path) -> bool:
    p, b = _norm(path), _norm(base)
    return p == b or p.startswith(b.rstrip(os.sep) + os.sep)


def _bare(part: str) -> str:
    return part.split(":", 1)[0].rstrip(". ").lower()  # the name Windows opens: no ":stream", no trailing dots/spaces


def _protected_path(path: Path, env) -> bool:
    path = Path(_undevice(str(path)))
    return _protected_one(path, env) or _protected_one(Path(_undevice(str(path.resolve()))), env)


def _lnorm(path) -> str:
    return _norm(Path(path)).lower()


def _under_ci(path, base) -> bool:
    p, b = _lnorm(path), _lnorm(base)
    return p == b or p.startswith(b.rstrip(os.sep) + os.sep)


def _claude_home(path: Path, env) -> bool:
    """~/.claude.json, ~/CLAUDE*.md, and CLAUDE.md, agents, skills, commands, channels, hooks, settings*.json under
    ~/.claude*/."""
    p = _lnorm(path)
    for home in _homes(env):
        h = _lnorm(home).rstrip(os.sep) + os.sep
        if not p.startswith(h):
            continue
        parts = [_bare(x) for x in p[len(h):].split(os.sep)]
        if parts[0].startswith(".claude.json") or len(parts) == 1 and fnmatch.fnmatch(parts[0], "claude*.md"):
            return True
        if parts[0].startswith(".claude") and len(parts) > 1 and (
                parts[1] in HOME_CLAUDE_NAMES or fnmatch.fnmatch(parts[1], "settings*.json")):
            return True
    return False


def _data_config(path: Path, env) -> bool:
    data = _hunter()[1].resolve_data_dir(env)
    if any(_under_ci(path, data / name) for name in DATA_PROTECTED):
        return True
    if not _under_ci(path, data):
        return False
    names = [_bare(n) for n in Path(_lnorm(path)).relative_to(Path(_lnorm(data))).parts]
    # a CLAUDE*.md file, or any .claude* or .mcp.json name at any depth
    return (fnmatch.fnmatch(names[-1] if names else "", "claude*.md")
            or any(n.startswith(".claude") or n == ".mcp.json" for n in names))


def _protected_one(path: Path, env) -> bool:
    name = _bare(path.name)
    if _under(path, _plugin_root(env)) or name in (GATE_LOG, OPTIN_FILE, STATE_FILE, BROWSE_LOG):
        return True
    # Interactive Write/Edit/shell to ~/.claude* config keep the owner's own permission prompt; headless nobody sees one
    if _data_config(path, env) or _headless(env) and _claude_home(path, env):
        return True
    for home in _homes(env):
        for folder in (".claude", ".claude-personal"):
            base = home / folder
            if _under(path, base / "hooks"):
                return True
            if _norm(path.parent) == _norm(base) and fnmatch.fnmatch(name, "settings*.json"):
                return True
            if _under(path, base / "plugins") and (
                    name in ("hooks.json", "hook_gate.py") or any(_bare(p) == "hooks" for p in path.parts)):
                return True
    parts = [_bare(p) for p in path.parts]
    return any(p in (".claude", ".claude-personal") and i + 1 < len(parts)
               and (parts[i + 1] == "hooks" or fnmatch.fnmatch(parts[i + 1], "settings*.json"))
               for i, p in enumerate(parts))


def _shell_text(command: str, env=None) -> str:
    """Lowercase, forward slashes; with env, also spell ~, $HOME, %USERPROFILE% and /c/... as the absolute home."""
    text = command.lower().replace("\\", "/")
    if env is None:
        return text
    home = str(env.get("USERPROFILE") or env.get("HOME") or Path.home()).lower().replace("\\", "/").rstrip("/")
    text = re.sub(r"\$\{home\}|\$home\b|\$env:(?:userprofile|home)\b|%userprofile%|(?<![\w.~-])~(?=/|$|[\s\"'])",
                  lambda _: home, text)
    if os.name == "nt":
        text = re.sub(r"(?<![\w:./-])/([a-z])/", r"\1:/", text)
    return text


def _own_script_match(command, env):
    """(script name, raw argument string, plugin root) of a command that runs a plugin script by its exact installed
    path, else None."""
    if not isinstance(command, str):
        return None
    root = _shell_text(str(_plugin_root(env))).rstrip("/")
    names = "|".join(OWN_SCRIPTS)
    # separators may be either slash in the script path only; the arguments are taken verbatim
    script = r"[\\/]".join(re.escape(p) for p in root.split("/"))
    m = re.fullmatch(rf"[ \t]*(?:python(?:3(?:\.\d+)?)?|py -3(?:\.\d+)?)[ \t]+([\"']?){script}[\\/]scripts[\\/]({names})\.py\1"
                     r"(?:[ \t]+(.*))?", command, re.DOTALL | re.IGNORECASE)
    if not m or (not m.group(1) and re.search(r"\s", root)):
        return None
    return m.group(2), m.group(3) or "", root


def _own_script(command, env, cwd=None):
    """None: not a plugin-script call; True: an allowed call; False: a plugin-script call with unsafe arguments
    (headless: also any argument outside the allowlist)."""
    found = _own_script_match(command, env)
    if not found:
        return None
    _, raw, root = found
    args = _shell_text(raw)
    flat = _flatten(args)
    if (UNSAFE_ARG_CHARS.search(args) or root in args or root in flat
            or re.search(r"(?:^|[\s/\"'=])\.\.(?:[/\s\"']|$)", args)):
        return False
    if (any(t in args or t in flat for t in EXEC_TOKENS + WRITE_TOKENS) or PROTECTED_SHELL_WRITE.search(args)
            or PROTECTED_SHELL_WRITE.search(flat)):
        return False
    tokens = _arg_tokens(raw)
    if tokens is None or not _args_ok(tokens, env, cwd):
        return False
    if not all(plain for _, plain in tokens):
        return False if _headless(env) else None  # interactive: an ordinary command, so Claude Code prompts
    return True


def _arg_tokens(raw: str):
    """[(token without one level of outer quotes, plain?)], or None when the quoting does not parse."""
    out, pos = [], 0
    for m in ARG_TOKEN.finditer(raw):
        if raw[pos:m.start()].strip():
            return None  # an unbalanced quote was skipped
        pos = m.end()
        tok = m.group(0)
        if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in "\"'" and tok[0] not in tok[1:-1]:
            tok, plain = tok[1:-1], bool(PLAIN_QUOTED_ARG.fullmatch(tok[1:-1]))
        else:
            plain = bool(PLAIN_ARG.fullmatch(tok))
        value = tok.partition("=")[2] if tok.startswith("--") else tok
        plain = plain and not (tok.startswith("//") or value.startswith("//"))  # UNC and device paths
        out.append((tok, plain))
    if raw[pos:].strip():
        return None
    return out


def _board_parser():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_board_cli", Path(__file__).resolve().parent / "board.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build_parser()


def _owner_moves(command, cwd, env) -> "list[str] | None":
    """[] when the command is not `board.py pull`; else a label per approved/applied move in its --in file, or None
    when the arguments or the file cannot be read. The arguments go through the script's own parser."""
    found = _own_script_match(command, env)
    if not found or found[0].lower() != "board":
        return []
    tokens = _arg_tokens(found[1])
    if tokens is None:
        return None
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            ns = _board_parser().parse_args([t for t, _ in tokens])
    except (SystemExit, Exception):
        return None
    if ns.cmd != "pull":
        return []
    path = _arg_path(ns.path.as_posix(), _home(env), cwd)
    try:
        moves = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return None
    if not isinstance(moves, list):
        return None
    return [f"{x['to']}: {_label(x.get('id'))}" for x in moves
            if isinstance(x, dict) and x.get("to") in ("approved", "applied")]


def _headless(env) -> bool:
    return env.get(HEADLESS_ENV) == "1"


def _home(env) -> Path:
    return Path(env.get("USERPROFILE") or env.get("HOME") or Path.home())


def _path_token(value: str) -> bool:
    """A path in the strict sense: contains /, starts with ., or starts with a drive letter. Web URLs are not."""
    if WEB_URL_ARG.fullmatch(value):
        return False
    return bool(value) and ("/" in value or value.startswith(".") or bool(re.match(r"[A-Za-z]:", value)))


def _pathlike(value: str) -> bool:
    if not value or URL_ARG.match(value):
        return False
    return bool(value[0] in "~./" or "/" in value or re.match(r"[a-z]:/", value, re.IGNORECASE)
                or re.search(r"\.[a-z][\w-]*$", value, re.IGNORECASE))


def _arg_path(value: str, home: Path, cwd) -> Path | None:
    """The absolute, normalised path an argument names; None when it cannot be told (~user, C:x, a URL)."""
    if URL_ARG.match(value):
        return None
    value = _undevice(value)
    if value == "~" or value.startswith("~/"):
        value = str(home) + value[1:]
    elif value.startswith("~"):
        return None
    if os.name == "nt":
        value = re.sub(r"^/([a-zA-Z])/", r"\1:/", value)
    path = Path(value)
    if path.drive and not path.root:
        return None
    if not path.is_absolute():
        path = Path(cwd or os.getcwd()) / path
    return Path(os.path.normpath(path))


def _flag_in(name: str, flags) -> bool:
    return len(name) > 2 and any(f.startswith(name) for f in flags)  # argparse accepts any unique prefix


def _args_ok(tokens, env, cwd) -> bool:
    """No argument names a protected file (Claude's home config included: own scripts run without a prompt).
    Headless: no --root/--data-dir, and every path stays in <data>/runs or <data>/jobs."""
    headless = _headless(env)
    data = _hunter()[1].resolve_data_dir(env)
    home = _home(env)
    for tok, _ in tokens:
        if tok.startswith("--"):
            name, eq, value = tok.partition("=")
            if headless and _flag_in(name.lower(), DATA_FLAGS):
                return False
            if not eq:
                continue
        else:
            value = tok
        if _unc_alias(value):
            return False
        if headless and not WEB_URL_ARG.fullmatch(value):  # bare names too: the run's cwd must stay clean
            named = _arg_path(value.replace("\\", "/"), home, cwd)
            if named is None or _protected_name(named):
                return False
        strict = _path_token(value)
        if not (strict or not headless and _pathlike(value)):  # headless: dotted IDs and hosts are not paths
            continue
        path = _arg_path(value.replace("\\", "/"), home, cwd)
        if path is None:
            if headless or strict:
                return False
            continue
        if _protected_path(path, env) or _claude_home(path, env):
            return False
        if headless and strict and not (_under_ci(path, data / "runs") or _under_ci(path, data / "jobs")):
            return False
    return True


def _protected_name(path: Path) -> bool:
    """Any part of the path is a session-config or gate file name (CLAUDE*.md, .mcp.json, .claude*, settings*.json,
    approvals, the browse opt-in, the gate log)."""
    for p in (path, path.resolve()):
        for part in Path(_undevice(str(p))).parts:
            n = _bare(part)
            if (n.startswith(".claude") or n in (".mcp.json", "approvals", OPTIN_FILE, GATE_LOG, STATE_FILE, BROWSE_LOG)
                    or fnmatch.fnmatch(n, "claude*.md") or fnmatch.fnmatch(n, "settings*.json")):
                return True
    return False


def _unc_alias(text: str) -> bool:
    """A path starting with two slashes (either kind) that is not a drive-letter path once a device prefix is removed:
    UNC and loopback shares, device UNC, volume GUIDs. Such aliases defeat every prefix compare."""
    t = text.strip("'\"")
    if not t.replace("\\", "/").startswith(("//", "/??/")) or re.match(r"[\\/]{2}[\])}+]", t):
        return False  # a server name never starts with ] ) } +: that is an escaped regex bracket (\]) seen as //]
    return not re.match(r"[A-Za-z]:(?:[\\/]|$)", _undevice(t))


def _is_own_script(command, env, cwd=None) -> bool:
    return _own_script(command, env, cwd) is True


def _flatten(text: str) -> str:
    """Undo quote splitting and collapse //, /./ and dir/../ so path checks see the target."""
    text = re.sub(r"/(?:\.?/)+", "/", re.sub(r"[\"'`]", "", text))
    while True:
        new = re.sub(r"(?<![^/\s])(?!\.\./)[^/\s]+/\.\./", "", text)
        if new == text:
            return text
        text = new


# A heredoc fed to cat or tee under a quoted delimiter is literal file content: only the line's redirect target writes.
# No pipe, substitution or second heredoc on that line, so the body cannot reach a command.
CAT_HEREDOC_LINE = re.compile(r"(?:[^\n|`$()<]*?(?:&&|;)[ \t]*)?[ \t]*(?:cat|tee)\b[^\n|`$()<]*<<(-?)[ \t]*(['\"])(\w+)\2"
                              r"[^\n|`$()<&;]*")
HTTP_METHOD_PATCH = re.compile(r"(?<![\w-])(?:-x|--request|--method|-method)(?:\s+|=)patch\b", re.IGNORECASE)


def _strip_cat_heredocs(text: str) -> str:
    """Bash only: drop quoted-delimiter heredoc bodies fed to cat or tee. The body ends at the first line equal to the
    delimiter (leading tabs removed for <<-), as bash ends it; an unterminated body is kept."""
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        out.append(lines[i])
        m = CAT_HEREDOC_LINE.fullmatch(lines[i])
        i += 1
        if not m:
            continue
        for j in range(i, len(lines)):
            if (lines[j].lstrip("\t") if m.group(1) else lines[j]) == m.group(3):
                i = j
                break
    return "\n".join(out)


def _strip_data(text: str) -> str:
    """Drop what is not a write or a command: fd duplications, null-device redirects, and git commit messages
    (quoted -m values and quoted-delimiter heredocs) unless they hold a command substitution."""
    text = BENIGN_REDIRECT.sub(" ", text)
    text = COMMIT_HEREDOC.sub(lambda m: m.group(1) + m.group(4), text)

    def message(m):
        quoted = m.group(2)
        # keep $( ) and backticks (they run), and \" (PowerShell does not treat it as an escape)
        return m.group(1) + "''" if quoted[0] == "'" or not re.search(r"\$\(|`|\\\"", quoted) else m.group(0)
    return GIT_COMMIT.sub(lambda m: COMMIT_MESSAGE.sub(message, m.group(0)), text)


def _mutates(text: str) -> bool:
    text = HTTP_METHOD_PATCH.sub(" ", text)  # an HTTP verb, not the patch tool
    return bool(SHELL_MUTATION.search(text) or INLINE_RUNTIME.search(text))


def _glob_hits_protected(text: str) -> bool:
    for part in re.split(r"[\s/<>=;|&(),]+", text):
        if re.search(r"[*?\[]", part) and not re.fullmatch(r"[*?]+(?:\.\w+)?", part):
            if any(fnmatch.fnmatch(name, part) for name in GLOB_NAMES):
                return True
    return False


def _names_protected_shell(command: str, cwd: str, env, bash: bool = False) -> bool:
    text = _shell_text(command, env)
    text = _strip_data(_strip_cat_heredocs(text) if bash else text)
    both = text + "\n" + _flatten(text)
    if any(t in both for t in EXEC_TOKENS):
        return True
    if not _mutates(text):
        return False
    root = _shell_text(str(_plugin_root(env))).rstrip("/")
    return (root in both or any(t in both for t in WRITE_TOKENS) or bool(PROTECTED_SHELL_WRITE.search(_flatten(text)))
            or _glob_hits_protected(_flatten(text)) or _under(Path(cwd), _plugin_root(env))
            or _shell_paths_protected(both, cwd, env))


def _shell_paths_protected(text: str, cwd: str, env) -> bool:
    """A mutating command that names the data folder's session config or routines folder (headless: also Claude's
    home config)."""
    home = _home(env)
    for tok in re.split(r"[\s;&|<>()=,'\"`]+", text):  # text holds the raw and the flattened spelling
        if _unc_alias(tok):
            return True
        if _pathlike(tok):
            path = _arg_path(tok, home, cwd)
            if path is not None and (_data_config(path, env) or _headless(env) and _claude_home(path, env)):
                return True
    return False


def _touches_protected(tool: str, tool_input: dict, cwd: str, env, datadir) -> bool:
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return True
        text = _shell_text(command)
        if any(OWNER_ONLY_CLI.search(t) for t in (text, _flatten(text), _flatten(text.replace("^", "")))):  # cmd's ^
            return True
        own = _own_script(command, env, cwd)
        if own is not None:
            return not own
        return _names_protected_shell(command, cwd, env, bash=tool == "Bash")
    paths = [tool_input[k] for k in PATH_KEYS if k in tool_input]
    if not paths or not all(isinstance(p, str) and p for p in paths):
        return True
    protected = (datadir.resolve_data_dir(env) / "approvals").resolve()
    for p in paths:
        if _unc_alias(p):
            return True
        path = Path(_undevice(p))
        if path.drive and not path.root:  # "C:x" resolves against a per-drive cwd the hook cannot see
            return True
        if not path.is_absolute():
            path = Path(cwd) / path
        if any(_bare(part) == "approvals" for part in path.parts):
            return True
        if path.resolve().is_relative_to(protected) or _protected_path(path, env):
            return True
    return False


TELEGRAM_PREFIX = "mcp__plugin_telegram_telegram__"
TELEGRAM_REPLY = TELEGRAM_PREFIX + "reply"


def _owner_chat_text(tool_input, root) -> bool:
    """The reply targets the chat the owner configured and attaches no files; any failure is a refusal."""
    try:
        from hunter import settings
        chat = settings.load(root)["telegram_chat_id"]
        return chat is not None and str(tool_input.get("chat_id")) == chat and not tool_input.get("files")
    except Exception:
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
        if tool in SHELL_TOOLS and _headless(env) and not _is_own_script(tool_input.get("command"), env, cwd):
            return _deny("headless run: the shell runs only the plugin scripts by their exact path"), tool, tool_input, None
        if tool in SHELL_TOOLS and _scheduler_shell(str(tool_input.get("command", ""))):
            return (_decision("ask", "this command changes the operating system scheduler; the owner must allow it"),
                    tool, tool_input, None)
        if tool in SHELL_TOOLS and _is_own_script(tool_input.get("command"), env, cwd):
            moves = _owner_moves(tool_input.get("command"), cwd, env)
            if moves is None or moves:
                if _headless(env):
                    return (_deny("headless run: approvals and sent marks from the board wait for the owner's next "
                                  "interactive sync"), tool, tool_input, None)
                reason = ("the board moves file could not be read; the owner must confirm this pull" if moves is None else
                          "the owner confirms these board moves came from their page: " + "; ".join(moves[:5])
                          + (f" (+{len(moves) - 5} more)" if len(moves) > 5 else ""))
                return _decision("ask", reason), tool, tool_input, None
            return None, tool, tool_input, "plugin script run by its exact installed path"
        if tool in SHELL_TOOLS and _outbound_shell(str(tool_input.get("command", "")), tool):
            return (_decision("ask", "this command can send data off this machine; the owner must confirm it"),
                    tool, tool_input, None)
        return None, tool, tool_input, None
    if (_headless(env) and tool.startswith(TELEGRAM_PREFIX)
            and not (tool == TELEGRAM_REPLY and _owner_chat_text(tool_input, datadir.resolve_data_dir(env)))):
        why = ("the summary goes only to the owner's configured chat, as text" if tool == TELEGRAM_REPLY else
               "only the summary reply to the owner's chat is allowed from the Telegram plugin")
        return _deny("headless run: " + why), tool, tool_input, None
    if _is_gated(tool, env) or _invites(tool, tool_input):  # before the ask-only branches, so a gated tool always needs an approval
        return _gated(approval, datadir, tool, tool_input, env, now), tool, tool_input, None
    if _is_browser(tool) and any(_touches_protected("Write", {"file_path": p}, cwd, env, datadir)
                                 for p in _output_paths(tool_input)):
        return (_deny("a browser output file may not replace a protected file"),
                tool, tool_input, None)
    if _headless(env) and _is_browser(tool) and not _browse_consented(tool_input, env, now):
        return (_deny("headless run: this browser address is not covered by the owner's browse consent"),
                tool, tool_input, None)
    if _headless(env) and _is_browser(tool) and not _is_browser_submit(tool):
        refusal = _reserve_browse(tool, tool_input, env, now)
        if refusal:
            return _deny("headless run: " + refusal), tool, tool_input, None
    if _is_browser_submit(tool):
        if _headless(env):
            return _deny("headless run: browser clicks, typing, scripts and dialogs need the owner"), tool, tool_input, None
        return (_decision("ask", _final_submit_call(tool, tool_input) and _final_submit(approval, datadir, env, now)
                          or "browser click, typing, script and form tools can submit; the owner must confirm each call"),
                tool, tool_input, None)
    if _is_browser(tool) and any(_script_url(u) for u in _urls(tool_input)):
        return (_decision("ask", "a javascript: or data: address runs script or loads a page the owner has not seen"),
                tool, tool_input, None)
    if MARK_READ_TOOL.fullmatch(tool) and isinstance(tool_input, dict) and tool_input.get("mark_as_read"):
        if _headless(env):
            return _deny("headless run: marking a Djinni conversation read changes what the owner sees"), tool, tool_input, None
        return (_decision("ask", "this marks a recruiter conversation read; the owner must confirm"),
                tool, tool_input, None)
    if DRAFT_TOOL.fullmatch(tool):
        return (_decision("ask", "creating an email draft puts text in the owner's mailbox; the owner must confirm"),
                tool, tool_input, None)
    if _mcp_verb(tool, OUTBOUND_LEAD):
        return (_decision("ask", "this tool can reply, post, publish or change data outside this machine; the owner must confirm it"),
                tool, tool_input, None)
    return None, tool, tool_input, None


# Quote look-alikes the reason must not show: NFKC already turns U+FF02 into '"', U+2033 into two U+2032, U+2036 into
# two U+2035.
QUOTE_LIKE = frozenset('"＂′″‵‶')


def _label(text, limit: int = 80) -> str:
    """Posting text made safe for a prompt: NFKC, no control, format, unassigned or combining characters, every quote
    look-alike as ', one line, at most limit characters."""
    out = []
    for c in unicodedata.normalize("NFKC", str(text)):
        cat = unicodedata.category(c)
        if c.isspace():
            out.append(" ")
        elif cat[0] in "CM":
            continue
        else:
            out.append("'" if cat in ("Pi", "Pf") or c in QUOTE_LIKE else c)
    text = " ".join("".join(out).split())
    return text if len(text) <= limit else text[:limit] + "…"


def _final_submit(approval, datadir, env, now) -> str | None:
    """The final-submit reason while exactly one fresh submit intent exists for a card still approved on the board."""
    try:
        from hunter import board, tracker
        root = datadir.resolve_data_dir(env)
        intents = board.fresh_intents(root, now)
        if len(intents) != 1 or not approval.board_approved(root, intents[0]["id"]):
            return None
        row = next(r for r in tracker.load(root) if r["id"] == intents[0]["id"])
        return (f'FINAL SUBMIT (allow only if this click submits the application): "{_label(row["title"])}" '
                f'at "{_label(row["company"])}"')
    except Exception:  # the plain browser reason still asks
        return None


def _urls(obj, key: str = ""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _urls(v, str(k))
    elif isinstance(obj, list):
        for v in obj:
            yield from _urls(v, key)
    elif isinstance(obj, str) and ("url" in key.lower() or URL_ARG.match(obj.strip())
                                   or re.match(r"(?:javascript|data|file|about|blob|view-source):", obj.strip(), re.I)):
        yield obj


def _script_url(url: str) -> bool:
    """A javascript: or data: address as a browser parses it (WHATWG: tab, CR and LF removed anywhere, leading C0
    controls and spaces dropped)."""
    return bool(SCRIPT_URL.match(re.sub(r"[\t\r\n]", "", url).lstrip("".join(map(chr, range(0x21))))))


def _browse_consented(tool_input, env, now) -> bool:
    """Every address in a headless browser call is on a site the owner opted in to (browse_budget's consent rules)."""
    datadir = _hunter()[1]
    import browse_budget
    try:
        sites = json.loads((datadir.resolve_data_dir(env) / OPTIN_FILE).read_text(encoding="utf-8")).get("sites")
    except (OSError, ValueError, AttributeError):
        sites = None
    sites = sites if isinstance(sites, dict) else {}
    now = time.time() if now is None else now
    for url in _urls(tool_input):
        if url in ("back", "forward"):
            continue
        # checked on the raw text: browsers read "\\" as "/" and drop some characters that urlparse keeps
        if not url.isascii() or re.search(r"[\\\s\x00-\x1f\x7f]", url):
            return False
        u = url if re.match(r"[a-z][a-z0-9+.-]*:", url, re.IGNORECASE) else "https://" + url
        m = CONSENT_URL.match(u)
        if not m:
            return False
        host = m.group(1)
        key = browse_budget.consent_key(sites, host.lower())
        entry = sites.get(key) if key else None
        if not isinstance(entry, dict):
            return False
        if entry.get("scope") == "once" and now - entry.get("opted_in_at", 0) > browse_budget.ONCE_TTL_S:
            return False
    return True


def _browse_state(root: Path):
    try:
        state = json.loads((root / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return state if isinstance(state, dict) else None


def _read_bound(tool_input, root: Path, now) -> bool:
    """The call reads the page of the last consented, reserved page load: fresh, and in the same tab when both name one."""
    state = _browse_state(root)
    t = state.get("t") if state else None
    if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= now - t <= READ_TTL_S:  # NaN, ±inf fail
        return False
    tab, call_tab = state.get("tab"), tool_input.get("tabId") if isinstance(tool_input, dict) else None
    return tab is None or call_tab is None or str(call_tab) == str(tab)


def _url_less_load(tool: str, tool_input) -> bool:
    """A browser call without an address that still loads a page: back, forward, reload, a reloading trace or audit."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    action = tool.lower().rsplit("__", 1)[-1]
    return (_is_navigation(tool) and any(u in ("back", "forward") for u in _urls(ti.get("url"), "url"))
            or action == "navigate_page"
            or action.endswith(("navigate_back", "navigate_forward"))
            or action == "performance_start_trace" and ti.get("reload") is not False
            or action == "lighthouse_audit" and ti.get("mode") != "snapshot")


def _is_navigation(tool: str) -> bool:
    return tool.lower().endswith(NAVIGATION_ACTIONS)


def _reserve_browse(tool: str, tool_input, env, now) -> str | None:
    """A consented headless navigation reserves one page load per distinct consent key of its `url` and binds page
    reads to it; any other call must read or reload that page. The refusal message, or None."""
    import browse_budget
    datadir = _hunter()[1]
    root = datadir.resolve_data_dir(env)
    try:
        sites = json.loads((root / OPTIN_FILE).read_text(encoding="utf-8")).get("sites")
    except (OSError, ValueError, AttributeError):
        sites = None
    sites = sites if isinstance(sites, dict) else {}
    now = time.time() if now is None else now
    ti = tool_input if isinstance(tool_input, dict) else {}
    keys = []
    for url in (_urls(ti.get("url"), "url") if _is_navigation(tool) else ()):
        if url in ("back", "forward"):
            continue
        u = url if re.match(r"[a-z][a-z0-9+.-]*:", url, re.IGNORECASE) else "https://" + url
        host = CONSENT_URL.match(u).group(1).lower()
        if browse_budget.board_without_terms(root, host):
            return f"{host} is a job board without a terms record opted in (<data>/sources.json); run the discover terms check first"
        key = browse_budget.consent_key(sites, host)
        if key not in keys:
            keys.append(key)
    if keys:
        tab = ti.get("tabId")
        state = {"t": now, "host": keys[-1], "tab": tab if isinstance(tab, (int, str)) and not isinstance(tab, bool) else None}
    elif tool.endswith(("tabs_context_mcp", "tabs_close_mcp")) or tool.endswith("tabs_create_mcp") and not ti.get("url"):
        return None
    elif not _read_bound(tool_input, root, now):
        return "page reads need a consented page load in this tab first"
    elif _url_less_load(tool, tool_input):
        state = _browse_state(root)
        keys = [state.get("host")]
        if not isinstance(keys[0], str):
            return "page reads need a consented page load in this tab first"
        state["t"] = now
    else:
        return None
    for key in keys:
        code, msg = browse_budget.reserve(root, key, now)
        if code:
            return msg
    datadir.write_atomic(root / STATE_FILE, json.dumps(state))
    return None


def _scheduler_shell(command: str) -> bool:
    text = _strip_data(command)
    # drop cmd's ^ and the POSIX shell's \ escapes (sch^tasks, sch\tasks)
    return any(SCHEDULER_SHELL.search(t) for t in (text, _flatten(text.replace("^", "").replace("\\", ""))))


def _outbound_shell(command: str, tool: str) -> bool:
    text = _strip_data(command)
    for t in (text, _flatten(text)):
        if OUTBOUND_SHELL.search(t) or ENCODED_SHELL.search(t):
            return True
        if INLINE_RUNTIME.search(t) and NET_WORDS.search(t) or tool == "PowerShell" and PS_NET.search(t):
            return True
    return False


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

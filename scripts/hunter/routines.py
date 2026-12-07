"""Headless routine permissions and the scheduler commands the owner applies. Builds strings only; runs nothing."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path, PurePath

from . import settings as S

ROUTINES = ("morning", "gmail", "nightly")
TIMEOUTS = {"morning": 90 * 60, "gmail": 30 * 60, "nightly": 90 * 60}  # all under the 2 h stale-lock age
GMAIL_START = (3, 0)
TASK_PATH = "\\CareerHunter\\"
CRON_START = "# >>> career-hunter >>>"
CRON_END = "# <<< career-hunter <<<"

# The whole headless permission set. Task 27's live check may amend the rule syntax here, in one place.
# {data} and {root} are absolute rule paths (//c/Users/... on Windows); {script} is the quoted script path as typed.
SCRIPTS = ("pipeline", "tracker", "queries", "plaintext", "store", "board", "watchlist", "gmail_alerts",
           "telegram_jobs_import", "market", "factcheck", "render", "pdf", "voice", "browse_budget", "research",
           "cv_template", "followup", "summary")
SETTINGS_ARGS = ("show", "apply *")  # never set-chat (owner-only) or clear-pending (only after the owner applies)
RULES = {
    "files": ("Read({data}/**)", "Glob({data}/**)", "Grep({data}/**)", "Read({root}/**)", "Glob({root}/**)",
              "Grep({root}/**)", "Write({data}/runs/**)", "Edit({data}/runs/**)", "Write({data}/jobs/**)",
              "Edit({data}/jobs/**)"),
    "script": 'Bash(python "{script}" *)',
    "settings": 'Bash(python "{script}" {args})',
    "mcp": tuple(f"mcp__{server}__{t}" for server in ("claude_ai_djinni", "djinni")
                 for t in ("search_jobs", "get_job", "get_salary_stats", "list_conversations", "get_conversation"))
    + tuple(f"mcp__claude_ai_Gmail__{t}" for t in ("search_threads", "get_thread", "get_message"))
    + ("mcp__claude_ai_Google_Drive__get_file_metadata", "mcp__claude_ai_Google_Drive__download_file_content")
    + tuple(f"mcp__claude-artifacts__{t}" for t in ("get_artifact", "db_query", "db_list", "db_get", "db_write",
                                                    "db_whoami")),
    "nightly": tuple(f"mcp__claude-in-chrome__{t}" for t in ("navigate", "get_page_text", "read_page", "find",
                                                             "tabs_context_mcp", "tabs_create_mcp", "tabs_close_mcp")),
    "agents": ("Agent", "Skill"),
    "denied": ("mcp__claude_ai_Gmail__create_draft", "mcp__claude_ai_Gmail__update_draft",
               # interactive use only asks for these; a routine never needs them
               "mcp__claude_ai_Google_Calendar__create_event", "mcp__claude_ai_Google_Drive__create_file",
               "mcp__claude_ai_Google_Drive__copy_file", "mcp__claude_ai_Google_Drive__update_file",
               "mcp__claude-in-chrome__computer", "mcp__claude-in-chrome__form_input",
               "mcp__claude-in-chrome__javascript_tool", "mcp__claude-in-chrome__file_upload",
               "mcp__claude-in-chrome__upload_image", "mcp__claude-in-chrome__browser_batch",
               "mcp__plugin_playwright_playwright", "mcp__playwright", "mcp__plugin_chrome-devtools-mcp_chrome-devtools",
               "mcp__chrome-devtools", "mcp__plugin_browser-use_browser-use", "mcp__browser-use", "mcp__puppeteer",
               "WebFetch", "WebSearch", "PowerShell", "Bash(schtasks *)", "Bash(crontab *)", "Bash(powershell *)",
               "Bash(pwsh *)", "Bash(curl *)", "Bash(wget *)"),
}


def _routine(name: str) -> str:
    if name not in ROUTINES:
        raise ValueError(f"unknown routine {name!r}")
    return name


def _rule_path(p: PurePath) -> str:
    """Absolute permission-rule path: C:\\x -> //c/x, /home/x -> //home/x."""
    posix = p.as_posix()
    if re.match(r"[A-Za-z]:/", posix):
        posix = "/" + posix[0].lower() + posix[2:]
    return "/" + posix


def _script_forms(root: Path, name: str) -> list[str]:
    """The script path as the agent may type it: native separators and forward slashes."""
    native = str(Path(root) / "scripts" / f"{name}.py")
    return list(dict.fromkeys((native, Path(native).as_posix())))


def allowed_tools(routine: str, plugin_root: Path, data_dir: Path, telegram: bool = True) -> list[str]:
    """List A. telegram=False when the telegram plugin is not loaded; its reply tool is for morning only."""
    _routine(routine)
    paths = {"data": _rule_path(Path(data_dir)), "root": _rule_path(Path(plugin_root))}
    tools = [r.format(**paths) for r in RULES["files"]]
    for name in SCRIPTS:
        tools += [RULES["script"].format(script=s) for s in _script_forms(plugin_root, name)]
    tools += [RULES["settings"].format(script=s, args=a) for s in _script_forms(plugin_root, "settings")
              for a in SETTINGS_ARGS]
    tools += RULES["mcp"]
    if routine == "nightly":
        tools += RULES["nightly"]
    if routine == "morning" and telegram:
        from hook_gate import TELEGRAM_REPLY
        tools.append(TELEGRAM_REPLY)
    return tools + list(RULES["agents"])


def disallowed_tools() -> list[str]:
    """List B, built from the gate's own constants so the two cannot drift."""
    from hook_gate import GATED_TOOLS
    return sorted(GATED_TOOLS) + [t for t in RULES["denied"] if t not in GATED_TOOLS]


def prompt(routine: str, run: Path, now: datetime) -> str:
    """The headless agent has no clock and no shell, so the local time and the run folder come from here."""
    return (f"Use the career-hunter routines skill to run the {_routine(routine)} routine. "
            "You are headless: nobody can answer a prompt. "
            f"Local time: {now:%Y-%m-%d %H:%M %z}. Your run folder (already created): {Path(run).as_posix()}")


def routine_argv(routine: str, plugin_root: Path, data_dir: Path, claude: str, telegram_root: Path | None,
                 run: Path, now: datetime) -> list[str]:
    telegram = routine == "morning" and telegram_root is not None
    argv = [claude, "-p", prompt(routine, run, now), "--setting-sources", "project", "--plugin-dir", str(plugin_root)]
    if telegram:  # owner decision: loaded even when a live channel session holds the bot
        argv += ["--plugin-dir", str(telegram_root)]
    if routine == "nightly":
        argv.append("--chrome")
    argv += ["--permission-mode", "dontAsk", "--permission-prompts", "none",
             "--allowedTools", *allowed_tools(routine, plugin_root, data_dir, telegram=telegram),
             "--disallowedTools", *disallowed_tools(), "--output-format", "json", "--no-session-persistence"]
    return argv


# Scheduler commands: printed for the owner, never run by the plugin.


def _checked(settings: dict) -> dict:
    errs = S.validate(settings)
    if errs:
        raise ValueError("settings invalid: " + "; ".join(errs))
    return settings["routines"]


def _hhmm(value) -> tuple[int, int]:
    """Re-checked here even after validate: only ASCII HH:MM reaches a command."""
    if not (isinstance(value, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value, re.ASCII)):
        raise ValueError(f"bad time {value!r}")
    return int(value[:2]), int(value[3:])


def _hours(value) -> int:
    if not (type(value) is int and value in S.EVERY_HOURS):
        raise ValueError(f"bad every_hours {value!r}")
    return value


def _ps(text: str) -> str:
    if re.search("[\u2018-\u201b]", text):  # PowerShell reads these as single quotes too
        raise ValueError("value has a typographic single quote, which PowerShell reads as a quote")
    return "'" + text.replace("'", "''") + "'"


def _task(name: str) -> str:
    return f'-TaskName "CareerHunter-{_routine(name)}" -TaskPath {_ps(TASK_PATH)}'


def _unregister(name: str) -> str:
    return f"Unregister-ScheduledTask {_task(name)} -Confirm:$false -ErrorAction SilentlyContinue"


def windows_commands(settings: dict, plugin_root: Path) -> list[str]:
    """One PowerShell command per routine: register the enabled ones, unregister the disabled ones."""
    routines = _checked(settings)
    script = str(Path(plugin_root) / "scripts" / "routine_run.py")
    cmds = []
    for name in ROUTINES:
        r = routines[name]
        if not r["enabled"]:
            cmds.append(_unregister(name))
            continue
        if name == "gmail":
            h, m = GMAIL_START
            trigger = (f"New-ScheduledTaskTrigger -Once -At {_ps(f'{h:02d}:{m:02d}')} "
                       f"-RepetitionInterval (New-TimeSpan -Hours {_hours(r['every_hours'])})")
        else:
            h, m = _hhmm(r["time"])
            trigger = f"New-ScheduledTaskTrigger -Daily -At {_ps(f'{h:02d}:{m:02d}')}"
        arg = _ps(f'"{script}" --routine {name}')
        cmds.append(f'Register-ScheduledTask {_task(name)} -Action (New-ScheduledTaskAction -Execute "python" '
                    f"-Argument {arg}) -Trigger ({trigger}) -Settings (New-ScheduledTaskSettingsSet "
                    "-StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries) -Force")
    return cmds


# No ">" may appear in a printed command (the gate reads it as a write and would deny, not ask), so the start
# marker is printed with octal escapes and matched as three non-"<" characters.
_START_RE = r"^# [^<]\{3\} career-hunter [^<]\{3\}$"
_END_RE = r"^# <<< career-hunter <<<$"
_START = r"printf '# \076\076\076 career-hunter \076\076\076\n'"
# Read the crontab once and refuse unless the markers pair up (none, or one start before one end), so sed never
# deletes everything after a lone or misplaced start marker.
_READ = ("t=$(crontab -l 2>/dev/null); "
         rf"""s=$(printf '%s\n' "$t" | grep -c '{_START_RE}'); e=$(printf '%s\n' "$t" | grep -c '{_END_RE}'); """
         rf"""a=$(printf '%s\n' "$t" | grep -n '{_START_RE}' | cut -d: -f1); """
         rf"""b=$(printf '%s\n' "$t" | grep -n '{_END_RE}' | cut -d: -f1); """
         'if [ "$s" != "$e" ] || [ "$s" -gt 1 ] || { [ "$s" = 1 ] && [ "$a" -gt "$b" ]; }; then '
         'echo "career-hunter: unmatched, repeated or out-of-order career-hunter markers in the crontab; '
         'fix them with crontab -e, then apply again" >&2; exit 1; fi; ')
_OLD = rf"""[ -n "$t" ] && printf '%s\n' "$t" | sed '/{_START_RE}/,/{_END_RE}/d'"""


def _cron_safe(path: str, what: str) -> str:
    if re.search(r"[\"'`$%\\\r\n]", path):
        raise ValueError(f"{what} has characters that are special to cron or the shell")
    return path


def cron_command(settings: dict, plugin_root: Path, claude: str) -> str:
    """Rewrites only the marked career-hunter block of the user's crontab; every other line is kept.
    claude is the absolute path found at plan time: cron's PATH rarely has it."""
    routines = _checked(settings)
    root = _cron_safe(Path(plugin_root).as_posix(), "plugin path")
    claude = _cron_safe(Path(claude).as_posix(), "claude path")
    if not re.match(r"/|[A-Za-z]:/", claude):
        raise ValueError("claude path must be absolute")
    lines = []
    for name in ROUTINES:
        r = routines[name]
        if not r["enabled"]:
            continue
        if name == "gmail":
            h, m = GMAIL_START
            when = f"{m} {h}-23/{_hours(r['every_hours'])} * * *"
        else:
            h, m = _hhmm(r["time"])
            when = f"{m} {h} * * *"
        lines.append(f"'{when} python3 \"{root}/scripts/routine_run.py\" --routine {name} --claude \"{claude}\"'")
    body = f"printf '%s\\n' {' '.join(lines)} '{CRON_END}'"
    return f"{_READ}({_OLD}; {_START}; {body}) | crontab -"


def remove_commands(os_name: str) -> list[str]:
    if os_name == "windows":
        return [_unregister(name) for name in ROUTINES]
    if os_name == "cron":
        return [f"{_READ}({_OLD}) | crontab -"]
    raise ValueError(f"unknown os {os_name!r}")

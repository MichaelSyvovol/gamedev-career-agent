import ast
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import hook_gate
import routine_run
from hunter import routines as R
from hunter import settings as S

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def tmp_path(tmp_path):
    """The fake claude.cmd passes the whole headless argv through cmd.exe (8191 characters), and the data path repeats
    in it: on a CI runner use its short temp folder instead of pytest's long one."""
    base = os.environ.get("RUNNER_TEMP")
    if os.name != "nt" or not base:
        yield tmp_path
        return
    short = Path(tempfile.mkdtemp(dir=base))
    yield short
    shutil.rmtree(short, ignore_errors=True)
SCRIPTS = REPO / "scripts"
CLAUDE = "/usr/local/bin/claude"
BYPASS = ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--bare", "bypassPermissions", "auto",
          "acceptEdits")
SPEC_SCRIPTS = {"pipeline", "tracker", "queries", "plaintext", "store", "board", "watchlist", "gmail_alerts",
                "telegram_jobs_import", "market", "factcheck", "render", "pdf", "voice", "browse_budget", "research",
                "cv_template", "settings", "followup", "summary"}


@pytest.fixture
def cache(tmp_path):
    """Plugin root the way Claude Code caches it, plus a data folder and a telegram plugin root."""
    home = tmp_path / "home"
    root = home / ".claude-personal" / "plugins" / "cache" / "career-hunter" / "1.0.0"
    (root / "scripts").mkdir(parents=True)
    data = tmp_path / "data"
    data.mkdir()
    tg = home / ".claude-personal" / "plugins" / "cache" / "official" / "telegram" / "0.0.7"
    tg.mkdir(parents=True)
    return root, data, tg, home


NOW = datetime(2026, 12, 7, 18, 36, tzinfo=timezone(timedelta(hours=2)))


def _argv(routine, cache, tg=True):
    root, data, tgroot, _ = cache
    return R.routine_argv(routine, root, data, "claude", tgroot if tg else None, data / "runs" / "r", NOW)


def _mcp(tools):
    return [t for t in tools if t.startswith("mcp__")]


def test_argv_has_no_bypass_flags(cache):
    for routine in R.ROUTINES:
        argv = _argv(routine, cache)
        for flag in BYPASS:
            assert flag not in argv, (routine, flag)
        assert not any(w in a for a in argv for w in ("dangerously", "bypassPermissions", "acceptEdits")), routine


def test_argv_dontask_and_no_prompts(cache):
    root, data, _, _ = cache
    for routine in R.ROUTINES:
        argv = _argv(routine, cache)
        assert argv[:3] == ["claude", "-p", R.prompt(routine, data / "runs" / "r", NOW)]
        assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
        assert argv[argv.index("--permission-prompts") + 1] == "none"
        assert argv[argv.index("--setting-sources") + 1] == "project"
        assert argv[argv.index("--plugin-dir") + 1] == str(root)
        assert argv.count("--permission-mode") == 1 and argv.count("--allowedTools") == 1
        assert "--no-session-persistence" in argv and argv[argv.index("--output-format") + 1] == "json"
        allowed = argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")]
        assert allowed == R.allowed_tools(routine, root, data, telegram=routine == "morning")
        assert "--allowedTools" not in argv[:argv.index("-p") + 2]


def test_prompt_text(tmp_path):
    run = tmp_path / "runs" / "2026-12-07-gmail-1836"
    assert R.prompt("gmail", run, NOW) == ("Use the career-hunter routines skill to run the gmail routine. "
                                           "You are headless: nobody can answer a prompt. "
                                           "Local time: 2026-12-07 18:36 +0200. "
                                           f"Your run folder (already created): {run.as_posix()}")
    with pytest.raises(ValueError):
        R.prompt("evil; rm", run, NOW)


def test_allowed_tools_exclude_gate_outbound(cache):
    root, data, _, _ = cache
    for routine in R.ROUTINES:
        allowed = R.allowed_tools(routine, root, data, telegram=True)
        assert allowed and _mcp(allowed)
        for tool in _mcp(allowed):
            assert not hook_gate._is_gated(tool, {}), tool
            assert not hook_gate.DRAFT_TOOL.fullmatch(tool), tool
            assert not hook_gate._is_browser_submit(tool), tool
            assert not hook_gate._mcp_verb(tool, hook_gate.OUTBOUND_LEAD) or tool.startswith(
                hook_gate.OWNER_FACING_SERVERS), tool
        assert not set(allowed) & set(R.disallowed_tools()), routine
        assert not any(t in ("Bash", "PowerShell", "WebFetch", "WebSearch", "Write", "Edit") for t in allowed)


def test_disallowed_covers_gated():
    denied = R.disallowed_tools()
    assert hook_gate.GATED_TOOLS <= set(denied)
    for t in ("mcp__claude_ai_Gmail__create_draft", "mcp__claude_ai_Gmail__update_draft", "WebFetch", "WebSearch",
              "PowerShell", "Bash(schtasks *)", "Bash(crontab *)", "Bash(powershell *)", "Bash(pwsh *)", "Bash(curl *)",
              "Bash(wget *)", "mcp__claude-in-chrome__computer", "mcp__claude-in-chrome__form_input",
              "mcp__claude-in-chrome__javascript_tool"):
        assert t in denied, t
    assert len(denied) == len(set(denied))


def _bash_rules(tools):
    return [t for t in tools if t.startswith("Bash(")]


def test_bash_rules_only_listed_scripts(cache):
    root, data, _, _ = cache
    roots = {root.as_posix(), str(root)}
    for routine in R.ROUTINES:
        rules = _bash_rules(R.allowed_tools(routine, root, data, telegram=True))
        assert rules
        names = set()
        for rule in rules:
            assert "Bash(python *)" != rule and not rule.startswith("Bash(python *")
            prefix = next(f'Bash(python "{r}' for r in roots if rule.startswith(f'Bash(python "{r}'))
            rest = rule[len(prefix):]
            assert rest[0] in "/\\" and rest[1:9] == "scripts" + rest[0] and rest.endswith(")")
            name, _, tail = rest[9:-1].partition('.py"')
            names.add(name)
            if name == "settings":
                assert tail in (" show", " apply *"), rule
            else:
                assert tail == " *", rule
            for bad in ("approve", "setup_profile", "routines", "routine_run", "linkedin_import", "telegram_import",
                        "accounts", "backfill", "set-chat"):
                assert bad not in rest[9:-1].replace("telegram_jobs_import", ""), rule
        assert names == SPEC_SCRIPTS, routine
    assert not any("clear-pending" in t for r in R.ROUTINES for t in R.allowed_tools(r, root, data, telegram=True))
    assert not any("set-chat" in t for r in R.ROUTINES for t in R.allowed_tools(r, root, data, telegram=True))


def test_file_rules_scoped(cache):
    root, data, _, _ = cache
    allowed = R.allowed_tools("morning", root, data, telegram=True)
    writes = [t for t in allowed if t.startswith(("Write(", "Edit("))]
    assert writes and all(t.endswith(("/runs/**)", "/jobs/**)")) for t in writes)
    reads = [t for t in allowed if t.startswith(("Read(", "Glob(", "Grep("))]
    assert reads and all(t.endswith("/**)") and t[t.index("(") + 1:].startswith("//") for t in reads)
    assert not any(t in ("Read", "Glob", "Grep") for t in allowed)


def test_rule_path_form():
    from pathlib import PurePosixPath, PureWindowsPath
    assert R._rule_path(PureWindowsPath(r"C:\Users\me\.career-hunter")) == "//c/Users/me/.career-hunter"
    assert R._rule_path(PurePosixPath("/home/me/.career-hunter")) == "//home/me/.career-hunter"


def test_chrome_only_nightly(cache):
    root, data, _, _ = cache
    for routine in R.ROUTINES:
        argv = _argv(routine, cache)
        chrome = [t for t in R.allowed_tools(routine, root, data, telegram=True) if "claude-in-chrome" in t]
        assert ("--chrome" in argv) == (routine == "nightly") == bool(chrome), routine
    assert "mcp__claude-in-chrome__navigate" in R.allowed_tools("nightly", root, data)


def test_telegram_only_in_morning(cache):
    root, data, tg, _ = cache
    reply = "mcp__plugin_telegram_telegram__reply"
    for routine in R.ROUTINES:
        argv = _argv(routine, cache)
        loaded = str(tg) in argv
        assert loaded == (routine == "morning"), routine
        if loaded:
            assert argv[argv.index(str(tg)) - 1] == "--plugin-dir"
        assert (reply in argv) == (routine == "morning"), routine
        assert not any("plugin_telegram" in t for t in R.allowed_tools(routine, root, data, telegram=routine == "morning")
                       if t != reply)
    assert reply not in _argv("morning", cache, tg=False)
    assert reply not in R.allowed_tools("gmail", root, data, telegram=True)
    src = (SCRIPTS / "hunter" / "routines.py").read_text(encoding="utf-8") + (SCRIPTS / "routine_run.py").read_text(
        encoding="utf-8")
    assert "liveness" not in src.lower() and "bot.pid" not in src


def test_unknown_routine_refused(cache):
    root, data, _, _ = cache
    for fn in (lambda: R.allowed_tools("evil", root, data), lambda: R.routine_argv("x", root, data, "claude", None, data, NOW)):
        with pytest.raises(ValueError):
            fn()


# Scheduler commands


def test_windows_command_visible_and_start_when_available(cache):
    root, *_ = cache
    cmds = R.windows_commands(S.DEFAULTS, root)
    morning = next(c for c in cmds if "CareerHunter-morning" in c)
    for part in ("Register-ScheduledTask", "-StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries",
                 "-TaskPath '\\CareerHunter\\'", "morning", "09:00",
                 str(root / "scripts" / "routine_run.py"), "--routine morning", "-Daily"):
        assert part in morning, part
    gmail = next(c for c in cmds if "CareerHunter-gmail" in c)
    assert "03:00" in gmail and "New-TimeSpan -Hours 6" in gmail
    assert len(cmds) == 3 and all("Register-ScheduledTask" in c for c in cmds)


def test_windows_disabled_routine_is_unregistered(cache):
    root, *_ = cache
    s = copy.deepcopy(S.DEFAULTS)
    s["routines"]["nightly"]["enabled"] = False
    cmds = R.windows_commands(s, root)
    nightly = next(c for c in cmds if "CareerHunter-nightly" in c)
    assert nightly.startswith("Unregister-ScheduledTask") and "-ErrorAction SilentlyContinue" in nightly


def test_windows_quotes_apostrophe_in_root(tmp_path):
    root = tmp_path / "O'Brien" / "plugin"
    cmd = R.windows_commands(S.DEFAULTS, root)[0]
    assert "O''Brien" in cmd and "O'Brien" not in cmd.replace("O''Brien", "")


@pytest.mark.parametrize("quote", ["\u2018", "\u2019", "\u201a", "\u201b"])
def test_windows_refuses_smart_single_quotes(tmp_path, quote):
    with pytest.raises(ValueError):
        R.windows_commands(S.DEFAULTS, tmp_path / f"a{quote}; calc; {quote}b")


def test_cron_keeps_other_lines(cache):
    root, *_ = cache
    cmd = R.cron_command(S.DEFAULTS, root, CLAUDE)
    assert cmd.endswith("| crontab -") and "crontab -l" in cmd
    assert R.CRON_END in cmd and "sed '" in cmd and "sed -i" not in cmd
    assert (f'0 9 * * * python3 "{root.as_posix()}/scripts/routine_run.py" --routine morning --claude "{CLAUDE}"'
            in cmd)
    assert "0 3-23/6 * * *" in cmd and "0 2 * * *" in cmd
    bash = shutil.which("bash")
    if not bash or "system32" in bash.lower():
        pytest.skip("no POSIX bash to run the printed command against a fake crontab")
    tab = root.parent / "tab.txt"
    tab.write_text("MAILTO=x\n5 5 * * * other-job\n# >>> career-hunter >>>\n0 1 * * * old line\n"
                   "# <<< career-hunter <<<\n1 1 * * * after\n", encoding="utf-8")
    fake = f'crontab() {{ if [ "$1" = -l ]; then cat "$F"; else cat > "$F.new"; fi; }}; '
    for command, keeps_block in ((cmd, True), (R.remove_commands("cron")[0], False)):
        subprocess.run([bash, "-c", fake + command], env={**os.environ, "F": tab.as_posix()}, check=True)
        new = (root.parent / "tab.txt.new").read_text(encoding="utf-8")
        assert "MAILTO=x\n5 5 * * * other-job\n1 1 * * * after\n" in new
        assert "old line" not in new
        assert (R.CRON_START in new and "--routine morning" in new) == keeps_block
        assert new.count(R.CRON_START) == int(keeps_block)
    for broken in ("# >>> career-hunter >>>\n0 1 * * * old\n", "# <<< career-hunter <<<\n",
                   "# <<< career-hunter <<<\n0 1 * * * old\n# >>> career-hunter >>>\n",
                   "# >>> career-hunter >>>\n# <<< career-hunter <<<\n# >>> career-hunter >>>\n# <<< career-hunter <<<\n"):
        tab.write_text("5 5 * * * other-job\n" + broken, encoding="utf-8")
        (root.parent / "tab.txt.new").unlink(missing_ok=True)
        for command in (cmd, R.remove_commands("cron")[0]):
            out = subprocess.run([bash, "-c", fake + command], env={**os.environ, "F": tab.as_posix()},
                                 capture_output=True, text=True)
            assert out.returncode != 0 and "marker" in out.stderr, broken
            assert not (root.parent / "tab.txt.new").exists()


def test_cron_refuses_shell_specials_in_root(tmp_path):
    for bad in ("a$b", "a`b", 'a"b', "a%b", "a'b") + (() if os.name == "nt" else ("a\\b",)):
        with pytest.raises(ValueError):
            R.cron_command(S.DEFAULTS, Path("/opt") / bad, CLAUDE)
        with pytest.raises(ValueError):
            R.cron_command(S.DEFAULTS, Path("/opt/ok"), f"/usr/bin/{bad}")
    with pytest.raises(ValueError):
        R.cron_command(S.DEFAULTS, Path("/opt/ok"), "claude")


@pytest.mark.parametrize("field,value", [
    ("time", "09:00'; Remove-Item C:/x -Recurse; '"), ("time", "09:00\n* * * * * curl x"), ("time", "９:００"),
    ("every_hours", "6; rm -rf /"), ("every_hours", 5)])
def test_hostile_settings_refused(cache, field, value):
    root, *_ = cache
    s = copy.deepcopy(S.DEFAULTS)
    name = "gmail" if field == "every_hours" else "morning"
    s["routines"][name][field] = value
    for fn in (lambda: R.windows_commands(s, root), lambda: R.cron_command(s, root, CLAUDE)):
        with pytest.raises(ValueError):
            fn()


def _scheduler_commands(root):
    s = copy.deepcopy(S.DEFAULTS)
    s["routines"]["nightly"]["enabled"] = False
    return (R.windows_commands(S.DEFAULTS, root) + R.windows_commands(s, root) + [R.cron_command(S.DEFAULTS, root, CLAUDE),
            R.cron_command(s, root, CLAUDE)] + R.remove_commands("windows") + R.remove_commands("cron"))


def test_every_printed_command_asks_at_the_gate(cache):
    root, data, _, home = cache
    env = {k: v for k, v in os.environ.items() if k not in ("CAREER_HUNTER_GATED", "CAREER_HUNTER_TEST")}
    env.update({"CAREER_HUNTER_DATA": str(data), "CLAUDE_PLUGIN_ROOT": str(root), "USERPROFILE": str(home),
                "HOME": str(home)})
    cmds = _scheduler_commands(root)
    assert len(cmds) >= 10
    for command in cmds:
        for tool in ("Bash", "PowerShell"):
            raw = json.dumps({"tool_name": tool, "tool_input": {"command": command}, "cwd": str(data)}).encode()
            out = hook_gate.decide(raw, env)
            assert out and out["hookSpecificOutput"]["permissionDecision"] == "ask", (tool, command, out)


def test_routines_module_runs_nothing():
    for path in (SCRIPTS / "hunter" / "routines.py", SCRIPTS / "routines.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(a.name.split(".")[0] in ("subprocess", "pty") for a in node.names), path
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in ("subprocess", "pty"), path
                assert not ((node.module or "") == "os" and {a.name for a in node.names} & {
                    "system", "popen", "execv", "execvp", "spawnv", "startfile"}), path
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                assert node.attr not in ("system", "popen", "startfile") and not node.attr.startswith(
                    ("exec", "spawn")), (path, node.attr)


# CLI


def _cli(script, data, *args, env=None):
    e = {**os.environ, "CAREER_HUNTER_DATA": str(data), **(env or {})}
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, env=e,
                          timeout=60)


def test_plan_prints_and_refuses_corrupt_settings(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    out = _cli("routines.py", data, "plan", "--os", "windows")
    assert out.returncode == 0, out.stderr
    plan = json.loads(out.stdout)
    assert plan["os"] == "windows" and len(plan["commands"]) == 3 and plan["remove"]
    assert str(SCRIPTS / "routine_run.py") in plan["commands"][0]
    bindir = _fake_claude(tmp_path)
    cron_out = _cli("routines.py", data, "plan", "--os", "cron", env={"PATH": str(bindir)})
    assert cron_out.returncode == 0, cron_out.stderr
    cron = json.loads(cron_out.stdout)
    claude = shutil.which("claude", path=str(bindir))
    assert f'--claude "{Path(claude).as_posix()}"' in cron["commands"][0]
    empty = tmp_path / "empty"
    empty.mkdir()
    missing = _cli("routines.py", data, "plan", "--os", "cron", env={"PATH": str(empty)})
    assert missing.returncode == 1 and "claude" in missing.stderr and not missing.stdout
    assert len(cron["commands"]) == 1 and "crontab -" in cron["commands"][0]
    (data / "settings.json").write_text("{not json", encoding="utf-8")
    bad = _cli("routines.py", data, "plan")
    assert bad.returncode == 1 and "settings" in bad.stderr and not bad.stdout


def test_record_installed_and_status(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    s = copy.deepcopy(S.DEFAULTS)
    s["scheduler_pending"] = True
    (data / "settings.json").write_text(json.dumps(s), encoding="utf-8")
    assert _cli("routines.py", data, "record").returncode != 0
    st = json.loads(_cli("routines.py", data, "status").stdout)
    assert st["installed"] is None and st["scheduler_pending"] is True
    out = _cli("routines.py", data, "record", "--installed")
    assert out.returncode == 0, out.stderr
    state = json.loads((data / "routines" / "state.json").read_text(encoding="utf-8"))
    assert state["plugin_root"] == str(REPO) and state["routines"] == list(R.ROUTINES) and state["installed_at"]
    assert "scheduler_pending" not in S.load(data)
    st = json.loads(_cli("routines.py", data, "status").stdout)
    assert st["installed"]["plugin_root"] == str(REPO) and st["plugin_root_changed"] is False
    assert st["scheduler_pending"] is False


# Runner

FAKE_CLAUDE = """import json, os, sys, time
out = os.environ["FAKE_CLAUDE_OUT"]
with open(out, "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "headless": os.environ.get("CAREER_HUNTER_HEADLESS"),
               "data": os.environ.get("CAREER_HUNTER_DATA")}, f)
print('{"type": "result", "result": "ok"}')
print("to stderr", file=sys.stderr)
time.sleep(float(os.environ.get("FAKE_CLAUDE_SLEEP", "0")))
sys.exit(int(os.environ.get("FAKE_CLAUDE_EXIT", "0")))
"""


def _fake_claude(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "fake_claude.py").write_text(FAKE_CLAUDE, encoding="utf-8")
    if os.name == "nt":
        (bindir / "claude.cmd").write_text(f'@"{sys.executable}" "%~dp0fake_claude.py" %*\r\n', encoding="utf-8")
    else:
        p = bindir / "claude"
        p.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$(dirname "$0")/fake_claude.py" "$@"\n', encoding="utf-8")
        p.chmod(0o755)
    return bindir


def _run(data, routine, path, **extra):
    env = {**os.environ, "PATH": path, "CAREER_HUNTER_TELEGRAM_PLUGIN": "", **extra}
    return _cli("routine_run.py", data, "--routine", routine, env=env)


def test_runner_lock_and_missing_claude(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    empty = tmp_path / "empty"
    empty.mkdir()
    out = _run(data, "gmail", str(empty))
    assert out.returncode == 0, out.stderr
    log = (data / "routines" / "gmail.log").read_text(encoding="utf-8")
    assert "claude not found" in log
    assert not (data / "routines" / "lock").exists()

    bindir = _fake_claude(tmp_path)
    rec = tmp_path / "argv.json"
    path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
    (data / "routines" / "lock").write_text(json.dumps({"pid": os.getpid(), "started": time.time()}), encoding="utf-8")
    busy = _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec))
    assert busy.returncode == 0 and not rec.exists()
    assert "holds the lock" in (data / "routines" / "gmail.log").read_text(encoding="utf-8")

    (data / "routines" / "lock").write_text(json.dumps({"pid": os.getpid(), "started": time.time() - 3 * 3600}),
                                            encoding="utf-8")
    done = _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec))
    assert done.returncode == 0, done.stderr
    got = json.loads(rec.read_text(encoding="utf-8"))
    run = Path(got["argv"][1].rpartition("Your run folder (already created): ")[2])
    assert run.is_dir() and run.parent.resolve() == (data / "runs").resolve()
    assert run.name.startswith(datetime.now().strftime("%Y-%m-%d-gmail-"))
    assert got["argv"][2:] == R.routine_argv("gmail", REPO, data, "claude", None, run, NOW)[3:]
    first = Path(got["cwd"])
    assert first.parent.resolve() == (data / "routines" / "tmp").resolve()
    assert not first.exists()  # removed after the run
    assert got["headless"] == "1" and Path(got["data"]).resolve() == data.resolve()
    log = (data / "routines" / "gmail.log").read_text(encoding="utf-8")
    assert '"result": "ok"' in log and "to stderr" in log and "exit 0" in log
    assert not (data / "routines" / "lock").exists()
    assert _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec)).returncode == 0
    again = json.loads(rec.read_text(encoding="utf-8"))
    assert again["argv"][1] != got["argv"][1]  # a rerun gets its own run folder
    second = Path(again["cwd"])
    assert second != first and not second.exists() and not any((data / "routines" / "tmp").iterdir())


def test_runner_dead_pid_lock_is_stale_and_corrupt_settings_refused(tmp_path):
    data = tmp_path / "data"
    (data / "routines").mkdir(parents=True)
    bindir = _fake_claude(tmp_path)
    rec = tmp_path / "argv.json"
    path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    (data / "routines" / "lock").write_text(json.dumps({"pid": dead.pid, "started": time.time()}), encoding="utf-8")
    assert _run(data, "nightly", path, FAKE_CLAUDE_OUT=str(rec)).returncode == 0
    assert "--chrome" in json.loads(rec.read_text(encoding="utf-8"))["argv"]
    rec.unlink()
    (data / "settings.json").write_text("[]", encoding="utf-8")
    bad = _run(data, "nightly", path, FAKE_CLAUDE_OUT=str(rec))
    assert bad.returncode == 1 and not rec.exists()
    assert "settings" in (data / "routines" / "nightly.log").read_text(encoding="utf-8")
    assert not (data / "routines" / "lock").exists()


def test_runner_skips_disabled_and_times_out(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    s = copy.deepcopy(S.DEFAULTS)
    s["routines"]["gmail"]["enabled"] = False
    (data / "settings.json").write_text(json.dumps(s), encoding="utf-8")
    bindir = _fake_claude(tmp_path)
    rec = tmp_path / "argv.json"
    path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
    assert _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec)).returncode == 0 and not rec.exists()
    assert "disabled" in (data / "routines" / "gmail.log").read_text(encoding="utf-8")
    out = _run(data, "morning", path, FAKE_CLAUDE_OUT=str(rec), FAKE_CLAUDE_SLEEP="30",
               CAREER_HUNTER_ROUTINE_TIMEOUT="2")
    assert out.returncode == 1
    assert "timed out" in (data / "routines" / "morning.log").read_text(encoding="utf-8")
    assert not (data / "routines" / "lock").exists()


def test_runner_loads_telegram_for_morning(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    tg = tmp_path / "tg"
    tg.mkdir()
    bindir = _fake_claude(tmp_path)
    rec = tmp_path / "argv.json"
    path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
    assert _run(data, "morning", path, FAKE_CLAUDE_OUT=str(rec), CAREER_HUNTER_TELEGRAM_PLUGIN=str(tg)).returncode == 0
    argv = json.loads(rec.read_text(encoding="utf-8"))["argv"]
    assert str(tg) in argv and "mcp__plugin_telegram_telegram__reply" in argv


def test_runner_uses_claude_path_from_plan(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    bindir = _fake_claude(tmp_path)
    claude = shutil.which("claude", path=str(bindir))
    rec = tmp_path / "argv.json"
    empty = tmp_path / "empty"
    empty.mkdir()
    out = _cli("routine_run.py", data, "--routine", "gmail", "--claude", claude,
               env={"PATH": str(empty) + os.pathsep + os.environ.get("PATH", ""), "CAREER_HUNTER_TELEGRAM_PLUGIN": "",
                    "FAKE_CLAUDE_OUT": str(rec)})
    assert out.returncode == 0, out.stderr
    assert rec.exists()
    gone = _cli("routine_run.py", data, "--routine", "gmail", "--claude", str(tmp_path / "nope" / "claude"),
                env={"FAKE_CLAUDE_OUT": str(tmp_path / "x.json")})
    assert gone.returncode == 0 and not (tmp_path / "x.json").exists()
    assert "claude not found" in (data / "routines" / "gmail.log").read_text(encoding="utf-8")


def test_runner_fresh_empty_lock_is_held_old_one_is_stale(tmp_path):
    data = tmp_path / "data"
    (data / "routines").mkdir(parents=True)
    bindir = _fake_claude(tmp_path)
    rec = tmp_path / "argv.json"
    path = str(bindir) + os.pathsep + os.environ.get("PATH", "")
    lock = data / "routines" / "lock"
    lock.write_text("", encoding="utf-8")  # a writer between create and content, as the old code could leave it
    assert _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec)).returncode == 0 and not rec.exists()
    assert lock.exists()
    old = time.time() - 120
    os.utime(lock, (old, old))
    assert _run(data, "gmail", path, FAKE_CLAUDE_OUT=str(rec)).returncode == 0 and rec.exists()
    assert not lock.exists() and not list((data / "routines").glob("lock*"))


def test_runner_lock_is_created_with_content(tmp_path, monkeypatch):
    import routine_run
    lock = tmp_path / "lock"
    seen = []
    real_link = os.link

    def spy(src, dst, *a, **k):
        seen.append(json.loads(Path(src).read_text(encoding="utf-8")))  # content exists before the name does
        return real_link(src, dst, *a, **k)
    monkeypatch.setattr(routine_run.os, "link", spy)
    assert routine_run._take_lock(lock) is True
    assert seen and seen[0]["pid"] == os.getpid()
    assert routine_run._take_lock(lock) is False
    assert [p.name for p in tmp_path.iterdir()] == ["lock"]


def test_telegram_root_from_installed_plugins(tmp_path, monkeypatch):
    import routine_run
    cfg = tmp_path / "cfg"
    tg = tmp_path / "tg-install"
    tg.mkdir()
    decoy = cfg / "plugins" / "cache" / "other" / "telegram" / "9.9.9"
    decoy.mkdir(parents=True)
    monkeypatch.delenv("CAREER_HUNTER_TELEGRAM_PLUGIN", raising=False)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cfg))
    assert routine_run._telegram_root() is None
    (cfg / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "telegram@claude-plugins-official": [{"scope": "user", "installPath": str(tg), "version": "0.0.7"}],
        "telegram@evil-market": [{"scope": "user", "installPath": str(decoy)}]}}), encoding="utf-8")
    assert routine_run._telegram_root() == tg
    (cfg / "plugins" / "installed_plugins.json").write_text("{bad", encoding="utf-8")
    assert routine_run._telegram_root() is None
    monkeypatch.setenv("CAREER_HUNTER_TELEGRAM_PLUGIN", str(decoy))
    assert routine_run._telegram_root() == decoy


def test_record_removed_clears_installed(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    assert _cli("routines.py", data, "record", "--removed").returncode == 0  # nothing installed yet: harmless
    assert _cli("routines.py", data, "record", "--installed").returncode == 0
    out = _cli("routines.py", data, "record", "--removed")
    assert out.returncode == 0, out.stderr
    state = json.loads((data / "routines" / "state.json").read_text(encoding="utf-8"))
    assert state["routines"] == []
    st = json.loads(_cli("routines.py", data, "status").stdout)
    assert st["plugin_root_changed"] is False


def test_run_dir_names_and_never_reuses(tmp_path):
    first = routine_run._run_dir(tmp_path, "morning", NOW)
    assert first == tmp_path / "runs" / "2026-12-07-morning" and first.is_dir()
    (first / "routine-result.json").write_text("{}", encoding="utf-8")
    again = routine_run._run_dir(tmp_path, "morning", NOW)
    assert again != first and again.parent == first.parent and again.name.startswith("2026-12-07-morning-1836-")
    assert (first / "routine-result.json").exists() and not any(again.iterdir())
    assert routine_run._run_dir(tmp_path, "gmail", NOW).name == "2026-12-07-gmail-1836"

"""Started by the OS scheduler: runs one routine headless with the fixed permission set. Runs no scheduler command."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import routines as R  # noqa: E402
from hunter import settings as S  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.pdfinfo import _kill_tree  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
STALE_AFTER = 2 * 3600
UNREADABLE_STALE_AFTER = 60
KILL_WAIT = 30
TELEGRAM_PLUGIN = "telegram@claude-plugins-official"


def _log(path: Path, text: str) -> None:
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {text}\n")


def _alive(pid: int) -> bool:
    if os.name == "nt":  # os.kill(pid, 0) on Windows would send CTRL_C_EVENT, so ask the kernel instead
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stale(lock: Path) -> bool:
    try:
        held = json.loads(lock.read_text(encoding="utf-8"))
        return time.time() - float(held["started"]) > STALE_AFTER or not _alive(int(held["pid"]))
    except FileNotFoundError:
        return True
    except (OSError, ValueError, KeyError, TypeError):
        try:  # unreadable or empty: stale only once no writer can still be finishing it
            return time.time() - lock.stat().st_mtime > UNREADABLE_STALE_AFTER
        except FileNotFoundError:
            return True


def _take_lock(lock: Path) -> bool:
    """The lock appears with its content in one step: write a private temp file, then hard-link it to the name."""
    tmp = lock.with_name(f"{lock.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"pid": os.getpid(), "started": time.time()}), encoding="utf-8")
    try:
        for _ in range(2):
            try:
                os.link(tmp, lock)
                return True
            except FileExistsError:
                if not _stale(lock):
                    return False
                lock.unlink(missing_ok=True)
        return False
    finally:
        tmp.unlink(missing_ok=True)


def _telegram_root():
    """CAREER_HUNTER_TELEGRAM_PLUGIN (empty: none), else the official plugin's installPath from installed_plugins.json."""
    forced = os.environ.get("CAREER_HUNTER_TELEGRAM_PLUGIN")
    if forced is not None:
        return Path(forced) if forced and Path(forced).is_dir() else None
    base = Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude"
    try:
        entries = json.loads((base / "plugins" / "installed_plugins.json").read_text(encoding="utf-8"))[
            "plugins"][TELEGRAM_PLUGIN]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for e in entries if isinstance(entries, list) else []:
        path = e.get("installPath") if isinstance(e, dict) else None
        if isinstance(path, str) and path and Path(path).is_dir():
            return Path(path)
    return None


def _run_dir(data_dir: Path, routine: str, now: datetime) -> Path:
    """Create this run's own folder: <date>-<routine> (gmail: <date>-gmail-<HHMM>), a fresh suffixed one when taken."""
    runs = Path(data_dir) / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    name = f"{now:%Y-%m-%d}-{routine}" + (f"-{now:%H%M}" if routine == "gmail" else "")
    try:
        (runs / name).mkdir()
        return runs / name
    except FileExistsError:  # a rerun the same day must not overwrite the earlier run's evidence
        return Path(tempfile.mkdtemp(prefix=f"{name}-{now:%H%M}-", dir=runs))


def _timeout(routine: str) -> int:
    t = R.TIMEOUTS[routine]
    try:  # for tests: may shorten the timeout, never lengthen it
        return min(t, int(os.environ.get("CAREER_HUNTER_ROUTINE_TIMEOUT", t)))
    except ValueError:
        return t


def run(routine: str, data: Path, claude_path: str | None = None) -> int:
    folder = data / "routines"
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / f"{routine}.log"
    try:
        settings = S.load(data)
    except ValueError as e:
        _log(log, f"{routine}: refused, {e}")
        return 1
    if not settings["routines"][routine]["enabled"]:
        _log(log, f"{routine}: disabled in settings.json, skipped")
        return 0
    if claude_path:
        claude = claude_path if Path(claude_path).is_file() else None
    else:
        claude = shutil.which("claude")
    if not claude:
        _log(log, f"{routine}: claude not found {'at the planned path' if claude_path else 'on PATH'}, skipped")
        return 0  # the scheduler must not retry-loop
    lock = folder / "lock"
    try:
        taken = _take_lock(lock)
    except OSError as e:
        _log(log, f"{routine}: cannot take the lock ({e}), skipped")
        return 1
    if not taken:
        _log(log, f"{routine}: another routine holds the lock, skipped")
        return 0
    cwd = None
    try:
        tg = _telegram_root() if routine == "morning" and settings["summary"]["telegram"] else None
        now = datetime.now().astimezone()
        run_folder = _run_dir(data, routine, now)
        argv = R.routine_argv(routine, PLUGIN_ROOT, data, claude, tg, run_folder, now)
        _log(log, f"{routine}: start{' with telegram' if tg else ''}, run folder {run_folder.name}")
        timeout = _timeout(routine)
        # a fresh empty folder per run, under the gate-protected routines/: nothing planted by one run reaches the next
        (folder / "tmp").mkdir(exist_ok=True)
        cwd = Path(tempfile.mkdtemp(dir=folder / "tmp"))
        env = {**os.environ, "CAREER_HUNTER_HEADLESS": "1", "CAREER_HUNTER_DATA": str(data)}
        with open(log, "ab") as out:
            # the log file, not a pipe: orphaned children must not block us after a timeout
            proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                    start_new_session=os.name != "nt")
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill_tree(proc)
                try:
                    proc.wait(timeout=KILL_WAIT)
                    _log(log, f"{routine}: timed out after {timeout} s, stopped")
                except subprocess.TimeoutExpired:
                    _log(log, f"{routine}: timed out after {timeout} s and could not be stopped; giving up")
                return 1
        _log(log, f"{routine}: exit {code}")
        return 0 if code == 0 else 1
    except OSError as e:
        _log(log, f"{routine}: failed to start claude: {e}")
        return 1
    finally:
        if cwd is not None:
            shutil.rmtree(cwd, ignore_errors=True)
            if cwd.exists():
                _log(log, f"{routine}: could not remove the run folder {cwd.name}")
        lock.unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run one Career Hunter routine headless (started by the OS scheduler).")
    ap.add_argument("--routine", required=True, choices=R.ROUTINES)
    ap.add_argument("--claude", default=None, help="absolute path of claude (cron plans pass it)")
    a = ap.parse_args(argv)
    return run(a.routine, resolve_data_dir().resolve(), a.claude)


if __name__ == "__main__":
    sys.exit(main())

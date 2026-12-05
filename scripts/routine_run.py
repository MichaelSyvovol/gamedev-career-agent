"""Started by the OS scheduler: runs one routine headless with the fixed permission set. Runs no scheduler command."""
import argparse
import json
import os
import shutil
import subprocess
import sys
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


def _take_lock(lock: Path) -> bool:
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            try:
                held = json.loads(lock.read_text(encoding="utf-8"))
                stale = time.time() - float(held["started"]) > STALE_AFTER or not _alive(int(held["pid"]))
            except (OSError, ValueError, KeyError, TypeError):
                stale = True  # unreadable lock: left by a crash mid-write
            if not stale:
                return False
            lock.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "started": time.time()}, f)
        return True
    return False


def _telegram_root():
    """CAREER_HUNTER_TELEGRAM_PLUGIN (empty: none), else the newest cached telegram plugin."""
    forced = os.environ.get("CAREER_HUNTER_TELEGRAM_PLUGIN")
    if forced is not None:
        return Path(forced) if forced and Path(forced).is_dir() else None
    base = Path(os.environ["CLAUDE_CONFIG_DIR"]) if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude"
    found = [p for p in (base / "plugins" / "cache").glob("*/telegram/*") if p.is_dir()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def _timeout(routine: str) -> int:
    t = R.TIMEOUTS[routine]
    try:  # for tests: may shorten the timeout, never lengthen it
        return min(t, int(os.environ.get("CAREER_HUNTER_ROUTINE_TIMEOUT", t)))
    except ValueError:
        return t


def run(routine: str, data: Path) -> int:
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
    claude = shutil.which("claude")
    if not claude:
        _log(log, f"{routine}: claude not found on PATH, skipped")
        return 0  # the scheduler must not retry-loop
    lock = folder / "lock"
    if not _take_lock(lock):
        _log(log, f"{routine}: another routine holds the lock, skipped")
        return 0
    try:
        tg = _telegram_root() if routine == "morning" and settings["summary"]["telegram"] else None
        argv = R.routine_argv(routine, PLUGIN_ROOT, data, claude, tg)
        _log(log, f"{routine}: start{' with telegram' if tg else ''}")
        timeout = _timeout(routine)
        with open(log, "ab") as out:
            # the log file, not a pipe: orphaned children must not block us after a timeout
            proc = subprocess.Popen(argv, cwd=data, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                    start_new_session=os.name != "nt")
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                _kill_tree(proc)
                proc.wait()
                _log(log, f"{routine}: timed out after {timeout} s, stopped")
                return 1
        _log(log, f"{routine}: exit {code}")
        return 0 if code == 0 else 1
    except OSError as e:
        _log(log, f"{routine}: failed to start claude: {e}")
        return 1
    finally:
        lock.unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run one Career Hunter routine headless (started by the OS scheduler).")
    ap.add_argument("--routine", required=True, choices=R.ROUTINES)
    a = ap.parse_args(argv)
    return run(a.routine, resolve_data_dir())


if __name__ == "__main__":
    sys.exit(main())

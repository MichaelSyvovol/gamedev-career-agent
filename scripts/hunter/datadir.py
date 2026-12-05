from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Mapping

from .models import Profile

SUBDIRS = ("jobs", "runs", "approvals", "postings")


def resolve_data_dir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    override = env.get("CAREER_HUNTER_DATA")
    return Path(override) if override else Path.home() / ".career-hunter"


CONSOLE_REFUSAL = "Refused: run this in your own terminal (a separate PowerShell or Terminal window, not ! in Claude Code); the script needs a real console."


def real_console() -> bool:
    """stdin is an interactive console. Windows isatty() is also True for the NUL device, so ask the console itself."""
    try:
        if not sys.stdin.isatty():
            return False
        if os.name != "nt":
            return True
        import ctypes
        import msvcrt
        from ctypes import wintypes
        mode = wintypes.DWORD()
        return bool(ctypes.windll.kernel32.GetConsoleMode(msvcrt.get_osfhandle(sys.stdin.fileno()), ctypes.byref(mode)))
    except (AttributeError, OSError, ValueError):
        return False


def ensure_layout(root: Path) -> None:
    for name in SUBDIRS:
        (root / name).mkdir(parents=True, exist_ok=True)


_JOB_ID = re.compile(r"[A-Za-z0-9._-]{1,80}")


def job_dir(root: Path, job_id: str, create: bool = True) -> Path:
    if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id) or ".." in job_id or job_id == ".":
        raise ValueError(f"invalid job id {job_id!r}: use 1-80 letters, digits, '.', '_' or '-'")
    base = (root / "jobs").resolve()
    path = (base / job_id).resolve()
    if path.parent != base:
        raise ValueError(f"job folder for {job_id!r} is outside {base}")
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path


def job_folder(root: Path, job_id: str) -> Path:
    """The one resolver for a job's drafts folder: jobs/<tracker id>, else the `job` alias in backfill-links.json."""
    own = job_dir(root, job_id, create=False)
    if own.is_dir():
        return own
    try:
        alias = json.loads((Path(root) / "backfill-links.json").read_text(encoding="utf-8"))[job_id]["job"]
        return job_dir(root, alias, create=False)
    except (OSError, ValueError, KeyError, TypeError):
        return own


def load_profile(root: Path) -> Profile:
    return Profile.from_dict(json.loads((root / "profile.json").read_text(encoding="utf-8")))


def save_profile(root: Path, profile: Profile) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "profile.json").write_text(
        json.dumps(profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


def write_atomic(path: Path, data: str | bytes) -> None:
    """Unique temp file in the same directory, then os.replace: readers never see a half-written file."""
    import tempfile
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

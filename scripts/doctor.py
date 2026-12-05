import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import ensure_layout, resolve_data_dir  # noqa: E402


def check_python():
    ok = sys.version_info >= (3, 10)
    return ok, f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} (need >= 3.10)"


def check_interpreter():
    found = [n for n in ("python", "python3", "py") if shutil.which(n)]
    return bool(found), f"interpreter on PATH: {', '.join(found) or 'none of python/python3/py'}"


def check_data_dir(data_dir):
    try:
        ensure_layout(data_dir)
        probe = data_dir / ".doctor-probe"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return True, f"data dir writable: {data_dir}"
    except OSError as e:
        return False, f"data dir not writable: {data_dir} ({e})"


def check_manifest(root):
    path = root / ".claude-plugin" / "plugin.json"
    try:
        name = json.loads(path.read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError) as e:
        return False, f"plugin manifest unreadable: {path} ({e})"
    return name == "career-hunter", f"plugin manifest name={name!r}"


def check_hooks(root):
    path = root / "hooks" / "hooks.json"
    if not path.exists():
        return True, "hooks file absent (not created yet)"
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, f"hooks file invalid: {path} ({e})"
    return True, "hooks file valid JSON"


def check_template(data_dir):
    try:
        configured = json.loads((data_dir / "profile.json").read_text(encoding="utf-8")).get("cv_template")
    except (OSError, ValueError, AttributeError):
        configured = None
    if not configured:
        return True, "no CV template configured (optional)"
    d = data_dir / "cv-template"
    missing = [n for n in ("template.docx", "template.txt", "template.json") if not (d / n).is_file()]
    if missing:
        return False, f"CV template set in the profile but {d} lacks {', '.join(missing)}: re-run setup group 6"
    return True, "CV template imported"


def _installed_state(data_dir):
    """The state.json dict when routines are installed, else None (absent, unreadable, malformed or removed)."""
    try:
        state = json.loads((data_dir / "routines" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    if isinstance(state, dict) and isinstance(state.get("routines"), list) and state["routines"]:
        return state
    return None


def _same_root(a, b):
    try:
        return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))
    except (OSError, ValueError, TypeError):
        return False


def routine_problems(data_dir, root):
    """Schedule problems the owner fixes by saying 'apply schedule'."""
    out = []
    state = _installed_state(data_dir)
    if state and not _same_root(state.get("plugin_root"), root):
        out.append("schedule points at an old plugin version; say 'apply schedule'")
    try:
        if json.loads((data_dir / "settings.json").read_text(encoding="utf-8")).get("scheduler_pending") is True:
            out.append("settings changed and the schedule is not updated; say 'apply schedule'")
    except (OSError, ValueError, AttributeError, RecursionError):
        pass
    return out


def check_routines(data_dir, root):
    problems = routine_problems(data_dir, root)
    if problems:
        return False, "; ".join(problems)
    return True, "routines schedule current or not installed"


def check_claude(data_dir):
    path = shutil.which("claude")
    if path:
        return True, f"claude on PATH: {path}"
    if _installed_state(data_dir):
        return False, "claude not on PATH but routines are installed: the scheduled runs will do nothing"
    return True, "claude not on PATH (routines need it; interactive use does not)"


def main(argv=None, plugin_root=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    root = plugin_root or ROOT
    data_dir = args.data_dir or resolve_data_dir()
    results = [check_python(), check_interpreter(), check_data_dir(data_dir),
               check_manifest(root), check_hooks(root), check_template(data_dir),
               check_claude(data_dir), check_routines(data_dir, root)]
    for ok, msg in results:
        print(f"{'OK' if ok else 'FAIL'} {msg}")
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())

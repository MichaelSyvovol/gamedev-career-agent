import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import routines as R  # noqa: E402
from hunter import settings as S  # noqa: E402
from hunter.datadir import resolve_data_dir, write_atomic  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parents[1]


def _state_path(root: Path) -> Path:
    return root / "routines" / "state.json"


def _state(root: Path):
    try:
        return json.loads(_state_path(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise ValueError(f"routines state unreadable: {e}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Print the scheduler commands for the routines; never runs them.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    plan = sub.add_parser("plan", help="print the commands that apply the schedule from settings.json")
    plan.add_argument("--os", choices=("windows", "cron"), default="windows" if os.name == "nt" else "cron")
    rec = sub.add_parser("record", help="note that the owner applied the printed plan")
    mode = rec.add_mutually_exclusive_group(required=True)
    mode.add_argument("--installed", action="store_true")
    mode.add_argument("--removed", action="store_true", help="note that the owner removed the schedule")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    try:
        settings = S.load(root)
        if a.cmd == "plan":
            if a.os == "windows":
                cmds = R.windows_commands(settings, PLUGIN_ROOT)
            else:
                claude = shutil.which("claude")
                if not claude:
                    raise ValueError("claude is not on PATH; cron needs its absolute path, so install it first")
                cmds = [R.cron_command(settings, PLUGIN_ROOT, os.path.abspath(claude))]
            print(json.dumps({"os": a.os, "commands": cmds, "remove": R.remove_commands(a.os)}, ensure_ascii=False,
                             indent=2))
        elif a.cmd == "record" and a.removed:
            state = _state(root) or {"plugin_root": str(PLUGIN_ROOT)}
            state.update(routines=[], removed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            _state_path(root).parent.mkdir(parents=True, exist_ok=True)
            write_atomic(_state_path(root), json.dumps(state, ensure_ascii=False, indent=2))
            print("recorded")
        elif a.cmd == "record":
            state = {"plugin_root": str(PLUGIN_ROOT), "routines": [n for n in R.ROUTINES if settings["routines"][n]["enabled"]],
                     "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            _state_path(root).parent.mkdir(parents=True, exist_ok=True)
            write_atomic(_state_path(root), json.dumps(state, ensure_ascii=False, indent=2))
            S.clear_pending(root)
            print("recorded")
        else:
            state = _state(root)
            print(json.dumps({"installed": state, "scheduler_pending": bool(settings.get("scheduler_pending")),
                              "plugin_root": str(PLUGIN_ROOT),
                              "plugin_root_changed": bool(state and state.get("routines")) and state.get("plugin_root") != str(PLUGIN_ROOT)},
                             ensure_ascii=False, indent=2))
    except (OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

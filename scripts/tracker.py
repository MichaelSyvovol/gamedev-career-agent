import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import tracker  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read the Career Hunter tracker, or move an item to a state the agent may set.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    h = sub.add_parser("history")
    h.add_argument("--id", default=None)
    st = sub.add_parser("set", help="drafted, rejected, closed, discovered or scored only; the owner moves the rest")
    st.add_argument("--id", required=True)
    st.add_argument("--state", required=True)
    st.add_argument("--note", default="")
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "set":
        try:
            tracker.set_state(root, a.id, a.state, a.note)
        except (ValueError, TimeoutError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        print(f"{a.id}: {a.state}")
        return 0
    items = tracker.load(root) if a.cmd == "list" else tracker.history(root, a.id)
    for it in items:
        print(json.dumps(it, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import tracker  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read the Career Hunter tracker.")
    ap.add_argument("--root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    h = sub.add_parser("history")
    h.add_argument("--id", default=None)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    items = tracker.load(root) if a.cmd == "list" else tracker.history(root, a.id)
    sys.stdout.reconfigure(encoding="utf-8")
    for it in items:
        print(json.dumps(it, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

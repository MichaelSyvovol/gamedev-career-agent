import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import board  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Board data, owner moves and the static HTML fallback.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, flag in (("export", "--out"), ("pull", "--in"), ("html", "--out")):
        sub.add_parser(name).add_argument(flag, dest="path", type=Path, required=True)
    tabs = sub.add_parser("export-tabs", help="Today and Settings tab data for the sync push")
    tabs.add_argument("--out", dest="path", type=Path, required=True)
    tabs.add_argument("--db-settings", type=Path, required=True,
                      help="the db's settings/current record as JSON (null when absent)")
    sub.add_parser("submit-intent", help="run right before the final Submit click of a board-approved job").add_argument(
        "--id", required=True)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    root = a.root or resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "submit-intent":
        try:
            path = board.submit_intent(root, a.id)
        except (OSError, ValueError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        print(f"wrote {path} (valid {board.INTENT_TTL // 60} minutes)")
        return 0
    if a.cmd == "pull":
        try:
            moves = json.loads(a.path.read_text(encoding="utf-8"))
            results = board.apply_moves(root, moves, run_dir=a.path.parent)
        except (OSError, ValueError, AttributeError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        for r in results:
            print(json.dumps(r, ensure_ascii=False))
        return 0 if all(r["ok"] for r in results) else 1
    if a.cmd == "export-tabs":
        try:
            rec = json.loads(a.db_settings.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        a.path.write_text(json.dumps(board.export_tabs(root, rec), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {a.path}")
        return 0
    cards = board.build_cards(root)
    a.path.write_text(json.dumps(cards, ensure_ascii=False, indent=2) if a.cmd == "export"
                      else board.render_html(cards), encoding="utf-8")
    print(f"wrote {a.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

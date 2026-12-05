import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import settings, summary  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Career Hunter daily summary: today/<date>.json and the Telegram text.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "text"):
        p = sub.add_parser(name)
        p.add_argument("--date", default=datetime.now(timezone.utc).date().isoformat(), help="YYYY-MM-DD (UTC)")
    a = ap.parse_args(argv)
    root = resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        doc = summary.build(root, date.fromisoformat(a.date))
        if a.cmd == "build":
            print(root / "today" / f"{a.date}.json")
        else:
            try:
                lang = settings.load(root)["summary"]["language"]
            except ValueError:
                lang = "en"
            print(summary.text(doc, lang))
    except (OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

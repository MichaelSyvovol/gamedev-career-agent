import argparse
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import settings, summary  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Career Hunter daily summary: today/<date>.json and the Telegram text.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "text"):
        p = sub.add_parser(name)
        p.add_argument("--date", default=datetime.now().astimezone().date().isoformat(), help="YYYY-MM-DD, default today (local); names today/<date>.json, the content covers the last 24 hours")
    a = ap.parse_args(argv)
    root = resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        f = root / "today" / f"{date.fromisoformat(a.date).isoformat()}.json"
        if a.cmd == "build" or not f.is_file():
            doc = summary.build(root, date.fromisoformat(a.date))
        else:
            doc = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or time.time() - f.stat().st_mtime > 7200:
                raise ValueError(f"stale or invalid {f.name}: run summary.py build first")
        if a.cmd == "build":
            print(f)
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

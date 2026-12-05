import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import accounts  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Record which job sites the owner has an account on. Never stores passwords, tokens or codes.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("--json", action="store_true", help="print one JSON array instead of one object per line")
    r = sub.add_parser("record")
    r.add_argument("--site", required=True)
    r.add_argument("--registered", action="store_true")
    r.add_argument("--profile-filled", action="store_true")
    r.add_argument("--profile-url", default=None)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "record":
        try:
            accounts.record(root, a.site, a.registered, a.profile_filled, a.profile_url)
        except ValueError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 1
        print(f"{a.site}: recorded")
        return 0
    rows = accounts.load(root)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    for row in [] if a.json else rows:
        print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

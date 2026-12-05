import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import watchlist  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402

PRESET = Path(__file__).resolve().parent.parent / "presets" / "gamedev" / "studios.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Company watchlist: the owner's companies first, then the preset studios; reads their public ATS job APIs.")
    ap.add_argument("--data-dir", type=Path, default=None)
    ap.add_argument("--preset", type=Path, default=PRESET)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--name", required=True)
    a.add_argument("--url")
    sub.add_parser("remove").add_argument("--name", required=True)
    sub.add_parser("list").add_argument("--json", action="store_true", help="print every entry as one JSON array")
    for c in ("enable", "disable"):
        sub.add_parser(c).add_argument("--name", required=True)
    for c in ("preset-on", "preset-off"):
        sub.add_parser(c)
    f = sub.add_parser("fetch")
    f.add_argument("--out", type=Path, default=None, help="write postings JSON here instead of stdout")
    f.add_argument("--status-out", type=Path, default=None, help="write {failed, read} JSON here")
    a = ap.parse_args(argv)
    d = a.data_dir or resolve_data_dir()
    try:
        if a.cmd == "add":
            row = watchlist.add(d, a.name, a.url, a.preset)
            print(f"added {row['name']}: " + (f"{row['ats']}/{row['slug']}" if row["ats"] else "no supported ATS found; kept unresolved (browser consent needed)"))
        elif a.cmd == "remove":
            n = watchlist.remove(d, a.name)
            print(f"removed {n}" if n else f"refused: no owner entry named {a.name!r}", file=sys.stdout if n else sys.stderr)
            return 0 if n else 1
        elif a.cmd == "list":
            sys.stdout.reconfigure(encoding="utf-8")
            rows = watchlist.load(d, a.preset)
            if a.json:
                print(json.dumps(rows, ensure_ascii=False, indent=2))
            for r in [] if a.json else rows:
                print(f"{'on ' if r.get('enabled', True) else 'off'} {r.get('origin'):6} {r.get('name')} ({r.get('ats') or 'unresolved'}/{r.get('slug') or '-'})")
        elif a.cmd in ("enable", "disable"):
            n = watchlist.set_enabled(d, a.cmd == "enable", a.preset, name=a.name)
            print(f"{a.cmd}d {n}" if n else f"refused: no entry named {a.name!r}", file=sys.stdout if n else sys.stderr)
            return 0 if n else 1
        elif a.cmd.startswith("preset-"):
            print(f"{a.cmd}: {watchlist.set_enabled(d, a.cmd == 'preset-on', a.preset, block=True)} studios")
        else:
            res = watchlist.fetch(d, a.preset)
            data = json.dumps([o.to_dict() for o in res["postings"]], ensure_ascii=False, indent=2)
            if a.out:
                a.out.parent.mkdir(parents=True, exist_ok=True)
                a.out.write_text(data, encoding="utf-8")
            else:
                sys.stdout.reconfigure(encoding="utf-8")
                print(data)
            status = {"read": res["read"], "failed": res["failed"]}
            if a.status_out:
                a.status_out.parent.mkdir(parents=True, exist_ok=True)
                a.status_out.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"read {len(res['read'])} studios, failed {len(res['failed'])}, postings {len(res['postings'])}", file=sys.stderr)
    except (OSError, ValueError, KeyError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

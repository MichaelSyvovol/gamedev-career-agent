import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import market  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Salary market points and matrix.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    src = add.add_mutually_exclusive_group(required=True)
    src.add_argument("--json", dest="point")
    src.add_argument("--file", dest="file", type=Path)
    sub.add_parser("build")
    sub.add_parser("export").add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if a.cmd == "add":
            raw = json.loads(a.file.read_text(encoding="utf-8") if a.file else a.point)
            p = market.add(root, raw)
            print(f"added {market.key(p.role, p.level, p.market)}")
        elif a.cmd == "build":
            print(f"built {len(market.rebuild(root)['matrix'])} cells")
        else:
            a.out.write_text(json.dumps(market.cells(root), ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"wrote {a.out}")
    except (ValueError, KeyError, TypeError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

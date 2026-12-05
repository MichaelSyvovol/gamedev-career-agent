import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import store  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.models import Opportunity  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Keep full posting text and skip postings seen in earlier runs.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="write only unseen postings to --out")
    n.add_argument("--in", dest="src", type=Path, required=True)
    n.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("save", help="store postings with their full text")
    s.add_argument("--in", dest="src", type=Path, required=True)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    try:
        opps = [Opportunity.from_dict(d) for d in json.loads(a.src.read_text(encoding="utf-8"))]
        if a.cmd == "new":
            new, seen = store.split_new(root, opps)
            a.out.write_text(json.dumps([o.to_dict() for o in new], ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"new {len(new)}, seen {len(seen)}")
        else:
            print(f"saved {len(store.save(root, opps))}")
    except (OSError, ValueError, TypeError, AttributeError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

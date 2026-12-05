import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import store  # noqa: E402
from hunter.models import Opportunity  # noqa: E402

LINKS = "backfill-links.json"  # {posting id: {"run": folder, "digest": path or null}}


def backfill(runs: Path, root: Path) -> dict:
    links_path = root / LINKS
    try:
        links = json.loads(links_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        links = {}
    res = {"stored": 0, "duplicates": 0, "errors": []}
    for f in sorted(Path(runs).glob("*/postings.json")):
        try:
            items = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(items, list):
                raise ValueError("not a list")
        except (OSError, ValueError) as e:
            res["errors"].append(f"{f.parent.name}: unreadable postings.json ({e})")
            continue
        digest = f.parent / "digest.md"
        for d in items:
            try:
                o = Opportunity.from_dict(d)
                if store.load_posting(root, o.id) is not None:
                    res["duplicates"] += 1
                    links.setdefault(o.id, {"run": f.parent.name, "digest": str(digest) if digest.is_file() else None})
                    continue
                store.save(root, [o])
            except (ValueError, TypeError, AttributeError, OSError) as e:
                res["errors"].append(f"{f.parent.name}: {type(e).__name__}: {e}")
                continue
            links[o.id] = {"run": f.parent.name, "digest": str(digest) if digest.is_file() else None}
            res["stored"] += 1
    root.mkdir(parents=True, exist_ok=True)
    tmp = links_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(links, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, links_path)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Store every runs/*/postings.json posting once (safe to re-run).")
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path, default=None, help="default: the parent of --runs")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    r = backfill(a.runs, a.data_dir or a.runs.parent)
    print(f"stored {r['stored']}, duplicates skipped {r['duplicates']}, errors {len(r['errors'])}")
    for e in r["errors"]:
        print(f"- {e}", file=sys.stderr)
    return 1 if r["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())

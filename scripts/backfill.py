import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import store, tracker  # noqa: E402
from hunter.datadir import job_dir, write_atomic  # noqa: E402
from hunter.models import Opportunity  # noqa: E402

LINKS = "backfill-links.json"  # {posting id: {"run": folder, "digest": path or null, optional "job": drafts folder under jobs/}}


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


def link_drafts(root: Path, mapping: dict[str, str]) -> tuple[dict, list]:
    """Write the `job` alias for tracker ids whose drafts sit in another folder. Never renames or moves anything."""
    try:
        links = json.loads((root / LINKS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        links = {}
    ids = [r["id"] for r in tracker.load(root)]
    tracked = set(ids)
    linked, left = {}, []
    by_key: dict[tuple, list[str]] = {}
    for d in sorted((root / "jobs").glob("*/posting.json")):
        try:
            p = json.loads(d.read_text(encoding="utf-8"))
            by_key.setdefault((p["company"], p["title"]), []).append(d.parent.name)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    for i in ids:
        folder = mapping.get(i)
        if folder is None and ((root / "jobs" / i).is_dir() or isinstance(links.get(i), dict) and links[i].get("job")):
            continue
        if folder is None:
            o = store.load_posting(root, i)
            hits = by_key.get((o.company, o.title), []) if o else []
            folder = hits[0] if len(hits) == 1 else None
        try:
            ok = (folder is not None and job_dir(root, folder, create=False).is_dir()
                  and (folder == i or folder not in tracked))  # never alias onto another tracked id's own folder
        except ValueError:
            ok = False
        if not ok:
            left.append(i)
            continue
        links.setdefault(i, {"run": None, "digest": None})["job"] = folder
        linked[i] = folder
    left += [i for i in mapping if i not in ids]
    if linked:
        write_atomic(root / LINKS, json.dumps(links, ensure_ascii=False, indent=2))
    return linked, sorted(set(left))


def main_link_drafts(argv) -> int:
    ap = argparse.ArgumentParser(prog="backfill.py link-drafts", description="Link drafts folders not named after their tracker id.")
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--map", action="append", default=[], metavar="ID=FOLDER", help="owner-supplied link; repeatable")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        mapping = dict(m.split("=", 1) for m in a.map)
    except ValueError:
        print("--map needs ID=FOLDER", file=sys.stderr)
        return 2
    linked, left = link_drafts(a.data_dir, mapping)
    for i, f in linked.items():
        print(f"linked {i} -> jobs/{f}")
    folders = {f for f in (a.data_dir / "jobs").glob("*") if f.is_dir()} if (a.data_dir / "jobs").is_dir() else set()
    for i in left:
        print(f"not linked: {i}")
    taken = set(linked.values())
    tracked = {r["id"] for r in tracker.load(a.data_dir)}
    for f in sorted(folders):
        if f.name not in taken and f.name not in tracked:
            print(f"unmatched folder: {f.name}")
    return 1 if left else 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["link-drafts"]:
        return main_link_drafts(argv[1:])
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

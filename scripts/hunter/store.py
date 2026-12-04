from __future__ import annotations

import json
import sys
from pathlib import Path

from .datadir import _JOB_ID
from .dedupe import _same_place, dedupe_key
from .models import Opportunity
from . import tracker


def _dir(root: Path) -> Path:
    d = Path(root) / "postings"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(root: Path, id: str) -> Path:
    if not isinstance(id, str) or not _JOB_ID.fullmatch(id) or ".." in id or id == "index":
        raise ValueError(f"invalid posting id {id!r}: use 1-80 letters, digits, '.', '_' or '-'")
    return _dir(root) / f"{id}.json"


def _index(root: Path) -> dict[str, dict[str, str]]:
    # key -> {posting id: location_terms}
    p = Path(root) / "postings" / "index.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and all(isinstance(v, dict) for v in data.values()):
            return data
    except ValueError:
        pass
    print(f"warning: {p} is corrupt, treating the posting index as empty", file=sys.stderr)
    return {}


def save(root: Path, opps: list[Opportunity]) -> list[str]:
    paths = [_path(root, o.id) for o in opps]  # validate every id before writing anything
    # shortcut: index rewrite is not locked, fine for one run at a time.
    index = _index(root)
    for o, p in zip(opps, paths):
        p.write_text(json.dumps(o.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        index.setdefault(dedupe_key(o), {})[o.id] = o.location_terms
    (_dir(root) / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return [o.id for o in opps]


def load_posting(root: Path, id: str) -> Opportunity | None:
    p = _path(root, id)
    return Opportunity.from_dict(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else None


def seen_keys(root: Path) -> set[str]:
    return {r["key"] for r in tracker.load(root) if r.get("key")} | set(_index(root))


def split_new(root: Path, opps: list[Opportunity]) -> tuple[list[Opportunity], list[Opportunity]]:
    # Tracker rows carry no location, so a tracker-only key counts as seen for any place.
    # A key in the store index is seen only when a stored posting's location overlaps.
    index = _index(root)
    tracker_keys = {r["key"] for r in tracker.load(root) if r.get("key")}
    new, old = [], []
    for o in opps:
        k = dedupe_key(o)
        if k in index:
            seen = any(_same_place(loc, o.location_terms) for loc in index[k].values())
        else:
            seen = k in tracker_keys
        (old if seen else new).append(o)
    return new, old

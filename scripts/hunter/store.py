from __future__ import annotations

import json
from pathlib import Path

from .datadir import _JOB_ID
from .dedupe import dedupe_key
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


def _index(root: Path) -> dict[str, str]:
    p = Path(root) / "postings" / "index.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save(root: Path, opps: list[Opportunity]) -> list[str]:
    # shortcut: index rewrite is not locked, fine for one run at a time.
    index = _index(root)
    ids = []
    for o in opps:
        _path(root, o.id).write_text(json.dumps(o.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        index[dedupe_key(o)] = o.id
        ids.append(o.id)
    (_dir(root) / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return ids


def load_posting(root: Path, id: str) -> Opportunity | None:
    p = _path(root, id)
    return Opportunity.from_dict(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else None


def seen_keys(root: Path) -> set[str]:
    return {r["key"] for r in tracker.load(root) if r.get("key")} | set(_index(root))


def split_new(root: Path, opps: list[Opportunity]) -> tuple[list[Opportunity], list[Opportunity]]:
    seen = seen_keys(root)
    new, old = [], []
    for o in opps:
        (old if dedupe_key(o) in seen else new).append(o)
    return new, old

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .models import Opportunity

COLUMNS = ("id", "company", "title", "url", "state", "score", "band", "updated")
_CHAIN = ["discovered", "scored", "drafted", "approved", "applied", "replied", "interview", "offer"]
STATES = ("discovered", "filtered-out", "scored", "drafted", "approved", "applied",
          "replied", "interview", "offer", "rejected", "closed")
TRANSITIONS: dict[str, set[str]] = {
    s: set(_CHAIN[i + 1:]) | {"rejected", "closed"} for i, s in enumerate(_CHAIN)
}
TRANSITIONS["discovered"] |= {"filtered-out"}
TRANSITIONS["scored"] |= {"filtered-out"}
TRANSITIONS["filtered-out"] = {"closed"}
TRANSITIONS["rejected"] = {"closed"}
TRANSITIONS["closed"] = set()

LOCK_TIMEOUT = 5.0
STALE_AFTER = 60.0
RETRY_FOR = 5.0


def _retry(fn):
    deadline = time.monotonic() + RETRY_FOR
    while True:
        try:
            return fn()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.05)


def _is_stale(lock: Path) -> bool:
    return time.time() - lock.stat().st_mtime > STALE_AFTER


def _reap(lock: Path) -> None:
    # Renaming is atomic: only one process can claim the stale lock; re-check what we actually got.
    mine = lock.with_name(f"{lock.name}.{os.getpid()}.{time.monotonic_ns()}")
    os.rename(lock, mine)
    try:
        if time.time() - mine.stat().st_mtime <= STALE_AFTER:
            try:
                os.link(mine, lock)
            except OSError:
                pass
    finally:
        mine.unlink(missing_ok=True)


@contextmanager
def _locked(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / "tracker.lock"
    deadline = time.monotonic() + LOCK_TIMEOUT
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            pass
        except PermissionError:
            pass  # Windows: lock being deleted by its owner right now
        try:
            if _is_stale(lock):
                _reap(lock)
        except OSError:
            continue
        if time.monotonic() > deadline:
            raise TimeoutError(f"tracker lock busy: {lock}")
        time.sleep(0.01)
    try:
        yield
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def _clean(v) -> str:
    return " ".join(str(v).replace("\t", " ").splitlines())


def load(root: Path) -> list[dict]:
    path = Path(root) / "tracker.tsv"
    if not path.exists():
        return []
    rows = []
    for line in _retry(lambda: path.read_text(encoding="utf-8")).splitlines()[1:]:
        if not line:
            continue
        r = dict(zip(COLUMNS, line.split("\t")))
        r["score"] = float(r["score"]) if r.get("score") else None
        rows.append(r)
    return rows


def history(root: Path, id: str | None = None) -> list[dict]:
    path = Path(root) / "history.jsonl"
    if not path.exists():
        return []
    events = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [e for e in events if id is None or e["id"] == id]


def upsert(root: Path, o: Opportunity, state: str, score: float | None = None,
           band: str | None = None, note: str = "") -> None:
    root = Path(root)
    if state not in STATES:
        raise ValueError(f"unknown state: {state}")
    with _locked(root):
        rows = {r["id"]: r for r in load(root)}
        old = rows.get(o.id)
        prev = old["state"] if old else None
        if prev and state != prev and state not in TRANSITIONS[prev]:
            raise ValueError(f"forbidden transition {prev} -> {state} for {o.id}")
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows[o.id] = {
            "id": o.id, "company": o.company, "title": o.title, "url": o.source_url, "state": state,
            "score": score if score is not None else (old or {}).get("score"),
            "band": band if band is not None else (old or {}).get("band") or "",
            "updated": ts,
        }
        lines = ["\t".join(COLUMNS)] + [
            "\t".join("" if r[c] is None else _clean(r[c]) for c in COLUMNS) for r in rows.values()]
        tmp = root / "tracker.tsv.tmp"
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        _retry(lambda: os.replace(tmp, root / "tracker.tsv"))
        with open(root / "history.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"ts": ts, "id": o.id, "from": prev, "to": state, "note": note},
                               ensure_ascii=False) + "\n")

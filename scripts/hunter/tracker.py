from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .dedupe import dedupe_key
from .models import Opportunity

COLUMNS = ("id", "company", "title", "url", "state", "score", "band", "updated", "sources", "published", "key")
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
OWNER_STATES = ("approved", "applied", "replied", "interview", "offer")
SETTABLE_STATES = ("discovered", "scored", "drafted", "rejected", "closed")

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
def _locked(root: Path, name: str = "tracker.lock"):
    root.mkdir(parents=True, exist_ok=True)
    lock = root / name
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
    lines = _retry(lambda: path.read_text(encoding="utf-8")).splitlines()
    header = lines[0].split("\t") if lines else []
    for line in lines[1:]:
        if not line:
            continue
        r = {c: "" for c in COLUMNS} | dict(zip(header, line.split("\t")))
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
           band: str | None = None, note: str = "", key: str | None = None) -> None:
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
            "sources": ";".join(o.sources) or (old or {}).get("sources") or "",
            "published": o.published or (old or {}).get("published") or "",
            "key": key or (old or {}).get("key") or dedupe_key(o),
        }
        _save(root, rows, ts, o.id, prev, state, note)


def _save(root: Path, rows: dict, ts: str, id: str, prev: str | None, state: str, note: str) -> None:
    """Write tracker.tsv and append the history line; the caller holds the lock."""
    lines = ["\t".join(COLUMNS)] + [
        "\t".join("" if r[c] is None else _clean(r[c]) for c in COLUMNS) for r in rows.values()]
    tmp = root / "tracker.tsv.tmp"
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    _retry(lambda: os.replace(tmp, root / "tracker.tsv"))
    with open(root / "history.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"ts": ts, "id": id, "from": prev, "to": state, "note": note}, ensure_ascii=False) + "\n")


def revert(root: Path, id: str, expected: str, to: str, note: str) -> None:
    """Undo one recorded move: only while the card is `expected` and its latest history entry is that move
    (`to` -> `expected` with this `note`). Bypasses TRANSITIONS, which forbids backward moves."""
    root = Path(root)
    with _locked(root):
        rows = {r["id"]: r for r in load(root)}
        row = rows.get(id)
        if row is None:
            raise ValueError(f"no tracker row with id {id}")
        if row["state"] != expected:
            raise ValueError(f"{id} is {row['state']} now, not {expected}")
        last = (history(root, id) or [{}])[-1]
        if (last.get("note"), last.get("from"), last.get("to")) != (note, to, expected):
            raise ValueError(f"the latest change of {id} is not {note} ({to} -> {expected})")
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rows[id] = {**row, "state": to, "updated": ts}
        _save(root, rows, ts, id, expected, to, f"undo {note}")


def _move(root: Path, id: str, state: str, note: str) -> None:
    row = next((r for r in load(root) if r["id"] == id), None)
    if row is None:
        raise ValueError(f"no tracker row with id {id}")
    o = Opportunity(id=id, title=row["title"], company=row["company"], source_url=row["url"],
                    sources=[x for x in row["sources"].split(";") if x], published=row["published"] or None)
    upsert(root, o, state, note=note)


def set_state(root: Path, id: str, state: str, note: str = "") -> None:
    if state in OWNER_STATES:
        raise ValueError(f"{state} is moved by the owner, not by the agent")
    if state not in SETTABLE_STATES:
        raise ValueError(f"state must be one of: {', '.join(SETTABLE_STATES)}")
    _move(root, id, state, note)


def owner_move(root: Path, id: str, state: str, note: str = "") -> None:
    # approved needs a matching draft hash, so it goes only through board.apply_moves
    if state == "approved":
        raise ValueError("approved is set only by apply_moves with a matching draft_hash")
    if state not in STATES:
        raise ValueError(f"unknown state: {state}")
    if state == "applied":  # every applied card gets an evidence file; a hook-written one is kept
        _to_applied(root, id, {"via": "owner"}, note, keep=True)
    else:
        _move(root, id, state, note)


def applied_file(root: Path, id: str) -> Path:
    """<data>/approvals/applied-<id>.json: outside jobs/, so only plugin code writes it (the gate protects approvals/)."""
    from .datadir import job_dir
    job_dir(Path(root), id, create=False)  # validates the id, which becomes part of a file name
    return Path(root) / "approvals" / f"applied-{id}.json"


def _to_applied(root: Path, id: str, evidence: dict, note: str, keep: bool = False) -> None:
    from .datadir import write_atomic
    path = applied_file(root, id)
    old = path.read_bytes() if path.exists() else None
    if old is None or not keep:
        path.parent.mkdir(parents=True, exist_ok=True)
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_atomic(path, json.dumps({"at": at, **evidence}, ensure_ascii=False, indent=2))
    try:
        _move(root, id, "applied", note)
    except BaseException:
        try:  # the row may already be written when only the history append failed: then the evidence stays
            moved = any(r["id"] == id and r["state"] == "applied" for r in load(root))
        except Exception:
            moved = False
        if not moved:
            path.unlink(missing_ok=True) if old is None else write_atomic(path, old)
        raise


def confirm_applied(root: Path, id: str, evidence: dict) -> None:
    """applied after a confirmed send or allowed final submit; only from approved, anything else changes nothing."""
    row = next((r for r in load(root) if r["id"] == id), None)
    if row is None or row["state"] != "approved":
        print(f"confirm_applied: {id} is {row['state'] if row else 'not tracked'}, not approved; nothing moved",
              file=sys.stderr)
        return
    _to_applied(root, id, evidence, "confirmed send")

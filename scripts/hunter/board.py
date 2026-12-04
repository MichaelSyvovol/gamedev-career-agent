from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path

from . import store, tracker
from .datadir import job_dir
from .models import Opportunity

DRAFT_FILES = ("cv.md", "cover-letter.txt", "email.txt")
_APPLIED = ("applied", "replied", "interview", "offer")
COLUMNS = (*tracker._CHAIN, "rejected", "closed", "filtered-out")


def readiness(job_dir: Path) -> dict[str, bool]:
    has = lambda n: (job_dir / n).is_file()  # noqa: E731
    try:
        check = json.loads((job_dir / "factcheck.json").read_text(encoding="utf-8"))
        clean = check["verdict"] == "clean" and not check["problems"]
    except (OSError, ValueError, KeyError, TypeError):
        clean = False
    return {"cv": has("cv.md"), "pdf": has("cv.pdf"), "cover_letter": has("cover-letter.txt"),
            "email": has("email.txt"), "factcheck": clean}


def draft_hash(job_dir: Path) -> str:
    h = hashlib.sha256()
    for n in DRAFT_FILES:
        p = job_dir / n
        h.update(n.encode() + b"\0" + (p.read_bytes() if p.is_file() else b"") + b"\0")
    return h.hexdigest()


def _summary(text: str) -> str:
    return "\n".join([l.strip() for l in text.splitlines() if l.strip()][:3])[:300]


def card(row: dict, posting: Opportunity | None, job: Path | None, market: dict | None,
         starred: set[str] = frozenset()) -> dict:
    return {
        "id": row["id"], "title": row["title"], "company": row["company"], "url": row["url"],
        "source": row["sources"].split(";")[0] if row["sources"] else "",
        "score": row["score"], "band": row["band"], "known": None,
        "summary": _summary(posting.text) if posting else "", "state": row["state"],
        "readiness": readiness(job) if job else readiness(Path("/nonexistent")),
        "applied": bool(posting and posting.applied) or row["state"] in _APPLIED,
        "star": row["company"] in starred, "market": market,
    }


def build_cards(root: Path, starred: set[str] = frozenset()) -> list[dict]:
    out = []
    for r in tracker.load(root):
        job = job_dir(root, r["id"], create=False)
        out.append(card(r, store.load_posting(root, r["id"]), job if job.is_dir() else None, None, starred))
    return out


def apply_moves(root: Path, moves: list[dict]) -> list[dict]:
    results = []
    for m in moves:
        id, to = m.get("id"), m.get("to")
        try:
            if to == "approved":
                job = job_dir(root, id, create=False)
                if not job.is_dir() or m.get("draft_hash") != draft_hash(job):
                    raise ValueError("draft_hash does not match the current drafts")
                tracker._move(root, id, "approved", "approved on the board")
                (job / "approved.json").write_text(json.dumps({
                    "draft_hash": m["draft_hash"], "via": "board",
                    "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=2),
                    encoding="utf-8")
            else:
                tracker.owner_move(root, id, to, "moved on the board")
            results.append({"id": id, "ok": True, "reason": ""})
        except (ValueError, TimeoutError, OSError, TypeError) as e:
            results.append({"id": id, "ok": False, "reason": str(e)})
    return results


def render_html(cards: list[dict]) -> str:
    e = html.escape
    cols = []
    for s in COLUMNS:
        items = "".join(
            f'<li><a href="{e(c["url"], quote=True)}">{e(c["title"])}</a> {e(c["company"])}'
            f'{" *" if c["star"] else ""} <small>{e(str(c["score"] if c["score"] is not None else "-"))} '
            f'{e(c["band"])}</small><br><small>{e(c["summary"]).replace(chr(10), "<br>")}</small></li>'
            for c in cards if c["state"] == s)
        cols.append(f"<section><h2>{e(s)}</h2><ul>{items}</ul></section>")
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>Career Hunter board</title>"
            "<style>body{font:14px sans-serif}main{display:flex;gap:8px;overflow-x:auto}"
            "section{min-width:220px}li{margin-bottom:8px}</style></head><body>"
            "<p><strong>This board is static: changes are not saved.</strong> Use the live board to move items.</p>"
            f"<main>{''.join(cols)}</main></body></html>")

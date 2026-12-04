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
READY_KEYS = ("cv", "pdf", "cover_letter", "email", "factcheck")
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
        data = (job_dir / n).read_bytes()  # FileNotFoundError when a draft is missing
        h.update(n.encode() + b"\n" + str(len(data)).encode() + b"\n" + data)
    return h.hexdigest()


def _known(root: Path) -> dict[str, float]:
    out: dict[str, float] = {}
    for p in sorted((Path(root) / "runs").glob("*/result.json")):  # oldest first, newest wins
        try:
            res = json.loads(p.read_text(encoding="utf-8"))
            for key in ("shortlist", "needs_verification", "below_threshold"):
                for e in res.get(key, []):
                    if isinstance(e, dict) and e.get("known_share") is not None:
                        out[e["id"]] = e["known_share"]
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            continue
    return out


def _summary(text: str) -> str:
    return "\n".join([l.strip() for l in text.splitlines() if l.strip()][:3])[:300]


def card(row: dict, posting: Opportunity | None, job: Path | None, market: dict | None,
         starred: set[str] = frozenset(), known: float | None = None) -> dict:
    return {
        "id": row["id"], "title": row["title"], "company": row["company"], "url": row["url"],
        "source": row["sources"].split(";")[0] if row["sources"] else "",
        "score": row["score"], "band": row["band"], "known": known,
        "summary": _summary(posting.text) if posting else "", "state": row["state"],
        "readiness": readiness(job) if job else dict.fromkeys(READY_KEYS, False),
        "applied": bool(posting and posting.applied) or row["state"] in _APPLIED,
        "star": row["company"] in starred, "market": market,
    }


def build_cards(root: Path, starred: set[str] = frozenset()) -> list[dict]:
    out, known = [], _known(root)
    for r in tracker.load(root):
        job = job_dir(root, r["id"], create=False)
        out.append(card(r, store.load_posting(root, r["id"]), job if job.is_dir() else None, None, starred, known.get(r["id"])))
    return out


def _approve(root: Path, id: str, want: str | None) -> None:
    job = job_dir(root, id, create=False)
    try:
        current = draft_hash(job)
    except OSError:
        raise ValueError("no complete draft to approve") from None
    if want != current:
        raise ValueError("draft_hash does not match the current drafts")
    rec = job / "approved.json"
    old = rec.read_bytes() if rec.exists() else None
    rec.write_text(json.dumps({"draft_hash": current, "via": "board", "approved_at": datetime.now(
        timezone.utc).isoformat(timespec="seconds")}, indent=2), encoding="utf-8")
    try:
        tracker._move(root, id, "approved", "approved on the board")
    except BaseException:
        rec.unlink(missing_ok=True) if old is None else rec.write_bytes(old)
        raise


def apply_moves(root: Path, moves: list[dict]) -> list[dict]:
    results = []
    for m in moves:
        id = m.get("id") if isinstance(m, dict) else None
        try:
            if not isinstance(m, dict):
                raise ValueError("move must be an object")
            if m.get("to") == "approved":
                _approve(root, id, m.get("draft_hash"))
            else:
                tracker.owner_move(root, id, m.get("to"), "moved on the board")
            results.append({"id": id, "ok": True, "reason": ""})
        except (ValueError, TimeoutError, OSError, TypeError) as e:
            results.append({"id": id, "ok": False, "reason": str(e)})
    return results


def _link(c: dict) -> str:
    t = html.escape(c["title"])
    if c["url"].lower().startswith(("http://", "https://")):
        return f'<a href="{html.escape(c["url"], quote=True)}">{t}</a>'
    return t


def render_html(cards: list[dict]) -> str:
    e = html.escape
    cols = []
    for s in COLUMNS:
        items = "".join(
            f'<li>{_link(c)} {e(c["company"])}'
            f'{" *" if c["star"] else ""} <small>{e(str(c["score"] if c["score"] is not None else "-"))} '
            f'{e(c["band"])}</small><br><small>{e(c["summary"]).replace(chr(10), "<br>")}</small></li>'
            for c in cards if c["state"] == s)
        cols.append(f"<section><h2>{e(s)}</h2><ul>{items}</ul></section>")
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>Career Hunter board</title>"
            "<style>body{font:14px sans-serif}main{display:flex;gap:8px;overflow-x:auto}"
            "section{min-width:220px}li{margin-bottom:8px}</style></head><body>"
            "<p><strong>This board is static: changes are not saved.</strong> Use the live board to move items.</p>"
            f"<main>{''.join(cols)}</main></body></html>")

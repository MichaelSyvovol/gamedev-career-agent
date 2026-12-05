from __future__ import annotations

import hashlib
import html
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from . import market as mkt, store, tracker
from .approval import _addrs, board_approved
from .datadir import job_dir, job_folder, write_atomic  # noqa: F401
from .models import Opportunity
from .urls import public_https

DRAFT_FILES = ("cv.md", "cover-letter.txt", "email.txt")
BOUND_FILES = ("cv.docx", "cv.pdf")  # attachments the approval also covers
_APPLIED = ("applied", "replied", "interview", "offer")
READY_KEYS = ("cv", "docx", "pdf", "cover_letter", "email", "factcheck")
COLUMNS = (*tracker._CHAIN, "rejected", "closed", "filtered-out")


def readiness(job_dir: Path, root: Path) -> dict[str, bool]:
    has = lambda n: (job_dir / n).is_file()  # noqa: E731
    try:
        check = json.loads((job_dir / "factcheck.json").read_text(encoding="utf-8"))
        clean = check["verdict"] == "clean" and not check["problems"]
    except (OSError, ValueError, KeyError, TypeError):
        clean = False
    pdf = has("cv.pdf")
    if pdf and (Path(root) / "cv-template" / "template.docx").exists():  # template mode: same test as pdf.py
        try:  # only pdf.py --docx writes the sidecar, naming the cv.docx it converted
            side = json.loads((job_dir / "cv.pdf.json").read_text(encoding="utf-8"))
            pdf = side["docx_sha256"] == hashlib.sha256((job_dir / "cv.docx").read_bytes()).hexdigest()
        except (OSError, ValueError, KeyError, TypeError):
            pdf = False
    return {"cv": has("cv.md"), "docx": has("cv.docx"), "pdf": pdf, "cover_letter": has("cover-letter.txt"),
            "email": has("email.txt"), "factcheck": clean}


def draft_hash(job_dir: Path) -> str:
    h = hashlib.sha256()
    for n in DRAFT_FILES:
        data = (job_dir / n).read_bytes()  # FileNotFoundError when a draft is missing
        h.update(n.encode() + b"\n" + str(len(data)).encode() + b"\n" + data)
    for n in BOUND_FILES:  # only when present, so jobs without them keep their old hash
        if (job_dir / n).is_file():
            data = (job_dir / n).read_bytes()
            h.update(n.encode() + b"\n" + str(len(data)).encode() + b"\n" + data)
    return h.hexdigest()


# shortcut: any address or "apply by email" phrase in the posting or NEXT.md means the email channel; upgrade
# when drafts record the channel explicitly.
_EMAIL_APPLY = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|appl(?:y|ication)s? (?:by|via) e-?mail"
                          r"|send (?:us )?(?:your )?(?:cv|resume|application)", re.IGNORECASE)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _https(url) -> str | None:
    return url if public_https(url) else None


def payload_hash(payload: dict) -> str:
    # Same bytes as the page's JSON.stringify over sorted keys.
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                          .encode("utf-8")).hexdigest()


def payload(job: Path, posting: Opportunity | None, source: str, cv_link: str | None = None) -> dict | None:
    email, letter = _read(job / "email.txt"), _read(job / "cover-letter.txt")
    if email is None or letter is None or not (job / "cv.md").is_file():
        return None
    head, _, rest = email.partition("\n\n")
    fields = dict(re.findall(r"^(Subject|To): *(.*)$", head, re.MULTILINE)) if rest else {}
    said = " ".join(t for t in (posting.text if posting else "", _read(job / "NEXT.md") or "") if t)
    if _EMAIL_APPLY.search(said):
        channel, subject, body = "email", fields.get("Subject") or None, (rest if fields else email).strip()
    else:
        channel, subject, body = ("djinni" if source == "djinni" else "form"), None, letter.strip()
    return {"channel": channel, "to": fields.get("To") or None if channel == "email" else None,
            "subject": subject, "body": body, "cv_link": _https(cv_link)}


def _salary(p: Opportunity | None) -> str:
    if not p or (p.salary_min is None and p.salary_max is None):
        return ""
    lo, hi = p.salary_min, p.salary_max
    rng = f"{lo}-{hi}" if lo is not None and hi is not None and lo != hi else str(lo if lo is not None else hi)
    return rng + (f" {p.salary_currency}" if p.salary_currency else "") + (f"/{p.salary_period}" if p.salary_period else "")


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


def salary_compare(posting: Opportunity | None, matrix: dict | None, fx: dict | None) -> str:
    if (not posting or not matrix or not fx or not posting.salary_period
            or (posting.salary_min is None and posting.salary_max is None)):
        return "unknown"
    try:
        usd = [None if v is None else mkt.to_usd_month(v, posting.salary_currency or "", posting.salary_period, fx)
               for v in (posting.salary_min, posting.salary_max)]
    except ValueError:
        return "unknown"
    cell = mkt.card_cell(matrix, posting.title, posting.level, posting.location_terms, posting.work_mode)
    return mkt.compare(tuple(usd), cell)


def card(row: dict, posting: Opportunity | None, job: Path | None, market: dict | None,
         known: float | None = None, cv_link: str | None = None,
         compare: str = "unknown", root: Path | None = None) -> dict:
    source = row["sources"].split(";")[0] if row["sources"] else ""
    try:
        dh = draft_hash(job) if job else None
    except OSError:
        dh = None
    pay = payload(job, posting, source, cv_link) if dh else None
    drafts = bool(job) and any((job / n).is_file() for n in DRAFT_FILES)
    return {
        "id": row["id"], "title": row["title"], "company": row["company"], "url": row["url"],
        "source": source,
        "score": row["score"], "band": row["band"], "known": known,
        "summary": _summary(posting.text) if posting else "", "state": row["state"],
        "readiness": readiness(job, root) if job and root else dict.fromkeys(READY_KEYS, False),
        "applied": bool(posting and posting.applied) or row["state"] in _APPLIED,
        "star": bool(posting and posting.star and any(x.startswith("watchlist:") for x in posting.sources)),
        "market": market, "salary": _salary(posting), "salary_compare": compare,
        "local": str(job) if drafts else None, "draft_hash": dh, "payload": pay,
        "payload_hash": payload_hash(pay) if pay else None,
    }


def build_cards(root: Path) -> list[dict]:
    out, known = [], _known(root)
    try:
        cv_link = json.loads((Path(root) / "profile.json").read_text(encoding="utf-8")).get("cv_link")
    except (OSError, ValueError, AttributeError):
        cv_link = None
    matrix = mkt.load(root).get("matrix")
    try:
        fx = mkt.load_fx() if matrix else None
    except (OSError, ValueError):
        fx = None
    for r in tracker.load(root):
        job = job_folder(root, r["id"])
        posting = store.load_posting(root, r["id"])
        out.append(card(r, posting, job if job.is_dir() else None, None,
                        known.get(r["id"]), cv_link, salary_compare(posting, matrix, fx), root))
    return out


def _recipient(job: Path, value) -> str | None:
    """The one address the owner typed on the board, lowercased; it must agree with a To: line in email.txt."""
    if value is None:
        return None
    found = _addrs(value)
    if len(found) != 1:
        raise ValueError("recipient must be exactly one plain email address")
    head = (_read(job / "email.txt") or "").partition("\n\n")[0]
    header = re.findall(r"^To: *(.*)$", head, re.MULTILINE)
    if header and _addrs(header) != found:
        raise ValueError("recipient differs from the To: line in email.txt")
    return found[0]


def _approve(root: Path, id: str, want: str | None, recipient=None) -> None:
    job = job_folder(root, id)
    try:
        current = draft_hash(job)
    except OSError:
        raise ValueError("no complete draft to approve") from None
    if want != current:
        raise ValueError("draft_hash does not match the current drafts")
    addr = _recipient(job, recipient)
    rec = job / "approved.json"
    old = rec.read_bytes() if rec.exists() else None
    write_atomic(rec, json.dumps({"draft_hash": current, "via": "board", **({"recipient": addr} if addr else {}),
                                    "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=2))
    try:
        tracker._move(root, id, "approved", "approved on the board")
    except BaseException:
        rec.unlink(missing_ok=True) if old is None else write_atomic(rec, old)
        raise


def apply_moves(root: Path, moves: list[dict]) -> list[dict]:
    results = []
    for m in moves:
        id = m.get("id") if isinstance(m, dict) else None
        try:
            if not isinstance(m, dict):
                raise ValueError("move must be an object")
            if m.get("to") == "approved":
                _approve(root, id, m.get("draft_hash"), m.get("recipient"))
            else:
                tracker.owner_move(root, id, m.get("to"), "moved on the board")
            results.append({"id": id, "ok": True, "reason": ""})
        except (ValueError, TimeoutError, OSError, TypeError) as e:
            results.append({"id": id, "ok": False, "reason": str(e)})
    return results


INTENT_TTL = 600  # seconds a final-submit intent stays fresh


def submit_intent(root: Path, id: str, now: float | None = None) -> Path:
    """<data>/approvals/submit-intent-<id>.json: the next allowed browser submit applies for this board-approved job."""
    now = time.time() if now is None else now
    job_dir(Path(root), id, create=False)  # validates the id, which becomes part of a file name
    if not board_approved(root, id):
        raise ValueError(f"{id} is not approved on the board with its current drafts")
    path = Path(root) / "approvals" / f"submit-intent-{id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps({"id": id, "at": now}))
    return path


def fresh_intents(root: Path, now: float | None = None) -> list[dict]:
    """Intents written in the last INTENT_TTL seconds whose id matches their file name: [{id, at, path}]."""
    now = time.time() if now is None else now
    out = []
    for path in sorted((Path(root) / "approvals").glob("submit-intent-*.json")):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
            id, at = rec["id"], rec["at"]
            if (isinstance(id, str) and path.name == f"submit-intent-{id}.json" and isinstance(at, (int, float))
                    and 0 <= now - at <= INTENT_TTL):
                out.append({"id": id, "at": at, "path": path})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def _link(c: dict) -> str:
    t = html.escape(c["title"])
    if public_https(c.get("url")):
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

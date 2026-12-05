from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import uuid
from email.utils import getaddresses
from pathlib import Path

RECIPIENT_KEYS = ("to", "cc", "bcc", "recipient", "recipients", "conversation_id", "job_id", "thread_id")
ATTACHMENT_KEYS = ("attachments", "attachment", "cv_id", "cv_ids", "files")


def action_hash(tool: str, recipient: str, attachments: list[str], content: str,
                fields: dict | None = None) -> str:
    canonical = json.dumps(
        {"tool": tool, "recipient": recipient, "attachments": sorted(attachments), "content": content,
         "fields": fields},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _flat(value) -> list[str]:
    items = value if isinstance(value, (list, tuple)) else [value]
    return [x if isinstance(x, str) else json.dumps(x, sort_keys=True, ensure_ascii=False) for x in items]


def action_from_tool_input(tool_input: dict) -> tuple[str, list[str], str]:
    recipient = ",".join(s for k in RECIPIENT_KEYS if k in tool_input for s in _flat(tool_input[k]))
    attachments = [s for k in ATTACHMENT_KEYS if k in tool_input for s in _flat(tool_input[k])]
    rest = {k: v for k, v in tool_input.items() if k not in RECIPIENT_KEYS and k not in ATTACHMENT_KEYS}
    if not rest:
        content = ""
    elif len(rest) == 1 and isinstance(next(iter(rest.values())), str):
        content = next(iter(rest.values()))
    else:
        content = json.dumps(rest, sort_keys=True, ensure_ascii=False, indent=2)
    return recipient, attachments, content


def write_record(root: Path, tool: str, recipient: str, attachments: list[str], content: str,
                 ttl_seconds: int = 900, now: float | None = None, fields: dict | None = None) -> Path:
    now = time.time() if now is None else now
    if not (_is_number(now) and _is_number(ttl_seconds)):
        raise ValueError("now and ttl_seconds must be finite numbers")
    digest = action_hash(tool, recipient, attachments, content, fields)
    folder = Path(root) / "approvals"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{int(now * 1000)}-{digest[:12]}-{uuid.uuid4().hex[:8]}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"hash": digest, "tool": tool, "created": now,
                               "expires": now + ttl_seconds, "used": False}, allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check_and_consume(root: Path, tool: str, recipient: str, attachments: list[str], content: str,
                      now: float | None = None, fields: dict | None = None) -> tuple[bool, str]:
    try:
        now = time.time() if now is None else now
        if not _is_number(now):
            return False, "clock is not a finite number"
        folder = Path(root) / "approvals"
        if not folder.is_dir():
            return False, "approvals folder missing"
        want = action_hash(tool, recipient, attachments, content, fields)
        records, bad = [], []
        for path in sorted(folder.glob("*.json")):
            if path.name.startswith(("applied-", "submit-intent-")):  # applied evidence and submit intents, not approvals
                continue
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
                if (not isinstance(rec, dict) or not isinstance(rec.get("hash"), str)
                        or not isinstance(rec.get("tool"), str) or not isinstance(rec.get("used"), bool)
                        or not _is_number(rec.get("expires"))):
                    raise ValueError("unexpected record shape")
            except FileNotFoundError:  # removed by a concurrent run
                continue
            except (OSError, ValueError) as e:  # one bad file must not block the other records
                bad.append(f"{path.name}: {e}")
                continue
            records.append((path, rec))
        matches = [(p, r) for p, r in records if r["hash"] == want and r["tool"] == tool]
        if not matches:
            note = f" (skipped unreadable records: {'; '.join(bad)})" if bad else ""
            return False, "no approval record for this exact action" + note
        saw_used = saw_expired = False
        for path, rec in matches:
            if rec["used"]:
                saw_used = True
            elif now >= rec["expires"]:
                saw_expired = True
            else:
                try:
                    fd = os.open(path.with_suffix(".claim"), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                except FileExistsError:
                    saw_used = True
                    continue
                os.close(fd)
                rec["used"] = True
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(rec), encoding="utf-8")
                os.replace(tmp, path)
                return True, f"approved by {path.name}"
        return False, "approval record already used" if saw_used else "approval record expired" if saw_expired else "no usable approval record"
    except Exception as e:  # fail closed on anything unexpected
        return False, f"approval check failed: {type(e).__name__}: {e}"


def board_approved(root: Path, job_id: str, rows: list[dict] | None = None) -> bool:
    """True only when the job is `approved` in the tracker and approved.json matches the current drafts."""
    try:
        from . import board, tracker
        from .datadir import job_folder
        if not isinstance(job_id, str):
            return False
        job = job_folder(Path(root), job_id)
        rec = json.loads((job / "approved.json").read_text(encoding="utf-8"))
        row = next((r for r in (tracker.load(Path(root)) if rows is None else rows) if r["id"] == job_id), None)
        have, want = rec.get("draft_hash") if isinstance(rec, dict) else None, board.draft_hash(job)
        return bool(row and row["state"] == "approved" and isinstance(want, str) and want
                    and isinstance(have, str) and have == want)
    except Exception:  # fail closed
        return False


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _addrs(value) -> list[str]:
    """Every address in value, lowercased; [] when any part is not a plain, fully parsed address."""
    items = value if isinstance(value, (list, tuple)) else [value]
    if not items or not all(isinstance(v, str) and not re.search(r"[\r\n]|<\s*@", v) for v in items):
        return []
    found = [a for _, a in getaddresses(items)]
    if len(found) != sum(v.count("@") for v in items):  # an @ the parser dropped hides another recipient
        return []
    return [a.lower() for a in found] if all(_EMAIL.fullmatch(a) for a in found) else []


def _norm(text) -> str:
    lines = str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(l.rstrip() for l in lines).strip()


def _body_ok(body, pay: dict) -> bool:
    want = _norm(pay["body"]) if isinstance(pay.get("body"), str) else ""
    if not isinstance(body, str) or not want:
        return False
    got, link = _norm(body), pay.get("cv_link")
    link = _norm(link) if isinstance(link, str) else ""
    return got == want or bool(link) and got.endswith("\n" + link) and got[:-len(link)].rstrip() == want


def _payload(root: Path, row: dict) -> dict | None:
    from . import board, store
    from .datadir import job_folder
    try:
        link = json.loads((root / "profile.json").read_text(encoding="utf-8")).get("cv_link")
    except (OSError, ValueError, AttributeError):
        link = None
    pay = board.payload(job_folder(root, row["id"]), store.load_posting(root, row["id"]),
                        (row.get("sources") or "").split(";")[0], link)
    return pay


def _approved_to(root: Path, job_id: str, pay: dict) -> list[str]:
    """The recipient the owner approved: approved.json's (typed on the board), else the To: line of email.txt."""
    from .datadir import job_folder
    try:
        rec = json.loads((job_folder(root, job_id) / "approved.json").read_text(encoding="utf-8"))
        got = _addrs(rec.get("recipient")) if isinstance(rec, dict) and "recipient" in rec else []
    except (OSError, ValueError):
        got = []
    return got or _addrs(pay["to"])


def _extra_keys(tool_input: dict, allowed: tuple[str, ...]) -> bool:
    return any(k not in allowed and v for k, v in tool_input.items())  # False, 0, "", [], {} and None are empty


def board_job_for_call(root: Path, tool: str, tool_input: dict) -> tuple[str, str] | None:
    """Map a gated call to exactly one board-approved job: (job id, fields matched). Anything else -> None."""
    try:
        from . import tracker
        root = Path(root)
        rows = tracker.load(root)
        if tool.endswith("djinni__apply_to_job"):
            if _extra_keys(tool_input, ("job_id", "cover_letter", "cv_id")):
                return None
            cv = tool_input.get("cv_id")
            cv = str(cv) if isinstance(cv, int) and not isinstance(cv, bool) else cv
            if cv is not None and not (isinstance(cv, str) and cv.isascii() and cv.isdigit()):
                return None
            jid = tool_input.get("job_id")
            n = str(jid) if isinstance(jid, int) and not isinstance(jid, bool) else jid
            if not isinstance(n, str) or not n.isascii() or not n.isdigit() or int(n) <= 0:
                return None
            n = str(int(n))
            url = re.compile(rf"^https://(?:www\.)?djinni\.co/(?:[\w-]+/)?jobs/{n}(?:[-/?#]|$)", re.IGNORECASE)
            hits = [r["id"] for r in rows if r["id"] == f"djinni-{n}" or url.search(r.get("url") or "")]
            if len(hits) != 1 or not board_approved(root, hits[0], rows):
                return None
            row = next(r for r in rows if r["id"] == hits[0])
            pay = _payload(root, row)
            if (not pay or pay["channel"] != "djinni" or not _body_ok(tool_input.get("cover_letter"), {"body": pay["body"]})):
                return None
            return hits[0], "job id, cover letter" + (f" (cv_id {cv} is not compared)" if cv else "")
        if tool.endswith("Gmail__send_message"):
            to = _addrs(tool_input.get("to"))
            if len(to) != 1 or _extra_keys(tool_input, ("to", "subject", "body")):
                return None
            if not isinstance(tool_input["to"], str) and len(tool_input["to"]) != 1:
                return None
            hits = []
            for r in rows:
                if r["state"] != "approved" or not board_approved(root, r["id"], rows):
                    continue
                pay = _payload(root, r)
                if (pay and pay["channel"] == "email" and pay["subject"] and tool_input.get("subject") == pay["subject"]
                        and _approved_to(root, r["id"], pay) == to and _body_ok(tool_input.get("body"), pay)):
                    hits.append(r["id"])
            if len(hits) == 1:
                return hits[0], "recipient, subject, body"
        return None
    except Exception:  # fail closed
        return None

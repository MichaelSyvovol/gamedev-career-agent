from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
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
    digest = action_hash(tool, recipient, attachments, content, fields)
    folder = Path(root) / "approvals"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{int(now * 1000)}-{digest[:12]}-{uuid.uuid4().hex[:8]}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"hash": digest, "tool": tool, "created": now,
                               "expires": now + ttl_seconds, "used": False}), encoding="utf-8")
    os.replace(tmp, path)
    return path


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_and_consume(root: Path, tool: str, recipient: str, attachments: list[str], content: str,
                      now: float | None = None, fields: dict | None = None) -> tuple[bool, str]:
    try:
        now = time.time() if now is None else now
        folder = Path(root) / "approvals"
        if not folder.is_dir():
            return False, "approvals folder missing"
        want = action_hash(tool, recipient, attachments, content, fields)
        records = []
        for path in sorted(folder.glob("*.json")):
            try:
                rec = json.loads(path.read_text(encoding="utf-8"))
                if (not isinstance(rec, dict) or not isinstance(rec.get("hash"), str)
                        or not isinstance(rec.get("tool"), str) or not isinstance(rec.get("used"), bool)
                        or not _is_number(rec.get("expires"))):
                    raise ValueError("unexpected record shape")
            except (OSError, ValueError) as e:
                return False, f"unreadable approval record {path.name}: {e}"
            records.append((path, rec))
        matches = [(p, r) for p, r in records if r["hash"] == want and r["tool"] == tool]
        if not matches:
            return False, "no approval record for this exact action"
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


def board_approved(root: Path, job_id: str) -> bool:
    """True only when the job is `approved` in the tracker and approved.json matches the current drafts."""
    try:
        from . import board, tracker
        from .datadir import job_dir
        if not isinstance(job_id, str):
            return False
        job = job_dir(Path(root), job_id, create=False)
        rec = json.loads((job / "approved.json").read_text(encoding="utf-8"))
        row = next((r for r in tracker.load(Path(root)) if r["id"] == job_id), None)
        return bool(row and row["state"] == "approved" and isinstance(rec, dict)
                    and rec.get("draft_hash") == board.draft_hash(job))
    except Exception:  # fail closed
        return False


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _addrs(value) -> list[str]:
    items = value if isinstance(value, (list, tuple)) else [value]
    return [a.lower() for v in items if isinstance(v, str) for a in _EMAIL.findall(v)]


def board_job_for_call(root: Path, tool: str, tool_input: dict) -> tuple[str, str] | None:
    """Map a gated call to exactly one board-approved job: (job id, what matched). Anything else -> None."""
    try:
        from . import board, store, tracker
        from .datadir import job_dir
        root = Path(root)
        rows = tracker.load(root)
        if tool.endswith("djinni__apply_to_job"):
            jid = tool_input.get("job_id")
            n = str(jid) if isinstance(jid, int) and not isinstance(jid, bool) else jid
            if not isinstance(n, str) or not n.isascii() or not n.isdigit() or int(n) <= 0:
                return None
            n = str(int(n))
            url = re.compile(rf"/jobs/{n}(?:[-/]|$)")
            hits = [r["id"] for r in rows if r["id"] == f"djinni-{n}" or url.search(r.get("url") or "")]
            if len(hits) == 1 and board_approved(root, hits[0]):
                return hits[0], f"Djinni job_id {n}"
            return None
        if tool.endswith("Gmail__send_message"):
            to = _addrs(tool_input.get("to"))
            if len(to) != 1 or any(tool_input.get(k) for k in ("cc", "bcc")) or len(set(to)) != 1:
                return None
            if not isinstance(tool_input.get("to"), str) and len(tool_input["to"]) != 1:
                return None
            subject = tool_input.get("subject")
            hits = []
            for r in rows:
                if r["state"] != "approved" or not board_approved(root, r["id"]):
                    continue
                pay = board.payload(job_dir(root, r["id"], create=False), store.load_posting(root, r["id"]),
                                    (r.get("sources") or "").split(";")[0])
                if (pay and pay["channel"] == "email" and pay["subject"] and subject == pay["subject"]
                        and _addrs(pay["to"]) == to):
                    hits.append(r["id"])
            if len(hits) == 1:
                return hits[0], f"recipient {to[0]} and subject {subject!r}"
        return None
    except Exception:  # fail closed
        return None

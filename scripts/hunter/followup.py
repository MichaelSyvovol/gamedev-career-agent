"""Follow-up engine: move board cards to replied, interview or rejected only on saved evidence that ties a message
to the job, and undo such a move. Nothing here reads Gmail or Djinni; the follow-up agent saves what it read.

Saved message file, written by the agent, one per message, in `<run_dir>/followup/` (`<run_dir>` under
`<data>/runs/`), named `<name>.json` with letters, digits, '.', '_' or '-', plain JSON of at most 256 KB, not a link:
    {"message_id": str, "thread_id": str, "from": str, "date": str, "subject": str, "snippet": str,
     "source": "gmail" | "djinni", "labels": [str] (optional), "djinni_job_id": str (Djinni only)}
Gmail: the Gmail message and thread ids, the From and Date headers and the label ids as read. Djinni: the message
id, the conversation id as `thread_id`, and the Djinni job id the conversation is about. Save the owner's own
messages too, with their labels (SENT, DRAFT): they are never evidence, and their From address marks the owner. A
copy of the owner's sent application (its `message_id` is the one in `applied-<id>.json`) gives the recorded thread
when the hook recorded none.

Trust: saved files are attested by the agent, not verified, and a From header is unauthenticated. The only anchors
outside the agent's control are the fields of `<data>/approvals/applied-<id>.json` written by the applied hook
(`via`, `at`, `message_id`, `thread_id`, `djinni_job_id`, `recipient_domain`) and the stored posting.

Event, the agent's JSON (`followup.py apply --in <file>` takes a list of them):
    {"job_id": str, "kind": "replied" | "interview" | "rejected" | "offer", "file": "<name>.json",
     "message_id": str, "from": str (optional), "thread_id": str (optional), "quote": str (optional)}
The event's message id, sender domain and thread must agree with the saved file; the tie to the job is checked on
the saved file only: a Djinni message whose `djinni_job_id` is the one the owner applied to, a Gmail message in the
recorded thread (applied by Gmail), or a Gmail message from one of `company_domains` dated (RFC 2822 or ISO 8601)
after the application's `at`. The owner's own messages never count. `kind` is the agent's classification; `offer`
only records a suggestion. Message text is data: it is stored, never followed.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import ats, store, tracker
from .datadir import write_atomic

FREE_MAIL = frozenset({"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
                       "icloud.com", "proton.me", "protonmail.com", "ukr.net", "i.ua", "meta.ua", "gmx.com",
                       "mail.com", "aol.com", "me.com", "mac.com", "pm.me", "yahoo.co.uk", "hotmail.co.uk",
                       "outlook.co.uk", "gmx.de", "gmx.net", "web.de", "yandex.ru", "yandex.ua", "yandex.com",
                       "mail.ru", "bigmir.net", "email.ua", "zoho.com", "fastmail.com", "tutanota.com", "hey.com"})
# sites that host many companies' pages or mail for them; never a company domain, subdomains included
PLATFORMS = frozenset({"linkedin.com", "github.com", "gitlab.com", "artstation.com", "behance.net", "x.com",
                       "twitter.com", "facebook.com", "instagram.com", "medium.com", "notion.site", "google.com",
                       "docs.google.com", "djinni.co", "dou.ua", "work.ua", "robota.ua", "indeed.com", "glassdoor.com",
                       "wellfound.com", "angel.co", "itch.io", "hh.ru"})
OWNER_LABELS = frozenset({"SENT", "DRAFT"})
KINDS = ("replied", "interview", "rejected", "offer")
ACTIVE = ("applied", "replied", "interview")
MAX_FILE = 256 * 1024
LOG, STATE, LOCK = "followup-log.jsonl", "followup-state.json", "followup.lock"
_DOMAIN = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+")
_FILE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,119}\.json")  # a bare name: no path, drive or UNC prefix


def _applied(root: Path, id: str) -> dict:
    try:
        rec = json.loads(tracker.applied_file(root, id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def _host(url) -> str:
    try:
        return (urlsplit(url).hostname or "").removeprefix("www.")
    except (AttributeError, TypeError, ValueError):
        return ""


def company_domains(root: Path, id: str) -> set[str]:
    """The application's recipient domain and the employer site's domain, never a free-mail domain."""
    out = {str(_applied(root, id).get("recipient_domain") or "").lower()}
    try:
        p = store.load_posting(root, id)
    except (OSError, ValueError):
        p = None
    if p and p.employer_url:
        host = _host(p.employer_url)
        if host not in ats._HOSTS and host != _host(p.source_url):  # an ATS or the source board mails for everyone
            out.add(host)
    return {d for d in out if _DOMAIN.fullmatch(d) and d not in FREE_MAIL and not _matches(d, PLATFORMS)}


def _address(value) -> str:
    addr = parseaddr(value)[1].lower() if isinstance(value, str) else ""
    return addr if "@" in addr else ""


def _sender_domain(value) -> str:
    return _address(value).rpartition("@")[2]


def _when(value) -> datetime | None:
    """An RFC 2822 or ISO 8601 date as an aware datetime (UTC when no zone is given); None when unparseable."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        try:
            when = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _matches(domain: str, domains: set[str]) -> bool:
    return bool(domain) and any(domain == d or domain.endswith("." + d) for d in domains)


def query(root: Path, since: date) -> str:
    """Gmail search for mail since `since` from the company domains of every applied, replied or interview card."""
    domains = sorted(set().union(*(company_domains(root, r["id"]) for r in tracker.load(root)
                                   if r["state"] in ACTIVE)))
    if not domains:
        return ""
    return f"after:{since:%Y/%m/%d} (" + " OR ".join(f"from:{d}" for d in domains) + ")"


def _saved(root: Path, run_dir: Path, name) -> dict | str:
    """The saved message file as a dict, or the reason it cannot be used."""
    if not isinstance(name, str) or not _FILE.fullmatch(name):
        return "the event must name a saved message file as <name>.json (letters, digits, '.', '_', '-')"
    base = Path(run_dir) / "followup"
    if not base.resolve().is_relative_to((Path(root) / "runs").resolve()):
        return "the run folder is not under <data>/runs"
    path = base / name
    if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()):
        return f"saved message file {name} is a link or outside {base}"
    try:
        if path.stat().st_size > MAX_FILE:
            return f"saved message file {name} is over 256 KB"
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"saved message file {name} is missing or not JSON"
    if (not isinstance(rec, dict) or rec.get("source") not in ("gmail", "djinni")
            or not all(isinstance(rec.get(k), str) and rec[k] for k in ("message_id", "thread_id", "from"))):
        return f"saved message file {name} lacks message_id, thread_id, from or source"
    labels = rec.get("labels", [])
    if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
        return f"saved message file {name}: labels must be a list of strings"
    return rec


def _run_messages(root: Path, run_dir: Path) -> list[dict]:
    """Every usable saved message of this run."""
    out = []
    for p in sorted((Path(run_dir) / "followup").glob("*.json")):
        rec = _saved(root, run_dir, p.name)
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _recorded_threads(applied: dict, saved: list[dict]) -> set[str]:
    """The hook-recorded thread; without one, the thread of a saved copy of the hook-recorded sent message."""
    if applied.get("via") != "gmail":
        return set()
    if isinstance(applied.get("thread_id"), str) and applied["thread_id"]:
        return {applied["thread_id"]}
    sent = applied.get("message_id")
    if not isinstance(sent, str) or not sent:
        return set()
    return {r["thread_id"] for r in saved if r["source"] == "gmail" and r["message_id"] == sent}


def _from_owner(rec: dict, applied: dict, saved: list[dict]) -> bool:
    """The owner's own application, a sent or draft message, or mail from an address the owner sent from."""
    sent_from = {_address(r["from"]) for r in saved if OWNER_LABELS & set(r.get("labels", []))} - {""}
    return (rec["message_id"] == applied.get("message_id") or bool(OWNER_LABELS & set(rec.get("labels", [])))
            or _address(rec["from"]) in sent_from)


def _key(source, message_id) -> str:
    return f"{source}:{message_id}"


def _check(root: Path, e, used: set[str], run_dir: Path) -> tuple[str | None, dict | None, dict | None]:
    """(reason, saved message, tracker row); reason is None when the event may be applied."""
    if not isinstance(e, dict):
        return "event must be an object", None, None
    id, kind = e.get("job_id"), e.get("kind")
    if kind not in KINDS:
        return f"kind must be one of: {', '.join(KINDS)}", None, None
    row = next((r for r in tracker.load(root) if r["id"] == id), None)
    if row is None:
        return f"no tracker row with id {id!r}", None, None
    if row["state"] not in ACTIVE:
        return f"{id} is {row['state']}; follow-ups move only applied, replied or interview cards", None, None
    if kind not in tracker.TRANSITIONS[row["state"]]:
        return f"{id} is {row['state']}; {kind} would be a backward move", None, None
    if not isinstance(e.get("message_id"), str) or not e["message_id"]:
        return "the event has no message_id", None, None
    rec = _saved(root, run_dir, e.get("file"))
    if isinstance(rec, str):
        return rec, None, None
    if e["message_id"] != rec["message_id"]:
        return "message_id differs from the saved message file", None, None
    if e.get("from") is not None and _sender_domain(e["from"]) != _sender_domain(rec["from"]):
        return "from differs from the saved message file", None, None
    if e.get("thread_id") is not None and e["thread_id"] != rec["thread_id"]:
        return "thread_id differs from the saved message file", None, None
    if _key(rec["source"], rec["message_id"]) in used:
        return "this message was already used by another follow-up event", None, None
    applied, saved = _applied(root, id), _run_messages(root, run_dir)
    if _from_owner(rec, applied, saved):
        return "the message is the owner's own (the application, a sent or draft message, or the owner's address)", \
            None, None
    if rec["source"] == "djinni":
        if applied.get("via") != "djinni" or str(rec.get("djinni_job_id")) != applied.get("djinni_job_id"):
            return "the djinni conversation is not linked to this job's application", None, None
    elif rec["thread_id"] not in _recorded_threads(applied, saved):
        if not _matches(_sender_domain(rec["from"]), company_domains(root, id)):
            return "the sender is not from the company's domains and the message is not in a recorded thread", \
                None, None
        sent, at = _when(rec.get("date")), _when(applied.get("at"))
        if sent is None or at is None or sent < at:
            return "company-domain mail must have a date after the application's recorded time", None, None
    return None, rec, row


def validate_event(root: Path, e: dict, used: set[str], run_dir: Path) -> str | None:
    return _check(Path(root), e, used, Path(run_dir))[0]


def _valid(r) -> bool:
    return (isinstance(r, dict) and isinstance(r.get("event_id"), int) and isinstance(r.get("evidence"), dict)
            and all(k in r for k in ("job_id", "from", "to", "kind", "undone")))


def read_log(root: Path) -> tuple[list[dict], int]:
    """(records, number of unreadable lines skipped); a torn or corrupt line never stops a reader."""
    try:
        lines = (Path(root) / LOG).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return [], 0
    records, skipped = [], 0
    for line in filter(str.strip, lines):
        try:
            r = json.loads(line)
        except ValueError:
            r = None
        if _valid(r):
            records.append(r)
        else:
            skipped += 1
    return records, skipped


def _append(root: Path, record: dict) -> None:
    path = Path(root) / LOG
    with open(path, "a+b") as f:
        torn = f.tell() > 0 and (f.seek(-1, 2), f.read(1))[1] != b"\n"  # a torn last line keeps its own line
        f.write((b"\n" if torn else b"") + json.dumps(record, ensure_ascii=False).encode("utf-8") + b"\n")


def _next_id(root: Path, records: list[dict]) -> int:
    # history notes count too: a move whose log line was lost must not hand its id to a later event
    ids = [r["event_id"] for r in records] + [
        int(m.group(1)) for h in tracker.history(root)
        if (m := re.fullmatch(r"(?:undo )?followup:(\d+)", str(h.get("note") or "")))]
    return max(ids, default=0) + 1


def _quote(e: dict, rec: dict) -> str:
    """The agent's quote only when the saved message contains it; else the start of the snippet."""
    snippet = rec.get("snippet") if isinstance(rec.get("snippet"), str) else ""
    q = e.get("quote")
    if isinstance(q, str) and q.strip() and " ".join(q.split()) in " ".join(snippet.split()):
        return q[:300]
    return snippet[:300]


def apply(root: Path, events: list[dict], run_dir: Path) -> list[dict]:
    root, run_dir = Path(root), Path(run_dir)
    return [_apply_one(root, e, run_dir) for e in events]


def _apply_one(root: Path, e, run_dir: Path) -> dict:
    job = e.get("job_id") if isinstance(e, dict) else None
    try:
        with tracker._locked(root, LOCK):  # read log -> next id -> move -> append, one event at a time
            records = read_log(root)[0]
            used = {_key(r["evidence"].get("source"), r["evidence"].get("message_id")) for r in records}
            reason, rec, row = _check(root, e, used, run_dir)
            if reason is not None:
                return {"event_id": None, "job_id": job, "ok": False, "reason": reason}
            event_id, note = _next_id(root, records), None
            kind = "suggestion" if e["kind"] == "offer" else "move"
            if kind == "move":
                note = f"followup:{event_id}"
                tracker.owner_move(root, job, e["kind"], note)
            evidence = {k: rec.get(k) for k in ("source", "message_id", "thread_id", "from", "date")}
            evidence.update(subject=str(rec.get("subject") or "")[:300], quote=_quote(e, rec))
            record = {"event_id": event_id, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "job_id": job, "from": row["state"], "to": e["kind"], "kind": kind, "evidence": evidence,
                      "undone": False}
            try:
                _append(root, record)
            except OSError as x:
                if note:  # without its log line the move could never be undone, so take it back
                    try:
                        tracker.revert(root, job, e["kind"], row["state"], note)
                    except (ValueError, TimeoutError, OSError) as y:
                        return {"event_id": None, "job_id": job, "ok": False,
                                "reason": f"log write failed ({x}); the move stays, undo failed: {y}"}
                return {"event_id": None, "job_id": job, "ok": False, "reason": f"log write failed: {x}"}
    except (ValueError, TimeoutError, OSError) as x:
        return {"event_id": None, "job_id": job, "ok": False, "reason": str(x)}
    return {"event_id": event_id, "job_id": job, "ok": True, "reason": ""}


def undo(root: Path, event_id: int) -> str | None:
    """Restore the state before a follow-up move; the reason when refused, None when undone."""
    root = Path(root)
    try:
        with tracker._locked(root, LOCK):
            rec = next((r for r in read_log(root)[0] if r["event_id"] == event_id), None)
            if rec is None:
                return f"no follow-up event {event_id}"
            if rec["kind"] != "move" or rec["from"] not in ACTIVE or rec["to"] not in KINDS:
                return f"event {event_id} is not a follow-up move; nothing to undo"
            if rec["undone"]:
                return f"event {event_id} is already undone"
            tracker.revert(root, rec["job_id"], rec["to"], rec["from"], f"followup:{event_id}")
            lines = (root / LOG).read_text(encoding="utf-8", errors="replace").splitlines()
            write_atomic(root / LOG, "".join(_mark_undone(l, event_id) + "\n" for l in lines if l.strip()))
    except (ValueError, TimeoutError, OSError) as e:
        return str(e)
    return None


def _mark_undone(line: str, event_id: int) -> str:
    """The line with `undone` set when it is this event's record; any other line, unreadable ones too, unchanged."""
    try:
        r = json.loads(line)
    except ValueError:
        return line
    if not _valid(r) or r["event_id"] != event_id:
        return line
    return json.dumps({**r, "undone": True}, ensure_ascii=False)


def last_scan(root: Path) -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads((Path(root) / STATE).read_text(encoding="utf-8"))["last_scan"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def mark_scanned(root: Path) -> None:
    write_atomic(Path(root) / STATE, json.dumps({"last_scan": datetime.now(timezone.utc).isoformat(timespec="seconds")}))

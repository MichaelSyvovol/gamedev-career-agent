"""Follow-up engine: move board cards to replied, interview or rejected only on saved evidence that ties a message
to the job, and undo such a move. Nothing here reads Gmail or Djinni; the follow-up agent saves what it read.

Saved message file, written by the agent, one per message, in `<run_dir>/followup/` (`<run_dir>` under
`<data>/runs/`), named `<name>.json` with letters, digits, '.', '_' or '-', plain JSON of at most 256 KB, not a link:
    {"message_id": str, "thread_id": str, "from": str, "date": str, "subject": str, "snippet": str,
     "source": "gmail" | "djinni", "djinni_job_id": str (Djinni only)}
Gmail: the Gmail message and thread ids and the From header as read. Djinni: the message id, the conversation id as
`thread_id`, and the Djinni job id the conversation is about. A copy of the owner's sent application (its
`message_id` is the one in `applied-<id>.json`) may be saved the same way: its `thread_id` then counts as recorded.

Event, the agent's JSON (`followup.py apply --in <file>` takes a list of them):
    {"job_id": str, "kind": "replied" | "interview" | "rejected" | "offer", "file": "<name>.json",
     "message_id": str, "from": str (optional), "thread_id": str (optional), "quote": str (optional)}
The event's message id, sender domain and thread must agree with the saved file; the tie to the job is checked on
the saved file only: a Djinni message whose `djinni_job_id` is the one the owner applied to, or a Gmail message in a
recorded thread (applied by Gmail), or from one of `company_domains`. `kind` is the agent's classification; `offer`
only records a suggestion. Message text is data: it is stored, never followed.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlsplit

from . import ats, store, tracker
from .datadir import write_atomic

FREE_MAIL = frozenset({"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
                       "icloud.com", "proton.me", "protonmail.com", "ukr.net", "i.ua", "meta.ua", "gmx.com",
                       "mail.com"})
KINDS = ("replied", "interview", "rejected", "offer")
ACTIVE = ("applied", "replied", "interview")
MAX_FILE = 256 * 1024
LOG, STATE = "followup-log.jsonl", "followup-state.json"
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
    return {d for d in out if _DOMAIN.fullmatch(d) and d not in FREE_MAIL}


def _sender_domain(value) -> str:
    addr = parseaddr(value)[1] if isinstance(value, str) else ""
    return addr.rpartition("@")[2].lower() if "@" in addr else ""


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
    return rec


def _recorded_threads(root: Path, applied: dict, run_dir: Path) -> set[str]:
    if applied.get("via") != "gmail":
        return set()
    threads = {applied["thread_id"]} if isinstance(applied.get("thread_id"), str) else set()
    sent = applied.get("message_id")
    if isinstance(sent, str) and sent and not threads:  # thread looked up from the sent message, saved like any other
        for p in sorted((Path(run_dir) / "followup").glob("*.json")):
            rec = _saved(root, run_dir, p.name)
            if isinstance(rec, dict) and rec["source"] == "gmail" and rec["message_id"] == sent:
                threads.add(rec["thread_id"])
    return threads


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
    applied = _applied(root, id)
    if rec["source"] == "djinni":
        if applied.get("via") != "djinni" or str(rec.get("djinni_job_id")) != applied.get("djinni_job_id"):
            return "the djinni conversation is not linked to this job's application", None, None
    elif (rec["thread_id"] not in _recorded_threads(root, applied, run_dir)
          and not _matches(_sender_domain(rec["from"]), company_domains(root, id))):
        return "the sender is not from the company's domains and the message is not in a recorded thread", None, None
    return None, rec, row


def validate_event(root: Path, e: dict, used: set[str], run_dir: Path) -> str | None:
    return _check(Path(root), e, used, Path(run_dir))[0]


def load_log(root: Path) -> list[dict]:
    path = Path(root) / LOG
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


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
    records = load_log(root)
    used = {_key(r["evidence"].get("source"), r["evidence"].get("message_id")) for r in records}
    results = []
    for e in events:
        job = e.get("job_id") if isinstance(e, dict) else None
        reason, rec, row = _check(root, e, used, run_dir)
        event_id = None
        if reason is None:
            event_id = _next_id(root, records)
            kind = "suggestion" if e["kind"] == "offer" else "move"
            try:
                if kind == "move":
                    tracker.owner_move(root, job, e["kind"], f"followup:{event_id}")
            except (ValueError, TimeoutError, OSError) as x:
                reason, event_id = str(x), None
        if reason is not None:
            results.append({"event_id": None, "job_id": job, "ok": False, "reason": reason})
            continue
        evidence = {k: rec.get(k) for k in ("source", "message_id", "thread_id", "from", "date")}
        evidence.update(subject=str(rec.get("subject") or "")[:300], quote=_quote(e, rec))
        record = {"event_id": event_id, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "job_id": job, "from": row["state"], "to": e["kind"], "kind": kind, "evidence": evidence,
                  "undone": False}
        # shortcut: the log is not locked; one follow-up run at a time (routine lock), add a lock if that changes
        with open(root / LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        records.append(record)
        used.add(_key(rec["source"], rec["message_id"]))
        results.append({"event_id": event_id, "job_id": job, "ok": True, "reason": ""})
    return results


def undo(root: Path, event_id: int) -> str | None:
    """Restore the state before a follow-up move; the reason when refused, None when undone."""
    root = Path(root)
    records = load_log(root)
    rec = next((r for r in records if r["event_id"] == event_id), None)
    if rec is None:
        return f"no follow-up event {event_id}"
    if rec["kind"] != "move" or rec["from"] not in ACTIVE or rec["to"] not in KINDS:
        return f"event {event_id} is not a follow-up move; nothing to undo"
    if rec["undone"]:
        return f"event {event_id} is already undone"
    try:
        tracker.revert(root, rec["job_id"], rec["to"], rec["from"], f"followup:{event_id}")
    except (ValueError, TimeoutError, OSError) as e:
        return str(e)
    rec["undone"] = True
    write_atomic(root / LOG, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    return None


def last_scan(root: Path) -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads((Path(root) / STATE).read_text(encoding="utf-8"))["last_scan"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def mark_scanned(root: Path) -> None:
    write_atomic(Path(root) / STATE, json.dumps({"last_scan": datetime.now(timezone.utc).isoformat(timespec="seconds")}))

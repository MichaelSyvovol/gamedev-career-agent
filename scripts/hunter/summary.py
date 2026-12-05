"""Daily summary: what changed on one day, as a JSON document (`<data>/today/<date>.json`) and a plain-text message.

Window: records stamped in (now - 24 h, now]: tracker history, `followup-log.jsonl`, and every run folder under
`runs/` that has a `result.json`, `routine-result.json` or `source-status.json` modified in the window. The date only
names the file `today/<date>.json`. Titles and quotes are untrusted
text: they pass through unchanged and the message is sent without any parse mode.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import followup, settings, tracker
from .datadir import write_atomic

LIMIT = 4096
MAX_ERRORS = 10
NL = chr(10)
NOTHING = {"en": "nothing new", "uk": "нічого нового"}
LABELS = {
    "en": {"new": "New", "drafted": "Drafted", "followups": "Follow-ups", "suggestions": "Suggestions (offer?)",
           "applied": "Applied", "errors": "Errors", "more": "more", "pending": "Scheduler change pending: apply the schedule"},
    "uk": {"new": "Нові", "drafted": "Чернетки", "followups": "Відповіді", "suggestions": "Пропозиції (оффер?)",
           "applied": "Подано", "errors": "Помилки", "more": "ще", "pending": "Зміна розкладу очікує: застосуй розклад"},
}


FILES = ("result.json", "routine-result.json", "source-status.json")


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ts(v) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _err(item) -> str:
    if isinstance(item, dict):
        item = f"{item.get('source') or item.get('step') or ''}: {item.get('error') or item.get('reason') or ''}"
    return f"failed: {str(item).strip(': ')}"[:200]


def build(root, day: date, now: datetime | None = None) -> dict:
    root, d = Path(root), day.isoformat()
    now = now or datetime.now(timezone.utc)

    def inwin(v) -> bool:
        t = _ts(v)
        # 2 s slack: on Windows py3.10 datetime.now() is coarse (~16 ms) and can trail a just-written mtime
        return t is not None and now - timedelta(hours=24) < t <= now + timedelta(seconds=2)

    rows = {r["id"]: r for r in tracker.load(root)}
    stars, errors = set(), []
    for run in sorted(p for p in (root / "runs").glob("*") if p.is_dir()):
        files = [run / f for f in FILES if (run / f).is_file()]
        if not any(inwin(datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)) for f in files):
            continue
        res = _json(run / "result.json")
        if isinstance(res, dict):
            for key in ("shortlist", "needs_verification", "below_threshold"):
                stars |= {e["id"] for e in res.get(key, []) if isinstance(e, dict) and e.get("star") and "id" in e}
        for name in ("routine-result.json", "source-status.json"):
            rr = _json(run / name)
            if isinstance(rr, dict):
                errors += [_err(i) for i in rr.get("failed") or []]

    def entry(id, **extra):
        r = rows.get(id, {})
        return {"id": id, "title": r.get("title", ""), "company": r.get("company", ""), "score": r.get("score"),
                "band": r.get("band", ""), "star": id in stars, **extra}

    hist = [e for e in tracker.history(root) if inwin(e.get("ts"))]
    first = {e["id"] for e in hist if e.get("from") is None and rows.get(e["id"], {}).get("state") != "filtered-out"}
    doc = {"date": d,
           "new": [entry(i) for i in dict.fromkeys(e["id"] for e in hist if e["id"] in first)],
           "drafted": [entry(e["id"]) for e in hist if e.get("to") == "drafted"],
           "applied": [entry(e["id"]) for e in hist if e.get("to") == "applied"]}
    recs = [r for r in followup.read_log(root)[0] if not r["undone"] and inwin(r.get("ts"))]
    for key, kind in (("followups", "move"), ("suggestions", "suggestion")):
        doc[key] = [entry(r["job_id"], event_id=r["event_id"], to=r["to"],
                          quote=str((r["evidence"] or {}).get("quote", ""))[:200]) for r in recs if r["kind"] == kind]
    try:
        doc["scheduler_pending"] = bool(settings.load(root).get("scheduler_pending"))
    except ValueError:
        doc["scheduler_pending"] = False
        errors.append("failed: settings.json is invalid")
    doc["errors"] = errors
    (root / "today").mkdir(exist_ok=True)
    write_atomic(root / "today" / f"{d}.json", json.dumps(doc, ensure_ascii=False, indent=2))
    return doc


def _line(e: dict) -> str:
    s = f"- {'* ' if e.get('star') else ''}{e.get('company', '')} - {e.get('title', '')}"
    if e.get("score") not in (None, ""):
        s += f" ({e['score']} {e.get('band', '')})".replace(" )", ")")
    if e.get("to"):
        s += f": {e['to']}"
    if e.get("quote"):
        s += f' "{e["quote"]}"'
    return s


def _u16(s: str) -> int:
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def text(doc: dict, lang: str) -> str:
    lang = lang if lang in LABELS else "en"
    lab = LABELS[lang]
    sections = [(k, doc.get(k) or []) for k in ("errors", "new", "drafted", "followups", "suggestions", "applied")]
    if not any(v for _, v in sections) and not doc.get("scheduler_pending"):
        return NOTHING[lang]
    head = [f"Career Hunter {doc.get('date', '')}"] + ([lab["pending"]] if doc.get("scheduler_pending") else [])
    body = [(lab[k], [(f"- {i}" if k == "errors" else _line(i))[:300] for i in items], k == "errors")
            for k, items in sections if items]
    dropped = err_dropped = 0
    dropped_in: dict = {}
    for title, lines, is_err in body:
        if is_err and len(lines) > MAX_ERRORS:
            err_dropped = len(lines) - MAX_ERRORS
            dropped_in[title] = err_dropped
            del lines[MAX_ERRORS:]

    def render() -> str:
        out = list(head)
        for title, lines, _ in body:
            if lines:
                out += [f"{title}: {len(lines) + dropped_in.get(title, 0)}"] + lines
        return NL.join(out + ([f"+{dropped} {lab['more']}"] if dropped else [])
                       + ([f"+{err_dropped} {lab['more']} {lab['errors'].lower()}"] if err_dropped else []))

    while _u16(render()) > LIMIT:
        # list items first, from the end; then error lines; the pending line always stays
        pick = next((b for b in reversed(body) if b[1] and not b[2]), None) or next((b for b in body if b[1]), None)
        if pick is None:
            break
        pick[1].pop()
        dropped_in[pick[0]] = dropped_in.get(pick[0], 0) + 1
        if pick[2]:
            err_dropped += 1
        else:
            dropped += 1
    return render()

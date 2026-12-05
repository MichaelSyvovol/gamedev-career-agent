"""Daily summary: what changed on one day, as a JSON document (`<data>/today/<date>.json`) and a plain-text message.

Sources: tracker history (by the history entry's UTC date), `followup-log.jsonl`, the day's run folders
(`runs/<YYYY-MM-DD>*/` and the pipeline's `runs/<YYYYMMDD>T*/`) and `settings.json`. Titles and quotes are untrusted
text: they pass through unchanged and the message is sent without any parse mode.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import followup, settings, tracker
from .datadir import write_atomic

LIMIT = 4096
NOTHING = {"en": "nothing new", "uk": "нічого нового"}
LABELS = {
    "en": {"new": "New", "drafted": "Drafted", "followups": "Follow-ups", "suggestions": "Suggestions (offer?)",
           "applied": "Applied", "errors": "Errors", "pending": "Scheduler change pending: apply the schedule"},
    "uk": {"new": "Нові", "drafted": "Чернетки", "followups": "Відповіді", "suggestions": "Пропозиції (оффер?)",
           "applied": "Подано", "errors": "Помилки", "pending": "Зміна розкладу очікує: застосуй розклад"},
}


def _runs(root: Path, day: date) -> list[Path]:
    runs = Path(root) / "runs"
    return sorted({*runs.glob(f"{day.isoformat()}*"), *runs.glob(f"{day:%Y%m%d}T*")})


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _err(kind: str, item) -> str:
    if isinstance(item, dict):
        item = f"{item.get('source') or item.get('step') or ''}: {item.get('error') or item.get('reason') or ''}"
    return f"{kind}: {str(item).strip(': ')}"[:200]


def build(root, day: date) -> dict:
    root, d = Path(root), day.isoformat()
    rows = {r["id"]: r for r in tracker.load(root)}
    stars, errors = set(), []
    for run in _runs(root, day):
        res = _json(run / "result.json")
        if isinstance(res, dict):
            for key in ("shortlist", "needs_verification", "below_threshold"):
                stars |= {e["id"] for e in res.get(key, []) if isinstance(e, dict) and e.get("star") and "id" in e}
        rr = _json(run / "routine-result.json")
        if isinstance(rr, dict):
            for kind in ("failed", "skipped"):
                errors += [_err(kind, i) for i in rr.get(kind) or []]

    def entry(id, **extra):
        r = rows.get(id, {})
        return {"id": id, "title": r.get("title", ""), "company": r.get("company", ""), "score": r.get("score"),
                "band": r.get("band", ""), "star": id in stars, **extra}

    hist = [e for e in tracker.history(root) if str(e.get("ts", ""))[:10] == d]
    first = {e["id"] for e in hist if e.get("from") is None}
    doc = {"date": d,
           "new": [entry(i) for i in dict.fromkeys(e["id"] for e in hist if e["id"] in first)],
           "drafted": [entry(e["id"]) for e in hist if e.get("to") == "drafted"],
           "applied": [entry(e["id"]) for e in hist if e.get("to") == "applied"]}
    recs = [r for r in followup.read_log(root)[0] if not r["undone"] and str(r.get("ts", ""))[:10] == d]
    for key, kind in (("followups", "move"), ("suggestions", "suggestion")):
        doc[key] = [entry(r["job_id"], event_id=r["event_id"], to=r["to"],
                          quote=str((r["evidence"] or {}).get("quote", ""))[:200]) for r in recs if r["kind"] == kind]
    try:
        doc["scheduler_pending"] = bool(settings.load(root).get("scheduler_pending"))
    except ValueError:
        doc["scheduler_pending"] = False
        errors.append("settings.json is invalid")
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


def text(doc: dict, lang: str) -> str:
    lang = lang if lang in LABELS else "en"
    lab = LABELS[lang]
    sections = [(k, doc.get(k) or []) for k in ("new", "drafted", "followups", "suggestions", "applied", "errors")]
    if not any(v for _, v in sections) and not doc.get("scheduler_pending"):
        return NOTHING[lang]
    out = [f"Career Hunter {doc.get('date', '')}"]
    for k, items in sections:
        if items:
            out.append(f"{lab[k]}: {len(items)}")
            out += [f"- {i}" if k == "errors" else _line(i) for i in items]
    if doc.get("scheduler_pending"):
        out.append(lab["pending"])
    t = "\n".join(out)
    return t if len(t) <= LIMIT else t[:LIMIT - 1] + "…"

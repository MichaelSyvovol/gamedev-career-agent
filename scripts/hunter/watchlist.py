from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

from . import ats
from .models import Opportunity

MAX_BYTES = 16_000_000
UA = "career-hunter/1.0"
FILE = "watchlist.json"
_KEY = ("ats", "slug")


def _read(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []


def _preset_rows(preset: Path | None) -> list[dict]:
    if not preset:
        return []
    doc = json.loads(Path(preset).read_text(encoding="utf-8"))
    return [{"name": s["name"], "url": s["url"], "ats": s["ats"], "slug": s["slug"], "origin": "preset", "enabled": True}
            for s in doc.get("studios", []) if isinstance(s, dict)]


def load(data_dir: Path, preset: Path | None = None) -> list[dict]:
    """Stored entries (they carry the enabled flags) plus preset studios not stored yet."""
    rows = _read(Path(data_dir) / FILE)
    have = {(r.get("ats"), r.get("slug")) for r in rows}
    return rows + [r for r in _preset_rows(preset) if (r["ats"], r["slug"]) not in have]


def _save(data_dir: Path, rows: list[dict]) -> None:
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / FILE).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def add(data_dir: Path, name: str, url: str | None = None, preset: Path | None = None) -> dict:
    """Owner entry. Without a recognised ATS URL the entry is kept with ats=None (unresolved, reported by fetch)."""
    name = name.strip()
    if not name:
        raise ValueError("name is required")
    kind, slug = (ats.detect_ats(url) if url else None) or (None, None)
    row = {"name": name, "url": url or "", "ats": kind, "slug": slug, "origin": "owner", "enabled": True}
    rows = [r for r in load(data_dir, preset) if not (r.get("origin") == "owner" and r.get("name", "").lower() == name.lower())]
    _save(data_dir, rows + [row])
    return row


def remove(data_dir: Path, name: str) -> int:
    rows = _read(Path(data_dir) / FILE)
    keep = [r for r in rows if not (r.get("origin") == "owner" and r.get("name", "").lower() == name.strip().lower())]
    _save(data_dir, keep)
    return len(rows) - len(keep)


def set_enabled(data_dir: Path, enabled: bool, preset: Path | None = None, name: str | None = None,
                block: bool = False) -> int:
    """Toggle one entry by name, or (block=True) every preset entry."""
    rows = load(data_dir, preset)
    n = 0
    for r in rows:
        if (block and r.get("origin") == "preset") or (name and r.get("name", "").lower() == name.strip().lower()):
            r["enabled"] = enabled
            n += 1
    _save(data_dir, rows)
    return n


def resolve(data_dir: Path, preset: Path | None = None) -> tuple[list[dict], list[dict]]:
    """(readable enabled entries with owner first, unresolved enabled entries)."""
    rows = [r for r in load(data_dir, preset) if r.get("enabled", True)]
    rows.sort(key=lambda r: r.get("origin") != "owner")  # stable: keeps each group's order
    ok = [r for r in rows if r.get("ats") in ats.KINDS and r.get("slug")]
    return ok, [r for r in rows if r not in ok]


def _get_json(url: str):
    if not url.startswith("https://"):
        raise ValueError("only https is read")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        body = r.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError(f"response larger than {MAX_BYTES} bytes")
    return json.loads(body)


def fetch(data_dir: Path, preset: Path | None = None, get=_get_json, delay: float = 1.0) -> dict:
    """Read every enabled studio. One failure never stops the rest. Owner entries are starred."""
    entries, unresolved = resolve(data_dir, preset)
    postings: list[Opportunity] = []
    read, failed = [], [{"source": f"watchlist:{r.get('name')}", "error": "no supported ATS found for this company"} for r in unresolved]
    for i, r in enumerate(entries):
        if i and delay:
            time.sleep(delay)
        label = f"watchlist:{r['name']}"
        try:
            jobs = ats.parse_jobs(r["ats"], get(ats.api_url(r["ats"], r["slug"])), company=r["name"])
        except (urllib.error.URLError, OSError, ValueError) as e:  # HTTP errors, timeouts, bad JSON, oversize
            failed.append({"source": label, "error": f"{type(e).__name__}: {e}"})
            continue
        star = r.get("origin") == "owner"
        postings += [replace(o, star=star, sources=[label]) for o in jobs]
        read.append({"source": label, "count": len(jobs)})
    return {"postings": postings, "read": read, "failed": failed}

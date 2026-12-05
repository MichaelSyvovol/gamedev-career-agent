from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

from . import ats
from .urls import public_https
from .models import Opportunity

MAX_BYTES = 16_000_000
UA = "career-hunter/1.0"
FILE = "watchlist.json"
_KEY = ("ats", "slug")


def _key(r: dict) -> str:
    return f"{r.get('ats')}/{r.get('slug')}"


def _state(path: Path) -> dict:
    """{owner: [...], preset_enabled: bool, preset_overrides: {ats/slug: bool}}. Reads the old list format too."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {}
    if isinstance(data, list):  # old format: owner rows and copies of preset rows with their enabled flag
        rows = [e for e in data if isinstance(e, dict)]
        presets = [e for e in rows if e.get("origin") == "preset"]
        on = [e.get("enabled", True) for e in presets]
        block = any(on) or not presets
        return {"owner": [e for e in rows if e.get("origin") != "preset"], "preset_enabled": block,
                "preset_overrides": {_key(e): bool(e.get("enabled", True)) for e in presets
                                     if bool(e.get("enabled", True)) != block}}
    data = data if isinstance(data, dict) else {}
    owner = data.get("owner") if isinstance(data.get("owner"), list) else []
    ov = data.get("preset_overrides") if isinstance(data.get("preset_overrides"), dict) else {}
    return {"owner": [e for e in owner if isinstance(e, dict)], "preset_enabled": data.get("preset_enabled") is not False,
            "preset_overrides": {k: v for k, v in ov.items() if isinstance(v, bool)}}


def _preset_rows(preset: Path | None) -> list[dict]:
    if not preset:
        return []
    doc = json.loads(Path(preset).read_text(encoding="utf-8"))
    return [{"name": s["name"], "url": s["url"], "ats": s["ats"], "slug": s["slug"], "origin": "preset"}
            for s in doc.get("studios", []) if isinstance(s, dict)]


def load(data_dir: Path, preset: Path | None = None) -> list[dict]:
    """Owner entries, then the preset studios read live from the preset file with the stored toggles applied."""
    st = _state(Path(data_dir) / FILE)
    rows = [dict(r, origin="owner") for r in st["owner"]]
    for r in _preset_rows(preset):
        r["enabled"] = st["preset_overrides"].get(_key(r), st["preset_enabled"])
        rows.append(r)
    return rows


def _save(data_dir: Path, st: dict) -> None:
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".watchlist-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
        os.replace(tmp, root / FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def add(data_dir: Path, name: str, url: str | None = None, preset: Path | None = None) -> dict:
    """Owner entry. Without a recognised ATS URL the entry is kept with ats=None (unresolved, reported by fetch)."""
    name = name.strip()
    if not name:
        raise ValueError("name is required")
    kind, slug = (ats.detect_ats(url) if url else None) or (None, None)
    row = {"name": name, "url": url or "", "ats": kind, "slug": slug, "origin": "owner", "enabled": True}
    st = _state(Path(data_dir) / FILE)
    st["owner"] = [r for r in st["owner"] if r.get("name", "").lower() != name.lower()] + [row]
    _save(data_dir, st)
    return row


def remove(data_dir: Path, name: str) -> int:
    st = _state(Path(data_dir) / FILE)
    before = len(st["owner"])
    st["owner"] = [r for r in st["owner"] if r.get("name", "").lower() != name.strip().lower()]
    _save(data_dir, st)
    return before - len(st["owner"])


def set_enabled(data_dir: Path, enabled: bool, preset: Path | None = None, name: str | None = None,
                block: bool = False) -> int:
    """Toggle one entry by name, or (block=True) the whole preset block, which also clears single-studio overrides."""
    st = _state(Path(data_dir) / FILE)
    n = 0
    if block:
        presets = _preset_rows(preset)
        st["preset_enabled"], st["preset_overrides"], n = enabled, {}, len(presets)
    if name:
        low = name.strip().lower()
        for r in st["owner"]:
            if r.get("name", "").lower() == low:
                r["enabled"] = enabled
                n += 1
        for r in _preset_rows(preset):
            if r["name"].lower() == low:
                st["preset_overrides"][_key(r)] = enabled
                n += 1
    _save(data_dir, st)
    return n


def resolve(data_dir: Path, preset: Path | None = None) -> tuple[list[dict], list[dict]]:
    """(readable enabled entries with owner first, unresolved enabled entries)."""
    rows = [r for r in load(data_dir, preset) if r.get("enabled", True)]
    rows.sort(key=lambda r: r.get("origin") != "owner")  # stable: keeps each group's order
    ok = [r for r in rows if r.get("ats") in ats.KINDS and r.get("slug")]
    return ok, [r for r in rows if r not in ok]


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_https(newurl):
            raise urllib.error.HTTPError(req.full_url, code, "redirect to a non-https or non-public URL refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_HttpsOnlyRedirect)


def _get_json(url: str):
    if not url.startswith("https://"):
        raise ValueError("only https is read")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with _opener.open(req, timeout=10) as r:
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
        except Exception as e:  # one studio's HTTP error, IncompleteRead, bad JSON, oversize or odd payload must not stop the rest
            failed.append({"source": label, "error": f"{type(e).__name__}: {e}"})
            continue
        star = r.get("origin") == "owner"
        postings += [replace(o, star=star, sources=[label]) for o in jobs]
        read.append({"source": label, "count": len(jobs)})
    return {"postings": postings, "read": read, "failed": failed}

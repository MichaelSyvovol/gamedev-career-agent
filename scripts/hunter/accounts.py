from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

_SECRET_KEY = re.compile(r"pass|token|secret|otp|code|api[_-]?key|pwd|credential|cookie|session", re.I)
_TOKENISH = re.compile(r"[A-Za-z0-9_-]{20,}")
_CODE = re.compile(r"\d{4,8}")


def _file(root: Path) -> Path:
    return Path(root) / "accounts.json"


def _site(site: str) -> str:
    if not isinstance(site, str):
        raise ValueError("site must be a string")
    s = re.sub(r"[^a-z0-9]+", "-", site.strip().lower()).strip("-")
    if not s or len(s) > 40 or _CODE.fullmatch(s) or _TOKENISH.fullmatch(s):
        raise ValueError(f"invalid site {site!r}")
    return s


def _url(url: str | None) -> str | None:
    if url is None:
        return None
    u = urlsplit(url) if isinstance(url, str) else None
    if (not u or u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment
            or len(url) > 300 or any(_TOKENISH.fullmatch(p) or _CODE.fullmatch(p) for p in u.path.split("/"))):
        raise ValueError("profile_url must be a plain https URL with no credentials, query, fragment or token-like part")
    return url


def load(root: Path) -> list[dict]:
    try:
        data = json.loads(_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def record(root: Path, site: str, registered: bool, profile_filled: bool, profile_url: str | None, **extra) -> None:
    bad = [k for k in extra if _SECRET_KEY.search(k)] or list(extra)
    if bad:
        raise ValueError(f"refused: accounts.json stores no fields besides the fixed five, got {bad}")
    if not isinstance(registered, bool) or not isinstance(profile_filled, bool):
        raise ValueError("registered and profile_filled must be true or false")
    row = {"site": _site(site), "registered": registered, "profile_filled": profile_filled,
           "date": datetime.now(timezone.utc).date().isoformat(), "profile_url": _url(profile_url)}
    rows = [r for r in load(root) if r.get("site") != row["site"]] + [row]
    rows.sort(key=lambda r: r["site"])
    Path(root).mkdir(parents=True, exist_ok=True)
    tmp = _file(root).with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _file(root))

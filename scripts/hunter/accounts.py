from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

_SECRET_KEY = re.compile(r"pass|token|secret|otp|code|api[_-]?key|pwd|credential|cookie|session", re.I)
_TOKENISH = re.compile(r"[A-Za-z0-9_-]{20,}")


def _file(root: Path) -> Path:
    return Path(root) / "accounts.json"


ALLOWED = ("Outscal", "GameDev DOU", "InGameJob", "Hitmarker", "Sorcery", "Grackle HQ", "Work With Indies")
_PRESET = Path(__file__).resolve().parents[2] / "presets" / "gamedev" / "sources.json"


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def _hosts() -> dict[str, str | None]:
    # slug -> host from the preset; None when the preset has no URL (Work With Indies)
    out = {_slug(n): None for n in ALLOWED}
    try:
        for g in json.loads(_PRESET.read_text(encoding="utf-8")).get("sources", []):
            for e in g.get("entries", []):
                if _slug(e.get("name", "")) in out and e.get("url"):
                    out[_slug(e["name"])] = urlsplit(e["url"]).hostname
    except (OSError, ValueError):
        pass
    return out


def _site(site: str) -> str:
    s = _slug(site) if isinstance(site, str) else ""
    if s not in _hosts():
        raise ValueError(f"invalid site {site!r}: allowed sites are {', '.join(ALLOWED)}")
    return s


def _url(site: str, url: str | None) -> str | None:
    if url is None:
        return None
    u = urlsplit(url) if isinstance(url, str) else None
    if not u or u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment or len(url) > 300:
        raise ValueError("profile_url must be a plain https URL with no credentials, query or fragment")
    host, want = u.hostname.lower(), _hosts()[site]
    if want is None:  # no known host: the host must at least name the site
        ok = "workwithindies" in host.replace("-", "")
    else:
        base = ".".join(want.split(".")[-2:])
        ok = host == base or host.endswith("." + base)
    if not ok or (want and _TOKENISH.fullmatch(host.split(".")[0]) and host != want):
        raise ValueError(f"profile_url host {host!r} does not belong to {site}")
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
    site = _site(site)
    row = {"site": site, "registered": registered, "profile_filled": profile_filled,
           "date": datetime.now(timezone.utc).date().isoformat(), "profile_url": _url(site, profile_url)}
    rows = [r for r in load(root) if r.get("site") != row["site"]] + [row]
    rows.sort(key=lambda r: r["site"])
    Path(root).mkdir(parents=True, exist_ok=True)
    tmp = _file(root).with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _file(root))

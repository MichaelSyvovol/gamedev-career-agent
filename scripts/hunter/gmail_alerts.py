from __future__ import annotations

import html
import ipaddress
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .dedupe import normalize_url

KNOWN_SENDERS = (
    "jobs-noreply@linkedin.com", "jobalerts-noreply@linkedin.com", "djinni.co", "dou.ua", "indeed.com",
    "glassdoor.com", "workable.com", "hitmarker.net", "wellfound.com",
)
FILE = "gmail-state.json"
_HREF = re.compile(r"""href\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_BARE = re.compile(r"""https?://[^\s<>"')\]]+""", re.I)
_SKIP = re.compile(r"unsubscribe|optout|opt-out|/settings|preferences|/help|support\.|/legal|/privacy|manage-?alerts?", re.I)
_JOB = re.compile(r"/(?:comm/)?jobs?(?:/|$)|/vacanc|/viewjob|/rc/clk|/pagead/clk|job-listing|/positions?/|/careers?/|/j/", re.I)
_REDIRECT_KEYS = ("url", "u", "redirect", "redirect_url", "target")


def search_query(since: date | None, label: str | None = None) -> str:
    senders = " OR ".join(KNOWN_SENDERS)
    when = f"after:{since:%Y/%m/%d}" if since else "newer_than:30d"
    return f"from:({senders}) {when}" + (f' label:"{label}"' if label else "")


def unwrap(url: str, _depth: int = 0) -> str:
    u = html.unescape(url).strip()
    if _depth >= 5:
        return u
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    host = p.netloc.lower()
    if host.endswith("linkedin.com"):
        m = re.search(r"/jobs/view/(?:[^/?]*-)?(\d+)", p.path)
        if m:
            return f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
    if host.endswith("indeed.com"):
        jk = parse_qs(p.query).get("jk")
        if jk and re.search(r"/(?:rc|pagead)/clk|/viewjob", p.path):
            return f"https://www.indeed.com/viewjob?jk={jk[0]}"
    for key in _REDIRECT_KEYS:
        for target in parse_qs(p.query).get(key, []):
            if re.match(r"https?://", target, re.I):
                return unwrap(target, _depth + 1)
    return u


def _public_host(u: str) -> bool:
    try:
        host = (urlsplit(u).hostname or "").rstrip(".")
    except ValueError:
        return False
    if not host or host == "localhost" or host.endswith((".local", ".localhost", ".internal")) or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False  # any IP literal


def extract_job_links(body: str) -> list[str]:
    raw = [a or b for a, b in _HREF.findall(body)] + _BARE.findall(body)
    seen: dict[str, str] = {}
    for r in raw:
        u = unwrap(r)
        if not re.match(r"https?://", u, re.I) or _SKIP.search(u) or not _public_host(u) or not _JOB.search(urlsplit(u).path):
            continue
        seen.setdefault(normalize_url(u), normalize_url(u))
    return list(seen.values())


def last_scan(data_dir: Path) -> date | None:
    try:
        return date.fromisoformat(json.loads((Path(data_dir) / FILE).read_text(encoding="utf-8"))["last_scan"][:10])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def mark_scanned(data_dir: Path, now: datetime | None = None) -> None:
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    tmp = root / (FILE + ".tmp")
    tmp.write_text(json.dumps({"last_scan": stamp}), encoding="utf-8")
    os.replace(tmp, root / FILE)

from __future__ import annotations

import re
from dataclasses import replace
from urllib.parse import parse_qsl, urlencode, urlsplit

from hunter.models import Opportunity

_SUFFIX = re.compile(r"(?:\s+(?:ltd|llc|inc|gmbh|corp|co|sp z o o|s r o|ооо|тов))+$")


def normalize_url(url: str) -> str:
    raw = url.strip()
    if not raw:
        return ""
    try:
        p = urlsplit(raw)
        host = re.sub(r":(80|443)$", "", p.netloc.lower()).removeprefix("www.")
        params = parse_qsl(p.query)
    except ValueError:
        return raw
    query = urlencode(
        sorted((k, v) for k, v in params if not k.lower().startswith("utm_") and k.lower() not in ("ref", "gclid"))
    )
    return "https://" + host + p.path.rstrip("/") + ("?" + query if query else "")


def _words(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())


def normalize_company(name: str) -> str:
    return _SUFFIX.sub("", _words(name))


def normalize_title(title: str) -> str:
    return _words(title)


def dedupe_key(o: Opportunity) -> str:
    company, title = normalize_company(o.company), normalize_title(o.title)
    if not company or not title:
        return "url|" + normalize_url(o.source_url) if o.source_url.strip() else "id|" + o.id
    return f"{company}|{title}|{_words(o.location_terms)}"


def dedupe(items: list[Opportunity]) -> list[Opportunity]:
    out: dict[str, Opportunity] = {}
    for o in items:
        k = dedupe_key(o)
        if k not in out:
            out[k] = replace(o, sources=list(o.sources))
            continue
        cur = out[k]
        merged = list(dict.fromkeys(cur.sources + o.sources))
        best = o if len(o.text) > len(cur.text) else cur
        out[k] = replace(best, sources=merged)
    return list(out.values())

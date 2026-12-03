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
    return f"{company}|{title}"


_GENERIC = {"remote", "hybrid", "onsite", "worldwide", "anywhere", "office", "or", "and", "in"}


def _tokens(location: str) -> set[str]:
    return set(_words(location).split()) - _GENERIC


def _same_place(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    return not ta or not tb or bool(ta & tb)


def _join_locations(*terms: str) -> str:
    seen: dict[str, str] = {}
    for term in terms:
        for part in term.split("; "):
            if part.strip():
                seen.setdefault(_words(part), part.strip())
    return "; ".join(seen.values())


def dedupe(items: list[Opportunity]) -> list[Opportunity]:
    out: list[Opportunity] = []
    by_key: dict[str, list[int]] = {}
    for o in items:
        k = dedupe_key(o)
        i = next((i for i in by_key.get(k, []) if _same_place(out[i].location_terms, o.location_terms)), None)
        if i is None:
            by_key.setdefault(k, []).append(len(out))
            out.append(replace(o, sources=list(o.sources)))
            continue
        cur = out[i]
        merged = list(dict.fromkeys(cur.sources + o.sources))
        best = o if len(o.text) > len(cur.text) else cur
        out[i] = replace(best, sources=merged, location_terms=_join_locations(cur.location_terms, o.location_terms))
    return out


def keys_for(items: list[Opportunity]) -> list[str]:
    # Same company and title that survived dedupe differ by location: later ones get a location suffix.
    seen: set[str] = set()
    keys = []
    for o in items:
        k = dedupe_key(o)
        if k in seen:
            k += "|" + " ".join(sorted(_tokens(o.location_terms)))
        seen.add(k)
        keys.append(k)
    return keys

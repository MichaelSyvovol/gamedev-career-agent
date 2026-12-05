from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .models import Opportunity
from .plaintext import html_to_text
from .urls import public_https

_SLUG = re.compile(r"[A-Za-z0-9._-]{1,80}")
_HOSTS = {
    "boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse",
    "boards.eu.greenhouse.io": "greenhouse", "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever", "jobs.eu.lever.co": "lever-eu",
    "jobs.ashbyhq.com": "ashby",
    "careers.smartrecruiters.com": "smartrecruiters", "jobs.smartrecruiters.com": "smartrecruiters",
    "apply.workable.com": "workable",
}
_API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "lever-eu": "https://api.eu.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{}/postings",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{}",
}
KINDS = tuple(_API)


def detect_ats(url: str) -> tuple[str, str] | None:
    try:
        u = urlsplit(url.strip())
        host = (u.hostname or "").lower()
    except (AttributeError, ValueError):
        return None
    kind = _HOSTS.get(host)
    parts = [p for p in u.path.split("/") if p]
    if u.scheme != "https" or not kind or not parts or not _SLUG.fullmatch(parts[0]) or parts[0] in (".", ".."):
        return None
    return kind, parts[0]


def api_url(kind: str, slug: str) -> str:
    if kind not in _API:
        raise ValueError(f"unknown ATS {kind!r}")
    if not isinstance(slug, str) or not _SLUG.fullmatch(slug) or slug in (".", ".."):
        raise ValueError(f"invalid slug {slug!r}")
    return _API[kind].format(slug)


def _s(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _date(v) -> str | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:  # lever: epoch ms
        try:
            return datetime.fromtimestamp(v / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (OverflowError, OSError, ValueError):
            return None
    return _s(v) or None


def _mode(v) -> str:
    v = _s(v).lower().replace("-", "").replace(" ", "")
    return v if v in ("remote", "hybrid", "onsite") else "unknown"


def _terms(*parts) -> str:
    seen: list[str] = []
    for p in parts:
        for t in (p if isinstance(p, list) else [p]):
            t = _s(t.get("location") if isinstance(t, dict) else t)
            if t and t not in seen:
                seen.append(t)
    return "; ".join(seen)


def _greenhouse(d, company):
    loc = d.get("location")
    return dict(id=d.get("id"), title=d.get("title"), url=d.get("absolute_url"),
                company=d.get("company_name"), terms=_terms(loc.get("name") if isinstance(loc, dict) else None),
                published=d.get("first_published") or d.get("updated_at"),
                text=html_to_text(html.unescape(_s(d.get("content")))))


def _lever(d, company):
    cats = d.get("categories") if isinstance(d.get("categories"), dict) else {}
    return dict(id=d.get("id"), title=d.get("text"), url=d.get("hostedUrl"),
                terms=_terms(cats.get("allLocations") or cats.get("location")), mode=_mode(d.get("workplaceType")),
                published=d.get("createdAt"), text=_s(d.get("descriptionPlain")) or html_to_text(_s(d.get("description"))))


def _ashby(d, company):
    mode = _mode(d.get("workplaceType"))
    if mode == "unknown" and d.get("isRemote") is True:
        mode = "remote"
    return dict(id=d.get("id"), title=d.get("title"), url=d.get("jobUrl"),
                terms=_terms(d.get("location"), d.get("secondaryLocations")), mode=mode,
                published=d.get("publishedAt"), text=_s(d.get("descriptionPlain")) or html_to_text(_s(d.get("descriptionHtml"))))


def _smartrecruiters(d, company):
    co = d.get("company") if isinstance(d.get("company"), dict) else {}
    loc = d.get("location") if isinstance(d.get("location"), dict) else {}
    ident = _s(co.get("identifier"))
    url = f"https://jobs.smartrecruiters.com/{ident}/{d.get('id')}" if _SLUG.fullmatch(ident) and d.get("id") else None
    full = re.sub(r"(\s*,)+\s*", ", ", _s(loc.get("fullLocation"))).strip(", ")
    mode = "remote" if loc.get("remote") is True else "hybrid" if loc.get("hybrid") is True else "unknown"
    return dict(id=d.get("id"), title=d.get("name"), url=url, company=co.get("name"), terms=full, mode=mode,
                published=d.get("releasedDate"), text="")


def _workable(d, company):
    place = ", ".join(x for x in (_s(d.get("city")), _s(d.get("state")), _s(d.get("country"))) if x)
    return dict(id=d.get("shortcode"), title=d.get("title"), url=d.get("url") or d.get("shortlink"), terms=place,
                mode="remote" if d.get("telecommuting") is True else "unknown",
                published=d.get("published_on") or d.get("created_at"), text=html_to_text(_s(d.get("description"))))


_PARSERS = {"greenhouse": (_greenhouse, lambda p: p.get("jobs") if isinstance(p, dict) else None),
            "lever": (_lever, lambda p: p),
            "lever-eu": (_lever, lambda p: p),
            "ashby": (_ashby, lambda p: p.get("jobs") if isinstance(p, dict) else None),
            "smartrecruiters": (_smartrecruiters, lambda p: p.get("content") if isinstance(p, dict) else None),
            "workable": (_workable, lambda p: p.get("jobs") if isinstance(p, dict) else None)}


def parse_jobs(kind: str, payload, company: str = "") -> list[Opportunity]:
    """Payload is untrusted: anything malformed is dropped, never raised."""
    if kind not in _PARSERS:
        raise ValueError(f"unknown ATS {kind!r}")
    parse, items = _PARSERS[kind]
    out = []
    for raw in items(payload) if isinstance(items(payload), list) else []:
        if not isinstance(raw, dict):
            continue
        f = parse(raw, company)
        name = _s(f.get("company")) or _s(company)
        url, title, jid = _s(f.get("url")), _s(f.get("title")), f.get("id")
        if not (name and title and jid not in (None, "") and public_https(url)):
            continue
        out.append(Opportunity(id=f"{kind}-{jid}", title=title, company=name, source_url=url,
                               published=_date(f.get("published")), location_terms=f.get("terms") or "",
                               work_mode=f.get("mode") or "unknown", text=f.get("text") or ""))
    return out

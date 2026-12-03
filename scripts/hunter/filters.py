from __future__ import annotations

import re
from dataclasses import dataclass, field

from hunter.models import Opportunity, Profile, Reason

REGIONS = {
    "us": ["us", "usa", "u.s.", "united states", "сша"],
    "eu": ["eu", "european union", "єс", "євросоюз"],
    "uk": ["uk", "united kingdom"],
    "canada": ["canada", "канада"],
    "ukraine": ["ukraine", "україна", "україни"],
}
_ALIASES = sorted((a for v in REGIONS.values() for a in v), key=len, reverse=True)
R = "(?:" + "|".join(re.escape(a) for a in _ALIASES) + ")"
F = re.I | re.U

GEO_PATTERNS = [
    rf"must\s+(?:be\s+)?(?:located|based|resident|residing|living)\s+in\s+(?:the\s+)?(?P<r>{R})(?!\w)",
    rf"(?<!\w)(?P<r>{R})\s+(?:residents|citizens)?\s*only(?!\w)",
    rf"(?:лише|тільки)\s+для\s+(?:резидентів|громадян)\s+(?P<r>{R})(?!\w)",
]
AUTH_PATTERNS = [
    rf"(?:must\s+(?:be\s+)?|legally\s+)authori[sz]ed\s+to\s+work\s+in\s+(?:the\s+)?(?P<r>{R})(?!\w)",
    rf"work\s+authori[sz]ation\s+(?:for\s+)?(?:the\s+)?(?P<r>{R})\s+(?:is\s+)?required",
]
AUTH_VAGUE = r"work\s+authori[sz]ation\s+(?:is\s+)?required|no\s+visa\s+sponsorship"
RELOC_PATTERNS = [
    r"relocat\w+\s+(?:is\s+)?(?:required|mandatory)",
    r"must\s+(?:be\s+willing\s+to\s+)?relocate",
    r"on-?site\s+(?:only|required|position)",
    r"fully\s+on-?site",
    r"office\s+presence\s+(?:is\s+)?required",
    r"необхідн\w+\s+переїзд",
]
WORLDWIDE = r"worldwide|anywhere|global(?:ly)?|по\s+всьому\s+світу"
SOFT = r"nice\s+to\s+have|bonus|a\s+plus|preferred|would\s+be\s+(?:an?\s+)?(?:plus|advantage)"


@dataclass
class FilterResult:
    verdict: str
    reasons: list[Reason] = field(default_factory=list)


def _region(alias: str) -> str:
    a = alias.lower()
    return next((k for k, v in REGIONS.items() if a in v), a)


def _in_region(country: str, region: str) -> bool:
    return _region(country) == region or country.lower() in REGIONS.get(region, [])


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def _find(patterns, sents):
    for s in sents:
        for p in patterns:
            m = re.search(p, s, F)
            if m:
                return s, m
    return None, None


def _salary(o: Opportunity, p: Profile, sents):
    top = o.salary_max if o.salary_max is not None else o.salary_min
    if top is None or p.min_salary_usd_month is None:
        return "pass", None
    cur, per = (o.salary_currency or "").upper(), (o.salary_period or "").lower()
    if cur not in ("USD", "EUR") or per not in ("month", "year"):
        return "verify", Reason("salary_unverifiable", "")
    monthly = top / 12 if per == "year" else top
    if monthly >= p.min_salary_usd_month:
        return "pass", None
    forms = {f"{top:,}", str(top), f"{top:,}".replace(",", " ")}
    q = next((s for s in sents if any(f in s for f in forms)), None)
    if q is None:
        return "verify", Reason("salary_unquotable", "")
    return "skip", Reason("salary_below_min", q)


def apply_filters(o: Opportunity, p: Profile) -> FilterResult:
    text = o.text or ""
    sents = _sentences(text)
    skips: list[Reason] = []
    verifies: list[Reason] = []

    if o.company.strip().casefold() in {c.strip().casefold() for c in p.excluded_companies}:
        skips.append(Reason("excluded_company", o.company))

    s, m = _find(GEO_PATTERNS, sents)
    if m and not _in_region(p.country, _region(m.group("r"))):
        skips.append(Reason("geo_excluded", s))
    elif not m and not o.location_terms.strip() and not re.search(WORLDWIDE, text, F):
        verifies.append(Reason("geo_unknown", ""))

    s, m = _find(AUTH_PATTERNS, sents)
    if m:
        reg = _region(m.group("r"))
        ok = _in_region(p.country, reg) or reg in {_region(a) for a in p.authorized_regions}
        if not ok:
            skips.append(Reason("work_authorization", s))
    else:
        s, m = _find([AUTH_VAGUE], sents)
        if m:
            verifies.append(Reason("work_authorization_unclear", s))

    s, m = _find(RELOC_PATTERNS, sents)
    if not p.relocation:
        if m and o.work_mode != "remote":
            skips.append(Reason("relocation_or_onsite", s))
        elif m or o.work_mode == "onsite":
            verifies.append(Reason("relocation_unclear", s or ""))

    v, r = _salary(o, p, sents)
    (skips if v == "skip" else verifies if v == "verify" else []).append(r) if r else None

    have = {x.casefold() for x in p.skills}
    for c in p.critical_requirements:
        if c.casefold() in have:
            continue
        q = next((x for x in sents if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", x, F)), None)
        q = q or next((x for x in o.requirements if c.casefold() in x.casefold()), None)
        if q:
            (verifies if re.search(SOFT, q, F) else skips).append(Reason("skill_gap", q))

    if skips:
        return FilterResult("skip", skips)
    if verifies or not text.strip():
        return FilterResult("verify", verifies or [Reason("empty_text", "")])
    return FilterResult("pass", [])

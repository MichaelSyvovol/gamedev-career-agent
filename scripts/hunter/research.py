"""Salary summary per market and a rule-based legitimacy tier. No currency conversion, no network."""
import math
from statistics import median

PERIODS = {"month", "year"}
KINDS = {"posting", "survey", "report"}
RED = {"asks_for_payment", "off_platform_chat_only", "unrealistic_pay", "no_company_identity"}
GOOD = {"company_site_found", "named_recruiter", "salary_stated", "dated_recent", "consistent_details"}


def clean(obs: list) -> tuple[list[dict], list[str]]:
    """Keep valid observations; report why others were dropped."""
    ok, bad = [], []
    for i, o in enumerate(obs if isinstance(obs, list) else []):
        try:
            lo, hi = float(o["min"]), float(o["max"])
            good = (
                isinstance(o.get("market"), str) and o["market"].strip()
                and isinstance(o.get("currency"), str) and o["currency"].strip()
                and o.get("period") in PERIODS and o.get("kind") in KINDS
                and isinstance(o.get("source"), str) and o["source"].strip()
                and math.isfinite(lo) and math.isfinite(hi)
                and 0 < lo <= hi
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            good = False
        if good:
            ok.append({**o, "min": lo, "max": hi})
        else:
            bad.append(f"observation {i} dropped: needs market, currency, period (month|year), kind, source, finite bounds with 0 < min <= max")
    return ok, bad


def summarise(obs: list) -> dict:
    ok, bad = clean(obs)
    groups: dict[tuple, list[dict]] = {}
    for o in ok:
        groups.setdefault((o["market"], o["currency"], o["period"], o.get("gross", "unknown")), []).append(o)
    rows = []
    for (market, cur, period, gross), g in sorted(groups.items()):
        mids = [(o["min"] + o["max"]) / 2 for o in g]
        rows.append({
            "market": market, "currency": cur, "period": period, "gross": gross, "n": len(g),
            "low": min(o["min"] for o in g), "high": max(o["max"] for o in g), "median_mid": median(mids),
            "sources": sorted({o["source"] for o in g}), "thin": len(g) < 3,
        })
    return {"rows": rows, "dropped": bad}


def legitimacy(signals) -> dict:
    s = {x for x in signals if isinstance(x, str)} if isinstance(signals, list) else set()
    red, good = sorted(s & RED), sorted(s & GOOD)
    if red:
        tier = "red"
    elif len(good) >= 4:
        tier = "A"
    elif len(good) >= 2:
        tier = "B"
    else:
        tier = "C"
    return {"tier": tier, "red_flags": red, "good_signals": good, "unknown_signals": sorted(s - RED - GOOD)}

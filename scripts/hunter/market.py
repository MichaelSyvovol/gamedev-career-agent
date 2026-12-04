from __future__ import annotations

import json
import math
import re
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path

from .datadir import write_atomic

FX_PATH = Path(__file__).resolve().parent.parent.parent / "presets" / "fx.json"
LEVELS = ("junior", "middle", "senior", "lead", "head")
MARKETS = ("ua", "remote-eu", "remote-us")


@dataclass
class Point:
    role: str
    level: str
    market: str
    low: float | None
    high: float | None
    median: float | None
    currency: str
    period: str
    source: str
    url: str | None
    date: str
    n: int = 1
    basis: str = "unknown"  # gross|net|unknown

    @classmethod
    def from_dict(cls, d: dict) -> "Point":
        p = cls(**{k: d[k] for k in ("role", "level", "market", "low", "high", "median", "currency", "period",
                                     "source", "url", "date", "n")}, basis=d.get("basis", "unknown"))
        if p.basis not in ("gross", "net", "unknown"):
            raise ValueError("basis must be gross, net or unknown")
        if not all(isinstance(getattr(p, k), str) and getattr(p, k).strip() for k in ("role", "level", "market", "source", "date")):
            raise ValueError("role, level, market, source and date are required text")
        p.level, p.market = p.level.lower(), p.market.lower()
        if not isinstance(p.n, int) or isinstance(p.n, bool) or p.n < 1:
            raise ValueError("n must be a whole number >= 1")
        for v in (p.low, p.high, p.median):
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
                raise ValueError("low, high and median must be finite numbers or null")
        if all(v is None for v in (p.low, p.high, p.median)):
            raise ValueError("a point needs low, high or median")
        return p


def load_fx(path: Path = FX_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def to_usd_month(value: float, currency: str, period: str, fx: dict) -> float:
    rate = fx["usd_per_unit"].get(currency.upper())
    if rate is None:
        raise ValueError(f"unknown currency {currency!r}")
    per = {"month": 1.0, "year": 1 / 12, "hour": float(fx.get("hours_per_month", 160))}.get(period)
    if per is None:
        raise ValueError(f"unknown period {period!r}")
    return value * rate * per


def key(role: str, level: str, market: str) -> str:
    return f"{role.strip().lower()}|{level.lower()}|{market.lower()}"


def _q(vals: list[float], i: int) -> float:
    return statistics.quantiles(vals, n=4, method="inclusive")[i]


def build(points: list[Point], fx: dict | None = None) -> dict[str, dict]:
    fx = fx or load_fx()
    groups: dict[str, list[tuple[Point, float, float, float]]] = {}
    for p in points:
        c = lambda v: None if v is None else to_usd_month(v, p.currency, p.period, fx)  # noqa: E731
        lo, hi, med = c(p.low), c(p.high), c(p.median)
        lo = lo if lo is not None else (med if med is not None else hi)
        hi = hi if hi is not None else (med if med is not None else lo)
        med = med if med is not None else (lo + hi) / 2
        groups.setdefault(key(p.role, p.level, p.market), []).append((p, lo, hi, med))
    out = {}
    for k, rows in groups.items():
        latest: dict[str, tuple] = {}  # one source = one point: the latest date wins
        for r in rows:
            if r[0].source.strip().lower() not in latest or r[0].date >= latest[r[0].source.strip().lower()][0].date:
                latest[r[0].source.strip().lower()] = r
        kept = list(latest.values())
        meds = [r[3] for r in kept]
        n = sum(r[0].n for r in kept)
        cell = {"role": kept[0][0].role.strip(), "level": kept[0][0].level, "market": kept[0][0].market,
                "median": round(statistics.median(meds)), "n_samples": n,
                "sources": [{"source": r[0].source, "url": r[0].url, "date": r[0].date, "n": r[0].n} for r in kept],
                "low_confidence": len(kept) < 2 or n < 3,
                "basis": kept[0][0].basis if len({r[0].basis for r in kept}) == 1 else "mixed"}
        if len(kept) == 1:  # one source has no spread of medians: show its own range, no percentiles
            r = kept[0]
            cell.update(p25=None, p75=None, range_low=round(r[1]) if r[1] != r[2] else None,
                        range_high=round(r[2]) if r[1] != r[2] else None, range_source=r[0].source)
        else:
            cell.update(p25=round(_q(meds, 0)), p75=round(_q(meds, 2)), range_low=None, range_high=None, range_source=None)
        out[k] = cell
    return out


def compare(card_range: tuple[float | None, float | None] | None, cell: dict | None, card_basis: str = "unknown") -> str:
    if not card_range or not cell or cell.get("low_confidence") or cell.get("p25") is None or cell.get("p75") is None:
        return "unknown"
    lo, hi = card_range
    if lo is None and hi is None:
        return "unknown"
    if "unknown" not in (card_basis, cell.get("basis", "unknown")) and card_basis != cell.get("basis"):
        return "basis_differs"
    lo, hi = (lo if lo is not None else hi), (hi if hi is not None else lo)
    if hi < cell["p25"]:
        return "below"
    if lo > cell["p75"]:
        return "above"
    return "within"


def _file(root: Path) -> Path:
    return Path(root) / "market" / "salaries.json"


def load(root: Path) -> dict:
    try:
        return json.loads(_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"points": [], "matrix": {}}


def save(root: Path, data: dict) -> None:
    f = _file(root)
    f.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(f, json.dumps(data, ensure_ascii=False, indent=2))


def add(root: Path, raw: dict, fx: dict | None = None) -> Point:
    p = Point.from_dict(raw)
    to_usd_month(1, p.currency, p.period, fx or load_fx())  # validates currency and period
    data = load(root)
    if asdict(p) not in data["points"]:
        data["points"].append(asdict(p))
    save(root, data)
    return p


def rebuild(root: Path, fx: dict | None = None) -> dict:
    fx = fx or load_fx()
    data = load(root)
    data["matrix"] = build([Point(**d) for d in data["points"]], fx)
    data["fx_date"] = fx.get("date")
    save(root, data)
    return data


def cells(root: Path) -> dict:
    """Board data block: every matrix cell plus the fx date, USD per month."""
    d = load(root)
    cells = {k: {**c, "id": re.sub(r"[^a-z0-9]+", "-", c["role"].lower()).strip("-") + f"~{c['level']}~{c['market']}"}
             for k, c in d.get("matrix", {}).items()}
    return {"cells": cells, "fx_date": d.get("fx_date"), "currency": "USD", "period": "month"}


_LEVEL_WORDS = {"head": r"head of|director|vp", "lead": r"lead|principal|staff|manager",
                "senior": r"senior|sr\.?", "junior": r"junior|jr\.?|intern|trainee", "middle": r"middle|mid-level|mid|regular"}


def _word(pat: str) -> re.Pattern:
    return re.compile(rf"(?<!\w)(?:{pat})(?!\w)", re.IGNORECASE)


def _level_of(text: str) -> str | None:
    found = {lv for lv, pat in _LEVEL_WORDS.items() if _word(pat).search(text or "")}
    return found.pop() if len(found) == 1 else None  # none or several levels: unknown


def _market_of(location: str, work_mode: str) -> str | None:
    loc = (location or "").lower()
    us = bool(_word(r"usa|us|u\.s\.|united states").search(loc))
    eu = bool(_word(r"eu|europe|european union|emea").search(loc))
    ua = "ukrain" in loc
    if us and (eu or ua):
        return None
    if us:
        return "remote-us"
    if work_mode == "remote" and (eu or ua):
        return "remote-eu"
    if work_mode in ("onsite", "hybrid") and ua and not eu:
        return "ua"
    return None


def card_cell(matrix: dict, title: str, level: str | None, location: str, work_mode: str) -> dict | None:
    """Heuristic: whole-word role name in the title (a tie between roles is unknown), level from the posting or the
    rest of the title, market only when location and work mode say so clearly."""
    mk = _market_of(location, work_mode)
    roles = {c["role"] for c in matrix.values() if _word(re.escape(c["role"])).search(title)}
    if not mk or not roles:
        return None
    top = max(len(r) for r in roles)
    best = [r for r in roles if len(r) == top]
    if len(best) != 1:
        return None
    rest = _word(re.escape(best[0])).sub(" ", title)
    lv = _level_of(level or "") or _level_of(rest)
    return next((c for c in matrix.values() if c["role"] == best[0] and c["level"] == lv and c["market"] == mk), None)

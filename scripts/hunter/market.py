from __future__ import annotations

import json
import re
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path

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

    @classmethod
    def from_dict(cls, d: dict) -> "Point":
        p = cls(**{k: d[k] for k in ("role", "level", "market", "low", "high", "median", "currency", "period",
                                     "source", "url", "date", "n")})
        if not all(isinstance(getattr(p, k), str) and getattr(p, k).strip() for k in ("role", "level", "market", "source", "date")):
            raise ValueError("role, level, market, source and date are required text")
        p.level, p.market = p.level.lower(), p.market.lower()
        if not isinstance(p.n, int) or isinstance(p.n, bool) or p.n < 1:
            raise ValueError("n must be a whole number >= 1")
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
        meds = [r[3] for r in rows]
        # shortcut: p25/p75 come from the spread of source medians, or the source's own range when only one
        # source exists; upgrade to sample-weighted quantiles when sources report raw n per band.
        p25, p75 = (rows[0][1], rows[0][2]) if len(rows) == 1 else (_q(meds, 0), _q(meds, 2))
        n = sum(r[0].n for r in rows)
        out[k] = {"role": rows[0][0].role.strip(), "level": rows[0][0].level, "market": rows[0][0].market,
                  "median": round(statistics.median(meds)), "p25": round(p25), "p75": round(p75), "n": n,
                  "sources": [{"source": r[0].source, "url": r[0].url, "date": r[0].date, "n": r[0].n} for r in rows],
                  "low_confidence": n < 3}
    return out


def compare(card_range: tuple[float | None, float | None] | None, cell: dict | None) -> str:
    if not card_range or not cell:
        return "unknown"
    lo, hi = card_range
    if lo is None and hi is None:
        return "unknown"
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
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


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


def _level_of(card_level: str | None, title: str) -> str | None:
    text = f"{card_level or ''} {title}".lower()
    for lv, words in (("head", ("head of", "director", "vp ")), ("lead", ("lead", "principal", "staff", "manager")),
                      ("senior", ("senior", "sr.", "sr ")), ("junior", ("junior", "jr", "intern", "trainee")),
                      ("middle", ("middle", "mid-level", "mid ", "regular"))):
        if any(w in text for w in words):
            return lv
    return None


def card_cell(matrix: dict, title: str, level: str | None, location: str, work_mode: str) -> dict | None:
    """Heuristic: longest role name found in the title, level from posting or the rest of the title, market from location."""
    loc = (location or "").lower()
    mk = "ua" if ("ukrain" in loc and work_mode != "remote") else "remote-us" if any(
        w in loc for w in ("usa", "united states", "us only")) else "remote-eu"
    roles = sorted({c["role"] for c in matrix.values() if c["role"].lower() in title.lower()}, key=len, reverse=True)
    if not roles:
        return None
    rest = re.sub(re.escape(roles[0]), " ", title, flags=re.IGNORECASE)
    lv = _level_of(level, rest)
    return next((c for c in matrix.values() if c["role"] == roles[0] and c["level"] == lv and c["market"] == mk), None)

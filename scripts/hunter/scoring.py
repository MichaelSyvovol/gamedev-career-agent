from dataclasses import dataclass
from typing import Mapping, Optional

DEFAULT_WEIGHTS: dict[str, float] = {
    "technical": 25,
    "level": 20,
    "experience": 20,
    "domain": 10,
    "ai": 10,
    "geography": 10,
    "salary": 5,
}

_BANDS = [(90, "priority"), (80, "prepare"), (70, "check"), (60, "reserve"), (0, "reject")]


@dataclass
class ScoreResult:
    total: Optional[float]
    band: str
    known_share: float
    queue: str
    breakdown: dict[str, Optional[float]]


def score(
    subscores: Mapping[str, Optional[float]],
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
    min_known_share: float = 0.70,
) -> ScoreResult:
    for k, v in subscores.items():
        if k not in weights:
            raise ValueError(f"unknown criterion: {k}")
        if v is not None and not 0.0 <= v <= 1.0:
            raise ValueError(f"sub-score {k}={v} outside 0..1")
    breakdown = {k: subscores.get(k) for k in weights}
    wsum = sum(weights.values())
    known = sum(w for k, w in weights.items() if breakdown[k] is not None)
    share = known / wsum
    low = share < min_known_share - 1e-9
    queue = "needs-verification" if low else "shortlist"
    if known == 0:
        return ScoreResult(None, "unknown", 0.0, "needs-verification", breakdown)
    total = round(100 * sum(w * breakdown[k] for k, w in weights.items() if breakdown[k] is not None) / known, 1)
    band = next(name for floor, name in _BANDS if total >= floor)
    if low and total >= 80:
        band = "check"
    return ScoreResult(total, band, share, queue, breakdown)

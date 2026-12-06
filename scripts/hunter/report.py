from __future__ import annotations

import re


def _text(v) -> str:
    s = re.sub(r"\s+", " ", "" if v is None else str(v)).strip()
    s = re.sub(r"[\\|`\[\]<]", lambda m: "\\" + m.group(), s)
    return re.sub(r"^(?=[#\-+>*]|\d+[.)])", "\\\\", s)


def _name(d: dict) -> str:
    return _text(d.get("source") or d.get("name") or "?")


def coverage(sources_read: list[dict], failed: list[dict], skipped: list[dict]) -> str:
    out = ["## Coverage", ""]
    if not sources_read:
        out += ["**NO SOURCES READ** - this run says nothing about what exists.", ""]
    out.append(f"Read ({len(sources_read)}):")
    out += [f"- {_name(s)}: {_text(s.get('count', '?'))} postings" for s in sources_read] or ["- none"]
    out.append(f"\nFailed ({len(failed)}):")
    out += [f"- {_name(s)}: {_text(s.get('error') or s.get('reason') or 'unknown error')}" for s in failed] or ["- none"]
    out.append(f"\nSkipped ({len(skipped)}):")
    out += [f"- {_name(s)}: {_text(s.get('reason') or 'unspecified')}" for s in skipped] or ["- none"]
    return "\n".join(out) + "\n"


_cell = _text


def _score(r: dict) -> float:
    return float(r["score"]) if r.get("score") not in (None, "") else float("-inf")


_BAND_ORDER = {"priority": 4, "prepare": 3, "check": 2, "reserve": 1, "reject": 0}


def rank_key(r: dict) -> tuple[int, bool, float]:
    """Band first; star only breaks ties inside a band; then score."""
    return _BAND_ORDER.get(r.get("band"), -1), bool(r.get("star")), _score(r)


_rank = rank_key


def _company(r: dict) -> str:
    return f"{_text(r.get('company'))} [star]" if r.get("star") else _text(r.get("company"))


def _list(title: str, rows: list[dict]) -> list[str]:
    if not rows:
        return []
    return ["", f"## {title}", ""] + [
        f"- {_company(r)} - {_text(r.get('title'))} ({r.get('score', '')}): {_text(r.get('reason') or 'no reason recorded')}"
        for r in rows]


def digest(rows: list[dict], top_n: int = 10, sources_read: list[dict] | None = None,
           failed: list[dict] | None = None, skipped: list[dict] | None = None) -> str:
    unscored = [r for r in rows if r.get("score") in (None, "")]
    ranked = sorted((r for r in rows if r not in unscored and r.get("band") not in ("reserve", "reject")),
                    key=_rank, reverse=True)
    out = ["# Digest", ""]
    if ranked:
        out += ["| # | Score | Band | Company | Title | Sources | Published |", "|---|---|---|---|---|---|---|"]
        out += [f"| {i} | {r.get('score', '')} | {_cell(r.get('band', ''))} | {_company(r)} | {_cell(r.get('title', ''))} | "
                f"{_cell(r.get('sources', ''))} | {_cell(r.get('published') or 'date not stated')} |"
                for i, r in enumerate(ranked[:top_n], 1)]
    elif sources_read:
        out.append("No candidates above the reserve band in the sources read (see coverage).")
    else:
        out.append("**NO SOURCES READ** - nothing can be concluded about the market.")
    if unscored:
        out += ["", "## Needs verification", ""] + [
            f"- {_company(r)} - {_text(r.get('title'))}: no score" for r in unscored]
    out += _list("Reserve", sorted((r for r in rows if r.get("band") == "reserve" and r not in unscored), key=_rank, reverse=True))
    out += _list("Rejected", sorted((r for r in rows if r.get("band") == "reject" and r not in unscored), key=_rank, reverse=True))
    if sources_read is not None:
        out += ["", coverage(sources_read, failed or [], skipped or []).rstrip()]
    return "\n".join(out) + "\n"

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from . import report, tracker
from .datadir import ensure_layout
from .dedupe import dedupe, dedupe_key, keys_for
from .filters import apply_filters
from .models import Opportunity, Profile
from .plaintext import html_to_text
from .scoring import DEFAULT_WEIGHTS, score

_STR_FIELDS = ("id", "title", "company", "source_url", "location_terms", "text", "work_mode", "language")
_HIGH_BANDS = ("priority", "prepare", "check")


def _reasons(*rules: tuple[str, str]) -> list[dict]:
    return [{"rule": r, "quote": q} for r, q in rules]


def _entry(id, company, title, verdict, reasons, **extra) -> dict:
    quotes = [r["quote"] for r in reasons if r["quote"]]
    return {"id": id, "company": company, "title": title, "verdict": verdict, "reasons": reasons,
            "reason": " | ".join(quotes) or ", ".join(r["rule"] for r in reasons), **extra}


def _normalise(raw, i: int) -> tuple[Opportunity | None, dict | None]:
    if not isinstance(raw, dict):
        return None, _entry(f"posting-{i}", "", "", "verify", _reasons(("malformed_posting", "")))
    d = {k: v for k, v in raw.items() if v is not None}
    if isinstance(d.get("location_terms"), list):
        d["location_terms"] = "; ".join(str(t) for t in d["location_terms"] if str(t).strip())
    id = d.get("id") if isinstance(d.get("id"), str) and d["id"].strip() else None
    bad = [k for k in _STR_FIELDS if k in d and not isinstance(d[k], str)]
    if not isinstance(d.get("sources", []), list) or not all(isinstance(s, str) for s in d.get("sources", [])):
        bad.append("sources")
    for k in ("title", "company"):
        if not (isinstance(d.get(k), str) and d[k].strip()):
            bad.append(k)
    if bad:
        return None, _entry(id or f"posting-{i}", str(d.get("company") or ""), str(d.get("title") or ""),
                            "verify", _reasons(("malformed_posting", "invalid or missing: " + ", ".join(sorted(set(bad))))))
    # star is trusted only as a real bool on a posting the watchlist fetch labelled itself
    d["star"] = d.get("star") is True and any(isinstance(x, str) and x.startswith("watchlist:") for x in d.get("sources", []))
    if isinstance(d.get("html"), str):
        d["text"] = html_to_text(d["html"])
    d.setdefault("source_url", "")
    d["id"] = id or hashlib.sha1(f"{d['company']}|{d['title']}|{d['source_url']}".encode("utf-8")).hexdigest()[:12]
    try:
        return Opportunity.from_dict(d), None
    except TypeError:
        return None, _entry(d["id"], d["company"], d["title"], "verify", _reasons(("malformed_posting", "")))


def _scoring_config(data_dir: Path) -> tuple[Mapping[str, float], float]:
    path = data_dir / "scoring.json"
    cfg = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return cfg.get("weights", DEFAULT_WEIGHTS), cfg.get("min_known_share", 0.70)


def _track(data_dir: Path, o: Opportunity, state: str, warnings: list[str], ctx: dict, **kw) -> None:
    key = ctx["keys"][o.id]
    try:
        tracker.upsert(data_dir, replace(o, id=ctx["rows"].get(key, o.id)), state, key=key, **kw)
    except ValueError as e:
        warnings.append(str(e))


def run(postings: list[dict], profile: Profile, subscores: Mapping[str, Mapping[str, float | None]],
        data_dir: Path, failed_sources: list[dict] | None = None,
        skipped_sources: list[dict] | None = None) -> dict:
    data_dir = Path(data_dir)
    ensure_layout(data_dir)
    weights, min_share = _scoring_config(data_dir)
    opps: list[Opportunity] = []
    verify: list[dict] = []
    for i, raw in enumerate(postings):
        o, bad = _normalise(raw, i)
        opps.append(o) if o else verify.append(bad)
    unique = dedupe(opps)
    ctx = {"keys": dict(zip((o.id for o in unique), keys_for(unique))),
           "rows": {r["key"] or dedupe_key(Opportunity(id=r["id"], title=r["title"], company=r["company"],
                                                       source_url=r["url"])): r["id"] for r in tracker.load(data_dir)}}
    kept = {o.id for o in unique}
    merged_ids = sorted({o.id for o in opps} - kept)
    counts = Counter(s or "(unlabelled)" for o in opps for s in (o.sources or [""]))
    sources_read = [{"source": s, "count": n} for s, n in counts.items()]

    shortlist, skipped, below, rows, warnings = [], [], [], [], []
    for o in unique:
        base = dict(url=o.source_url, sources=o.sources, star=o.star)
        try:
            res = apply_filters(o, profile)
        except Exception as e:  # untrusted posting fields of the wrong type must not stop the run
            res = None
            err = _reasons(("filter_error", f"{type(e).__name__}: {e}"))
        if res is None:
            e = _entry(o.id, o.company, o.title, "verify", err, **base)
            verify.append(e)
            _track(data_dir, o, "discovered", warnings, ctx, note="filter_error")
        elif res.verdict == "skip":
            e = _entry(o.id, o.company, o.title, "skip", [{"rule": r.rule, "quote": r.quote} for r in res.reasons], **base)
            skipped.append(e)
            _track(data_dir, o, "filtered-out", warnings, ctx, note=", ".join(r.rule for r in res.reasons))
        elif res.verdict == "verify":
            e = _entry(o.id, o.company, o.title, "verify", [{"rule": r.rule, "quote": r.quote} for r in res.reasons], **base)
            verify.append(e)
            _track(data_dir, o, "discovered", warnings, ctx, note=", ".join(r.rule for r in res.reasons))
        else:
            try:
                sc = score(subscores.get(o.id) or {}, weights, min_share)
            except ValueError as ex:
                sc, err = None, _reasons(("invalid_subscores", str(ex)))
            if sc is None or sc.total is None:
                e = _entry(o.id, o.company, o.title, "pass", err if sc is None else _reasons(("no_subscores", "")), **base)
                verify.append(e)
                _track(data_dir, o, "discovered", warnings, ctx, note=e["reasons"][0]["rule"])
                continue
            e = _entry(o.id, o.company, o.title, "pass", [], score=sc.total, band=sc.band,
                       known_share=round(sc.known_share, 2), **base)
            if sc.queue == "needs-verification":
                e["reason"] = f"only {sc.known_share:.0%} of the criteria are known"
                verify.append(e)
            elif sc.band in _HIGH_BANDS:
                shortlist.append(e)
            else:
                below.append(e)
            rows.append({"id": o.id, "company": o.company, "title": o.title, "score": sc.total,
                         "sources": ";".join(o.sources), "published": o.published or "", "star": o.star, "band": sc.band, "reason": e["reason"] or f"known share {sc.known_share:.0%}"})
            _track(data_dir, o, "scored", warnings, ctx, score=sc.total, band=sc.band, note=sc.queue)

    shortlist.sort(key=report.rank_key, reverse=True)
    cov = report.coverage(sources_read, failed_sources or [], skipped_sources or [])
    text = report.digest(rows, sources_read=sources_read, failed=failed_sources or [],
                         skipped=skipped_sources or [])
    for title, items in (("Needs verification", verify), ("Skipped by filters", skipped)):
        if items:
            text += f"\n## {title}\n\n" + "\n".join(
                f"- {e['company']} - {e['title']}: {e['reason'] or 'no reason recorded'}" for e in items) + "\n"
    run_dir = data_dir / "runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir.mkdir(parents=True)
    (run_dir / "digest.md").write_text(text, encoding="utf-8", newline="\n")
    result = {"shortlist": shortlist, "needs_verification": verify, "skipped": skipped, "below_threshold": below,
              "merged_ids": merged_ids, "warnings": warnings, "coverage": cov, "digest": str(run_dir / "digest.md")}
    (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return result

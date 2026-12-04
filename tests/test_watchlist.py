import json
import urllib.error
from pathlib import Path

import pytest

from hunter import ats, pipeline, report, watchlist
from hunter.models import Opportunity, Profile

ROOT = Path(__file__).resolve().parent.parent
REAL_PRESET = ROOT / "presets" / "gamedev" / "studios.json"
FX = Path(__file__).parent / "fixtures"


@pytest.fixture
def preset(tmp_path):
    p = tmp_path / "studios.json"
    p.write_text(json.dumps({"studios": [
        {"name": "Preset A", "ats": "greenhouse", "slug": "a", "url": "https://boards.greenhouse.io/a"},
        {"name": "Preset B", "ats": "lever", "slug": "b", "url": "https://jobs.lever.co/b"}]}), encoding="utf-8")
    return p


def names(rows):
    return [r["name"] for r in rows]


def test_watchlist_owner_first(tmp_path, preset):
    watchlist.add(tmp_path / "d", "Mine", "https://jobs.ashbyhq.com/mine", preset)
    ok, unresolved = watchlist.resolve(tmp_path / "d", preset)
    assert names(ok) == ["Mine", "Preset A", "Preset B"] and unresolved == []
    assert ok[0]["origin"] == "owner" and (ok[0]["ats"], ok[0]["slug"]) == ("ashby", "mine")


def test_unknown_url_kept_unresolved(tmp_path, preset):
    row = watchlist.add(tmp_path / "d", "No ATS", "https://example.com/careers", preset)
    assert row["ats"] is None
    ok, unresolved = watchlist.resolve(tmp_path / "d", preset)
    assert names(unresolved) == ["No ATS"] and "No ATS" not in names(ok)
    res = watchlist.fetch(tmp_path / "d", preset, get=lambda u: [], delay=0)
    assert any("No ATS" in f["source"] for f in res["failed"])


def test_add_replaces_same_name_and_remove(tmp_path, preset):
    d = tmp_path / "d"
    watchlist.add(d, "Mine", "https://jobs.lever.co/one", preset)
    watchlist.add(d, "mine", "https://jobs.lever.co/two", preset)
    assert [r["slug"] for r in watchlist.load(d, preset) if r["origin"] == "owner"] == ["two"]
    assert watchlist.remove(d, "Mine") == 1 and watchlist.remove(d, "Mine") == 0
    assert watchlist.remove(d, "Preset A") == 0  # preset entries are toggled, not removed


def test_preset_block_toggle(tmp_path, preset):
    d = tmp_path / "d"
    watchlist.add(d, "Mine", "https://jobs.lever.co/mine", preset)
    assert watchlist.set_enabled(d, False, preset, block=True) == 2
    assert names(watchlist.resolve(d, preset)[0]) == ["Mine"]
    watchlist.set_enabled(d, True, preset, block=True)
    assert len(watchlist.resolve(d, preset)[0]) == 3
    watchlist.set_enabled(d, False, preset, name="preset b")
    assert names(watchlist.resolve(d, preset)[0]) == ["Mine", "Preset A"]
    watchlist.set_enabled(d, False, preset, name="Mine")
    assert names(watchlist.resolve(d, preset)[0]) == ["Preset A"]


def test_fetch_isolates_failures_stars_owner_only(tmp_path, preset):
    d = tmp_path / "d"
    watchlist.add(d, "Mine", "https://jobs.ashbyhq.com/mine", preset)
    lever = json.loads((FX / "ats" / "lever.json").read_text(encoding="utf-8"))
    seen = []

    def get(url):
        seen.append(url)
        if "greenhouse" in url:
            raise urllib.error.HTTPError(url, 503, "unavailable", {}, None)
        if "api.ashbyhq.com" in url:
            raise json.JSONDecodeError("bad", "x", 0)
        return lever

    res = watchlist.fetch(d, preset, get=get, delay=0)
    assert len(seen) == 3
    assert {f["source"] for f in res["failed"]} == {"watchlist:Mine", "watchlist:Preset A"}
    assert res["read"] == [{"source": "watchlist:Preset B", "count": 2}]
    assert all(not o.star and o.sources == ["watchlist:Preset B"] for o in res["postings"])
    kinds = {"api.ashbyhq.com": "ashby", "boards-api.greenhouse.io": "greenhouse", "api.lever.co": "lever"}
    fx = lambda u: json.loads((FX / "ats" / f"{next(v for k, v in kinds.items() if k in u)}.json").read_text(encoding="utf-8"))
    res2 = watchlist.fetch(d, preset, get=fx, delay=0)
    assert {(o.sources[0], o.star) for o in res2["postings"]} == {("watchlist:Mine", True), ("watchlist:Preset A", False), ("watchlist:Preset B", False)}


def test_get_json_rejects_http_and_oversize(monkeypatch):
    with pytest.raises(ValueError):
        watchlist._get_json("http://api.lever.co/x")
    monkeypatch.setattr(watchlist, "MAX_BYTES", 4)

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self, n): return b"x" * n

    monkeypatch.setattr(watchlist.urllib.request, "urlopen", lambda req, timeout: R())
    with pytest.raises(ValueError, match="larger"):
        watchlist._get_json("https://api.lever.co/x")


def test_real_preset_is_well_formed():
    doc = json.loads(REAL_PRESET.read_text(encoding="utf-8"))
    s = doc["studios"]
    assert len(s) == 50 and len({(x["ats"], x["slug"]) for x in s}) == 50
    for x in s:
        assert ats.detect_ats(x["url"]) == (x["ats"], x["slug"]) and x["verified"]
        assert ats.api_url(x["ats"], x["slug"]).startswith("https://")


def test_star_does_not_change_score(tmp_path):
    profile = Profile.from_dict(json.loads((FX / "profile.json").read_text(encoding="utf-8")))
    subs = json.loads((FX / "subscores.json").read_text(encoding="utf-8"))
    raw = json.loads(sorted((FX / "postings").glob("*.json"))[0].read_text(encoding="utf-8"))
    sid = raw["id"]
    plain = pipeline.run([raw], profile, subs, tmp_path / "a")
    starred = pipeline.run([dict(raw, star=True)], profile, subs, tmp_path / "b")
    score = lambda r: [e.get("score") for q in ("shortlist", "needs_verification", "skipped", "below_threshold") for e in r[q] if e["id"] == sid]
    assert score(plain) == score(starred) and score(plain) != []
    assert Opportunity.from_dict(dict(raw, star=True)).star is True


def test_star_ranks_first_in_digest_with_marker():
    rows = [{"id": "1", "company": "Big", "title": "T", "score": 95, "band": "priority"},
            {"id": "2", "company": "Mine", "title": "T", "score": 80, "band": "prepare", "star": True}]
    out = report.digest(rows, sources_read=[{"source": "x", "count": 2}])
    assert out.index("Mine [star]") < out.index("Big")
    assert "| 95 |" in out and "| 80 |" in out

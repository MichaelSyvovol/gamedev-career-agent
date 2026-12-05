import http.client
import json
import urllib.error
import urllib.request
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

    monkeypatch.setattr(watchlist._opener, "open", lambda req, timeout: R())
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
    starred = pipeline.run([dict(raw, star=True, sources=["watchlist:X"])], profile, subs, tmp_path / "b")
    score = lambda r: [e.get("score") for q in ("shortlist", "needs_verification", "skipped", "below_threshold") for e in r[q] if e["id"] == sid]
    assert score(plain) == score(starred) and score(plain) != []
    assert Opportunity.from_dict(dict(raw, star=True)).star is True
    assert any(e.get("star") for q in ("shortlist", "needs_verification", "skipped", "below_threshold") for e in starred[q] if e["id"] == sid)


def test_star_ranks_first_in_digest_with_marker():
    rows = [{"id": "1", "company": "Big", "title": "T", "score": 95, "band": "priority"},
            {"id": "2", "company": "Mine", "title": "T", "score": 91, "band": "priority", "star": True}]
    out = report.digest(rows, sources_read=[{"source": "x", "count": 2}])
    assert out.index("Mine [star]") < out.index("Big")
    assert "| 95 |" in out and "| 91 |" in out


def test_fetch_survives_incomplete_read_and_odd_payload(tmp_path, preset):
    d = tmp_path / "d"
    watchlist.add(d, "Mine", "https://jobs.ashbyhq.com/mine", preset)

    def get(url):
        if "ashby" in url:
            raise http.client.IncompleteRead(b"abc")
        if "greenhouse" in url:
            return {"jobs": [{"id": 1, "title": "T", "absolute_url": "https://x/1", "company_name": "C", "location": None}]}
        return [{"id": "z", "text": "Lever job", "hostedUrl": "https://jobs.lever.co/b/z", "createdAt": 1e30, "categories": None}]

    res = watchlist.fetch(d, preset, get=get, delay=0)
    assert [f["source"] for f in res["failed"]] == ["watchlist:Mine"]
    assert {r["source"] for r in res["read"]} == {"watchlist:Preset A", "watchlist:Preset B"}
    assert next(o for o in res["postings"] if o.title == "Lever job").published is None


def test_redirect_to_non_https_refused():
    h = watchlist._HttpsOnlyRedirect()
    req = urllib.request.Request("https://api.lever.co/v0/postings/x")
    with pytest.raises(urllib.error.HTTPError, match="non-https"):
        h.redirect_request(req, None, 302, "Found", {}, "http://evil.example/x")
    assert h.redirect_request(req, None, 302, "Found", {}, "https://api.eu.lever.co/x").full_url == "https://api.eu.lever.co/x"


def test_redirect_failure_recorded_per_studio(tmp_path, preset):
    def get(url):
        raise urllib.error.HTTPError(url, 302, "redirect to a non-https URL refused", {}, None)

    res = watchlist.fetch(tmp_path / "d", preset, get=get, delay=0)
    assert len(res["failed"]) == 2 and res["read"] == []


def test_storage_keeps_only_owner_and_toggles_and_reads_updated_preset(tmp_path, preset):
    d = tmp_path / "d"
    watchlist.add(d, "Mine", "https://jobs.lever.co/mine", preset)
    watchlist.set_enabled(d, False, preset, name="Preset A")
    st = json.loads((d / "watchlist.json").read_text(encoding="utf-8"))
    assert [r["name"] for r in st["owner"]] == ["Mine"] and st["preset_overrides"] == {"greenhouse/a": False}
    assert not list(d.glob(".watchlist-*"))
    doc = json.loads(preset.read_text(encoding="utf-8"))
    doc["studios"].append({"name": "Preset C", "ats": "ashby", "slug": "c", "url": "https://jobs.ashbyhq.com/c"})
    preset.write_text(json.dumps(doc), encoding="utf-8")
    assert names(watchlist.resolve(d, preset)[0]) == ["Mine", "Preset B", "Preset C"]


def test_old_format_file_is_read_and_migrated(tmp_path, preset):
    d = tmp_path / "d"
    d.mkdir()
    old = [{"name": "Mine", "url": "", "ats": "lever", "slug": "mine", "origin": "owner", "enabled": True},
           {"name": "Preset A", "url": "", "ats": "greenhouse", "slug": "a", "origin": "preset", "enabled": False},
           {"name": "Preset B", "url": "", "ats": "lever", "slug": "b", "origin": "preset", "enabled": True}]
    (d / "watchlist.json").write_text(json.dumps(old), encoding="utf-8")
    assert names(watchlist.resolve(d, preset)[0]) == ["Mine", "Preset B"]
    watchlist.add(d, "Other", "https://jobs.lever.co/o", preset)
    st = json.loads((d / "watchlist.json").read_text(encoding="utf-8"))
    assert isinstance(st, dict) and names(watchlist.resolve(d, preset)[0]) == ["Mine", "Other", "Preset B"]


def test_star_ranks_only_within_band():
    rows = [{"id": "1", "company": "Big", "title": "T", "score": 92, "band": "priority"},
            {"id": "2", "company": "Mine", "title": "T", "score": 72, "band": "check", "star": True},
            {"id": "3", "company": "Plain", "title": "T", "score": 75, "band": "check"}]
    out = report.digest(rows, sources_read=[{"source": "x", "count": 3}])
    assert out.index("Big") < out.index("Mine [star]") < out.index("Plain")


def test_star_accepted_only_as_bool_from_watchlist():
    raw = {"id": "x", "title": "T", "company": "C", "source_url": "https://x/1"}
    n = lambda **kw: pipeline._normalise(dict(raw, **kw), 0)[0].star
    assert n(star=True, sources=["watchlist:Mine"]) is True
    assert n(star=True, sources=["djinni"]) is False and n(star=True) is False
    assert n(star="yes", sources=["watchlist:Mine"]) is False and n(star=1, sources=["watchlist:Mine"]) is False


def test_redirect_to_non_public_host_refused():
    h = watchlist._HttpsOnlyRedirect()
    req = urllib.request.Request("https://api.lever.co/v0/postings/x")
    for bad in ("https://127.0.0.1/x", "https://localhost/x", "https://a@evil.example/x", "https://db.internal/x"):
        with pytest.raises(urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "Found", {}, bad)


def test_cli_list_json_and_remove(tmp_path, preset):
    import subprocess
    import sys
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "watchlist.py"), "--data-dir", str(tmp_path / "d"),
                                     "--preset", str(preset), *a], capture_output=True, text=True)
    assert run("add", "--name", "Mine", "--url", "https://jobs.lever.co/mine").returncode == 0
    rows = json.loads(run("list", "--json").stdout)
    mine = [r for r in rows if r["origin"] == "owner"]
    assert [(r["name"], r["ats"], r["slug"], r["enabled"]) for r in mine] == [("Mine", "lever", "mine", True)]
    assert len(rows) == 3 and "Preset A" in [r["name"] for r in rows]
    assert run("remove", "--name", "Mine").returncode == 0 and run("remove", "--name", "Mine").returncode == 1
    assert [r["name"] for r in json.loads(run("list", "--json").stdout) if r["origin"] == "owner"] == []

import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import tracker
from hunter.models import Profile
from hunter.pipeline import run

FX = Path(__file__).parent / "fixtures"
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "pipeline.py"


def load(name):
    return json.loads((FX / name).read_text(encoding="utf-8"))


@pytest.fixture
def postings():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FX / "postings").glob("*.json"))]


@pytest.fixture
def profile():
    return Profile.from_dict(load("profile.json"))


@pytest.fixture
def result(postings, profile, tmp_path):
    return run(postings, profile, load("subscores.json"), tmp_path)


def by_id(result):
    out = {}
    for queue in ("shortlist", "needs_verification", "skipped"):
        for e in result[queue]:
            out[e["id"]] = (queue, e)
    return out


def test_fixture_count():
    assert len(list((FX / "postings").glob("*.json"))) == 20


def test_pipeline_matches_expected_on_fixtures(result):
    expected = load("expected.json")
    found = by_id(result)
    queue_names = {"shortlist": "shortlist", "needs_verification": "needs-verification", "skipped": "skipped"}
    assert set(expected) == set(found) | set(result["merged_ids"])
    for id, exp in expected.items():
        if exp["verdict"] == "duplicate":
            assert id in result["merged_ids"]
            continue
        queue, e = found[id]
        assert (e["verdict"], queue_names[queue], e.get("band"), e.get("score")) == \
            (exp["verdict"], exp["queue"], exp["band"], exp["score"]), id
    assert Path(result["digest"]).read_text(encoding="utf-8").startswith("# Digest")


def test_pipeline_dedupes_duplicates(result, tmp_path):
    assert set(result["merged_ids"]) == {"dup-01", "dup-02"}
    found = by_id(result)
    assert set(found["pass-02"][1]["sources"]) == {"djinni", "dou"}
    assert set(found["pass-05"][1]["sources"]) == {"wellfound", "linkedin"}
    ids = {r["id"] for r in tracker.load(tmp_path)}
    assert len(ids) == 18 and not ids & {"dup-01", "dup-02"}


def test_pipeline_skips_have_quotes(result, postings):
    text = {p["id"]: p.get("text", "") for p in postings}
    digest = Path(result["digest"]).read_text(encoding="utf-8")
    assert len(result["skipped"]) == 9
    for e in result["skipped"]:
        assert e["reason"].strip()
        assert e["reason"] in digest
        if not e["id"].startswith("excl"):
            assert all(q in text[e["id"]] for q in e["reason"].split(" | ")), e["id"]


def test_pipeline_submits_nothing(result, tmp_path):
    assert not [p for p in (tmp_path / "approvals").rglob("*") if p.is_file()]
    states = {r["state"] for r in tracker.load(tmp_path)}
    assert states <= {"discovered", "filtered-out", "scored"}
    assert {r["id"]: r["state"] for r in tracker.load(tmp_path)}["us-01"] == "filtered-out"
    assert {r["id"]: r["state"] for r in tracker.load(tmp_path)}["pass-01"] == "scored"


def test_pipeline_survives_malformed_posting(postings, profile, tmp_path):
    bad = [{}, {"title": "No company"}, {"company": "No title"}, "just a string", None,
           {"id": "x", "title": "T", "company": "C", "salary_max": "lots", "text": "Remote worldwide."},
           {"id": "y", "title": ["list"], "company": "C"}]
    res = run(bad + postings, profile, load("subscores.json"), tmp_path)
    verify = {e["id"] for e in res["needs_verification"]}
    assert len(res["needs_verification"]) >= 7 + 2
    assert "x" in verify and "y" in verify
    assert all(e["verdict"] == "verify" and e["reasons"] for e in res["needs_verification"])
    assert "pass-01" in by_id(res)


def test_pipeline_missing_subscores_means_needs_verification(postings, profile, tmp_path):
    res = run(postings, profile, {}, tmp_path)
    assert res["shortlist"] == []
    queue, e = by_id(res)["pass-01"]
    assert queue == "needs_verification" and e["verdict"] == "pass"


def test_pipeline_low_known_share_is_needs_verification(postings, profile, tmp_path):
    sub = {"pass-01": {"technical": 1.0, "level": 1.0, "experience": 1.0}}
    queue, e = by_id(run(postings, profile, sub, tmp_path))["pass-01"]
    assert queue == "needs_verification" and e["band"] == "check"


def test_pipeline_invalid_subscores_do_not_crash(postings, profile, tmp_path):
    res = run(postings, profile, {"pass-01": {"nonsense": 1.0}, "pass-02": {"technical": 7}}, tmp_path)
    found = by_id(res)
    assert found["pass-01"][0] == found["pass-02"][0] == "needs_verification"


def test_pipeline_rerun_is_stable(postings, profile, tmp_path):
    run(postings, profile, load("subscores.json"), tmp_path)
    again = run(postings, profile, load("subscores.json"), tmp_path)
    assert len(again["shortlist"]) == 7 and not again.get("warnings")


def test_pipeline_cli_with_spaced_cyrillic_path(tmp_path):
    data = tmp_path / "дані career"
    postings = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FX / "postings").glob("*.json"))]
    pfile = tmp_path / "postings.json"
    pfile.write_text(json.dumps(postings, ensure_ascii=False), encoding="utf-8")
    cp = subprocess.run(
        [sys.executable, str(SCRIPT), "--postings", str(pfile), "--profile", str(FX / "profile.json"),
         "--subscores", str(FX / "subscores.json"), "--data-dir", str(data)],
        capture_output=True, text=True, encoding="utf-8")
    assert cp.returncode == 0, cp.stderr
    first, rest = cp.stdout.split("\n", 1)
    assert Path(first).read_text(encoding="utf-8").startswith("# Digest")
    assert len(json.loads(rest)["shortlist"]) == 7

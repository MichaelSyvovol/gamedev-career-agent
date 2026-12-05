import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from hunter import settings, summary, tracker
from hunter.models import Opportunity

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "summary.py"
DAY = datetime.now(timezone.utc).date()


@pytest.fixture
def data(tmp_path):
    (tmp_path / "runs").mkdir()
    return tmp_path


def opp(id="a1", title="Gameplay Programmer", company="Acme"):
    return Opportunity(id=id, title=title, company=company, source_url=f"https://x.test/{id}")


def doc(**kw):
    base = {"date": "2026-12-05", "new": [], "drafted": [], "followups": [], "suggestions": [], "applied": [],
            "scheduler_pending": False, "errors": []}
    return {**base, **kw}


def test_nothing_new_one_line_en():
    assert summary.text(doc(), "en") == "nothing new"


def test_nothing_new_one_line_uk():
    assert summary.text(doc(), "uk") == "нічого нового"


def test_empty_build_is_nothing_new(data):
    d = summary.build(data, DAY)
    assert summary.text(d, "en") == "nothing new"
    assert (data / "today" / f"{DAY.isoformat()}.json").exists()


def test_lists_new_and_followups(data):
    tracker.upsert(data, opp(), "scored", score=82.0, band="priority")
    tracker.upsert(data, opp("b2", "Tools Dev", "Beta"), "applied")
    log = {"event_id": 1, "ts": datetime.now(timezone.utc).isoformat(), "job_id": "b2", "from": "applied",
           "to": "replied", "kind": "move", "evidence": {"quote": "let's talk"}, "undone": False}
    undone = {**log, "event_id": 2, "undone": True}
    sug = {**log, "event_id": 3, "to": "offer", "kind": "suggestion"}
    (data / "followup-log.jsonl").write_text("\n".join(json.dumps(r) for r in (log, undone, sug)) + "\n", encoding="utf-8")
    d = summary.build(data, DAY)
    assert [n["id"] for n in d["new"]] == ["a1", "b2"]
    assert [f["event_id"] for f in d["followups"]] == [1]
    assert [f["event_id"] for f in d["suggestions"]] == [3]
    assert [a["id"] for a in d["applied"]] == ["b2"]
    t = summary.text(d, "en")
    assert "Acme - Gameplay Programmer" in t and "Beta - Tools Dev" in t and "replied" in t and "offer" in t


def test_scheduler_pending_line():
    t = summary.text(doc(scheduler_pending=True), "en")
    assert "scheduler" in t.lower()


def test_scheduler_pending_breaks_nothing_new():
    assert summary.text(doc(scheduler_pending=True), "uk") != "нічого нового"


def test_errors_from_routine_results(data):
    r = data / "runs" / f"{DAY.isoformat()}-morning"
    r.mkdir()
    (r / "routine-result.json").write_text(json.dumps(
        {"routine": "morning", "steps_done": [], "failed": [{"source": "djinni", "error": "boom"}],
         "skipped": ["salaries"]}), encoding="utf-8")
    d = summary.build(data, DAY)
    assert len(d["errors"]) == 2 and "djinni" in d["errors"][0]
    assert summary.text(d, "en") != "nothing new"


def test_errors_break_nothing_new():
    assert summary.text(doc(errors=["x"]), "en") != "nothing new"


def test_text_capped_4096():
    new = [{"id": str(i), "title": "T" * 100, "company": "C" * 50, "score": 80, "band": "priority"} for i in range(200)]
    assert len(summary.text(doc(new=new), "en")) <= 4096


def test_titles_are_plain_text():
    title = "<b>*Lead* [x](http://e)</b>"
    t = summary.text(doc(new=[{"id": "a", "title": title, "company": "A_B", "score": 1, "band": "x"}]), "en")
    assert title in t and "A_B" in t


def test_cli_text(data):
    p = subprocess.run([sys.executable, str(SCRIPT), "text", "--date", DAY.isoformat()], capture_output=True,
                       text=True, encoding="utf-8", env={**__import__("os").environ, "CAREER_HUNTER_DATA": str(data)})
    assert p.returncode == 0 and p.stdout.strip() == "нічого нового"

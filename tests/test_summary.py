import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from hunter import settings, summary, tracker
from hunter.models import Opportunity

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "summary.py"


@pytest.fixture
def data(tmp_path):
    (tmp_path / "runs").mkdir()
    return tmp_path


def opp(id="a1", title="Gameplay Programmer", company="Acme"):
    return Opportunity(id=id, title=title, company=company, source_url=f"https://x.test/{id}")


def now():
    return datetime.now(timezone.utc)


def day():
    return now().astimezone().date()


def doc(**kw):
    base = {"date": "2026-12-05", "new": [], "drafted": [], "followups": [], "suggestions": [], "applied": [],
            "scheduler_pending": False, "errors": []}
    return {**base, **kw}


def test_nothing_new_one_line_en():
    assert summary.text(doc(), "en") == "nothing new"


def test_nothing_new_one_line_uk():
    assert summary.text(doc(), "uk") == "нічого нового"


def test_empty_build_is_nothing_new(data):
    d = summary.build(data, day(), now=now())
    assert summary.text(d, "en") == "nothing new"
    assert (data / "today" / f"{day().isoformat()}.json").exists()


def test_lists_new_and_followups(data):
    tracker.upsert(data, opp(), "scored", score=82.0, band="priority")
    tracker.upsert(data, opp("b2", "Tools Dev", "Beta"), "applied")
    log = {"event_id": 1, "ts": datetime.now(timezone.utc).isoformat(), "job_id": "b2", "from": "applied",
           "to": "replied", "kind": "move", "evidence": {"quote": "let's talk"}, "undone": False}
    undone = {**log, "event_id": 2, "undone": True}
    sug = {**log, "event_id": 3, "to": "offer", "kind": "suggestion"}
    (data / "followup-log.jsonl").write_text("\n".join(json.dumps(r) for r in (log, undone, sug)) + "\n", encoding="utf-8")
    d = summary.build(data, day(), now=now())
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


def test_errors_only_failed_from_both_files(data):
    r = data / "runs" / "2026-12-05-morning"
    r.mkdir()
    (r / "routine-result.json").write_text(json.dumps(
        {"routine": "morning", "steps_done": [], "failed": [{"source": "djinni", "error": "boom"}],
         "skipped": ["salaries"]}), encoding="utf-8")
    (r / "source-status.json").write_text(json.dumps(
        {"failed": [{"source": "gmail", "error": "denied"}], "skipped": [{"source": "web", "reason": "x"}]}), encoding="utf-8")
    d = summary.build(data, day(), now=now())
    assert len(d["errors"]) == 2 and "djinni" in d["errors"][0] and "gmail" in d["errors"][1]
    assert summary.text(d, "en") != "nothing new"


def test_run_file_a_few_ms_ahead_of_coarse_clock_counts(data):
    r = data / "runs" / "2026-12-05-morning"
    r.mkdir()
    f = r / "routine-result.json"
    f.write_text(json.dumps({"routine": "morning", "failed": [{"source": "djinni", "error": "boom"}]}), encoding="utf-8")
    t = now()
    os.utime(f, (t.timestamp() + 0.02, t.timestamp() + 0.02))  # Windows py3.10 datetime.now() lags mtime by up to ~16 ms
    assert len(summary.build(data, day(), now=t)["errors"]) == 1


def test_skipped_only_is_nothing_new(data):
    r = data / "runs" / "2026-12-05-morning"
    r.mkdir()
    (r / "routine-result.json").write_text(json.dumps({"failed": [], "skipped": ["salaries"]}), encoding="utf-8")
    (r / "source-status.json").write_text(json.dumps({"failed": [], "skipped": [{"source": "w", "reason": "x"}]}), encoding="utf-8")
    assert summary.text(summary.build(data, day(), now=now()), "en") == "nothing new"


def test_filtered_out_is_not_new(data):
    tracker.upsert(data, opp("f1"), "filtered-out")
    tracker.upsert(data, opp("a1"), "scored")
    assert [n["id"] for n in summary.build(data, day(), now=now())["new"]] == ["a1"]


def test_window_is_24h(data):
    tracker.upsert(data, opp("a1"), "scored")
    later = now() + timedelta(hours=25)
    assert summary.build(data, day(), now=later)["new"] == []


def test_star_from_pipeline_folder(data):
    tracker.upsert(data, opp("a1"), "scored")
    r = data / "runs" / "20261205T090000000000Z"
    r.mkdir()
    (r / "result.json").write_text(json.dumps({"shortlist": [{"id": "a1", "star": True}]}), encoding="utf-8")
    assert summary.build(data, day(), now=now())["new"][0]["star"] is True


def test_text_reads_existing_file(data):
    (data / "today").mkdir()
    (data / "today" / "2026-12-05.json").write_text(json.dumps(doc(errors=["x"])), encoding="utf-8")
    p = subprocess.run([sys.executable, str(SCRIPT), "text", "--date", "2026-12-05"], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "CAREER_HUNTER_DATA": str(data)})
    assert "x" in p.stdout and p.stdout.strip() != "нічого нового"


def test_errors_break_nothing_new():
    assert summary.text(doc(errors=["x"]), "en") != "nothing new"


def test_text_capped_4096_utf16_keeps_pending_and_marker():
    new = [{"id": str(i), "title": "Т😀" * 50, "company": "C" * 50, "score": 80, "band": "priority"} for i in range(200)]
    t = summary.text(doc(new=new, scheduler_pending=True, errors=["boom"]), "en")
    assert len(t.encode("utf-16-le")) // 2 <= 4096
    assert "+" in t and " more" in t and "scheduler" in t.lower() and "boom" in t
    assert t.index("Scheduler") < t.index("New:") and t.index("boom") < t.index("New:")


def test_titles_are_plain_text():
    title = "<b>*Lead* [x](http://e)</b>"
    t = summary.text(doc(new=[{"id": "a", "title": title, "company": "A_B", "score": 1, "band": "x"}]), "en")
    assert title in t and "A_B" in t


def test_cli_text(data):
    (data / "settings.json").write_text(json.dumps({"summary": {"telegram": True, "language": "uk"}}), encoding="utf-8")
    p = subprocess.run([sys.executable, str(SCRIPT), "text"], capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "CAREER_HUNTER_DATA": str(data)})
    assert p.returncode == 0 and p.stdout.strip() == "нічого нового"


def _units(t):
    return len(t.encode("utf-16-le")) // 2


def test_cap_property():
    for n_new in (0, 1, 30, 200):
        for k in (0, 1, 5, 40):
            for tl in (1, 60, 150):
                for ne in (0, 1, 10, 11, 14, 60):
                    mk = lambda n: [{"id": str(i), "title": "Т😀" * tl, "company": "C" * 50, "score": 80, "band": "p",
                                     "to": "replied", "quote": "q" * 200} for i in range(n)]
                    errs = [f"failed: {'Е😀' * 100}" for _ in range(ne)]
                    d = doc(new=mk(n_new), drafted=mk(k), applied=mk(k), followups=mk(k), suggestions=mk(k),
                            scheduler_pending=True, errors=errs)
                    t = summary.text(d, "en")
                    assert _units(t) <= 4096 and "Scheduler" in t
                    full = ne + sum(len(x) for x in (d["new"], d["drafted"], d["applied"], d["followups"], d["suggestions"]))
                    shown = sum(1 for l in t.splitlines() if l.startswith("- "))
                    assert ("more" in t) == (shown < full)
                    assert ne <= 10 or "more errors" in t


def _cli(data, *a):
    return subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "CAREER_HUNTER_DATA": str(data)})


def test_text_refuses_stale_file(data):
    (data / "today").mkdir()
    f = data / "today" / "2026-12-05.json"
    f.write_text(json.dumps(doc(errors=["x"])), encoding="utf-8")
    old = f.stat().st_mtime - 3 * 3600
    os.utime(f, (old, old))
    p = _cli(data, "text", "--date", "2026-12-05")
    assert p.returncode != 0 and "stale" in p.stderr


def test_text_refuses_non_dict(data):
    (data / "today").mkdir()
    (data / "today" / "2026-12-05.json").write_text("[1]", encoding="utf-8")
    p = _cli(data, "text", "--date", "2026-12-05")
    assert p.returncode != 0 and "stale" in p.stderr and "Traceback" not in p.stderr

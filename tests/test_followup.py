import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from hunter import followup, store, tracker
from hunter.models import Opportunity

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "followup.py"


@pytest.fixture
def data(tmp_path):
    (tmp_path / "data" / "approvals").mkdir(parents=True)
    return tmp_path / "data"


@pytest.fixture
def run(data):
    d = data / "runs" / "r1"
    (d / "followup").mkdir(parents=True)
    return d


def job(data, id="a1", state="applied", applied=None, employer=None):
    o = Opportunity(id=id, title="Gameplay Programmer", company="Acme", source_url=f"https://djinni.co/jobs/{id}",
                    employer_url=employer)
    tracker.upsert(data, o, state)
    if employer:
        store.save(data, [o])
    if applied is not None:
        (data / "approvals" / f"applied-{id}.json").write_text(
            json.dumps({"at": "2026-12-01T10:00:00+00:00", **applied}), encoding="utf-8")


GMAIL = {"via": "gmail", "message_id": "sent1", "thread_id": "t1", "recipient_domain": "acme.com"}


def msg(run, name="m1.json", **fields):
    rec = {"message_id": "m1", "thread_id": "t1", "from": "Hiring <hr@acme.com>", "date": "2026-12-04",
           "subject": "Re: Gameplay role", "snippet": "Thanks, let's talk on Monday", "source": "gmail", **fields}
    (run / "followup" / name).write_text(json.dumps(rec), encoding="utf-8")
    return name


def ev(kind="replied", file="m1.json", **extra):
    return {"job_id": "a1", "kind": kind, "file": file, "message_id": "m1", **extra}


def state(data, id="a1"):
    return next(r["state"] for r in tracker.load(data) if r["id"] == id)


def log(data):
    p = data / "followup-log.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def test_reply_in_recorded_thread_moves_replied(data, run):
    job(data, applied={**GMAIL, "recipient_domain": "gmail.com"})
    msg(run, **{"from": "Recruiter <someone@gmail.com>"})
    [res] = followup.apply(data, [ev()], run)
    assert res == {"event_id": 1, "job_id": "a1", "ok": True, "reason": ""}
    assert state(data) == "replied"


def test_company_domain_mail_moves_interview(data, run):
    job(data, applied={"via": "owner"}, employer="https://www.acme.com/careers")
    msg(run, thread_id="other", **{"from": "Talent <talent@mail.acme.com>"})
    [res] = followup.apply(data, [ev("interview", thread_id="other")], run)
    assert res["ok"], res
    assert state(data) == "interview"
    assert followup.company_domains(data, "a1") == {"acme.com"}


def test_freemail_sender_not_company_domain(data, run):
    job(data, applied={"via": "gmail", "message_id": "sent1", "thread_id": "t1", "recipient_domain": "gmail.com"},
        employer="https://gmail.com/jobs")
    assert followup.company_domains(data, "a1") == set()
    msg(run, thread_id="t2", **{"from": "x@gmail.com"})
    [res] = followup.apply(data, [ev()], run)
    assert not res["ok"] and res["event_id"] is None
    assert state(data) == "applied"
    assert {"gmail.com", "ukr.net"} <= followup.FREE_MAIL


def test_rejected_from_interview(data, run):
    job(data, state="interview", applied=GMAIL)
    msg(run)
    assert followup.apply(data, [ev("rejected")], run)[0]["ok"]
    assert state(data) == "rejected"


def test_offer_is_suggestion_only(data, run):
    job(data, state="interview", applied=GMAIL)
    msg(run)
    [res] = followup.apply(data, [ev("offer")], run)
    assert res["ok"] and res["event_id"] == 1
    assert state(data) == "interview"
    [rec] = log(data)
    assert rec["kind"] == "suggestion" and (rec["from"], rec["to"]) == ("interview", "offer")
    assert followup.undo(data, 1) is not None  # nothing moved, nothing to undo


def test_backward_move_refused(data, run):
    job(data, state="interview", applied=GMAIL)
    msg(run)
    [res] = followup.apply(data, [ev("replied")], run)
    assert not res["ok"] and "interview" in res["reason"]
    assert state(data) == "interview" and log(data) == []


def test_same_message_not_used_twice(data, run):
    job(data, applied=GMAIL)
    msg(run)
    first, second = followup.apply(data, [ev("replied"), ev("interview")], run)
    assert first["ok"] and not second["ok"] and "used" in second["reason"]
    assert not followup.apply(data, [ev("interview")], run)[0]["ok"]
    assert state(data) == "replied"


@pytest.mark.parametrize("event", [
    {"job_id": "a1", "kind": "replied"}, ev(file="missing.json"), ev(message_id=None), ev(job_id="ghost"),
    ev(kind="closed"), ev(kind="applied"), "not an object"])
def test_missing_evidence_refused(data, run, event):
    job(data, applied=GMAIL)
    msg(run)
    [res] = followup.apply(data, [event], run)
    assert not res["ok"] and res["reason"]
    assert state(data) == "applied" and log(data) == []


def test_djinni_conversation_must_link_job(data, run):
    job(data, applied={"via": "djinni", "djinni_job_id": "860544"}, employer="https://acme.com")
    msg(run, "d1.json", message_id="c1", thread_id="conv1", source="djinni", djinni_job_id="999",
        **{"from": "hr@acme.com"})
    msg(run, "d2.json", message_id="c2", thread_id="conv2", source="djinni", djinni_job_id="860544",
        **{"from": "Recruiter"})
    bad, good = followup.apply(data, [ev(file="d1.json", message_id="c1"), ev(file="d2.json", message_id="c2")], run)
    assert not bad["ok"] and "djinni" in bad["reason"]
    assert good["ok"], good
    assert state(data) == "replied"


def test_undo_restores_previous(data, run):
    job(data, applied=GMAIL)
    msg(run)
    followup.apply(data, [ev("interview")], run)
    assert followup.undo(data, 1) is None
    assert state(data) == "applied"
    assert log(data)[0]["undone"] is True
    assert followup.undo(data, 1) is not None
    assert followup.undo(data, 7) is not None


def test_undo_refused_after_owner_moved(data, run):
    job(data, applied=GMAIL)
    msg(run)
    followup.apply(data, [ev("replied")], run)
    tracker.owner_move(data, "a1", "interview", "moved on the board")
    reason = followup.undo(data, 1)
    assert reason and "interview" in reason
    assert state(data) == "interview" and log(data)[0]["undone"] is False


def cli(data, *args):
    env = {**os.environ, "CAREER_HUNTER_DATA": str(data)}
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", env=env)


def test_query_since_last_scan(data):
    job(data, applied=GMAIL, employer="https://careers.acme.com/jobs/1")
    job(data, "b2", applied={"via": "gmail", "recipient_domain": "ukr.net"})
    job(data, "c3", state="rejected", applied={"via": "gmail", "recipient_domain": "old.com"})
    q = followup.query(data, date(2026, 12, 1))
    assert q.startswith("after:2026/12/01 ") and "from:acme.com" in q and "from:careers.acme.com" in q
    assert "ukr.net" not in q and "old.com" not in q
    (data / "followup-state.json").write_text(json.dumps({"last_scan": "2026-12-03T07:00:00+00:00"}), encoding="utf-8")
    out = cli(data, "query")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().startswith("after:2026/12/02 ")  # one day of overlap; used message ids stop repeats
    today = datetime.now(timezone.utc).date().isoformat()
    assert cli(data, "mark-scanned").returncode == 0
    last = json.loads((data / "followup-state.json").read_text(encoding="utf-8"))["last_scan"]
    assert last[:10] >= today


def test_forged_from_in_agent_json_refused(data, run):
    job(data, applied={"via": "owner"}, employer="https://acme.com")
    msg(run, **{"from": "spam@other.org"})
    [res] = followup.apply(data, [ev(**{"from": "hr@acme.com"})], run)
    assert not res["ok"] and "from" in res["reason"]
    [res] = followup.apply(data, [ev()], run)  # the saved file alone does not tie other.org to the job
    assert not res["ok"]
    assert state(data) == "applied"


def test_thread_must_match_saved_file(data, run):
    job(data, applied={**GMAIL, "recipient_domain": "gmail.com"})
    msg(run, thread_id="t2", **{"from": "x@gmail.com"})
    [res] = followup.apply(data, [ev(thread_id="t1")], run)
    assert not res["ok"] and "thread" in res["reason"]
    assert state(data) == "applied"


def test_thread_from_saved_copy_of_sent_message(data, run):
    job(data, applied={"via": "gmail", "message_id": "sent1", "recipient_domain": "gmail.com"})
    msg(run, "sent.json", message_id="sent1", thread_id="t5", **{"from": "me@gmail.com"})
    msg(run, thread_id="t5", **{"from": "x@gmail.com"})
    assert followup.apply(data, [ev()], run)[0]["ok"]


def test_log_record_schema(data, run):
    job(data, applied=GMAIL)
    msg(run)
    followup.apply(data, [ev(quote="let's talk")], run)
    [rec] = log(data)
    assert set(rec) == {"event_id", "ts", "job_id", "from", "to", "kind", "evidence", "undone"}
    assert (rec["event_id"], rec["job_id"], rec["from"], rec["to"], rec["kind"], rec["undone"]) == \
        (1, "a1", "applied", "replied", "move", False)
    assert rec["evidence"]["message_id"] == "m1" and rec["evidence"]["quote"] == "let's talk"
    assert rec["evidence"]["from"] == "Hiring <hr@acme.com>" and rec["evidence"]["source"] == "gmail"
    out = cli(data, "list", "--json")
    assert out.returncode == 0 and json.loads(out.stdout)[0]["event_id"] == 1


def test_event_id_in_history_note(data, run):
    job(data, applied=GMAIL)
    msg(run)
    msg(run, "m2.json", message_id="m2")
    followup.apply(data, [ev(), ev("interview", file="m2.json", message_id="m2")], run)
    notes = [h["note"] for h in tracker.history(data, "a1")]
    assert notes[-2:] == ["followup:1", "followup:2"]


def test_quote_not_in_message_is_replaced_by_snippet(data, run):
    job(data, applied=GMAIL)
    msg(run)
    followup.apply(data, [ev(quote="Congratulations, offer attached")], run)
    assert log(data)[0]["evidence"]["quote"] == "Thanks, let's talk on Monday"


def test_saved_file_must_be_inside_followup_small_and_not_a_link(data, run):
    job(data, applied=GMAIL)
    rec = json.loads((run / "followup" / msg(run)).read_text(encoding="utf-8"))
    (run / "outside.json").write_text(json.dumps(rec), encoding="utf-8")
    (run / "followup" / "big.json").write_text(json.dumps({**rec, "snippet": "x" * 300_000}), encoding="utf-8")
    events = [ev(file="../outside.json"), ev(file=str(run / "outside.json")), ev(file="big.json")]
    try:
        os.symlink(run / "outside.json", run / "followup" / "link.json")
        events.append(ev(file="link.json"))
    except OSError:
        pass  # no symlink privilege on this Windows account
    for res in followup.apply(data, events, run):
        assert not res["ok"], res
    other = data.parent / "elsewhere"
    (other / "followup").mkdir(parents=True)
    msg(other)
    assert not followup.apply(data, [ev()], other)[0]["ok"]  # the run folder must be under <data>/runs
    assert state(data) == "applied"


def test_cli_apply_and_undo(data, run):
    job(data, applied=GMAIL)
    msg(run)
    events = run / "events.json"
    events.write_text(json.dumps([ev()]), encoding="utf-8")
    out = cli(data, "apply", "--in", events, "--run", run)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)[0]["ok"] and state(data) == "replied"
    assert cli(data, "undo", "--event", 1).returncode == 0 and state(data) == "applied"
    again = cli(data, "undo", "--event", 1)
    assert again.returncode == 1 and again.stderr.strip()


def test_owner_sent_application_is_not_evidence(data, run):
    job(data, applied=GMAIL)
    msg(run, message_id="sent1", **{"from": "Me <me@gmail.com>"})
    [res] = followup.apply(data, [ev(message_id="sent1")], run)
    assert not res["ok"] and "owner" in res["reason"]
    assert state(data) == "applied"


@pytest.mark.parametrize("label", ["SENT", "DRAFT"])
def test_sent_or_draft_label_is_not_evidence(data, run, label):
    job(data, applied=GMAIL)
    msg(run, labels=["INBOX", label])
    [res] = followup.apply(data, [ev()], run)
    assert not res["ok"] and "owner" in res["reason"]


def test_sender_of_a_saved_sent_message_is_the_owner(data, run):
    job(data, applied=GMAIL)
    msg(run, "mine.json", message_id="x9", thread_id="t7", labels=["SENT"], **{"from": "Me <ME@gmail.com>"})
    msg(run, **{"from": "me@gmail.com"})
    [res] = followup.apply(data, [ev()], run)
    assert not res["ok"] and "owner" in res["reason"]
    msg(run, "m2.json", message_id="m2", **{"from": "hr@acme.com"})
    assert followup.apply(data, [ev(file="m2.json", message_id="m2")], run)[0]["ok"]


def test_labels_must_be_a_list_of_strings(data, run):
    job(data, applied=GMAIL)
    msg(run, labels="SENT")
    assert not followup.apply(data, [ev()], run)[0]["ok"]


@pytest.mark.parametrize("when,ok", [
    ("Thu, 01 Oct 2026 10:00:00 +0000", False), ("2026-10-01T10:00:00+00:00", False), ("not a date", False),
    ("", False), ("Fri, 04 Dec 2026 10:00:00 +0200", True), ("2026-12-02", True)])
def test_company_domain_mail_must_be_after_application(data, run, when, ok):
    job(data, applied={"via": "owner"}, employer="https://acme.com")
    msg(run, thread_id="x", date=when)
    assert followup.apply(data, [ev("rejected")], run)[0]["ok"] is ok
    assert state(data) == ("rejected" if ok else "applied")


def test_company_domain_without_application_time_refused(data, run):
    job(data, employer="https://acme.com")
    msg(run, thread_id="x")
    [res] = followup.apply(data, [ev()], run)
    assert not res["ok"] and "date" in res["reason"]


def test_recorded_thread_mail_needs_no_date_check(data, run):
    job(data, applied={**GMAIL, "recipient_domain": "gmail.com"})
    msg(run, date="garbage", **{"from": "x@gmail.com"})
    assert followup.apply(data, [ev()], run)[0]["ok"]


def test_sent_copy_needs_hook_recorded_message_id(data, run):
    job(data, "b2", applied={"via": "gmail", "recipient_domain": "gmail.com"})
    msg(run, "sent.json", message_id="sent1", thread_id="ANY", labels=["SENT"], **{"from": "me@gmail.com"})
    msg(run, thread_id="ANY", **{"from": "stranger@gmail.com"})
    [res] = followup.apply(data, [ev(job_id="b2")], run)
    assert not res["ok"]
    assert state(data, "b2") == "applied"


def test_platform_hosts_never_company_domains(data):
    for i, url in enumerate(["https://www.linkedin.com/company/acme", "https://acme.itch.io", "https://github.com/acme",
                             "https://acme.notion.site/jobs", "https://docs.google.com/forms/x", "https://jobs.dou.ua/x",
                             "https://acme.artstation.com"]):
        job(data, f"p{i}", applied={"via": "owner"}, employer=url)
        assert followup.company_domains(data, f"p{i}") == set(), url
    job(data, "r1", applied={"via": "gmail", "recipient_domain": "mail.linkedin.com"})
    assert followup.company_domains(data, "r1") == set()
    assert {"aol.com", "yandex.ua", "hey.com", "gmx.de", "bigmir.net"} <= followup.FREE_MAIL


def test_corrupt_log_lines_skipped_and_reported(data, run):
    job(data, applied=GMAIL)
    msg(run)
    msg(run, "m2.json", message_id="m2")
    followup.apply(data, [ev()], run)
    with open(data / "followup-log.jsonl", "a", encoding="utf-8") as f:
        f.write('{"event_id": 9, "torn')  # a torn last line without a newline
    [res] = followup.apply(data, [ev("interview", file="m2.json", message_id="m2")], run)
    assert res["ok"] and res["event_id"] == 2
    records, skipped = followup.read_log(data)
    assert [r["event_id"] for r in records] == [1, 2] and skipped == 1
    out = cli(data, "list")
    assert out.returncode == 0 and "#2" in out.stdout and "1" in out.stderr and "skipped" in out.stderr
    assert followup.undo(data, 2) is None


def test_log_write_failure_fails_that_event_only(data, run, monkeypatch):
    job(data, applied=GMAIL)
    job(data, "b2", applied=GMAIL)
    msg(run)
    msg(run, "m2.json", message_id="m2")
    real = followup._append
    calls = []

    def flaky(root, record):
        calls.append(record["job_id"])
        if len(calls) == 1:
            raise OSError("disk full")
        real(root, record)
    monkeypatch.setattr(followup, "_append", flaky)
    first, second = followup.apply(data, [ev(), ev(job_id="b2", file="m2.json", message_id="m2")], run)
    assert not first["ok"] and "disk full" in first["reason"]
    assert state(data) == "applied"  # the move was rolled back
    assert second["ok"] and state(data, "b2") == "replied"


def test_apply_and_undo_hold_the_followup_lock(data, run, monkeypatch):
    job(data, applied=GMAIL)
    msg(run)
    seen = []
    real = followup.tracker._locked

    def spy(root, name="tracker.lock"):
        seen.append(name)
        return real(root, name)
    monkeypatch.setattr(followup.tracker, "_locked", spy)
    followup.apply(data, [ev()], run)
    followup.undo(data, 1)
    assert seen.count("followup.lock") == 2


def test_junction_out_of_run_folder_refused(data, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    rec = {"message_id": "m1", "thread_id": "t1", "from": "hr@acme.com", "date": "2026-12-04", "subject": "s",
           "snippet": "s", "source": "gmail"}
    (outside / "m1.json").write_text(json.dumps(rec), encoding="utf-8")
    run = data / "runs" / "r9"
    run.mkdir(parents=True)
    if os.name == "nt":
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(run / "followup"), str(outside)], capture_output=True)
        ok = made.returncode == 0
    else:
        try:
            os.symlink(outside, run / "followup")
            ok = True
        except OSError:
            ok = False
    if not ok:
        pytest.skip("cannot make a junction or link here")
    job(data, applied=GMAIL)
    [res] = followup.apply(data, [ev()], run)
    assert not res["ok"] and "runs" in res["reason"]
    assert state(data) == "applied"


def test_board_send_evidence_counts_like_gmail(data, run):
    job(data, applied={"via": "board", "recipient_domain": "acme.com"})
    assert "from:acme.com" in followup.query(data, date(2026, 12, 1))
    msg(run, date="2026-12-04")
    assert followup.validate_event(data, ev(), set(), run) is None
    msg(run, date="2026-11-30")  # before the recorded time: refused, as for gmail evidence
    assert followup.validate_event(data, ev(), set(), run) is not None
    job(data, "b2", applied={"via": "board", "recipient_domain": "gmail.com"})
    assert "gmail.com" not in followup.query(data, date(2026, 12, 1))

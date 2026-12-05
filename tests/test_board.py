import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import board, datadir, store, tracker
from hunter.datadir import job_dir
from hunter.models import Opportunity

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def seed(root, i="a1", title="Gameplay Programmer", state="drafted", text="One.\nTwo.\nThree.\nFour.", src="s1", **kw):
    o = Opportunity(id=i, title=title, company="Acme", source_url=f"https://x.test/{i}", sources=[src], text=text, **kw)
    store.save(root, [o])
    tracker.upsert(root, o, "discovered")
    tracker.upsert(root, o, "scored", score=7.5, band="good")
    if state != "scored":
        tracker.upsert(root, o, state)
    return o


def fill(root, i="a1"):
    j = job_dir(root, i)
    for n in ("cv.md", "cover-letter.txt", "email.txt"):
        (j / n).write_text(n, encoding="utf-8")
    return j


def test_card_fields(tmp_path):
    seed(tmp_path)
    c = board.build_cards(tmp_path)[0]
    assert (c["title"], c["company"], c["source"], c["url"]) == ("Gameplay Programmer", "Acme", "s1", "https://x.test/a1")
    assert (c["score"], c["band"], c["state"], c["star"], c["applied"]) == (7.5, "good", "drafted", False, False)
    assert c["known"] is None and c["market"] is None  # no run result yet
    assert len(c["summary"].splitlines()) <= 3 and len(c["summary"]) <= 300
    assert set(c["readiness"]) == {"cv", "docx", "pdf", "cover_letter", "email", "factcheck"}


def test_star_comes_from_the_stored_watchlist_posting(tmp_path):
    seed(tmp_path, i="w1", src="watchlist:Acme", star=True)
    seed(tmp_path, i="n1", src="s1", star=True)
    seed(tmp_path, i="p1", src="watchlist:Acme")
    by = {c["id"]: c["star"] for c in board.build_cards(tmp_path)}
    assert by == {"w1": True, "n1": False, "p1": False}


def test_readiness_flags(tmp_path):
    j = job_dir(tmp_path, "a1")
    assert not any(board.readiness(j, tmp_path).values())
    (j / "cv.md").write_text("x", encoding="utf-8")
    (j / "cv.pdf").write_bytes(b"x")
    (j / "factcheck.json").write_text(json.dumps({"verdict": "problems", "problems": [{}]}), encoding="utf-8")
    r = board.readiness(j, tmp_path)
    assert r["cv"] and r["pdf"] and not r["email"] and not r["factcheck"]
    (j / "factcheck.json").write_text(json.dumps({"verdict": "clean", "problems": []}), encoding="utf-8")
    assert board.readiness(j, tmp_path)["factcheck"]
    (j / "factcheck.json").write_text("{bad", encoding="utf-8")
    assert not board.readiness(j, tmp_path)["factcheck"]


def test_readiness_has_docx(tmp_path):
    j = job_dir(tmp_path, "a1")
    assert list(board.readiness(j, tmp_path)) == ["cv", "docx", "pdf", "cover_letter", "email", "factcheck"]
    assert list(board.READY_KEYS) == list(board.readiness(j, tmp_path))
    (j / "cv.docx").write_bytes(b"PK")
    assert board.readiness(j, tmp_path)["docx"]


def test_readiness_template_mode_pdf_needs_matching_sidecar(tmp_path):
    j = job_dir(tmp_path, "a1")
    (j / "cv.pdf").write_bytes(b"%PDF from cv.html")
    assert board.readiness(j, tmp_path)["pdf"]  # no template: the HTML path counts
    (tmp_path / "cv-template").mkdir()
    (tmp_path / "cv-template" / "template.docx").write_bytes(b"PK")
    (j / "cv.docx").write_bytes(b"PK-cv")
    assert not board.readiness(j, tmp_path)["pdf"]  # HTML-made PDF: no sidecar
    side = j / "cv.pdf.json"
    side.write_text(json.dumps({"docx_sha256": hashlib.sha256(b"PK-old").hexdigest()}), encoding="utf-8")
    assert not board.readiness(j, tmp_path)["pdf"]  # stale: made from another cv.docx
    side.write_text("{bad", encoding="utf-8")
    assert not board.readiness(j, tmp_path)["pdf"]
    side.write_text(json.dumps({"docx_sha256": hashlib.sha256(b"PK-cv").hexdigest()}), encoding="utf-8")
    assert board.readiness(j, tmp_path)["pdf"] and board.readiness(j, tmp_path)["docx"]
    (j / "cv.docx").unlink()
    assert not board.readiness(j, tmp_path)["pdf"]


def test_draft_hash_unchanged_without_docx_or_pdf(tmp_path):
    j = fill(tmp_path)
    old = "e02d2bcff863a7085cfec58a0ffac9f534add58f0e7ab588dbfee3c4ff380f43"  # pinned before cv.docx/cv.pdf were bound
    assert board.draft_hash(j) == old
    (j / "cv.docx").write_bytes(b"PK")
    with_docx = board.draft_hash(j)
    assert with_docx != old
    (j / "cv.pdf").write_bytes(b"%PDF")
    assert board.draft_hash(j) not in (old, with_docx)
    (j / "cv.docx").write_bytes(b"PK2")
    assert board.draft_hash(j) not in (old, with_docx)


def test_board_approval_binds_docx_and_pdf(tmp_path):
    from hunter.approval import board_approved
    seed(tmp_path)
    j = fill(tmp_path)
    (j / "cv.docx").write_bytes(b"PK-1")
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j)}])[0]["ok"]
    assert board_approved(tmp_path, "a1")
    (j / "cv.docx").write_bytes(b"PK-2")
    assert not board_approved(tmp_path, "a1")
    (j / "cv.docx").write_bytes(b"PK-1")
    assert board_approved(tmp_path, "a1")
    (j / "cv.pdf").write_bytes(b"%PDF")
    assert not board_approved(tmp_path, "a1")


def test_apply_moves_rejects_forbidden(tmp_path):
    seed(tmp_path)
    res = board.apply_moves(tmp_path, [{"id": "a1", "to": "discovered"}, {"id": "zz", "to": "closed"},
                                       {"id": "a1", "to": "bogus"}, {"id": "../x", "to": "closed"}])
    assert [r["ok"] for r in res] == [False] * 4 and all(r["reason"] for r in res)
    assert [r["state"] for r in tracker.load(tmp_path)] == ["drafted"]
    with pytest.raises(ValueError):
        tracker.owner_move(tmp_path, "a1", "approved", "")


def test_approved_needs_matching_hash(tmp_path):
    seed(tmp_path)
    j = fill(tmp_path)
    assert not board.apply_moves(tmp_path, [{"id": "a1", "to": "approved"}])[0]["ok"]
    assert not board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": "nope"}])[0]["ok"]
    assert not (j / "approved.json").exists()
    h = board.draft_hash(j)
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": h}])[0]["ok"]
    rec = json.loads((j / "approved.json").read_text(encoding="utf-8"))
    assert rec["draft_hash"] == h and rec["via"] == "board" and rec["approved_at"]
    assert tracker.load(tmp_path)[0]["state"] == "approved"
    assert tracker.history(tmp_path, "a1")[-1]["to"] == "approved"
    (j / "cv.md").write_text("changed", encoding="utf-8")
    assert board.draft_hash(j) != h


def test_owner_states_allowed_from_board(tmp_path):
    seed(tmp_path)
    j = fill(tmp_path)
    board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j)}])
    res = board.apply_moves(tmp_path, [{"id": "a1", "to": s} for s in ("applied", "replied", "interview", "offer")])
    assert all(r["ok"] for r in res)
    assert tracker.load(tmp_path)[0]["state"] == "offer"
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "rejected"}])[0]["ok"]


def test_static_html_has_readonly_notice(tmp_path):
    seed(tmp_path)
    h = board.render_html(board.build_cards(tmp_path))
    assert "static" in h and "changes are not saved" in h
    assert "http://" not in h.replace("https://x.test", "") and "<script" not in h
    for s in ("discovered", "offer", "rejected", "closed", "filtered-out"):
        assert s in h


def test_html_escapes_text(tmp_path):
    seed(tmp_path, title="<script>alert(1)</script>")
    h = board.render_html(board.build_cards(tmp_path))
    assert "<script>" not in h and "&lt;script&gt;" in h


def test_cli(tmp_path):
    seed(tmp_path)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPTS / "board.py"), "--root", str(tmp_path), *a],  # noqa: E731
                                    capture_output=True, text=True)
    assert run("export", "--out", str(tmp_path / "c.json")).returncode == 0
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))[0]["id"] == "a1"
    (tmp_path / "m.json").write_text(json.dumps([{"id": "a1", "to": "closed"}]), encoding="utf-8")
    assert run("pull", "--in", str(tmp_path / "m.json")).returncode == 0
    assert tracker.load(tmp_path)[0]["state"] == "closed"
    assert run("html", "--out", str(tmp_path / "b.html")).returncode == 0
    assert "changes are not saved" in (tmp_path / "b.html").read_text(encoding="utf-8")


def test_approve_refused_without_drafts(tmp_path):
    seed(tmp_path)
    job_dir(tmp_path, "a1")
    r = board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": board.hashlib.sha256().hexdigest()}])[0]
    assert not r["ok"] and r["reason"] == "no complete draft to approve"
    assert tracker.load(tmp_path)[0]["state"] == "drafted"


def test_approve_refused_with_partial_drafts(tmp_path):
    seed(tmp_path)
    j = fill(tmp_path)
    (j / "email.txt").unlink()
    r = board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": "x"}])[0]
    assert not r["ok"] and r["reason"] == "no complete draft to approve"
    assert not (j / "approved.json").exists()


def test_non_http_url_not_linked(tmp_path):
    o = seed(tmp_path)
    o.source_url = "javascript:alert(1)"
    tracker.upsert(tmp_path, o, "drafted")
    h = board.render_html(board.build_cards(tmp_path))
    assert "href" not in h and "Gameplay Programmer" in h


def test_known_from_newest_run_result(tmp_path):
    seed(tmp_path)
    for ts, k in (("20260101T000000Z", 0.5), ("20260102T000000Z", 0.9)):
        d = tmp_path / "runs" / ts
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps({"shortlist": [{"id": "a1", "known_share": k}]}), encoding="utf-8")
    assert board.build_cards(tmp_path)[0]["known"] == 0.9


def test_known_takes_the_latest_written_result_not_the_last_name(tmp_path):
    import os
    seed(tmp_path)
    for name, k, t in (("2026-12-05-nightly", 0.5, 1_000_000), ("2026-12-05-morning", 0.9, 2_000_000)):
        d = tmp_path / "runs" / name
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps({"shortlist": [{"id": "a1", "known_share": k}]}), encoding="utf-8")
        os.utime(d / "result.json", (t, t))
    assert board.build_cards(tmp_path)[0]["known"] == 0.9


def test_non_dict_move_gets_error_result(tmp_path):
    r = board.apply_moves(tmp_path, ["x", None])
    assert [x["ok"] for x in r] == [False, False]


def drafts(root, email="Subject: Hello\n\nBody text\n", i="a1"):
    j = job_dir(root, i)
    (j / "cv.md").write_text("cv", encoding="utf-8")
    (j / "cover-letter.txt").write_text("Dear team,\nletter\n", encoding="utf-8")
    (j / "email.txt").write_text(email, encoding="utf-8")
    return j


def test_card_draft_hash_and_email_payload(tmp_path):
    seed(tmp_path, text="Send your CV to jobs@acme.test")
    j = drafts(tmp_path, "To: jobs@acme.test\nSubject: Hello\n\nBody text\n")
    c = board.build_cards(tmp_path)[0]
    assert c["draft_hash"] == board.draft_hash(j) and c["local"] == str(j)
    assert c["payload"] == {"channel": "email", "to": "jobs@acme.test", "subject": "Hello", "body": "Body text",
                            "cv_link": None}
    assert c["payload_hash"] == board.payload_hash(c["payload"])


def test_email_payload_without_recipient_leaves_to_null(tmp_path):
    seed(tmp_path, text="Apply by email, please.")
    drafts(tmp_path)
    p = board.build_cards(tmp_path)[0]["payload"]
    assert p["channel"] == "email" and p["to"] is None and p["subject"] == "Hello" and p["body"] == "Body text"


def test_form_and_djinni_payload_use_cover_letter(tmp_path):
    seed(tmp_path)
    seed(tmp_path, i="d1", src="djinni")
    drafts(tmp_path)
    drafts(tmp_path, i="d1")
    by = {c["id"]: c["payload"] for c in board.build_cards(tmp_path)}
    assert by["a1"] == {"channel": "form", "to": None, "subject": None, "body": "Dear team,\nletter", "cv_link": None}
    assert by["d1"]["channel"] == "djinni"


def test_no_hash_or_payload_without_all_drafts(tmp_path):
    seed(tmp_path, text="mail jobs@acme.test")
    j = drafts(tmp_path)
    (j / "email.txt").unlink()
    c = board.build_cards(tmp_path)[0]
    assert c["draft_hash"] is None and c["payload"] is None and c["payload_hash"] is None
    assert c["local"] == str(j)
    seed(tmp_path, i="b2")
    assert next(x for x in board.build_cards(tmp_path) if x["id"] == "b2")["local"] is None


def test_cv_link_https_only(tmp_path):
    seed(tmp_path)
    drafts(tmp_path)
    for link, want in (("https://cv.test/me.pdf", "https://cv.test/me.pdf"), ("http://cv.test/me.pdf", None),
                       ("javascript:alert(1)", None)):
        (tmp_path / "profile.json").write_text(json.dumps({"cv_link": link}), encoding="utf-8")
        assert board.build_cards(tmp_path)[0]["payload"]["cv_link"] == want


def test_payload_hash_is_canonical_json():
    want = board.hashlib.sha256('{"a":null,"b":"é\\n"}'.encode("utf-8")).hexdigest()
    assert board.payload_hash({"b": "é\n", "a": None}) == want


def test_card_salary_range(tmp_path):
    seed(tmp_path, salary_min=3000, salary_max=4500, salary_currency="USD", salary_period="month")
    seed(tmp_path, i="b2", salary_max=5000)
    by = {c["id"]: c["salary"] for c in board.build_cards(tmp_path)}
    assert by == {"a1": "3000-4500 USD/month", "b2": "5000"}


def test_card_links_reject_non_public_hosts(tmp_path):
    seed(tmp_path)
    drafts(tmp_path)
    for link in ("https://127.0.0.1/cv", "https://a@evil.example/cv", "https://localhost/cv"):
        (tmp_path / "profile.json").write_text(json.dumps({"cv_link": link}), encoding="utf-8")
        assert board.build_cards(tmp_path)[0]["payload"]["cv_link"] is None


def test_render_html_tolerates_missing_or_non_string_url(tmp_path):
    seed(tmp_path)
    cards = board.build_cards(tmp_path)
    for bad in (None, 5, "https://127.0.0.1/x"):
        cards[0]["url"] = bad
        assert "href" not in board.render_html(cards)
    del cards[0]["url"]
    assert "href" not in board.render_html(cards)


def test_approve_write_is_atomic_and_rolls_back(tmp_path, monkeypatch):
    seed(tmp_path)
    j = fill(tmp_path)
    h = board.draft_hash(j)
    (j / "approved.json").write_text("OLD", encoding="utf-8")
    monkeypatch.setattr(datadir.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("boom")))
    assert not board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": h}])[0]["ok"]
    monkeypatch.undo()
    assert (j / "approved.json").read_text(encoding="utf-8") == "OLD" and not list(j.glob("*.tmp"))
    monkeypatch.setattr(tracker, "_move", lambda *a: (_ for _ in ()).throw(OSError("tracker")))
    assert not board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": h}])[0]["ok"]
    assert (j / "approved.json").read_text(encoding="utf-8") == "OLD" and not list(j.glob("*.tmp"))


def test_approve_records_the_typed_recipient(tmp_path):
    seed(tmp_path, text="Apply by email.")
    j = drafts(tmp_path)
    move = {"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j)}
    for bad in ("a@b.test, c@d.test", "x@y.test\nBcc: z@y.test", "Hire <hire@acme.test> <@x.y:a@b.c>", "nope", 5):
        assert not board.apply_moves(tmp_path, [dict(move, recipient=bad)])[0]["ok"]
    assert not (j / "approved.json").exists() and tracker.load(tmp_path)[0]["state"] == "drafted"
    assert board.apply_moves(tmp_path, [dict(move, recipient=" Hire@Acme.test ")])[0]["ok"]
    assert json.loads((j / "approved.json").read_text(encoding="utf-8"))["recipient"] == "hire@acme.test"


def test_approve_without_recipient_still_works_and_header_must_agree(tmp_path):
    seed(tmp_path, text="Apply by email.")
    j = drafts(tmp_path, "Subject: Hello\nTo: jobs@acme.test\n\nBody text\n")
    move = {"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j)}
    assert not board.apply_moves(tmp_path, [dict(move, recipient="other@acme.test")])[0]["ok"]
    assert board.apply_moves(tmp_path, [move])[0]["ok"]
    assert "recipient" not in json.loads((j / "approved.json").read_text(encoding="utf-8"))


def _alias(root, i, folder):
    p = root / "backfill-links.json"
    p.write_text(json.dumps({i: {"run": "r1", "digest": None, "job": folder}}), encoding="utf-8")


def test_board_finds_drafts_via_alias(tmp_path):
    seed(tmp_path, i="djinni-1")
    fill(tmp_path, "acme-qa")
    _alias(tmp_path, "djinni-1", "acme-qa")
    c = board.build_cards(tmp_path)[0]
    assert c["draft_hash"] and c["readiness"]["cv"] and c["readiness"]["email"]


def test_readiness_finds_docx_via_alias(tmp_path):
    seed(tmp_path, i="djinni-1")
    (fill(tmp_path, "acme-qa") / "cv.docx").write_bytes(b"PK")
    _alias(tmp_path, "djinni-1", "acme-qa")
    assert board.build_cards(tmp_path)[0]["readiness"]["docx"]
    assert not board.readiness(job_dir(tmp_path, "djinni-1"), tmp_path)["docx"]


def test_board_no_alias_no_drafts(tmp_path):
    seed(tmp_path, i="djinni-1")
    fill(tmp_path, "acme-qa")
    c = board.build_cards(tmp_path)[0]
    assert not c["draft_hash"] and not any(c["readiness"].values())


def test_job_folder_prefers_tracker_id_folder(tmp_path):
    own, other = fill(tmp_path, "djinni-1"), fill(tmp_path, "acme-qa")
    _alias(tmp_path, "djinni-1", "acme-qa")
    assert board.job_folder(tmp_path, "djinni-1") == own != other


def test_job_folder_alias_key_in_backfill_links(tmp_path):
    fill(tmp_path, "acme-qa")
    _alias(tmp_path, "djinni-1", "acme-qa")
    assert board.job_folder(tmp_path, "djinni-1") == (tmp_path / "jobs" / "acme-qa").resolve()
    links = json.loads((tmp_path / "backfill-links.json").read_text(encoding="utf-8"))
    assert links["djinni-1"] == {"run": "r1", "digest": None, "job": "acme-qa"}
    _alias(tmp_path, "djinni-2", "../x")
    assert board.job_folder(tmp_path, "djinni-2") == (tmp_path / "jobs" / "djinni-2").resolve()


def _approved(root, i="a1"):
    seed(root, i=i)
    j = fill(root, i)
    assert board.apply_moves(root, [{"id": i, "to": "approved", "draft_hash": board.draft_hash(j)}])[0]["ok"]
    return j


def test_owner_move_to_applied_writes_owner_evidence(tmp_path):
    _approved(tmp_path)
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "applied"}])[0]["ok"]
    ev = json.loads((tmp_path / "approvals" / "applied-a1.json").read_text(encoding="utf-8"))
    assert ev["via"] == "owner" and ev["at"] and set(ev) == {"via", "at"}
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "replied"}])[0]["ok"]
    assert json.loads((tmp_path / "approvals" / "applied-a1.json").read_text(encoding="utf-8")) == ev


def test_board_sent_move_keeps_hook_evidence(tmp_path):
    _approved(tmp_path)
    tracker.confirm_applied(tmp_path, "a1", {"via": "gmail", "message_id": "m1", "thread_id": "t1"})
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "applied"}])[0]["ok"]  # the page's `sent` row, pulled later
    ev = json.loads((tmp_path / "approvals" / "applied-a1.json").read_text(encoding="utf-8"))
    assert (ev["via"], ev["thread_id"]) == ("gmail", "t1")


def test_board_sent_pair_writes_board_evidence_with_recipient_domain(tmp_path):
    from datetime import date
    from hunter import followup
    seed(tmp_path)
    j = fill(tmp_path)
    moves = [{"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j), "recipient": "Hire@Studio.example"},
             {"id": "a1", "to": "applied"}]  # the page's `sent` row, as the board skill writes it
    assert all(r["ok"] for r in board.apply_moves(tmp_path, moves))
    ev = json.loads((tmp_path / "approvals" / "applied-a1.json").read_text(encoding="utf-8"))
    assert (ev["via"], ev["recipient_domain"]) == ("board", "studio.example") and ev["at"]
    assert set(ev) == {"via", "at", "recipient_domain"}
    assert "from:studio.example" in followup.query(tmp_path, date(2026, 12, 1))


def test_applied_without_a_preceding_approval_stays_owner_evidence(tmp_path):
    seed(tmp_path, i="b2")
    j = fill(tmp_path, "b2")
    assert board.apply_moves(tmp_path, [{"id": "b2", "to": "approved", "draft_hash": board.draft_hash(j),
                                         "recipient": "hire@studio.example"}])[0]["ok"]
    assert board.apply_moves(tmp_path, [{"id": "b2", "to": "applied"}])[0]["ok"]  # an owner drag in a later pull
    ev = json.loads((tmp_path / "approvals" / "applied-b2.json").read_text(encoding="utf-8"))
    assert set(ev) == {"via", "at"} and ev["via"] == "owner"


def test_refused_owner_move_to_applied_writes_no_evidence(tmp_path):
    seed(tmp_path)
    assert board.apply_moves(tmp_path, [{"id": "a1", "to": "rejected"}])[0]["ok"]
    assert not board.apply_moves(tmp_path, [{"id": "a1", "to": "applied"}])[0]["ok"]
    assert not (tmp_path / "approvals" / "applied-a1.json").exists()


def test_submit_intent_needs_board_approval(tmp_path):
    seed(tmp_path)
    j = fill(tmp_path)
    for bad in ("a1", "missing", "../x"):
        with pytest.raises(ValueError):
            board.submit_intent(tmp_path, bad)
    board.apply_moves(tmp_path, [{"id": "a1", "to": "approved", "draft_hash": board.draft_hash(j)}])
    path = board.submit_intent(tmp_path, "a1", now=1000.0)
    assert path == tmp_path / "approvals" / "submit-intent-a1.json"
    assert [i["id"] for i in board.fresh_intents(tmp_path, now=1600.0)] == ["a1"]
    assert board.fresh_intents(tmp_path, now=1601.0) == []
    (j / "cv.md").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError):
        board.submit_intent(tmp_path, "a1")


def test_fresh_intents_ignore_forged_or_broken_files(tmp_path):
    d = tmp_path / "approvals"
    d.mkdir()
    (d / "submit-intent-a1.json").write_text(json.dumps({"id": "b2", "at": 1000.0}), encoding="utf-8")
    (d / "submit-intent-c3.json").write_text("{bad", encoding="utf-8")
    (d / "submit-intent-d4.json").write_text(json.dumps({"id": "d4", "at": "1000"}), encoding="utf-8")
    (d / "submit-intent-e5.json").write_text(json.dumps({"id": "e5", "at": 2000.0}), encoding="utf-8")  # in the future
    assert board.fresh_intents(tmp_path, now=1100.0) == []


def test_cli_submit_intent(tmp_path):
    _approved(tmp_path)
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPTS / "board.py"), "--root", str(tmp_path), *a],  # noqa: E731
                                    capture_output=True, text=True)
    r = run("submit-intent", "--id", "a1")
    assert r.returncode == 0 and "submit-intent-a1.json" in r.stdout
    assert [i["id"] for i in board.fresh_intents(tmp_path)] == ["a1"]
    r = run("submit-intent", "--id", "zz")
    assert r.returncode == 1 and r.stderr.startswith("refused:")


# ---------- Today and Settings tabs (Task 32) ----------

def _followup_event(root, i="a1"):
    seed(root, i=i, state="drafted")
    tracker.owner_move(root, i, "applied", "moved on the board")
    (root / "approvals").mkdir(exist_ok=True)
    (root / "approvals" / f"applied-{i}.json").write_text(json.dumps(
        {"via": "gmail", "at": "2026-12-01T10:00:00+00:00", "message_id": "sent1", "thread_id": "t1",
         "recipient_domain": "acme.com"}), encoding="utf-8")
    run = root / "runs" / "r1"
    (run / "followup").mkdir(parents=True)
    (run / "followup" / "m1.json").write_text(json.dumps(
        {"message_id": "m1", "thread_id": "t1", "from": "Hiring <hr@acme.com>", "date": "2026-12-04",
         "subject": "Re: role", "snippet": "<img src=x onerror=alert(1)> let's talk", "source": "gmail"}),
        encoding="utf-8")
    from hunter import followup
    [res] = followup.apply(root, [{"job_id": i, "kind": "replied", "file": "m1.json", "message_id": "m1"}], run)
    assert res["ok"], res
    return res["event_id"]


def _state(root, i="a1"):
    return next(r["state"] for r in tracker.load(root) if r["id"] == i)


def test_pull_runs_undo(tmp_path):
    n = _followup_event(tmp_path)
    assert _state(tmp_path) == "replied"
    [res] = board.apply_moves(tmp_path, [{"undo": n}])
    assert res == {"id": f"undo/{n}", "ok": True, "reason": ""}
    assert _state(tmp_path) == "applied"
    [again] = board.apply_moves(tmp_path, [{"undo": n}])
    assert not again["ok"] and "already undone" in again["reason"]


@pytest.mark.parametrize("bad", ["1", 1.0, True, None, -1, 0, [1], {"x": 1}, "1; rm -rf /"])
def test_pull_refuses_bad_undo_id(tmp_path, bad):
    _followup_event(tmp_path)
    [res] = board.apply_moves(tmp_path, [{"undo": bad}])
    assert not res["ok"] and "event id" in res["reason"]
    assert len(res["id"]) <= 40
    assert _state(tmp_path) == "replied"


def _today(root, d, **kw):
    (root / "today").mkdir(exist_ok=True)
    doc = {"date": d, "new": [], "drafted": [], "followups": [], "suggestions": [], "applied": [],
           "scheduler_pending": False, "errors": [], **kw}
    (root / "today" / f"{d}.json").write_text(json.dumps(doc), encoding="utf-8")
    return doc


def test_export_today_docs_limited_14(tmp_path):
    days = [f"2026-11-{d:02d}" for d in range(1, 21)]
    for d in days:
        _today(tmp_path, d)
    (tmp_path / "today" / "notes.json").write_text("{}", encoding="utf-8")
    (tmp_path / "today" / "2026-11-30.json").write_text("{broken", encoding="utf-8")
    out = board.export_tabs(tmp_path)
    assert sorted(out["today"]) == days[-14:]


def test_push_writes_today_doc(tmp_path):
    from datetime import datetime, timezone
    from hunter import summary
    n = _followup_event(tmp_path)
    d = datetime.now(timezone.utc).astimezone().date()
    doc = summary.build(tmp_path, d)
    out = board.export_tabs(tmp_path)
    assert out["today"][d.isoformat()] == doc
    rec = out["followups"][str(n)]
    assert (rec["event_id"], rec["job_id"], rec["to"], rec["kind"], rec["undone"]) == (n, "a1", "replied", "move", False)
    assert rec["evidence"]["quote"].startswith("<img") and "message_id" not in rec["evidence"]
    assert "telegram_chat_id" not in out["settings"] and out["settings"]["auto_drafts"] == "priority"


def test_cli_export_tabs(tmp_path):
    _today(tmp_path, "2026-12-05")
    out = tmp_path / "tabs.json"
    db = tmp_path / "db-settings.json"
    db.write_text("null", encoding="utf-8")
    cmd = [sys.executable, str(SCRIPTS / "board.py"), "--root", str(tmp_path), "export-tabs", "--out", str(out)]
    assert subprocess.run(cmd, capture_output=True, text=True).returncode != 0  # the db record is required
    r = subprocess.run(cmd + ["--db-settings", str(db)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(out.read_text(encoding="utf-8"))
    assert list(got["today"]) == ["2026-12-05"] and got["settings"]["auto_drafts"] == "priority"


def test_pull_applies_settings_file(tmp_path):
    from hunter import settings
    run = tmp_path / "runs" / "r1"
    run.mkdir(parents=True)
    page = {"routines": {"morning": {"enabled": True, "time": "08:30"}}, "summary": {"language": "en"},
            "telegram_chat_id": "666", "by": "page", "at": "2026-12-05T10:00:00Z"}
    [res] = board.apply_moves(tmp_path, [{"settings": page}], run_dir=run)
    assert res["id"] == "settings/current" and res["ok"], res
    assert res["changed"] == ["routines", "summary"] and res["scheduler_change"] is True
    stored = settings.load(tmp_path)
    assert stored["routines"]["morning"]["time"] == "08:30" and stored["summary"]["language"] == "en"
    assert stored["telegram_chat_id"] is None and stored["scheduler_pending"] is True
    assert json.loads((run / "board-settings.json").read_text(encoding="utf-8")) == {
        "routines": {"morning": {"enabled": True, "time": "08:30"}}, "summary": {"language": "en"}}
    assert res["reason"] == "ignored: telegram_chat_id"
    before = (tmp_path / "settings.json").read_bytes()
    for bad in ({"auto_drafts": "all"}, {"routines": {"gmail": {"every_hours": 5}}},
                {"routines": {"nightly": {"time": "25:00", "cmd": "x"}}}):
        [r] = board.apply_moves(tmp_path, [{"settings": {**bad, "by": "page"}}], run_dir=run)
        assert not r["ok"] and r["reason"], bad
    for bad in ("not an object", ["by", "page"]):
        [r] = board.apply_moves(tmp_path, [{"settings": bad}], run_dir=run)
        assert not r["ok"] and r["reason"], bad
    assert (tmp_path / "settings.json").read_bytes() == before


def test_cli_pull_writes_board_settings_next_to_input(tmp_path):
    run = tmp_path / "runs" / "r1"
    run.mkdir(parents=True)
    src = run / "board-moves.json"
    src.write_text(json.dumps([{"settings": {"auto_drafts": "off", "by": "page"}}]), encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "board.py"), "--root", str(tmp_path), "pull", "--in", str(src)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.splitlines()[0])["changed"] == ["auto_drafts"]
    assert json.loads((run / "board-settings.json").read_text(encoding="utf-8")) == {"auto_drafts": "off"}


def test_pull_refuses_unknown_settings_keys(tmp_path):
    from hunter import settings
    for extra in ({"send_to": "x@y.z"}, {"version": 1}, {"scheduler_pending": False}):
        [r] = board.apply_moves(tmp_path, [{"settings": {"auto_drafts": "off", "by": "page", **extra}}])
        assert not r["ok"] and next(iter(extra)) in r["reason"], extra
    assert not (tmp_path / "settings.json").exists() and settings.load(tmp_path)["auto_drafts"] == "priority"


@pytest.mark.parametrize("by", [None, "agent", "Page", 1])
def test_pull_refuses_settings_not_from_page(tmp_path, by):
    rec = {"auto_drafts": "off", **({} if by is None else {"by": by})}
    [r] = board.apply_moves(tmp_path, [{"settings": rec}])
    assert not r["ok"] and "by" in r["reason"]
    assert not (tmp_path / "settings.json").exists()


def test_export_settings_only_when_push_may_overwrite(tmp_path):
    from hunter import settings
    settings.apply(tmp_path, {"auto_drafts": "off"})
    cur = settings.load(tmp_path)
    mine = {k: cur[k] for k in board.SETTINGS_KEYS}
    may = lambda rec: board.export_tabs(tmp_path, db_settings=rec)["settings"] is not None  # noqa: E731
    assert may(None)  # no record yet
    assert may({**mine, "by": "agent"})  # the agent's own copy
    assert may({**mine, "by": "page", "at": "t"})  # a page record the pull applied
    assert not may({**mine, "auto_drafts": "priority", "by": "page"})  # saved after the pull
    assert not may({**mine, "routines": {"gmail": {"every_hours": 5}}, "by": "page"})  # refused: owner sees it
    assert not may({**mine, "send_to": "x", "by": "page"})  # refused unknown key
    out = board.export_tabs(tmp_path, db_settings={**mine, "by": "page"})["settings"]
    assert "telegram_chat_id" not in out and out["auto_drafts"] == "off"


def test_export_skips_malformed_followup_records(tmp_path):
    n = _followup_event(tmp_path)
    good = json.loads((tmp_path / "followup-log.jsonl").read_text(encoding="utf-8").splitlines()[0])
    with open(tmp_path / "followup-log.jsonl", "a", encoding="utf-8") as f:
        for bad in ({**good, "event_id": True}, {**good, "event_id": "7"}, {**good, "event_id": 8, "evidence": "x"},
                    {**good, "event_id": 0}):
            f.write(json.dumps(bad) + chr(10))
    assert list(board.export_tabs(tmp_path)["followups"]) == [str(n)]


def test_export_today_broken_doc_replaced_by_next_older(tmp_path):
    days = [f"2026-11-{d:02d}" for d in range(1, 17)]
    for d in days:
        _today(tmp_path, d)
    (tmp_path / "today" / "2026-11-10.json").write_text("{broken", encoding="utf-8")
    (tmp_path / "today" / "2026-11-12.json").write_text("[1, 2]", encoding="utf-8")
    assert sorted(board.export_tabs(tmp_path)["today"]) == [d for d in days if d not in ("2026-11-10", "2026-11-12")][-14:]


def test_page_never_builds_markup_from_strings():
    page = (SCRIPTS.parent / "skills" / "board" / "assets" / "board.html").read_text(encoding="utf-8")
    script = page[page.index("<script>"):]
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "DOMParser",
                 "createContextualFragment", "srcdoc", "eval(", "new Function"):
        assert sink not in script, sink
    assert all(t in page for t in ('{id:"today"', '{id:"routine-settings"'))
    assert '{id:"settings"' not in page  # claude.ai reserves #settings and strips it from the address
    assert "telegram_chat_id" not in script  # the page never sets the chat id


def test_export_keeps_page_settings_when_settings_file_is_invalid(tmp_path):
    (tmp_path / "settings.json").write_text("{bad", encoding="utf-8")
    assert board.export_tabs(tmp_path, db_settings={"auto_drafts": "off", "by": "page"})["settings"] is None
    assert "error" in board.export_tabs(tmp_path, db_settings=None)["settings"]

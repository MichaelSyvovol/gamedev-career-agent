import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hunter.approval import action_from_tool_input, action_hash, check_and_consume, write_record

REPO = Path(__file__).resolve().parent.parent
ARGS = ("mcp__claude_ai_Gmail__send_message", "a@example.com", ["cv.pdf"], "Hello, exact text.")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "approvals").mkdir()
    return tmp_path


def test_record_roundtrip_allows_once(root):
    path = write_record(root, *ARGS, now=1000.0)
    rec = json.loads(path.read_text(encoding="utf-8"))
    assert rec["used"] is False and rec["expires"] == 1900.0 and rec["tool"] == ARGS[0]
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is True


def test_replay_denied(root):
    write_record(root, *ARGS, now=1000.0)
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is True
    assert check_and_consume(root, *ARGS, now=1002.0)[0] is False


def test_expired_denied(root):
    write_record(root, *ARGS, ttl_seconds=10, now=1000.0)
    assert check_and_consume(root, *ARGS, now=1010.0)[0] is False


def test_wrong_recipient_denied(root):
    write_record(root, *ARGS, now=1000.0)
    tool, _, att, content = ARGS
    assert check_and_consume(root, tool, "b@example.com", att, content, now=1001.0)[0] is False


def test_wrong_content_denied(root):
    write_record(root, *ARGS, now=1000.0)
    tool, rcp, att, _ = ARGS
    assert check_and_consume(root, tool, rcp, att, "Hello, exact text!", now=1001.0)[0] is False


def test_wrong_attachment_denied(root):
    write_record(root, *ARGS, now=1000.0)
    tool, rcp, _, content = ARGS
    assert check_and_consume(root, tool, rcp, ["other.pdf"], content, now=1001.0)[0] is False
    assert check_and_consume(root, tool, rcp, [], content, now=1001.0)[0] is False


def test_tampered_hash_denied(root):
    path = write_record(root, *ARGS, now=1000.0)
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec["hash"] = "0" * 64
    path.write_text(json.dumps(rec), encoding="utf-8")
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is False


def test_missing_record_denied(root, tmp_path_factory):
    assert check_and_consume(root, *ARGS, now=1.0)[0] is False
    assert check_and_consume(tmp_path_factory.mktemp("empty"), *ARGS, now=1.0)[0] is False


def test_stale_claim_denies(root):
    path = write_record(root, *ARGS, now=1000.0)
    path.with_suffix(".claim").write_text("", encoding="utf-8")
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is False


def test_hash_covers_full_input_grouped_by_key():
    tool = "t"
    split = {"to": "a", "cc": "b"}
    joined = {"to": "a,b"}
    assert action_from_tool_input(split)[0] == action_from_tool_input(joined)[0] == "a,b"
    assert action_hash(tool, "a,b", [], "", fields=split) != action_hash(tool, "a,b", [], "", fields=joined)
    assert action_hash(tool, "a,b", [], "", fields=split) == action_hash(tool, "a,b", [], "", fields=dict(reversed(list(split.items()))))
    assert action_hash(tool, "a,b", [], "") != action_hash(tool, "a,b", [], "", fields=split)


def test_record_with_fields_rejects_regrouped_input(root):
    split = {"to": "a", "cc": "b", "body": "hi"}
    joined = {"to": "a,b", "body": "hi"}
    write_record(root, "t", *action_from_tool_input(split), fields=split, now=1000.0)
    assert check_and_consume(root, "t", *action_from_tool_input(joined), fields=joined, now=1001.0)[0] is False
    assert check_and_consume(root, "t", *action_from_tool_input(split), now=1001.0)[0] is False
    assert check_and_consume(root, "t", *action_from_tool_input(split), fields=split, now=1001.0)[0] is True


def _run_approve(tmp_path, extra_env, *flags, tool_input=None, args=None):
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"content": "Hello"} if tool_input is None else tool_input), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CAREER_HUNTER_TEST"}
    env.update(CAREER_HUNTER_DATA=str(tmp_path / "data"), **extra_env)
    args = args or ["--tool", "t", "--input-file", str(path)]
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "approve.py"), *args, *flags],
        input=b"yes\n", capture_output=True, env=env)


def test_approve_refuses_without_tty(tmp_path):
    for extra, flags in (({}, ()), ({}, ("--assume-tty-for-tests",)), ({"CAREER_HUNTER_TEST": "1"}, ())):
        proc = _run_approve(tmp_path, extra, *flags)
        assert proc.returncode != 0
        assert not (tmp_path / "data" / "approvals").exists()


def test_approve_refuses_null_device_stdin(tmp_path):
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"content": "Hello"}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CAREER_HUNTER_TEST"}
    env["CAREER_HUNTER_DATA"] = str(tmp_path / "data")
    proc = subprocess.run([sys.executable, str(REPO / "scripts" / "approve.py"), "--tool", "t", "--input-file", str(path)],
                          stdin=subprocess.DEVNULL, capture_output=True, env=env)
    assert proc.returncode == 2 and proc.stderr.decode().strip() == CONSOLE_REFUSAL
    assert not (tmp_path / "data" / "approvals").exists()


def test_approve_test_mode_writes_record(tmp_path):
    proc = _run_approve(tmp_path, {"CAREER_HUNTER_TEST": "1"}, "--assume-tty-for-tests")
    assert proc.returncode == 0, proc.stderr
    fields = {"content": "Hello"}
    assert check_and_consume(tmp_path / "data", "t", *action_from_tool_input(fields), fields=fields)[0] is True


def test_approve_has_no_recipient_content_or_attach_mode(tmp_path):
    (tmp_path / "c.txt").write_text("Hello", encoding="utf-8")
    for args in (["--tool", "t", "--recipient", "r", "--content-file", str(tmp_path / "c.txt")],
                 ["--tool", "t", "--attach", "x.pdf"], ["--tool", "t"]):
        proc = _run_approve(tmp_path, {"CAREER_HUNTER_TEST": "1"}, "--assume-tty-for-tests", args=args)
        assert proc.returncode == 2, args
        assert not (tmp_path / "data" / "approvals").exists()


def test_approve_input_file_writes_record_covering_full_input(tmp_path):
    tool_input = {"to": "a", "cc": "b", "body": "hi\n"}
    proc = _run_approve(tmp_path, {"CAREER_HUNTER_TEST": "1"}, "--assume-tty-for-tests", tool_input=tool_input)
    assert proc.returncode == 0, proc.stderr
    joined = {"to": "a,b", "body": "hi\n"}
    data = tmp_path / "data"
    assert check_and_consume(data, "t", *action_from_tool_input(joined), fields=joined)[0] is False
    assert check_and_consume(data, "t", *action_from_tool_input(tool_input), fields=tool_input)[0] is True


def test_approve_escapes_control_characters(tmp_path):
    evil = {"to": "r\rx", "body": "ok\x1b[2J\x1b]0;pwned\x07\rFAKE: Approved\x00\x7f\x9b tab\there\nnext line"}
    proc = _run_approve(tmp_path, {"CAREER_HUNTER_TEST": "1"}, "--assume-tty-for-tests", tool_input=evil,
                        args=["--tool", "t\x1b[31m", "--input-file", str(tmp_path / "in.json")])
    out = proc.stdout
    assert proc.returncode == 0, proc.stderr
    for bad in (b"\x1b", b"\r", b"\x07", b"\x00", b"\x7f", b"\xc2\x9b"):
        assert bad not in out, bad
    assert b"\\x1b" in out and b"\\x0d" in out
    assert b"tab\there\nnext line" in out


def test_escape_control_shows_bidi_and_zero_width():
    from approve import escape_control
    s = "pay\u202eetirw\u200b to a\u2028b\u2066c"
    assert escape_control(s) == "pay\\u202eetirw\\u200b to a\\u2028b\\u2066c"
    assert escape_control("\U000e0041") == "\\U000e0041"


def test_escape_control_keeps_plain_text_and_newlines():
    from approve import escape_control
    assert escape_control("Привіт, team\n\tok") == "Привіт, team\n\tok"


def _board_job(root, state="approved", id="a1", url="https://x.test/a1", email="Subject: Hello\n\nBody text\n",
               source="s", text="Apply by email.", recipient=None):
    from hunter import board, store, tracker
    from hunter.datadir import job_dir
    from hunter.models import Opportunity
    o = Opportunity(id=id, title="T", company="Acme", source_url=url, sources=[source], text=text)
    store.save(root, [o])
    tracker.upsert(root, o, "discovered")
    tracker.upsert(root, o, "scored", score=7.0, band="good")
    tracker.upsert(root, o, "drafted")
    j = job_dir(root, id)
    for n in ("cv.md", "cover-letter.txt", "email.txt"):
        (j / n).write_text(email if n == "email.txt" else n, encoding="utf-8")
    if state == "approved":
        move = {"id": id, "to": "approved", "draft_hash": board.draft_hash(j)}
        assert board.apply_moves(root, [dict(move, recipient=recipient) if recipient else move])[0]["ok"]
    return j


def test_board_approved_true_then_false_when_stale(tmp_path):
    from hunter.approval import board_approved
    j = _board_job(tmp_path)
    assert board_approved(tmp_path, "a1")
    (j / "cv.md").write_text("changed", encoding="utf-8")
    assert not board_approved(tmp_path, "a1")


def test_board_approved_false_without_record_state_or_job(tmp_path):
    from hunter.approval import board_approved
    j = _board_job(tmp_path)
    (j / "approved.json").unlink()
    assert not board_approved(tmp_path, "a1")
    assert not board_approved(tmp_path, "missing")
    assert not board_approved(tmp_path, "../x")
    assert not board_approved(tmp_path, 5)


@pytest.mark.parametrize("one,other", [
    ({"to": "a", "cc": "b", "body": "hi"}, {"to": "a", "bcc": "b", "body": "hi"}),
    ({"to": "a", "cc": "b", "body": "hi"}, {"to": "a,b", "body": "hi"}),
    ({"to": ["a", "b"], "body": "hi"}, {"to": "a,b", "body": "hi"}),
    ({"to": "a", "subject": "Hello"}, {"to": "a", "body": "Hello"}),
])
def test_gate_hash_keeps_key_names_and_structure(root, one, other):
    write_record(root, "t", *action_from_tool_input(one), fields=one, now=1000.0)
    assert check_and_consume(root, "t", *action_from_tool_input(other), fields=other, now=1001.0)[0] is False


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_expiry_denied(root, bad):
    path = write_record(root, *ARGS, now=1000.0)
    path.write_text(path.read_text(encoding="utf-8").replace('"expires": 1900.0', f'"expires": {bad}'), encoding="utf-8")
    assert bad in path.read_text(encoding="utf-8")
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is False


def test_non_finite_now_or_ttl_rejected(root):
    write_record(root, *ARGS, now=1000.0)
    assert check_and_consume(root, *ARGS, now=float("nan"))[0] is False
    for kw in ({"now": float("nan")}, {"now": float("inf")}, {"ttl_seconds": float("inf"), "now": 1.0}):
        with pytest.raises(ValueError):
            write_record(root, *ARGS, **kw)


def test_unrelated_bad_records_do_not_block_a_valid_one(root):
    (root / "approvals" / "junk.json").write_text("{not json", encoding="utf-8")
    (root / "approvals" / "readme.json").write_text('{"note": "x"}', encoding="utf-8")
    ok, reason = check_and_consume(root, *ARGS, now=1001.0)
    assert ok is False and "junk.json" in reason
    write_record(root, *ARGS, now=1000.0)
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is True


def test_vanished_record_is_skipped(root, monkeypatch):
    write_record(root, *ARGS, now=1000.0)
    ghost = root / "approvals" / "0-ghost.json"
    ghost.write_text("{}", encoding="utf-8")
    real = Path.read_text

    def read(self, *a, **kw):
        if self.name == ghost.name:
            raise FileNotFoundError(self)
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, "read_text", read)
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is True


def test_body_ok_rules():
    from hunter.approval import _body_ok
    assert not _body_ok("", {"body": "  \n"})
    assert not _body_ok("  ", {"body": " \r\n "})
    assert _body_ok("Hi\nhttps://cv.test/me", {"body": "Hi", "cv_link": "https://cv.test/me\r\n"})
    assert not _body_ok("Hi\n['https://cv.test/me']", {"body": "Hi", "cv_link": ["https://cv.test/me"]})
    assert _body_ok("Hi", {"body": "Hi", "cv_link": ["https://cv.test/me"]})


def test_board_approved_needs_non_empty_hash(tmp_path, monkeypatch):
    from hunter import board
    from hunter.approval import board_approved
    j = _board_job(tmp_path)
    (j / "approved.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(board, "draft_hash", lambda job: None)
    assert not board_approved(tmp_path, "a1")
    (j / "approved.json").write_text('{"draft_hash": ""}', encoding="utf-8")
    monkeypatch.setattr(board, "draft_hash", lambda job: "")
    assert not board_approved(tmp_path, "a1")


@pytest.mark.parametrize("to", [
    '"attacker"@evil.com, hire@example.com', "hire@example.com@evil.com", "hire@example.com, attacker@[127.0.0.1]",
    "hire@example.com junk", "hire@example.com\r\nBcc: x@evil.com", "hire@example.com\nx",
    ["hire@example.com", 5], ["hire@example.com", "x@evil.com"], "", None, "<@evil.com:hire@example.com>",
    ["<@evil.com:hire@example.com>"], "Hire <hire@example.com> <@x.y:a@b.c>", '"a@b"hire@example.com'])
def test_addrs_strict(to):
    from hunter.approval import _addrs
    assert _addrs("hire@example.com") == _addrs(["Hire <Hire@Example.com>"]) == ["hire@example.com"]
    assert _addrs(to) != ["hire@example.com"]


def test_board_approved_follows_alias(tmp_path):
    from hunter import board
    from hunter.approval import board_approved
    j = _board_job(tmp_path, state="drafted", id="djinni-1")
    j.rename(tmp_path / "jobs" / "acme-qa")
    (tmp_path / "backfill-links.json").write_text(json.dumps({"djinni-1": {"run": "r", "digest": None, "job": "acme-qa"}}), encoding="utf-8")
    j = board.job_folder(tmp_path, "djinni-1")
    assert j.name == "acme-qa"
    assert board.apply_moves(tmp_path, [{"id": "djinni-1", "to": "approved", "draft_hash": board.draft_hash(j)}])[0]["ok"]
    assert board_approved(tmp_path, "djinni-1")


def test_deny_reason_skips_applied_and_intent_files(root):
    (root / "approvals" / "applied-a1.json").write_text('{"via": "owner", "at": "x"}', encoding="utf-8")
    (root / "approvals" / "submit-intent-a1.json").write_text('{"id": "a1", "at": 1}', encoding="utf-8")
    (root / "approvals" / "junk.json").write_text("{bad", encoding="utf-8")
    ok, reason = check_and_consume(root, "t", "r", [], "c")
    assert not ok and "junk.json" in reason
    assert "applied-" not in reason and "submit-intent-" not in reason


CONSOLE_REFUSAL = "Refused: run this in your own terminal (a separate PowerShell or Terminal window, not ! in Claude Code); the script needs a real console."

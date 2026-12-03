import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hunter.approval import check_and_consume, write_record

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


def test_corrupt_json_denied(root):
    write_record(root, *ARGS, now=1000.0)
    (root / "approvals" / "junk.json").write_text("{not json", encoding="utf-8")
    ok, reason = check_and_consume(root, *ARGS, now=1001.0)
    assert ok is False and "junk.json" in reason


def test_stale_claim_denies(root):
    path = write_record(root, *ARGS, now=1000.0)
    path.with_suffix(".claim").write_text("", encoding="utf-8")
    assert check_and_consume(root, *ARGS, now=1001.0)[0] is False


def _run_approve(tmp_path, extra_env, *flags):
    content = tmp_path / "c.txt"
    content.write_text("Hello", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "CAREER_HUNTER_TEST"}
    env.update(CAREER_HUNTER_DATA=str(tmp_path / "data"), **extra_env)
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "approve.py"), "--tool", "t", "--recipient", "r",
         "--content-file", str(content), *flags],
        input="yes\n", capture_output=True, text=True, env=env)


def test_approve_refuses_without_tty(tmp_path):
    for extra, flags in (({}, ()), ({}, ("--assume-tty-for-tests",)), ({"CAREER_HUNTER_TEST": "1"}, ())):
        proc = _run_approve(tmp_path, extra, *flags)
        assert proc.returncode != 0
        assert not (tmp_path / "data" / "approvals").exists()


def test_approve_test_mode_writes_record(tmp_path):
    proc = _run_approve(tmp_path, {"CAREER_HUNTER_TEST": "1"}, "--assume-tty-for-tests")
    assert proc.returncode == 0, proc.stderr
    assert check_and_consume(tmp_path / "data", "t", "r", [], "Hello")[0] is True

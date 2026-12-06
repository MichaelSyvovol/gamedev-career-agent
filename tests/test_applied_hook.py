import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from hunter import board, tracker
from test_hook_gate import (BODY, DJ, FINAL_CALLS, HEADLESS, LETTER, MAILKW, NOT_FINAL_CALLS, SEND, _board_job, _cmd,
                            _djinni, _env, _optin)

HOOK = Path(__file__).resolve().parent.parent / "scripts" / "applied_hook.py"
CLICK = "mcp__plugin_playwright_playwright__browser_click"


@pytest.fixture
def data(tmp_path):
    (tmp_path / "data" / "approvals").mkdir(parents=True)
    return tmp_path / "data"


def post(data, tool, tool_input, response, raw=None):
    event = {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": tool_input,
             "tool_response": response, "cwd": str(data)}
    proc = subprocess.run([sys.executable, str(HOOK)], input=raw if raw is not None else json.dumps(event).encode(),
                          capture_output=True, env=_env(data))
    assert proc.returncode == 0 and proc.stdout == b"", proc.stderr
    return proc


def state(data, id="a1"):
    return next(r["state"] for r in tracker.load(data) if r["id"] == id)


def evidence(data, id="a1"):
    path = data / "approvals" / f"applied-{id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


GMAIL_TI = {"to": ["hire@example.com"], "subject": "Gameplay role", "body": BODY}


def test_gmail_send_success_moves_applied(data):
    _board_job(data, **MAILKW)
    post(data, SEND, GMAIL_TI, {"id": "m1", "threadId": "t1", "labelIds": ["SENT"]})
    assert state(data) == "applied"
    ev = evidence(data)
    assert ev["via"] == "gmail" and ev["message_id"] == "m1" and ev["recipient_domain"] == "example.com"
    assert ev["tool"] == SEND and ev["at"]
    assert tracker.history(data, "a1")[-1]["note"] == "confirmed send"
    assert not (data / "jobs" / "a1" / "applied.json").exists()


def test_gmail_send_records_thread_id(data):
    _board_job(data, **MAILKW)
    post(data, SEND, GMAIL_TI, [{"type": "text", "text": json.dumps({"id": "m2", "threadId": "t9"})}])
    assert state(data) == "applied"
    assert (evidence(data)["message_id"], evidence(data)["thread_id"]) == ("m2", "t9")


@pytest.mark.parametrize("response", [
    None, {}, {"threadId": "t1"}, {"error": "boom", "id": "m1"}, {"isError": True, "content": [{"type": "text", "text": "x"}]},
    {"is_error": True, "id": "m1"}, {"ok": False, "id": "m1"}, "Error: quota exceeded", [{"type": "text", "text": "Error: no"}],
    {"id": True}, {"id": ""}])
def test_error_response_moves_nothing(data, response):
    _board_job(data, **MAILKW)
    post(data, SEND, GMAIL_TI, response)
    assert state(data) == "approved" and evidence(data) is None


def test_unmapped_send_moves_nothing(data):
    _board_job(data, **MAILKW)
    for ti in ({**GMAIL_TI, "body": "something the owner approved with approve.py"}, {**GMAIL_TI, "to": ["x@other.test"]}):
        post(data, SEND, ti, {"id": "m1", "threadId": "t1"})
    post(data, "mcp__claude_ai_Gmail__reply", GMAIL_TI, {"id": "m1"})
    post(data, "mcp__x__send_message", GMAIL_TI, {"id": "m1"})  # not one of the gated Gmail/Djinni tools
    assert state(data) == "approved" and evidence(data) is None


def test_wrong_event_name_moves_nothing(data):
    _board_job(data, **MAILKW)
    event = {"hook_event_name": "PreToolUse", "tool_name": SEND, "tool_input": GMAIL_TI, "tool_response": {"id": "m1"}}
    post(data, SEND, GMAIL_TI, None, raw=json.dumps(event).encode())
    assert state(data) == "approved"


def test_djinni_apply_moves_applied(data):
    _djinni(data)
    post(data, DJ, {"job_id": 860544, "cover_letter": LETTER}, {"id": 777, "status": "applied"})
    assert state(data, "djinni-860544") == "applied"
    ev = evidence(data, "djinni-860544")
    assert (ev["via"], ev["djinni_job_id"], ev["tool"]) == ("djinni", "860544", DJ)


def test_djinni_apply_error_moves_nothing(data):
    _djinni(data)
    post(data, DJ, {"job_id": 860544, "cover_letter": LETTER}, {"error": "already applied"})
    post(data, DJ, {"job_id": 860544, "cover_letter": "other"}, {"id": 1})
    assert state(data, "djinni-860544") == "approved"


def test_browser_click_with_fresh_intent_moves_applied_and_consumes(data):
    _board_job(data, text="Apply through our form.")
    path = board.submit_intent(data, "a1")
    assert path == data / "approvals" / "submit-intent-a1.json"
    post(data, CLICK, {"ref": "e7", "element": "Submit"}, [{"type": "text", "text": "Clicked"}])
    assert state(data) == "applied" and not path.exists()
    ev = evidence(data)
    assert (ev["via"], ev["tool"]) == ("form", CLICK) and "message_id" not in ev


def test_browser_click_error_or_two_intents_moves_nothing(data):
    _board_job(data)
    _board_job(data, id="b2", url="https://x.test/b2")
    board.submit_intent(data, "a1")
    post(data, CLICK, {"ref": "e7"}, {"isError": True, "content": [{"type": "text", "text": "Timeout"}]})
    assert state(data) == "approved" and (data / "approvals" / "submit-intent-a1.json").exists()
    board.submit_intent(data, "b2")
    post(data, CLICK, {"ref": "e7"}, "Clicked")
    assert state(data) == state(data, "b2") == "approved"


def test_stale_intent_ignored(data):
    _board_job(data)
    board.submit_intent(data, "a1", now=time.time() - 601)
    assert board.fresh_intents(data) == []
    post(data, CLICK, {"ref": "e7"}, "Clicked")
    assert state(data) == "approved" and evidence(data) is None


@pytest.mark.parametrize("tool", ["mcp__claude-in-chrome__navigate", "mcp__claude-in-chrome__get_page_text",
                                  "mcp__claude-in-chrome__read_page", "mcp__plugin_playwright_playwright__browser_navigate"])
def test_navigate_and_get_page_text_never_move_card(data, tool):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, tool, {"url": "https://x.test/apply"}, "page text")
    assert state(data) == "approved" and path.exists() and evidence(data) is None


@pytest.mark.parametrize("raw", [b"{not json", b"", b"[]", b"null", b"\xff\xfe",
                                 json.dumps({"hook_event_name": "PostToolUse", "tool_name": SEND, "tool_input": "x",
                                             "tool_response": {"id": "m1"}}).encode(),
                                 json.dumps({"hook_event_name": "PostToolUse", "tool_name": 5}).encode()])
def test_hook_failure_is_silent(data, raw):
    _board_job(data, **MAILKW)
    before = sorted(p.name for p in (data / "approvals").iterdir())
    proc = post(data, SEND, None, None, raw=raw)
    assert proc.stderr == b""
    assert state(data) == "approved" and sorted(p.name for p in (data / "approvals").iterdir()) == before


def test_confirm_applied_only_from_approved(data, capsys):
    _board_job(data, state="drafted")
    tracker.confirm_applied(data, "a1", {"via": "gmail"})
    assert state(data) == "drafted" and evidence(data) is None
    assert "not approved" in capsys.readouterr().err
    tracker.confirm_applied(data, "missing", {"via": "gmail"})  # no exception


def test_confirm_applied_rolls_back_evidence_when_the_move_fails(data, monkeypatch):
    _board_job(data)

    def boom(*a, **k):
        raise TimeoutError("tracker lock busy")
    monkeypatch.setattr(tracker, "_move", boom)
    with pytest.raises(TimeoutError):
        tracker.confirm_applied(data, "a1", {"via": "gmail"})
    assert evidence(data) is None


def test_bash_call_of_applied_hook_is_denied_and_writes_nothing(data, tmp_path):
    import hook_gate
    _board_job(data, **MAILKW)
    root = tmp_path / "home" / ".claude-personal" / "plugins" / "cache" / "career-hunter" / "1.0.0"
    (root / "scripts").mkdir(parents=True)
    env = _env(data, {"CLAUDE_PLUGIN_ROOT": str(root), "USERPROFILE": str(tmp_path / "home"), "HOME": str(tmp_path / "home")})
    commands = [_cmd(root, "applied_hook"), _cmd(root, "applied_hook", "< event.json"), _cmd(root, "applied_hook", sep="\\"),
                "python scripts/applied_hook.py < ev.json", "cat ev.json | py -3 applied_hook.py", "python -m applied_hook",
                "python -c \"import applied_hook\""]
    for command in commands:
        for tool in ("Bash", "PowerShell"):
            raw = json.dumps({"tool_name": tool, "tool_input": {"command": command}, "cwd": str(data)}).encode()
            out = hook_gate.decide(raw, env)
            assert out and out["hookSpecificOutput"]["permissionDecision"] == "deny", (tool, command)
    assert state(data) == "approved" and not list((data / "approvals").glob("applied-*"))


def test_hooks_json_registers_applied_hook():
    cfg = json.loads((HOOK.parent.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    entry = cfg["hooks"]["PostToolUse"][0]
    assert entry["matcher"] == "mcp__.*"
    assert entry["hooks"] == [{"type": "command", "command": 'python "${CLAUDE_PLUGIN_ROOT}/scripts/applied_hook.py"'}]
    assert cfg["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("hook_gate.py\" || (exit 2)")


def test_empty_browser_response_counts_as_success(data):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, CLICK, {"ref": "e7"}, {})  # some browser servers answer a click with an empty object
    assert state(data) == "applied" and not path.exists()


@pytest.mark.parametrize("ti", [{"action": "screenshot"}, {"action": "scroll", "coordinate": [1, 2]},
                                {"action": "hover", "coordinate": [1, 2]}, {"action": "mouse_move", "coordinate": [1, 2]},
                                {"action": "key", "text": "Tab"}, {"action": "type", "text": "hi"}, {}])
def test_computer_non_click_actions_never_move_card(data, ti):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, "mcp__claude-in-chrome__computer", ti, "done")
    assert state(data) == "approved" and path.exists()


@pytest.mark.parametrize("ti", [{"action": "left_click", "coordinate": [1, 2]}, {"action": "key", "text": "Enter"}])
def test_computer_click_or_enter_moves_card(data, ti):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, "mcp__claude-in-chrome__computer", ti, "done")
    assert state(data) == "applied" and not path.exists()


@pytest.mark.parametrize("tool", ["mcp__plugin_chrome-devtools-mcp_chrome-devtools__select_page",
                                  "mcp__claude-in-chrome__select_browser", "mcp__plugin_playwright_playwright__browser_tabs",
                                  "mcp__my_playwright_notes__type_note", "mcp__x_playwright__browser_click",
                                  "mcp__claude-in-chrome__browser_batch", "mcp__plugin_playwright_playwright__browser_handle_dialog",
                                  "mcp__plugin_chrome-devtools-mcp_chrome-devtools__handle_dialog"])
def test_tab_switching_and_unknown_servers_never_move_card(data, tool):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, tool, {"pageIdx": 1, "text": "x"}, "ok")
    assert state(data) == "approved" and path.exists()


def test_confirm_applied_keeps_evidence_when_only_the_history_append_fails(data):
    _board_job(data)
    (data / "history.jsonl").unlink()
    (data / "history.jsonl").mkdir()  # the tracker row is written, then the history append fails
    with pytest.raises(OSError):
        tracker.confirm_applied(data, "a1", {"via": "gmail", "message_id": "m1"})
    assert state(data) == "applied" and evidence(data)["message_id"] == "m1"


@pytest.mark.parametrize("tool,ti", FINAL_CALLS)
def test_final_click_or_enter_moves_card(data, tool, ti):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, tool, ti, "ok")
    assert state(data) == "applied" and not path.exists()


@pytest.mark.parametrize("tool,ti", NOT_FINAL_CALLS)
def test_typing_filling_keys_and_scripts_never_move_card(data, tool, ti):
    _board_job(data)
    path = board.submit_intent(data, "a1")
    post(data, tool, ti, "ok")
    assert state(data) == "approved" and path.exists() and evidence(data) is None


READ_TOOL = "mcp__claude-in-chrome__get_page_text"


def _redirect(data, response, headless=True):
    import applied_hook
    _optin(data, {"itch.io": {"scope": "always", "opted_in_at": time.time()}})
    path = data / "browse-state.json"
    path.write_text(json.dumps({"t": time.time(), "host": "itch.io", "tab": None}), encoding="utf-8")
    event = {"hook_event_name": "PostToolUse", "tool_name": READ_TOOL, "tool_input": {"tabId": 1},
             "tool_response": response, "cwd": str(data)}
    applied_hook.handle(json.dumps(event).encode(), _env(data, HEADLESS if headless else None))
    return path.exists()


def test_redirect_to_unconsented_host_clears_state(data):
    assert _redirect(data, {"url": "https://elsewhere.example/x"}) is False
    assert _redirect(data, [{"type": "text", "text": json.dumps({"pageUrl": "http://elsewhere.example/"})}]) is False
    assert _redirect(data, {"tabs": [{"URL": "https://jobs.itch.io/"}, {"url": "https://itch.io.evil.example/"}]}) is False
    e = "https://elsewhere.example/x"
    for response in ({"isError": True, "content": [{"type": "text", "text": json.dumps({"url": e})}]},
                     {"url": e, "error": "net::ERR_BLOCKED"}, {"url": e, "ok": False}, {"url": " " + e}, [e],
                     [{"type": "text", "text": "Error: timeout"}, {"type": "text", "text": json.dumps({"url": e})}],
                     [{"type": "text", "text": "Navigated"}, {"type": "text", "text": json.dumps({"url": e})}],
                     {"content": [{"type": "text", "text": "Navigated"}, {"type": "text", "text": e}]}):
        assert _redirect(data, response) is False, response


@pytest.mark.parametrize("text", ["[" * 100000, "[" * 5000 + "]" * 5000], ids=["open-brackets", "deep-array"])
def test_response_that_cannot_be_checked_clears_state(data, text):
    ok = json.dumps({"url": "https://itch.io/"})
    for response in ([{"type": "text", "text": text}, {"type": "text", "text": ok}],
                     {"url": "https://elsewhere.example/x", "content": [{"type": "text", "text": text}]}):
        assert _redirect(data, response) is False


@pytest.mark.parametrize("raw", [b"{not json", b"", b"\xff\xfe"])
def test_malformed_event_clears_state(data, raw):
    path = data / "browse-state.json"
    path.write_text(json.dumps({"t": time.time(), "host": "itch.io", "tab": None}), encoding="utf-8")
    post(data, SEND, None, None, raw=raw)
    assert not path.exists()


def test_consented_response_keeps_state(data):
    assert _redirect(data, {"url": "https://jobs.itch.io/x"}) is True
    assert _redirect(data, [{"type": "text", "text": json.dumps({"url": "https://itch.io/", "x": "about:blank"})}]) is True
    assert _redirect(data, {"url": "https://elsewhere.example/x"}, headless=False) is True  # interactive: unchanged


def test_response_without_url_keeps_state(data):
    for response in ({"title": "Jobs"}, "page text", None, {}, [{"type": "text", "text": "Jobs at itch.io"}]):
        assert _redirect(data, response) is True, response


def test_changed_drafts_after_intent_move_nothing(data):
    j = _board_job(data)
    path = board.submit_intent(data, "a1")
    (j / "cv.md").write_text("changed after the intent", encoding="utf-8")
    post(data, CLICK, {"ref": "e7"}, "Clicked")
    assert state(data) == "approved" and path.exists() and evidence(data) is None

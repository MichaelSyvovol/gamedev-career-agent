"""PostToolUse hook: move a board-approved card to `applied` after a confirmed send or an allowed final submit.

Trusted: the event's tool name and tool response. The agent-written tool input only maps the call to a board-approved
job (approval.board_job_for_call) or, for a browser call, tells a click or Enter key from typing; an unmapped call moves
nothing. A form submitted by a script (evaluate, javascript, exec) moves no card: the owner moves it on the board.
Silent on any failure: exit 0, nothing written.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ERROR_TEXT = re.compile(r"\W*error\b", re.IGNORECASE)


def _error(resp) -> bool:
    return isinstance(resp, dict) and bool(resp.get("isError") or resp.get("is_error") or resp.get("error")
                                           or resp.get("ok") is False or resp.get("success") is False)


def _payload(resp):
    """The tool result with MCP content blocks and JSON text unwrapped; None when it is missing or reports an error."""
    if resp is None or _error(resp):
        return None
    if isinstance(resp, dict) and isinstance(resp.get("content"), list):
        resp = resp["content"]
    if isinstance(resp, list):
        resp = "\n".join(b["text"] for b in resp
                         if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    if isinstance(resp, str):
        if ERROR_TEXT.match(resp):
            return None
        try:
            resp = json.loads(resp)
        except ValueError:
            return resp
        except RecursionError:  # too deep to read: treated like an error result
            return None
    return None if _error(resp) else resp


def _texts(resp) -> list:
    """Each MCP text block on its own: parsed JSON, or the raw string."""
    blocks = resp.get("content") if isinstance(resp, dict) else resp
    out = []
    for b in blocks if isinstance(blocks, list) else ():
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            try:
                out.append(json.loads(b["text"]))
            except ValueError:
                out.append(b["text"])
    return out


def _id(payload, *keys) -> str | None:
    for k in keys:
        v = payload.get(k)
        if isinstance(v, (str, int)) and not isinstance(v, bool) and str(v):
            return str(v)
    return None


def handle(raw: bytes, env, now: float | None = None) -> None:
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import hook_gate
    from hunter import approval, board, datadir, tracker
    event = json.loads(raw.decode("utf-8"))
    if not isinstance(event, dict) or event.get("hook_event_name") != "PostToolUse":
        return
    tool, tool_input, resp = event.get("tool_name"), event.get("tool_input"), event.get("tool_response")
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        return
    root = datadir.resolve_data_dir(env)
    if hook_gate._headless(env) and hook_gate._is_browser(tool):
        # Address fields are read from the raw response and from each text block (parsed JSON, else the raw string).
        # The page binding clears when one names a host without the owner's consent, or when the check fails.
        try:
            landed = [u.strip() for part in [resp, *_texts(resp)] for u in hook_gate._urls(part)]
            landed = [u for u in landed if re.match(r"https?://", u, re.IGNORECASE)]
            clear = bool(landed) and not hook_gate._browse_consented({"url": landed}, env, now)
        except Exception:
            clear = True
        if clear:
            (root / hook_gate.STATE_FILE).unlink(missing_ok=True)
    payload, intent = _payload(resp), None
    if tool in hook_gate.GATED_TOOLS:
        hit = approval.board_job_for_call(root, tool, tool_input)
        if not hit or not isinstance(payload, dict):
            return
        job = hit[0]
        if tool.endswith("Gmail__send_message"):
            message = _id(payload, "id", "messageId", "message_id")
            if not message:
                return
            evidence = {"via": "gmail", "message_id": message,
                        "recipient_domain": approval._addrs(tool_input["to"])[0].split("@", 1)[1]}
            thread = _id(payload, "threadId", "thread_id")
            if thread:
                evidence["thread_id"] = thread
        else:  # board_job_for_call maps only Gmail send_message and Djinni apply_to_job
            if not _id(payload, "id", "application_id"):
                return
            evidence = {"via": "djinni", "djinni_job_id": str(int(tool_input["job_id"]))}
    elif hook_gate._final_submit_call(tool, tool_input):
        intents = board.fresh_intents(root, now)
        if len(intents) != 1 or payload is None or not approval.board_approved(root, intents[0]["id"]):
            return
        intent = intents[0]
        job, evidence = intent["id"], {"via": "form"}
    else:
        return
    at = datetime.fromtimestamp(time.time() if now is None else now, timezone.utc).isoformat(timespec="seconds")
    tracker.confirm_applied(root, job, {"via": evidence.pop("via"), "at": at, **evidence, "tool": tool})
    if intent and any(r["id"] == job and r["state"] == "applied" for r in tracker.load(root)):
        intent["path"].unlink(missing_ok=True)


def main() -> int:
    try:
        handle(sys.stdin.buffer.read(), os.environ)
    except BaseException:  # PostToolUse cannot block; a failure stays silent, writes nothing and drops the page binding
        try:
            from hunter import datadir
            (datadir.resolve_data_dir(os.environ) / "browse-state.json").unlink(missing_ok=True)
        except BaseException:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

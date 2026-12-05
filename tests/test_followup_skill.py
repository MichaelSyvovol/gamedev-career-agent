import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FILES = [REPO / "skills" / "followup" / "SKILL.md", REPO / "agents" / "followup-reader.md"]
ALLOWED = {"search_threads", "get_thread", "get_message", "list_conversations", "get_conversation"}
# every Gmail and Djinni connector tool; naming any outside ALLOWED fails
CONNECTOR = {"send_message", "create_draft", "update_draft", "delete_draft", "label_message",
             "label_thread", "unlabel_message", "unlabel_thread", "update_message_labels", "trash_message",
             "trash_thread", "untrash_message", "untrash_thread", "mark_message_spam", "mark_thread_spam",
             "create_label", "delete_label", "update_label", "download_gmail_attachment", "list_drafts", "get_draft",
             "list_labels", "apply_to_job", "reply_in_conversation", "archive_conversation", "mark_as_read",
             "update_profile", "upload_cv", "create_subscription", "update_subscription", "delete_subscription"}


WRITE = ("send_", "reply", "forward", "draft", "mark_", "label", "archive", "trash", "delete_", "update_", "create_",
         "apply_")


def test_followup_files_name_only_read_only_tools():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        words = set(re.findall(r"[a-z]+(?:_[a-z]+)+", text))
        assert not (words & CONNECTOR), (f.name, words & CONNECTOR)
        words |= set(re.findall(r"`([a-z_]+)`", text))  # a backticked bare word such as `reply` is a tool name
        assert not {w for w in words if w.startswith(WRITE)} - ALLOWED, (f.name, words)
        assert not re.findall(r"mcp__\w+", text), f.name
    skill = FILES[0].read_text(encoding="utf-8")
    assert all(t in skill for t in ALLOWED)
    agent = FILES[1].read_text(encoding="utf-8")
    assert re.search(r"^tools: Read$", agent, re.M) and re.search(r"^model: sonnet$", agent, re.M)

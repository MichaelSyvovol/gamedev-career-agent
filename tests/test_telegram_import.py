import json
import subprocess
import sys
from pathlib import Path

from telegram_import import flat, pick

LONG = " ".join(["word"] * 45)


def test_flat_handles_entity_lists():
    assert flat(["Hi ", {"type": "bold", "text": "there"}]) == "Hi there"


def test_pick_keeps_only_own_long_messages():
    msgs = [
        {"type": "message", "from": "Me", "text": LONG},
        {"type": "message", "from": "Other", "text": LONG},
        {"type": "message", "from": "Me", "text": "short"},
        {"type": "service", "from": "Me", "text": LONG},
    ]
    assert pick(msgs, "Me") == [LONG]


def test_cli_writes_only_own_messages(tmp_path):
    f = tmp_path / "result.json"
    f.write_text(json.dumps({"messages": [{"type": "message", "from": "Me", "text": LONG}, {"type": "message", "from": "Other", "text": LONG}]}))
    script = Path(__file__).parents[1] / "scripts" / "telegram_import.py"
    r = subprocess.run([sys.executable, str(script), "--file", str(f), "--from-name", "Me", "--lang", "uk", "--data-dir", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0
    assert len(list((tmp_path / "voice" / "samples" / "uk").glob("*.txt"))) == 1


def test_folder_and_full_export_layout(tmp_path):
    exp = tmp_path / "exp"
    (exp / "a").mkdir(parents=True)
    (exp / "a" / "result.json").write_text(json.dumps({"chats": {"list": [{"messages": [{"type": "message", "from": "Me", "text": LONG}]}]}}))
    (exp / "b.json").write_text(json.dumps({"messages": [{"type": "message", "from": "Me", "text": LONG + " x"}]}))
    script = Path(__file__).parents[1] / "scripts" / "telegram_import.py"
    r = subprocess.run([sys.executable, str(script), "--file", str(exp), "--from-name", "Me", "--lang", "en", "--data-dir", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0 and "2 messages" in r.stdout


def test_cli_never_overwrites_existing_samples(tmp_path):
    d = tmp_path / "voice" / "samples" / "uk"
    d.mkdir(parents=True)
    (d / "telegram-002.txt").write_text("keep me", encoding="utf-8")
    (d / "other.txt").write_text("x", encoding="utf-8")
    f = tmp_path / "result.json"
    f.write_text(json.dumps({"messages": [{"type": "message", "from": "Me", "text": LONG}] * 2}))
    script = Path(__file__).parents[1] / "scripts" / "telegram_import.py"
    subprocess.run([sys.executable, str(script), "--file", str(f), "--from-name", "Me", "--lang", "uk", "--data-dir", str(tmp_path)], check=True)
    assert (d / "telegram-002.txt").read_text(encoding="utf-8") == "keep me"
    assert len(list(d.glob("*.txt"))) == 4

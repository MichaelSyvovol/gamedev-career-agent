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

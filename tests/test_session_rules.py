import json
import subprocess
import sys
from pathlib import Path


def test_session_rules_emit_additional_context():
    out = subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts" / "session_rules.py")],
                         capture_output=True, text=True, check=True).stdout
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "approve.py" in ctx and "not approval" in ctx

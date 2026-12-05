import json
import subprocess
import sys
from pathlib import Path


def test_session_rules_emit_additional_context():
    out = subprocess.run([sys.executable, str(Path(__file__).parents[1] / "scripts" / "session_rules.py")],
                         capture_output=True, text=True, check=True).stdout
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "approve.py" in ctx and "not approval" in ctx


def test_session_rules_routines_hint(tmp_path):
    import os
    script = str(Path(__file__).parents[1] / "scripts" / "session_rules.py")
    env = {**os.environ, "CAREER_HUNTER_DATA": str(tmp_path)}

    def ctx():
        out = subprocess.run([sys.executable, script], capture_output=True, text=True, check=True, env=env).stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    assert "apply schedule" in ctx() and "old plugin version" not in ctx()
    (tmp_path / "routines").mkdir()
    (tmp_path / "routines" / "state.json").write_text(json.dumps({"plugin_root": "/old", "routines": ["morning"]}), encoding="utf-8")
    assert "old plugin version" in ctx()
    (tmp_path / "routines" / "state.json").write_text(json.dumps({"plugin_root": "/old", "routines": []}), encoding="utf-8")
    assert "old plugin version" not in ctx()

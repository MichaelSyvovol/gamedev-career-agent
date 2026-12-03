import json
import sys
from pathlib import Path

import doctor


def make_plugin(tmp_path, manifest=None):
    root = tmp_path / "plugin"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(
        manifest if manifest is not None else json.dumps({"name": "career-hunter"}), encoding="utf-8")
    return root


def test_doctor_ok_on_valid_setup(tmp_path, capsys):
    code = doctor.main(["--data-dir", str(tmp_path / "d")], plugin_root=make_plugin(tmp_path))
    out = capsys.readouterr().out
    assert code == 0
    assert "FAIL" not in out and out.count("OK") >= 5


def test_doctor_fails_on_bad_manifest(tmp_path, capsys):
    code = doctor.main(["--data-dir", str(tmp_path / "d")], plugin_root=make_plugin(tmp_path, "{nope"))
    assert code == 1
    assert "FAIL" in capsys.readouterr().out

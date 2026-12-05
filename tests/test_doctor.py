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


def test_doctor_prints_utf8_even_when_console_encoding_is_narrow(tmp_path):
    import os
    import subprocess
    script = Path(doctor.__file__)
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    proc = subprocess.run([sys.executable, str(script), "--data-dir", str(tmp_path / "дані")],
                          capture_output=True, env=env)
    assert b"\xd0\xb4\xd0\xb0\xd0\xbd\xd1\x96" in proc.stdout, proc.stderr


def test_doctor_reports_template_missing(tmp_path, capsys):
    data = tmp_path / "d"
    data.mkdir()
    (data / "profile.json").write_text(json.dumps({"cv_template": {"kind": "gdoc", "file_id": "a"}}), encoding="utf-8")
    plugin = make_plugin(tmp_path)
    code = doctor.main(["--data-dir", str(data)], plugin_root=plugin)
    out = capsys.readouterr().out
    assert code == 1 and "FAIL" in out and "cv-template" in out
    (data / "cv-template").mkdir(exist_ok=True)
    (data / "cv-template" / "template.docx").write_bytes(b"x")
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 1
    assert "template.txt" in capsys.readouterr().out
    (data / "cv-template" / "template.txt").write_text("x", encoding="utf-8")
    (data / "cv-template" / "template.json").write_text("{}", encoding="utf-8")
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 0


def _state(data, plugin_root):
    (data / "routines").mkdir(parents=True, exist_ok=True)
    (data / "routines" / "state.json").write_text(json.dumps({"plugin_root": str(plugin_root), "routines": ["morning"]}), encoding="utf-8")


def test_doctor_flags_old_plugin_root(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", lambda n: "x")  # independent of claude and python on this PATH
    data = tmp_path / "d"
    plugin = make_plugin(tmp_path)
    _state(data, plugin)
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 0
    _state(data, tmp_path / "old-version")
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 1
    assert "old plugin version" in capsys.readouterr().out


def test_doctor_flags_scheduler_pending(tmp_path, capsys):
    data = tmp_path / "d"
    data.mkdir()
    (data / "settings.json").write_text(json.dumps({"scheduler_pending": True}), encoding="utf-8")
    assert doctor.main(["--data-dir", str(data)], plugin_root=make_plugin(tmp_path)) == 1
    assert "apply schedule" in capsys.readouterr().out


def _installed(data, plugin_root, routines=("morning",)):
    (data / "routines").mkdir(parents=True, exist_ok=True)
    (data / "routines" / "state.json").write_text(
        json.dumps({"plugin_root": str(plugin_root), "routines": list(routines)}), encoding="utf-8")


def test_doctor_no_warning_after_remove(tmp_path, capsys):
    data = tmp_path / "d"
    plugin = make_plugin(tmp_path)
    _installed(data, tmp_path / "old-version")
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 1
    capsys.readouterr()
    _installed(data, tmp_path / "old-version", routines=())
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 0


def test_doctor_survives_malformed_state(tmp_path):
    data = tmp_path / "d"
    plugin = make_plugin(tmp_path)
    (data / "routines").mkdir(parents=True)
    for bad in ("{nope", "[]", '{"routines": 5}', '{"plugin_root": 3, "routines": ["x"]}'):
        (data / "routines" / "state.json").write_text(bad, encoding="utf-8")
        assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) in (0, 1)


def test_doctor_fails_when_installed_and_claude_missing(tmp_path, capsys, monkeypatch):
    data = tmp_path / "d"
    plugin = make_plugin(tmp_path)
    monkeypatch.setattr(doctor.shutil, "which", lambda n: None if n == "claude" else "x")
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 0
    _installed(data, plugin)
    assert doctor.main(["--data-dir", str(data)], plugin_root=plugin) == 1
    assert "claude" in capsys.readouterr().out

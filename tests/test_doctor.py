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

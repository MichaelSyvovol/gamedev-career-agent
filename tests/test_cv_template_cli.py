import base64
import json
import subprocess
import sys
from pathlib import Path

import docx_fixtures as fx

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "cv_template.py"


def run(*args, data):
    return subprocess.run([sys.executable, str(SCRIPT), "--data-dir", str(data), *args],
                          capture_output=True, text=True, encoding="utf-8")


def test_import_writes_three_files(tmp_path):
    src, data = fx.build(tmp_path / "cv.docx"), tmp_path / "data"
    cp = run("import", "--docx", str(src), data=data)
    assert cp.returncode == 0, cp.stderr
    d = data / "cv-template"
    assert (d / "template.docx").read_bytes() == src.read_bytes()
    assert "Alex Example" in (d / "template.txt").read_text(encoding="utf-8")
    meta = json.loads((d / "template.json").read_text(encoding="utf-8"))
    assert {"sha256", "imported_at", "source_modified", "sections"} <= set(meta)
    assert meta["sections"][0]["heading"] == "Experience"
    assert meta["sections"][0]["blocks"][0][0] == {"id": "0.0.0", "text": "Designed ten arena levels", "editable": True}
    assert "Experience" in cp.stdout and "Designed ten arena levels" in cp.stdout
    assert "Experience" in run("show", data=data).stdout
    assert not (data / "profile.json").exists()


def test_import_refuses_non_docx(tmp_path):
    bad, data = tmp_path / "cv.docx", tmp_path / "data"
    bad.write_text("not a zip", encoding="utf-8")
    cp = run("import", "--docx", str(bad), data=data)
    assert cp.returncode == 1 and cp.stderr
    assert not (data / "cv-template").exists()
    assert run("import", "--docx", str(tmp_path / "missing.docx"), data=data).returncode == 1


def test_b64_import_roundtrip(tmp_path):
    src, data = fx.build(tmp_path / "cv.docx"), tmp_path / "data"
    b64 = tmp_path / "x.b64"
    b64.write_text(base64.b64encode(src.read_bytes()).decode(), encoding="ascii")
    assert run("import", "--b64-file", str(b64), data=data).returncode == 0
    assert (data / "cv-template" / "template.docx").read_bytes() == src.read_bytes()
    b64.write_text("!!!not base64", encoding="ascii")
    assert run("import", "--b64-file", str(b64), data=tmp_path / "d2").returncode == 1


def test_failed_write_never_leaves_a_lone_docx(tmp_path, monkeypatch):
    import cv_template
    src = fx.build(tmp_path / "cv.docx")
    real = cv_template.write_atomic

    def flaky(path, data):
        if Path(path).name == "template.json":
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(cv_template, "write_atomic", flaky)
    assert cv_template.main(["--data-dir", str(tmp_path / "data"), "import", "--docx", str(src)]) == 1
    assert not (tmp_path / "data" / "cv-template" / "template.docx").exists()


def test_b64_with_line_breaks(tmp_path):
    src, data = fx.build(tmp_path / "cv.docx"), tmp_path / "data"
    enc = base64.encodebytes(src.read_bytes()).decode()
    assert enc.count(chr(10)) > 1
    b64 = tmp_path / "x.b64"
    b64.write_text(enc, encoding="ascii")
    assert run("import", "--b64-file", str(b64), data=data).returncode == 0

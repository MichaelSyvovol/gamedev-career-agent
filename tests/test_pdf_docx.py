import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pdf_fixtures import make_pdf

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / "scripts" / "pdf.py"


def fake_converter(tmp_path, template_pdf: bytes, cv_pdf: bytes) -> Path:
    (tmp_path / "t.pdf").write_bytes(template_pdf)
    (tmp_path / "c.pdf").write_bytes(cv_pdf)
    script = tmp_path / "conv.py"
    script.write_text(
        "import sys, shutil, pathlib\n"
        f"src = {str(tmp_path)!r} + ('/t.pdf' if pathlib.Path(sys.argv[1]).name == 'template.docx' else '/c.pdf')\n"
        "shutil.copy(src, sys.argv[2])\n", encoding="utf-8")
    return script


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    (d / "jobs" / "j1").mkdir(parents=True)
    (d / "jobs" / "j1" / "cv.docx").write_bytes(b"PK-cv")
    (d / "cv-template").mkdir()
    (d / "cv-template" / "template.docx").write_bytes(b"PK-template")
    return d


def seed_stale(data):
    (data / "jobs" / "j1" / "cv.pdf").write_bytes(b"stale")
    (data / "jobs" / "j1" / "cv.pdf.json").write_text('{"docx_sha256": "x"}', encoding="utf-8")


def run(data, *args, converter=None):
    env = {**os.environ, "CAREER_HUNTER_BROWSER": str(data / "none.exe")}
    env.pop("CAREER_HUNTER_CONVERTER", None)
    if converter:
        env["CAREER_HUNTER_CONVERTER"] = str(converter)
    return subprocess.run([sys.executable, str(PDF), "--data-dir", str(data), "--id", "j1", *args],
                          capture_output=True, text=True, env=env)


def test_matching_pdf_written_and_template_cached(data, tmp_path):
    conv = fake_converter(tmp_path, make_pdf(1, ("ABCDEF+Calibri",)), make_pdf(1, ("QRSTUV+Calibri-Bold",), compressed=True))
    r = run(data, "--docx", converter=conv)
    assert r.returncode == 0, r.stderr
    assert (data / "jobs" / "j1" / "cv.pdf").is_file()
    side = json.loads((data / "jobs" / "j1" / "cv.pdf.json").read_text(encoding="utf-8"))
    assert side == {"docx_sha256": hashlib.sha256(b"PK-cv").hexdigest()}
    assert len(list((data / "cv-template").glob("template-*.pdf"))) == 1


def test_page_count_mismatch_refused(data, tmp_path):
    seed_stale(data)
    conv = fake_converter(tmp_path, make_pdf(1), make_pdf(2))
    r = run(data, "--docx", converter=conv)
    assert r.returncode == 1 and "refused: pages 2 != 1" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_font_missing_refused(data, tmp_path):
    seed_stale(data)
    conv = fake_converter(tmp_path, make_pdf(1, ("Calibri", "Cambria")), make_pdf(1, ("Calibri", "Arial")))
    r = run(data, "--docx", converter=conv)
    assert r.returncode == 1 and "refused: fonts missing: cambria" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_pdf_html_refused_in_template_mode(data):
    seed_stale(data)
    (data / "jobs" / "j1" / "cv.html").write_text("<p>x</p>", encoding="utf-8")
    r = run(data)
    assert r.returncode == 1 and "template mode: use --docx" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_html_path_unchanged_without_template(data):
    (data / "cv-template" / "template.docx").unlink()
    r = run(data)
    assert r.returncode == 2 and "cv.html" in r.stderr


def test_no_converter_reports_unverified(data, tmp_path):
    seed_stale(data)
    r = run(data, "--docx", converter=tmp_path / "missing.py")
    assert r.returncode == 1 and "page count unverified" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_zero_pages_refused(data, tmp_path):
    seed_stale(data)
    conv = fake_converter(tmp_path, b"%PDF-1.7 encrypted junk", b"%PDF-1.7 encrypted junk")
    r = run(data, "--docx", converter=conv)
    assert r.returncode == 1 and "refused" in r.stderr and "page count" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_empty_template_fonts_refused(data, tmp_path):
    seed_stale(data)
    conv = fake_converter(tmp_path, make_pdf(1, ()), make_pdf(1, ("Calibri",)))
    r = run(data, "--docx", converter=conv)
    assert r.returncode == 1 and "refused" in r.stderr and "fonts" in r.stderr
    assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_zlib_bomb_and_garbage_refused_without_traceback(data, tmp_path):
    import zlib
    bomb = b"%PDF-1.5\n1 0 obj\n<< /Filter /FlateDecode >>\nstream\n" + zlib.compress(b"0" * 300_000_000) + b"\nendstream\nendobj\n"
    for cv in (bomb, b"\x00\xff garbage stream\nendstream stream\n"):
        seed_stale(data)
        conv = fake_converter(tmp_path, make_pdf(1), cv)
        r = run(data, "--docx", converter=conv)
        assert r.returncode == 1 and "Traceback" not in r.stderr and "refused" in r.stderr
        assert not (data / "jobs" / "j1" / "cv.pdf").exists() and not (data / "jobs" / "j1" / "cv.pdf.json").exists()


def test_template_cache_revalidated_and_keyed_by_converter(data, tmp_path):
    conv = fake_converter(tmp_path, make_pdf(1), make_pdf(1))
    assert run(data, "--docx", converter=conv).returncode == 0
    (cached,) = (data / "cv-template").glob("template-*.pdf")
    assert "override" in cached.name
    cached.write_bytes(b"corrupt")
    assert run(data, "--docx", converter=conv).returncode == 0
    (cached,) = (data / "cv-template").glob("template-*.pdf")
    assert cached.read_bytes().startswith(b"%PDF-1.4")

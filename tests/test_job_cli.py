import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from hunter.datadir import job_dir

ROOT = Path(__file__).resolve().parent.parent
FX = Path(__file__).resolve().parent / "fixtures"
FACTCHECK = ROOT / "scripts" / "factcheck.py"
RENDER = ROOT / "scripts" / "render.py"
POSTING = {"id": "fable-1", "title": "Senior QA Engineer", "company": "Fable Studio",
           "text": "Senior QA Engineer at Fable Studio. We are building a co-op action game on Unity. Remote within Europe."}


def run(script, data, *args):
    return subprocess.run([sys.executable, str(script), "--data-dir", str(data), *args],
                          capture_output=True, text=True, encoding="utf-8")


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def put(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def load(name):
    return json.loads((FX / "drafts" / name).read_text(encoding="utf-8"))


@pytest.fixture
def data(tmp_path):
    d = tmp_path / "data"
    cv = tmp_path / "private" / "cv.md"
    cv.parent.mkdir()
    shutil.copy(FX / "cv" / "cv-sample.md", cv)
    profile = json.loads((FX / "profile.json").read_text(encoding="utf-8"))
    put(d / "profile.json", {**profile, "cv_path": str(cv)})
    return d


def make_job(data, job="j1", posting=POSTING, **drafts):
    folder = data / "jobs" / job
    put(folder / "posting.json", posting)
    for name, doc in drafts.items():
        put(folder / f"{name}.json", doc)
    return folder


def clean_job(data):
    return make_job(data, cv=load("cv-good.json"), letter=load("letter-good.json"), email=load("email-good.json"))


def test_job_dir_rejects_traversal(tmp_path):
    for bad in ("../x", "a/b", "a\\b", str(tmp_path / "abs"), "/abs", "", "..", ".", "x" * 81, "a..b"):
        with pytest.raises(ValueError):
            job_dir(tmp_path, bad)
    assert not (tmp_path / "jobs").exists() or not any((tmp_path / "jobs").iterdir())
    assert job_dir(tmp_path, "ok-1.v2_x") == tmp_path / "jobs" / "ok-1.v2_x" and (tmp_path / "jobs" / "ok-1.v2_x").is_dir()


def test_factcheck_clean_exit_0_writes_hashes(data):
    folder = clean_job(data)
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))
    assert out["verdict"] == "clean" and out["problems"] == []
    assert set(out["hashes"]) == {"posting.json", "cv.json", "letter.json", "email.json"}
    assert out["voice_label"].startswith("Voice: neutral professional register (0 en samples")


def test_factcheck_inflated_letter_exit_1(data):
    folder = make_job(data, cv=load("cv-good.json"), letter=load("letter-inflated.json"))
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 1
    assert "place: letter.json sentences[3]" in r.stdout and "problem:" in r.stdout and "fix:" in r.stdout
    assert r.stdout.strip().endswith("VERDICT: 1 problems")
    assert json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))["verdict"] == "problems"


def test_factcheck_shape_problem_blocks(data):
    letter = load("letter-good.json")
    letter["sentences"] = letter["sentences"][:3]
    make_job(data, cv=load("cv-good.json"), letter=letter)
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 1 and "sentence_count" in r.stdout


def test_factcheck_missing_cv_path_exit_2_writes_nothing(data):
    clean_job(data)
    profile = json.loads((data / "profile.json").read_text(encoding="utf-8"))
    del profile["cv_path"]
    put(data / "profile.json", profile)
    before = tree(data)
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 2 and "cv_path" in r.stderr
    assert tree(data) == before


def test_factcheck_pdf_cv_exit_2(data, tmp_path):
    clean_job(data)
    pdf = tmp_path / "private" / "cv.pdf"
    pdf.write_bytes(b"%PDF")
    profile = json.loads((data / "profile.json").read_text(encoding="utf-8"))
    put(data / "profile.json", {**profile, "cv_path": str(pdf)})
    before = tree(data)
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 2 and ".txt or .md" in r.stderr
    assert tree(data) == before


def test_factcheck_invalid_id_exit_2_writes_nothing(data):
    before = tree(data)
    for bad in ("../x", "a/b", ""):
        assert run(FACTCHECK, data, "--id", bad).returncode == 2
    assert run(RENDER, data, "--id", "../x").returncode == 2
    assert tree(data) == before and not (data / "jobs").exists()


def test_factcheck_missing_job_exit_2_creates_nothing(data):
    r = run(FACTCHECK, data, "--id", "nope")
    assert r.returncode == 2 and not (data / "jobs").exists()


def test_render_refuses_without_factcheck(data):
    folder = clean_job(data)
    r = run(RENDER, data, "--id", "j1")
    assert r.returncode == 1 and "factcheck" in r.stderr
    assert not (folder / "NEXT.md").exists() and not (folder / "cv.md").exists()


def test_render_refuses_after_problems(data):
    folder = make_job(data, cv=load("cv-good.json"), letter=load("letter-inflated.json"))
    run(FACTCHECK, data, "--id", "j1")
    assert run(RENDER, data, "--id", "j1").returncode == 1 and not (folder / "cv.md").exists()


def test_render_refuses_after_edit(data):
    folder = clean_job(data)
    assert run(FACTCHECK, data, "--id", "j1").returncode == 0
    letter = load("letter-good.json")
    letter["sentences"][3]["text"] = "As QA Lead I led a team of 10 QA engineers on a multiplayer mobile title."
    put(folder / "letter.json", letter)
    r = run(RENDER, data, "--id", "j1")
    assert r.returncode == 1 and "letter.json" in r.stderr
    assert not (folder / "cover-letter.txt").exists()


def test_render_refuses_draft_added_after_check(data):
    folder = make_job(data, cv=load("cv-good.json"))
    assert run(FACTCHECK, data, "--id", "j1").returncode == 0
    put(folder / "letter.json", load("letter-inflated.json"))
    r = run(RENDER, data, "--id", "j1")
    assert r.returncode == 1 and "letter.json" in r.stderr


def test_render_writes_only_inside_job_dir(data):
    folder = clean_job(data)
    assert run(FACTCHECK, data, "--id", "j1").returncode == 0
    before = tree(data)
    r = run(RENDER, data, "--id", "j1")
    assert r.returncode == 0, r.stderr
    new = set(tree(data)) - set(before)
    assert new == {str(Path("jobs") / "j1" / n) for n in
                   ("cv.md", "cv.txt", "cv.html", "cover-letter.txt", "email.txt", "NEXT.md")}
    assert {k: v for k, v in tree(data).items() if k not in new} == before
    assert (folder / "email.txt").read_text(encoding="utf-8").startswith("Subject: ")
    assert "cv.html" in r.stdout and "ATS warning" not in r.stdout


def test_render_only_for_drafts_present(data):
    folder = make_job(data, cv=load("cv-good.json"))
    run(FACTCHECK, data, "--id", "j1")
    assert run(RENDER, data, "--id", "j1").returncode == 0
    assert not (folder / "cover-letter.txt").exists() and not (folder / "email.txt").exists()


def test_next_md_has_no_send_and_approve_command(data):
    folder = clean_job(data)
    run(FACTCHECK, data, "--id", "j1")
    run(RENDER, data, "--id", "j1")
    text = (folder / "NEXT.md").read_text(encoding="utf-8")
    assert "Nothing was sent." in text and "Verdict: clean" in text
    assert "Voice: neutral professional register" in text and "print to PDF" in text
    assert 'scripts/approve.py" --tool <tool name> --input-file' in text.replace("\\", "/")
    assert "own terminal" in text and "pending/<n>.json" in text.replace("\\", "/")
    assert "mcp__" not in text and "create_draft" not in text


def test_ukrainian_posting_end_to_end(data):
    posting = json.loads((FX / "jobs" / "uk-tailor-posting.json").read_text(encoding="utf-8"))
    letter = {"kind": "letter", "role": "Head of QA", "company": "Stonebridge Interactive", "subject": None, "sentences": [
        {"text": "I am applying for the Head of QA role at Stonebridge Interactive.", "source_kind": "posting",
         "source": "Stonebridge Interactive шукає керівника відділу QA"},
        {"text": "Your project is a cooperative action game for mobile.", "source_kind": "posting",
         "source": "мобільну гру в жанрі кооперативного екшену"},
        {"text": "I have 7 years of experience in game QA across PC and mobile.", "source_kind": "cv",
         "source": "7 years of experience in game QA across PC and mobile."},
        {"text": "As QA Lead I led a team of 5 QA engineers on a multiplayer mobile title.", "source_kind": "cv",
         "source": "Led a team of 5 QA engineers on a multiplayer mobile title."},
        {"text": "That fits your remote setup within Europe.", "source_kind": "posting",
         "source": "Віддалена робота в межах Європи."},
        {"text": "I would be glad to talk this week.", "source_kind": "none", "source": ""}]}
    folder = make_job(data, job="uk-tailor", posting=posting, cv=load("cv-good.json"), letter=letter)
    r = run(FACTCHECK, data, "--id", "uk-tailor")
    assert r.returncode == 0, r.stdout
    out = json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))
    assert [n["place"] for n in out["notes"]] == ["letter.json role_translated"]
    assert run(RENDER, data, "--id", "uk-tailor").returncode == 0
    assert "Head of QA" in (folder / "cover-letter.txt").read_text(encoding="utf-8")
    assert "Verdict: clean" in (folder / "NEXT.md").read_text(encoding="utf-8")
    assert "role_translated" in (folder / "NEXT.md").read_text(encoding="utf-8")


def test_nothing_written_to_approvals_or_pending(data):
    (data / "approvals").mkdir()
    clean_job(data)
    run(FACTCHECK, data, "--id", "j1")
    run(RENDER, data, "--id", "j1")
    assert list((data / "approvals").iterdir()) == [] and not (data / "pending").exists()


def test_malformed_draft_is_a_problem_not_a_crash(data):
    folder = make_job(data, cv=load("cv-good.json"))
    (folder / "letter.json").write_text("{not json", encoding="utf-8")
    r = run(FACTCHECK, data, "--id", "j1")
    assert r.returncode == 1 and "letter.json" in r.stdout and "Traceback" not in r.stderr


def test_render_prints_ats_warnings(data):
    cv = {"sections": [{"heading": "Experience", "items": [
        {"text": "QA Lead at Northwind Games.", "source": "QA Lead, Northwind Games (2019-2026)"}]}]}
    make_job(data, cv=cv)
    run(FACTCHECK, data, "--id", "j1")
    assert "ATS warning: no 'Skills' heading" in run(RENDER, data, "--id", "j1").stdout


def test_factcheck_voice_label_uses_posting_language(data):
    make_job(data, posting={**POSTING, "language": "uk"}, cv=load("cv-good.json"))
    run(FACTCHECK, data, "--id", "j1")
    out = json.loads((data / "jobs" / "j1" / "factcheck.json").read_text(encoding="utf-8"))
    assert " uk samples" in out["voice_label"]


def test_pdf_cli_needs_cv_html_and_browser_override(data, tmp_path):
    script = ROOT / "scripts" / "pdf.py"
    make_job(data)
    r = run(script, data, "--id", "j1")
    assert r.returncode == 2 and "cv.html" in r.stderr
    (data / "jobs" / "j1" / "cv.html").write_text("<p>x</p>", encoding="utf-8")
    import os
    env = {**os.environ, "CAREER_HUNTER_BROWSER": str(tmp_path / "missing.exe")}
    r = subprocess.run([sys.executable, str(script), "--data-dir", str(data), "--id", "j1"], capture_output=True, text=True, env=env)
    assert r.returncode == 1 and "print to PDF" in r.stderr

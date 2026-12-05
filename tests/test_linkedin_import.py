import subprocess
import sys
from pathlib import Path

from linkedin_import import owner_name, owner_texts

FX = Path(__file__).parent / "fixtures" / "linkedin"
SCRIPT = Path(__file__).parents[1] / "scripts" / "linkedin_import.py"


def test_owner_name():
    assert owner_name(FX / "Profile.csv") == "Test Owner"


def test_only_owner_rows():
    texts = " ".join(t["text"] for t in owner_texts(FX))
    assert "Received" not in texts and "somebody else" not in texts
    assert {t["kind"] for t in owner_texts(FX)} >= {"summary", "position", "project", "recommendation", "application-answer", "job-message", "message"}


def test_language_split():
    langs = {t["text"][:6]: t["lang"] for t in owner_texts(FX)}
    assert langs["Привіт"] == "uk" and langs["Привет"] == "ru" and langs["Hi Rit"] == "en"


def test_job_messages_marked_and_multiline_kept():
    m = [t for t in owner_texts(FX) if t["text"].startswith("Hi Rita")]
    assert m[0]["kind"] == "job-message" and "\n" in m[0]["text"]
    assert [t for t in owner_texts(FX) if t["kind"] == "message" and t["lang"] == "uk"]


def test_empty_and_summary_dedup():
    ts = owner_texts(FX)
    assert all(t["text"].strip() for t in ts)
    assert sum(t["kind"] == "summary" for t in ts) == 1


def run(root):
    return subprocess.run([sys.executable, str(SCRIPT), "--export", str(FX), "--min-words", "5", "--data-dir", str(root)], capture_output=True, text=True)


def test_no_overwrite_and_ru_structure(tmp_path):
    d = tmp_path / "voice" / "samples" / "en"
    d.mkdir(parents=True)
    (d / "linkedin-001.txt").write_text("keep me", encoding="utf-8")
    assert run(tmp_path).returncode == 0
    assert (d / "linkedin-001.txt").read_text(encoding="utf-8") == "keep me"
    assert (d / "linkedin-002.txt").exists()
    assert list((tmp_path / "voice" / "samples" / "ru-structure").glob("linkedin-*.txt"))
    assert not (tmp_path / "voice" / "samples" / "ru").exists()
    n = len(list(d.iterdir()))
    run(tmp_path)
    assert len(list(d.iterdir())) > n  # a second run appends, never overwrites


def test_inbox_row_with_owner_name_excluded():
    assert not [t for t in owner_texts(FX) if t["text"].startswith("Imposter")]


def test_template_copies_deduped():
    assert len([t for t in owner_texts(FX) if "apply for the QA position" in t["text"]]) == 1


def test_application_answers_scrubbed():
    ans = " ".join(t["text"] for t in owner_texts(FX) if t["kind"] == "application-answer")
    assert "like the studio tools" in ans
    assert "@" not in ans and "http" not in ans and "123 4567" not in ans

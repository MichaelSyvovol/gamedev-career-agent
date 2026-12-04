import json
import subprocess
import sys
from pathlib import Path

from hunter.voice import inventory, label, leaks, status

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "voice.py"
WORDS = " ".join(f"word{i}" for i in range(45))


def put(root, lang, n, text=WORDS):
    d = root / "voice" / "samples" / lang
    d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (d / f"s{i}.txt").write_text(text, encoding="utf-8")


def test_two_samples_neutral_with_label(tmp_path):
    put(tmp_path, "en", 2)
    n = inventory(tmp_path)["en"]
    assert status(n) == "neutral"
    assert label("en", n) == "Voice: neutral professional register (2 en samples; a voice profile needs 3)"


def test_three_samples_tentative(tmp_path):
    put(tmp_path, "en", 3)
    n = inventory(tmp_path)["en"]
    assert status(n) == "tentative"
    assert label("en", n) == "Voice: tentative profile (3 en samples)"
    assert [status(i) for i in (4, 5, 7, 8)] == ["tentative", "provisional", "provisional", "reliable"]


def test_languages_counted_separately(tmp_path):
    put(tmp_path, "en", 3)
    put(tmp_path, "uk", 2)
    assert inventory(tmp_path) == {"en": 3, "uk": 2}


def test_short_file_not_counted(tmp_path):
    put(tmp_path, "en", 2)
    (tmp_path / "voice" / "samples" / "en" / "short.txt").write_text("too short", encoding="utf-8")
    assert inventory(tmp_path)["en"] == 2


def test_leak_eight_word_run_detected():
    sample = "I led the QA team through two launches and one big migration last year"
    profile = "Habit: opens with led the QA team through two launches and one big."
    assert leaks(profile, [sample])


def test_leak_email_detected():
    assert leaks("Contact me at someone@example.com", [])


def test_clean_profile_no_leaks():
    assert leaks("Short sentences. Prefers active verbs.", ["Completely different sample text here for the check"]) == []


def test_cli_status_empty_folder(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "status", "--data-dir", str(tmp_path)],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0 and json.loads(r.stdout) == {}


def test_cli_check_reports_leak_exit_1(tmp_path):
    put(tmp_path, "en", 1)
    (tmp_path / "voice" / "profile-en.md").write_text("mail me: a@b.co", encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), "check", "--lang", "en", "--data-dir", str(tmp_path)],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "a@b.co" in r.stdout


def test_profile_confidence_lowers_status_never_raises(tmp_path):
    from hunter.voice import effective_status, label, profile_cap
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "profile-uk.md").write_text("# p\n- Confidence: tentative; 10 uk samples\n", encoding="utf-8")
    cap = profile_cap(tmp_path, "uk")
    assert cap == "tentative" and effective_status(10, cap) == "tentative"
    assert effective_status(3, "reliable") == "tentative"
    assert "tentative" in label("uk", 10, cap)
    assert profile_cap(tmp_path, "en") is None


def test_borrowed_profile_label(tmp_path):
    from hunter.voice import label, profile_cap
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "profile-en.md").write_text("- Confidence: tentative; borrowed from the uk profile; 1 en sample\n", encoding="utf-8")
    cap = profile_cap(tmp_path, "en")
    assert cap == "borrowed" and "borrowed" in label("en", 1, cap)

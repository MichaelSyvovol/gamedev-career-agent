import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter.scoring import DEFAULT_WEIGHTS

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "setup_profile.py"
ANSWERS = {"country": "Ukraine", "skills": ["Unity", "Python"], "target_roles": ["Head of QA"],
           "relocation": False, "min_salary_usd_month": 3000}


def setup(tmp_path, answers, *flags):
    f = tmp_path / "answers.json"
    f.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    data = tmp_path / "дані data"
    cp = subprocess.run([sys.executable, str(SCRIPT), "--answers", str(f), "--data-dir", str(data), *flags],
                        capture_output=True, text=True, encoding="utf-8")
    return cp, data


def test_setup_requires_confirm(tmp_path):
    cp, data = setup(tmp_path, ANSWERS)
    assert cp.returncode == 2
    assert not data.exists() or not list(data.iterdir())


def test_setup_writes_files_with_confirm(tmp_path):
    cp, data = setup(tmp_path, ANSWERS, "--confirm")
    assert cp.returncode == 0, cp.stderr
    prof = json.loads((data / "profile.json").read_text(encoding="utf-8"))
    assert prof["country"] == "Ukraine" and prof["skills"] == ["Unity", "Python"]
    assert prof["excluded_companies"] == []
    assert json.loads((data / "scoring.json").read_text(encoding="utf-8"))["weights"] == DEFAULT_WEIGHTS
    assert (data / "preferences.json").exists()


def test_setup_lists_unset(tmp_path):
    cp, _ = setup(tmp_path, ANSWERS)
    lines = {l.split(":")[0].strip(): l for l in cp.stdout.splitlines() if ":" in l}
    assert lines["excluded_companies"].endswith("unset")
    assert lines["critical_requirements"].endswith("unset")
    assert not lines["country"].endswith("unset")


@pytest.mark.parametrize("key", ["password", "API_TOKEN", "client_Secret", "openai_api_key", "apiKey"])
def test_setup_never_accepts_secret_keys(tmp_path, key):
    for answers in ({**ANSWERS, key: "x"}, {**ANSWERS, "preferences": {key: "x"}}):
        cp, data = setup(tmp_path, answers, "--confirm")
        assert cp.returncode == 1
        assert "secret" in cp.stderr.lower()
        assert not data.exists() or not list(data.iterdir())


def test_setup_rejects_bad_answers(tmp_path):
    for bad in ({"skills": ["Unity"]}, {**ANSWERS, "relocation": "yes"}, {**ANSWERS, "skills": "Unity"},
                {**ANSWERS, "unknown_key": 1}, {**ANSWERS, "min_salary_usd_month": True}):
        cp, data = setup(tmp_path, bad, "--confirm")
        assert cp.returncode == 1, bad
        assert not data.exists() or not list(data.iterdir())


def test_setup_accepts_cv_path_and_stores_it_in_profile_only(tmp_path):
    cv = tmp_path / "private" / "cv.md"
    cv.parent.mkdir()
    cv.write_text("invented cv", encoding="utf-8")
    cp, data = setup(tmp_path, {**ANSWERS, "cv_path": str(cv)}, "--confirm")
    assert cp.returncode == 0, cp.stderr
    assert json.loads((data / "profile.json").read_text(encoding="utf-8"))["cv_path"] == str(cv)
    assert not (data / "cv.md").exists() and "cv_path" not in (data / "preferences.json").read_text(encoding="utf-8")


def test_setup_cv_path_unset_by_default_and_must_be_a_file_outside_the_repo(tmp_path):
    cp, data = setup(tmp_path, ANSWERS, "--confirm")
    assert json.loads((data / "profile.json").read_text(encoding="utf-8"))["cv_path"] is None
    repo_file = Path(SCRIPT).resolve().parent.parent / "README.md"
    for bad in (str(tmp_path / "missing.md"), str(repo_file), "", 5, str(tmp_path)):
        cp, _ = setup(tmp_path, {**ANSWERS, "cv_path": bad})
        assert cp.returncode == 1, bad


def test_setup_scoring_comes_from_the_gamedev_preset(tmp_path):
    preset = json.loads((SCRIPT.parent.parent / "presets" / "gamedev" / "scoring.json").read_text(encoding="utf-8"))
    assert preset["weights"] == DEFAULT_WEIGHTS and preset["min_known_share"] == 0.7
    assert preset["bands"] == {"priority": 90, "prepare": 80, "check": 70, "reserve": 60, "reject": 0}
    cp, data = setup(tmp_path, ANSWERS, "--confirm")
    written = json.loads((data / "scoring.json").read_text(encoding="utf-8"))
    assert written == {"weights": preset["weights"], "min_known_share": preset["min_known_share"]}


def test_validate_watchlist_and_communities(tmp_path):
    good = {**ANSWERS, "watchlist": [{"name": "Acme Games", "url": "https://acme.example/careers"}, {"name": "Beta"}],
            "community_sources": {"telegram": ["https://t.me/gamedev_jobs", "@gamedevjobs", "t.me/some_chan"],
                                  "facebook": ["https://www.facebook.com/groups/gamedevua"]}}
    cp, data = setup(tmp_path, good, "--confirm")
    assert cp.returncode == 0, cp.stderr
    prof = json.loads((data / "profile.json").read_text(encoding="utf-8"))
    assert prof["community_sources"]["telegram"][1] == "@gamedevjobs" and "watchlist" in cp.stdout
    for bad in ({"watchlist": [{"url": "https://a.example"}]}, {"watchlist": [{"name": "A", "url": "http://a.example"}]},
                {"watchlist": "Acme"}, {"community_sources": {"telegram": ["https://evil.example/x"]}},
                {"community_sources": {"facebook": ["https://facebook.com/someone"]}},
                {"community_sources": {"discord": []}}, {"community_sources": {"telegram": "@abcde"}}):
        cp, d2 = setup(tmp_path, {**ANSWERS, **bad}, "--confirm")
        assert cp.returncode == 1, bad


def test_community_links_are_stored_stripped(tmp_path):
    cp, data = setup(tmp_path, {**ANSWERS, "community_sources": {"telegram": ["  @gamedevjobs "]}}, "--confirm")
    assert json.loads((data / "profile.json").read_text(encoding="utf-8"))["community_sources"]["telegram"] == ["@gamedevjobs"]


def test_validate_cv_template_kinds(tmp_path):
    import setup_profile
    docx = tmp_path / "cv.docx"
    docx.write_bytes(b"x")
    inside = SCRIPT.parent.parent / "README.md"
    assert setup_profile.validate({**ANSWERS, "cv_template": {"kind": "gdoc", "file_id": "abc123"}}) == []
    assert setup_profile.validate({**ANSWERS, "cv_template": {"kind": "docx", "path": str(docx)}}) == []
    for bad in ({"kind": "gdoc"}, {"kind": "gdoc", "file_id": " "}, {"kind": "docx", "path": str(tmp_path / "no.docx")},
                {"kind": "docx", "path": str(inside)}, {"kind": "docx", "path": str(tmp_path)},
                {"kind": "zip"}, "x", {"kind": "gdoc", "file_id": "a", "x": 1}):
        assert setup_profile.validate({**ANSWERS, "cv_template": bad}), bad
    txt = tmp_path / "cv.txt"
    txt.write_text("x", encoding="utf-8")
    assert setup_profile.validate({**ANSWERS, "cv_template": {"kind": "docx", "path": str(txt)}})


def test_setup_stores_cv_template_in_profile(tmp_path):
    cp, data = setup(tmp_path, {**ANSWERS, "cv_template": {"kind": "gdoc", "file_id": "abc123"}}, "--confirm")
    assert cp.returncode == 0, cp.stderr
    assert json.loads((data / "profile.json").read_text(encoding="utf-8"))["cv_template"] == {"kind": "gdoc", "file_id": "abc123"}


def test_rerun_without_cv_template_keeps_the_existing_one(tmp_path):
    tpl = {"kind": "gdoc", "file_id": "abc123"}
    setup(tmp_path, {**ANSWERS, "cv_template": tpl}, "--confirm")
    cp, data = setup(tmp_path, ANSWERS, "--confirm")
    assert cp.returncode == 0, cp.stderr
    assert json.loads((data / "profile.json").read_text(encoding="utf-8"))["cv_template"] == tpl

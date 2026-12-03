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

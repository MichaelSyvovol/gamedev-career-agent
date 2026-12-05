import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import accounts

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def test_record_and_load(tmp_path):
    accounts.record(tmp_path, "Outscal", True, False, None)
    accounts.record(tmp_path, "outscal", True, True, "https://outscal.com/u/mike")
    accounts.record(tmp_path, "Work With Indies", False, False, None)
    rows = accounts.load(tmp_path)
    assert [r["site"] for r in rows] == ["outscal", "work-with-indies"]
    r = rows[0]
    assert set(r) == {"site", "registered", "profile_filled", "date", "profile_url"}
    assert r["profile_filled"] is True and r["profile_url"] == "https://outscal.com/u/mike"
    assert list(tmp_path.glob("*.tmp")) == []


def test_load_missing_or_corrupt(tmp_path):
    assert accounts.load(tmp_path) == []
    (tmp_path / "accounts.json").write_text("{nope", encoding="utf-8")
    assert accounts.load(tmp_path) == []


def test_rejects_secret_fields(tmp_path):
    for key in ("password", "passwd", "token", "client_secret", "otp", "code", "api_key", "apiKey"):
        with pytest.raises(ValueError):
            accounts.record(tmp_path, "outscal", True, False, None, **{key: "x"})
    for url in ("https://hitmarker.net/u?token=abc", "http://hitmarker.net/u", "https://user:pw@hitmarker.net/u",
                "123456", "javascript:alert(1)", "https://evil.test/u", "https://hitmarker.net.evil.test/u",
                "https://a1B2c3D4e5F6g7H8i9J0k1L2.evil.test/u", "https://nothitmarker.net/u"):
        with pytest.raises(ValueError):
            accounts.record(tmp_path, "hitmarker", True, False, url)
    for site in ("482913", "", "a1B2c3D4e5F6g7H8i9J0k1L2m3N4", "djinni", "linkedin", "hunter2"):
        with pytest.raises(ValueError):
            accounts.record(tmp_path, site, True, False, None)
    with pytest.raises(ValueError):
        accounts.record(tmp_path, "outscal", "yes", False, None)
    assert not (tmp_path / "accounts.json").exists()


def test_cli(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPTS / "accounts.py"), "--root", str(tmp_path), "record", "--site", "Hitmarker",
                        "--registered", "--profile-url", "https://hitmarker.net/p/mike"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([sys.executable, str(SCRIPTS / "accounts.py"), "--root", str(tmp_path), "list"], capture_output=True, text=True)
    assert json.loads(r.stdout.splitlines()[0])["site"] == "hitmarker"
    r = subprocess.run([sys.executable, str(SCRIPTS / "accounts.py"), "--root", str(tmp_path), "list", "--json"], capture_output=True, text=True)
    assert [x["site"] for x in json.loads(r.stdout)] == ["hitmarker"]
    r = subprocess.run([sys.executable, str(SCRIPTS / "accounts.py"), "--root", str(tmp_path), "record", "--site", "hitmarker",
                        "--profile-url", "https://x.test/?code=1"], capture_output=True, text=True)
    assert r.returncode == 1


def test_profile_url_positive(tmp_path):
    for site, url in (("hitmarker", "https://hitmarker.net/p/1234567"),
                      ("hitmarker", "https://hitmarker.net/u/mike-senior-game-designer"),
                      ("hitmarker", "https://www.hitmarker.net/u/mike"),
                      ("gamedev-dou", "https://gamedev.dou.ua/u/mike")):
        accounts.record(tmp_path, site, True, True, url)
    assert len(accounts.load(tmp_path)) == 2


def test_allow_list(tmp_path):
    for name in accounts.ALLOWED:
        accounts.record(tmp_path, name, True, False, None)
    assert len(accounts.load(tmp_path)) == 7
    accounts.record(tmp_path, "work-with-indies", True, True, "https://www.workwithindies.com/u/mike")


ROOT = Path(__file__).resolve().parent.parent


def test_safety_phrases_in_agent_and_skill():
    for f in ("agents/account-assistant.md", "skills/accounts/SKILL.md"):
        t = (ROOT / f).read_text(encoding="utf-8").lower()
        for phrase in ("password", "captcha", "terms", "create", "stops before" if "skills" in f else "stop before",
                       "one yes covers one site" if "skills" in f else "one site only", "linkedin", "untrusted"):
            assert phrase in t, (f, phrase)
    assert "disallowedTools:" in (ROOT / "agents/account-assistant.md").read_text(encoding="utf-8")

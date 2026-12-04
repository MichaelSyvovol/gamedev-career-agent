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
    for url in ("https://x.test/u?token=abc", "https://x.test/u/a1B2c3D4e5F6g7H8i9J0k1L2", "http://x.test/u",
                "https://user:pw@x.test/u", "123456", "javascript:alert(1)"):
        with pytest.raises(ValueError):
            accounts.record(tmp_path, "outscal", True, False, url)
    for site in ("482913", "", "a1B2c3D4e5F6g7H8i9J0k1L2m3N4"):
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
    r = subprocess.run([sys.executable, str(SCRIPTS / "accounts.py"), "--root", str(tmp_path), "record", "--site", "hitmarker",
                        "--profile-url", "https://x.test/?code=1"], capture_output=True, text=True)
    assert r.returncode == 1

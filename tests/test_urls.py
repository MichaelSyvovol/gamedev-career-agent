import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from hunter.urls import public_https


@pytest.mark.parametrize("u", ["https://example.com/x", "https://jobs.studio.co.uk/a?b=1"])
def test_public_ok(u):
    assert public_https(u)


@pytest.mark.parametrize("u", [
    "http://example.com", "https://127.0.0.1/", "https://[::1]/", "https://10.0.0.1/x", "https://localhost/",
    "https://a.localhost/", "https://printer.local/", "https://db.internal/", "https://trusted.example@evil.example/",
    "https://user:pw@example.com/", "https://intranet/", "https://example.com:bad/", "", None, 5, "javascript:alert(1)"])
def test_public_rejected(u):
    assert not public_https(u)


CASES = json.loads((Path(__file__).parent / "fixtures" / "url_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("url,want", CASES)
def test_shared_cases_python(url, want):
    assert public_https(url) is want


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_shared_cases_match_board_js():
    page = (Path(__file__).parents[1] / "skills" / "board" / "assets" / "board.html").read_text(encoding="utf-8")
    src = re.search(r"const safeUrl=.*?return u\.trim\(\)\};", page, re.S).group(0)
    code = src + "\nconst c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(c.map(([u])=>safeUrl(u)!==null)))"
    out = subprocess.run(["node", "-e", code], input=json.dumps(CASES), capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [want for _, want in CASES]

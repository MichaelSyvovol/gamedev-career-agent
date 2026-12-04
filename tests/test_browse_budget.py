import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "browse_budget.py"


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args, "--data-dir", str(root)], capture_output=True, text=True, input="")


def optin(root, site="example.com"):
    (root / "browse-optin.json").write_text(json.dumps({"sites": {site: {"owner_accepted_terms_risk": True}}}), encoding="utf-8")


def test_check_refuses_site_without_owner_optin(tmp_path):
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 2 and "not opted in" in r.stderr


def test_optin_needs_a_terminal(tmp_path):
    r = run(tmp_path, "optin", "--site", "example.com")
    assert r.returncode == 2 and not (tmp_path / "browse-optin.json").exists()


def test_yes_flag_does_not_bypass_the_terminal_check(tmp_path):
    r = run(tmp_path, "optin", "--site", "example.com", "--yes")
    assert r.returncode == 2 and not (tmp_path / "browse-optin.json").exists()


def test_check_waits_between_loads_and_counts(tmp_path):
    optin(tmp_path)
    assert run(tmp_path, "check", "--site", "example.com").returncode == 0
    run(tmp_path, "record", "--site", "example.com")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 0 and "wait" in r.stdout


def test_block_starts_a_cooldown(tmp_path):
    optin(tmp_path)
    run(tmp_path, "record", "--site", "example.com", "--status", "blocked")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 3 and "cooldown" in r.stderr


def test_daily_cap(tmp_path):
    optin(tmp_path)
    import time
    now = time.time()
    (tmp_path / "browse-log.jsonl").write_text("\n".join(json.dumps({"t": now - 1000 - i, "site": "example.com", "status": "ok"}) for i in range(40)), encoding="utf-8")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 3 and "cap" in r.stderr

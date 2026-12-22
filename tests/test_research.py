import json
import subprocess
import sys
from pathlib import Path

from hunter.research import legitimacy, summarise

O = {"market": "UA", "currency": "USD", "period": "month", "kind": "survey", "source": "dou", "gross": "gross"}


def test_median_and_thin_flag():
    r = summarise([{**O, "min": 3000, "max": 4000}, {**O, "min": 4000, "max": 5000}])
    row = r["rows"][0]
    assert row["median_mid"] == 4000 and row["n"] == 2 and row["thin"] is True


def test_currencies_and_periods_never_mixed():
    r = summarise([{**O, "min": 1, "max": 2}, {**O, "currency": "EUR", "min": 1, "max": 2}, {**O, "period": "year", "min": 1, "max": 2}])
    assert len(r["rows"]) == 3


def test_invalid_observations_dropped_with_reason():
    r = summarise([{**O, "min": 5, "max": 1}, {"market": "UA"}, "x"])
    assert r["rows"] == [] and len(r["dropped"]) == 3


def test_legitimacy_red_flag_wins_and_tiers():
    assert legitimacy(["asks_for_payment", "company_site_found", "named_recruiter", "salary_stated", "dated_recent"])["tier"] == "red"
    assert legitimacy(["company_site_found", "named_recruiter", "salary_stated", "dated_recent"])["tier"] == "A"
    assert legitimacy(["salary_stated", "dated_recent"])["tier"] == "B"
    assert legitimacy([])["tier"] == "C"


def test_cli_writes_research_json_and_rejects_bad_id(tmp_path):
    script = Path(__file__).parents[1] / "scripts" / "research.py"
    f = tmp_path / "in.json"
    f.write_text(json.dumps({"observations": [{**O, "min": 1, "max": 2}], "signals": ["salary_stated"]}))
    ok = subprocess.run([sys.executable, str(script), "--data-dir", str(tmp_path), "--id", "j1", "--file", str(f)], capture_output=True, text=True)
    assert ok.returncode == 0 and (tmp_path / "jobs" / "j1" / "research.json").exists()
    bad = subprocess.run([sys.executable, str(script), "--data-dir", str(tmp_path), "--id", "../x", "--file", str(f)], capture_output=True, text=True)
    assert bad.returncode == 1


def test_nonfinite_salary_bounds_are_dropped():
    valid = {**O, "min": 100, "max": 200}
    result = summarise([valid, {**valid, "max": "1e999"}, {**valid, "min": "nan"}])
    assert result["rows"] == summarise([valid])["rows"]
    assert len(result["dropped"]) == 2
    assert "observation 1 dropped" in result["dropped"][0]
    json.dumps(result, allow_nan=False)

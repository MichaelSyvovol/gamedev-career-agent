import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import board, market, store, tracker
from hunter.models import Opportunity

FX = {"date": "2026-12-05", "usd_per_unit": {"USD": 1.0, "EUR": 1.1, "UAH": 0.025}, "hours_per_month": 160}
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "market.py"


def pt(med, n=1, lo=None, hi=None, cur="USD", per="month", level="senior", market_="ua", role="QA Lead", src="djinni"):
    return market.Point(role, level, market_, lo, hi, med, cur, per, src, "https://x.test/s", "2026-12-01", n)


def test_to_usd_month():
    assert market.to_usd_month(1000, "EUR", "month", FX) == pytest.approx(1100)
    assert market.to_usd_month(120000, "USD", "year", FX) == pytest.approx(10000)
    assert market.to_usd_month(10, "USD", "hour", FX) == pytest.approx(1600)
    with pytest.raises(ValueError):
        market.to_usd_month(1, "XXX", "month", FX)
    with pytest.raises(ValueError):
        market.to_usd_month(1, "USD", "decade", FX)


def test_build_matrix():
    m = market.build([pt(3000), pt(4000), pt(5000, cur="EUR"), pt(9000, level="lead")], FX)
    c = m["qa lead|senior|ua"]
    assert (c["median"], c["n"], c["low_confidence"]) == (4000, 3, False)
    assert c["p25"] == 3500 and c["p75"] == 4750
    assert c["sources"][0] == {"source": "djinni", "url": "https://x.test/s", "date": "2026-12-01", "n": 1}
    assert set(m) == {"qa lead|senior|ua", "qa lead|lead|ua"}
    assert market.build([], FX) == {}


def test_single_point_uses_own_range_and_low_sample_flag():
    c = market.build([pt(None, lo=2000, hi=3000, n=2)], FX)["qa lead|senior|ua"]
    assert (c["median"], c["p25"], c["p75"], c["n"], c["low_confidence"]) == (2500, 2000, 3000, 2, True)


def test_compare_card_range():
    cell = {"p25": 3000, "p75": 4000}
    assert market.compare((1000, 2000), cell) == "below"
    assert market.compare((3500, 5000), cell) == "within"
    assert market.compare((4500, 6000), cell) == "above"
    assert market.compare((4500, None), cell) == "above"
    assert market.compare(None, cell) == market.compare((1, 2), None) == market.compare((None, None), cell) == "unknown"


def test_add_validates_and_dedupes(tmp_path):
    raw = {"role": "QA Lead", "level": "Senior", "market": "ua", "low": None, "high": None, "median": 3000,
           "currency": "USD", "period": "month", "source": "dou", "url": None, "date": "2026-12-01", "n": 5}
    market.add(tmp_path, raw, FX)
    market.add(tmp_path, raw, FX)
    assert len(market.load(tmp_path)["points"]) == 1
    for bad in ({**raw, "currency": "XXX"}, {**raw, "n": 0}, {**raw, "median": None}, {**raw, "source": ""}):
        with pytest.raises(ValueError):
            market.add(tmp_path, bad, FX)


def test_cli_add_build_export(tmp_path):
    raw = {"role": "QA Lead", "level": "senior", "market": "ua", "low": 2000, "high": 3000, "median": None,
           "currency": "EUR", "period": "month", "source": "dou", "url": "https://dou.ua/x", "date": "2026-12-01", "n": 4}
    run = lambda *a: subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp_path), *a], capture_output=True, text=True)  # noqa: E731
    assert run("add", "--json", json.dumps(raw)).returncode == 0
    assert run("build").returncode == 0
    out = tmp_path / "m.json"
    assert run("export", "--out", str(out)).returncode == 0
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["cells"]["qa lead|senior|ua"]["n"] == 4 and d["currency"] == "USD"
    assert run("add", "--json", json.dumps({**raw, "currency": "XXX"})).returncode == 1


def test_card_salary_compare(tmp_path):
    o = Opportunity(id="a1", title="Senior QA Lead", company="Acme", source_url="https://x.test/a1", sources=["s"],
                    level="senior", salary_min=1000, salary_max=1500, salary_currency="USD", salary_period="month",
                    work_mode="remote", location_terms="EU")
    store.save(tmp_path, [o])
    tracker.upsert(tmp_path, o, "discovered")
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "unknown"  # no matrix yet
    for med in (3000, 3500, 4000):
        market.add(tmp_path, {"role": "QA Lead", "level": "senior", "market": "remote-eu", "low": None, "high": None,
                              "median": med, "currency": "USD", "period": "month", "source": "x", "url": None,
                              "date": "2026-12-01", "n": 1})
    market.rebuild(tmp_path)
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "below"

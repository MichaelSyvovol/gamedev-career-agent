import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import board, market, store, tracker
from hunter.models import Opportunity

FX = {"date": "2026-12-05", "usd_per_unit": {"USD": 1.0, "EUR": 1.1, "UAH": 0.025}, "hours_per_month": 160}
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "market.py"


def pt(med, n=1, lo=None, hi=None, cur="USD", per="month", level="senior", market_="ua", role="QA Lead", src="djinni",
       date="2026-12-01", basis="unknown"):
    return market.Point(role, level, market_, lo, hi, med, cur, per, src, "https://x.test/s", date, n, basis)


def test_to_usd_month():
    assert market.to_usd_month(1000, "EUR", "month", FX) == pytest.approx(1100)
    assert market.to_usd_month(120000, "USD", "year", FX) == pytest.approx(10000)
    assert market.to_usd_month(10, "USD", "hour", FX) == pytest.approx(1600)
    with pytest.raises(ValueError):
        market.to_usd_month(1, "XXX", "month", FX)
    with pytest.raises(ValueError):
        market.to_usd_month(1, "USD", "decade", FX)


def test_build_matrix():
    m = market.build([pt(3000, src="a"), pt(4000, src="b"), pt(5000, cur="EUR", src="c"), pt(9000, level="lead")], FX)
    c = m["qa lead|senior|ua"]
    assert (c["median"], c["n_samples"], c["low_confidence"]) == (4000, 3, False)
    assert c["p25"] == 3500 and c["p75"] == 4750 and c["range_low"] is None
    assert c["sources"][0] == {"source": "a", "url": "https://x.test/s", "date": "2026-12-01", "n": 1}
    assert set(m) == {"qa lead|senior|ua", "qa lead|lead|ua"}
    assert market.build([], FX) == {}


def test_same_source_counts_once_latest_wins():
    c = market.build([pt(1000, n=5, src="DOU", date="2026-01-01"), pt(2000, n=5, src="dou", date="2026-06-01")], FX)["qa lead|senior|ua"]
    assert (c["median"], len(c["sources"]), c["n_samples"], c["low_confidence"]) == (2000, 1, 5, True)  # one source


def test_single_source_range_no_percentiles():
    c = market.build([pt(None, lo=2000, hi=3000, n=9, src="dou")], FX)["qa lead|senior|ua"]
    assert (c["p25"], c["p75"], c["range_low"], c["range_high"], c["range_source"]) == (None, None, 2000, 3000, "dou")
    assert c["median"] == 2500 and c["low_confidence"] is True
    d = market.build([pt(3000, src="dou")], FX)["qa lead|senior|ua"]  # median only: a dot, no range
    assert d["range_low"] is None and d["p25"] is None


def test_low_sample_flag_two_sources():
    c = market.build([pt(3000, src="a"), pt(4000, src="b")], FX)["qa lead|senior|ua"]
    assert (c["n_samples"], c["low_confidence"]) == (2, True)


def test_basis_in_cell():
    c = market.build([pt(3000, src="a", basis="gross"), pt(4000, src="b", basis="net")], FX)["qa lead|senior|ua"]
    assert c["basis"] == "mixed"
    assert market.build([pt(3000, src="a", basis="net")], FX)["qa lead|senior|ua"]["basis"] == "net"


def test_compare_card_range():
    cell = {"p25": 3000, "p75": 4000, "low_confidence": False, "basis": "unknown"}
    assert market.compare((1000, 2000), cell) == "below"
    assert market.compare((3500, 5000), cell) == "within"
    assert market.compare((4500, 6000), cell) == "above"
    assert market.compare((4500, None), cell) == "above"
    assert market.compare((3500, 3600), {**cell, "low_confidence": True}) == "unknown"  # thin data: no claim
    assert market.compare((3500, 3600), {**cell, "p25": None, "p75": None}) == "unknown"
    assert market.compare((3500, 3600), {**cell, "basis": "net"}, "gross") == "basis_differs"
    assert market.compare((3500, 3600), {**cell, "basis": "net"}, "net") == "within"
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
    assert d["cells"]["qa lead|senior|ua"]["n_samples"] == 4 and d["currency"] == "USD"
    assert run("add", "--json", json.dumps({**raw, "currency": "XXX"})).returncode == 1
    f = tmp_path / "p.json"
    f.write_text(json.dumps({**raw, "source": "DOU (report), 2026"}), encoding="utf-8")
    assert run("add", "--file", str(f)).returncode == 0
    assert run("add", "--file", str(tmp_path / "missing.json")).returncode == 1


M = market.build([pt(m, src=f"s{m}", role=r, level=lv, market_=mk) for r in ("QA", "QA Lead", "Art") for lv in ("junior", "senior")
                 for mk in ("ua", "remote-eu", "remote-us") for m in (3000, 3500, 4000)], FX)


def cell(title, level=None, loc="", mode="remote"):
    return market.card_cell(M, title, level, loc, mode)


def test_card_cell_matches_whole_words():
    assert cell("Senior QA Lead", None, "EU")["role"] == "QA Lead"  # longest role wins, level from the rest
    assert cell("Senior QA Engineer", None, "Europe")["role"] == "QA"
    assert cell("Senior Quality Assurance", None, "EU") is None
    assert cell("Senior Smart Contract Dev", None, "EU") is None  # "art" inside "Smart"
    assert cell("Internal QA", None, "EU") is None  # "intern" is not "Internal"; no level at all
    assert cell("Leading QA", None, "EU") is None
    assert cell("Intern QA", None, "EU")["level"] == "junior"
    assert cell("QA", "senior", "EU")["level"] == "senior"
    assert cell("Senior Junior QA", None, "EU") is None  # two levels: unknown
    tie = market.build([pt(3000, role="Art", src="a"), pt(3000, role="QA", src="b")], FX)
    assert market.card_cell(tie, "Art QA Senior", None, "EU", "remote") is None  # equal-length roles


def test_card_cell_market_only_when_clear():
    assert cell("Senior QA", loc="EU")["market"] == "remote-eu"
    assert cell("Senior QA", loc="Ukraine")["market"] == "remote-eu"
    assert cell("Senior QA", loc="Kyiv, Ukraine", mode="hybrid")["market"] == "ua"
    assert cell("Senior QA", loc="USA")["market"] == "remote-us"
    assert cell("Senior QA", loc="") is None
    assert cell("Senior QA", loc="Berlin", mode="onsite") is None
    assert cell("Senior QA", loc="Worldwide") is None
    assert cell("Senior QA", loc="US or EU") is None


def _posting(tmp_path, **kw):
    o = Opportunity(id="a1", title="Senior QA Lead", company="Acme", source_url="https://x.test/a1", sources=["s"],
                    level="senior", salary_min=1000, salary_max=1500, salary_currency="USD", salary_period="month",
                    work_mode="remote", location_terms="EU", **kw)
    store.save(tmp_path, [o])
    tracker.upsert(tmp_path, o, "discovered")


def _market(tmp_path, sources):
    for i, med in enumerate(sources):
        market.add(tmp_path, {"role": "QA Lead", "level": "senior", "market": "remote-eu", "low": None, "high": None,
                              "median": med, "currency": "USD", "period": "month", "source": f"src{i}", "url": None,
                              "date": "2026-12-01", "n": 1})
    market.rebuild(tmp_path)


def test_card_salary_compare(tmp_path):
    _posting(tmp_path)
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "unknown"  # no matrix yet
    _market(tmp_path, (3000, 3500, 4000))
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "below"


def test_card_thin_cell_is_unknown(tmp_path):
    _posting(tmp_path)
    _market(tmp_path, (3000, 3500))  # two sources, n=2: low confidence
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "unknown"


def test_card_without_period_is_unknown(tmp_path):
    _posting(tmp_path)
    _market(tmp_path, (3000, 3500, 4000))
    o = store.load_posting(tmp_path, "a1")
    o.salary_period = None
    store.save(tmp_path, [o])
    assert board.build_cards(tmp_path)[0]["salary_compare"] == "unknown"


def test_point_rejects_non_finite_or_non_numeric_values(tmp_path):
    raw = {"role": "QA Lead", "level": "senior", "market": "ua", "low": None, "high": None, "median": 3000,
           "currency": "USD", "period": "month", "source": "dou", "url": None, "date": "2026-12-01", "n": 5}
    for field, bad in (("median", float("nan")), ("median", float("inf")), ("median", "3000"), ("median", True),
                       ("low", "x"), ("high", [1])):
        with pytest.raises(ValueError):
            market.add(tmp_path, {**raw, field: bad}, FX)
    assert market.load(tmp_path)["points"] == []


def test_save_is_atomic_and_leaves_no_temp(tmp_path):
    market.save(tmp_path, {"points": [], "matrix": {}})
    market.save(tmp_path, {"points": [1], "matrix": {}})
    assert [p.name for p in (tmp_path / "market").iterdir()] == ["salaries.json"]

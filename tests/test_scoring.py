import pytest

from hunter.scoring import DEFAULT_WEIGHTS, score

KEYS = list(DEFAULT_WEIGHTS)


def all_of(v):
    return {k: v for k in KEYS}


def test_all_ones_is_100_priority():
    r = score(all_of(1.0))
    assert (r.total, r.band, r.queue, r.known_share) == (100.0, "priority", "shortlist", 1.0)


def test_all_zero_is_0_reject():
    r = score(all_of(0.0))
    assert (r.total, r.band) == (0.0, "reject")


def test_weighted_sum_example():
    s = all_of(1.0) | {"level": 0.5, "experience": 1.0, "geography": 0.5, "salary": 0.0}
    r = score(s)
    assert (r.total, r.band) == (80.0, "prepare")


def test_unknown_salary_renormalises():
    r = score(all_of(1.0) | {"salary": None})
    assert r.total == 100.0
    assert r.known_share == 0.95
    assert r.breakdown["salary"] is None
    assert r.queue == "shortlist"


def test_known_share_below_70_caps_band_and_queues():
    s = all_of(1.0) | {"technical": None, "level": None}
    r = score(s)
    assert r.known_share == pytest.approx(0.55)
    assert r.total == 100.0
    assert r.band == "check"
    assert r.queue == "needs-verification"


def test_unknown_differs_from_zero():
    unknown = score(all_of(1.0) | {"salary": None}).total
    zero = score(all_of(1.0) | {"salary": 0.0}).total
    assert unknown > zero


@pytest.mark.parametrize(
    "total,band",
    [(90, "priority"), (89.9, "prepare"), (80, "prepare"), (79.9, "check"),
     (70, "check"), (69.9, "reserve"), (60, "reserve"), (59.9, "reject")],
)
def test_band_boundaries_90_80_70_60(total, band):
    assert score(all_of(total / 100)).band == band


def test_out_of_range_raises():
    with pytest.raises(ValueError):
        score(all_of(1.0) | {"ai": 1.1})
    with pytest.raises(ValueError):
        score(all_of(1.0) | {"ai": -0.1})
    with pytest.raises(ValueError):
        score(all_of(1.0) | {"bogus": 0.5})


def test_all_unknown_total_none_needs_verification():
    r = score(all_of(None))
    assert r.total is None
    assert r.known_share == 0.0
    assert r.queue == "needs-verification"

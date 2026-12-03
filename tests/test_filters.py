from hunter.filters import apply_filters
from hunter.models import Opportunity, Profile


def prof(**kw):
    d = dict(country="Ukraine", authorized_regions=["Ukraine", "EU"], relocation=False,
             min_salary_usd_month=3000, excluded_companies=["BadCorp"],
             critical_requirements=["Unreal Engine"], skills=["Unity", "C#"], target_roles=["Producer"])
    d.update(kw)
    return Profile(**d)


def opp(text, **kw):
    d = dict(id="1", title="Dev", company="GoodCo", source_url="http://x", text=text,
             location_terms="Worldwide", work_mode="remote")
    d.update(kw)
    return Opportunity(**d)


def test_skip_us_only_quotes_sentence():
    r = apply_filters(opp("Great team. Candidates must be located in the US. Apply now."), prof())
    assert r.verdict == "skip"
    assert "must be located in the US" in r.reasons[0].quote


def test_skip_excluded_company():
    r = apply_filters(opp("Remote worldwide role.", company="badcorp"), prof())
    assert r.verdict == "skip" and r.reasons[0].quote


def test_skip_salary_below_min_usd_month():
    r = apply_filters(opp("Remote worldwide. Salary: $1,500 - $2,000 per month.", salary_min=1500,
                          salary_max=2000, salary_currency="USD", salary_period="month"), prof())
    assert r.verdict == "skip"
    assert "2,000" in r.reasons[0].quote or "1,500" in r.reasons[0].quote


def test_verify_salary_unknown_currency():
    r = apply_filters(opp("Remote worldwide. Pay 500 per month.", salary_min=500, salary_max=500,
                          salary_currency="UAH", salary_period="month"), prof())
    assert r.verdict == "verify"


def test_verify_when_posting_silent_on_geography():
    r = apply_filters(opp("We build fun games.", location_terms="", work_mode="unknown"), prof())
    assert r.verdict == "verify"


def test_pass_remote_worldwide():
    r = apply_filters(opp("Fully remote, hiring worldwide."), prof())
    assert r.verdict == "pass" and r.reasons == []


def test_skip_requires_relocation():
    r = apply_filters(opp("Relocation is required to our Austin office.", work_mode="onsite"), prof())
    assert r.verdict == "skip" and "Relocation is required" in r.reasons[0].quote


def test_critical_requirement_missing_skips_with_quote_and_skill_gap():
    r = apply_filters(opp("Remote worldwide. You have 3 years of Unreal Engine experience."), prof())
    assert r.verdict == "skip"
    assert r.reasons[0].rule == "skill_gap" and "Unreal Engine" in r.reasons[0].quote


def test_empty_text_returns_verify_not_crash():
    r = apply_filters(opp("", location_terms="", work_mode="unknown"), prof())
    assert r.verdict == "verify"


def test_ukrainian_posting_us_only():
    r = apply_filters(opp("Вакансія. Лише для резидентів США.", language="uk"), prof())
    assert r.verdict == "skip" and "Лише для резидентів США" in r.reasons[0].quote

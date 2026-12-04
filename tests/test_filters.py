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


def test_contact_us_only_is_not_a_country():
    r = apply_filters(opp("Contact us only via the form. Remote worldwide."), prof())
    assert r.verdict == "pass"


def test_ukraine_or_eu_only_passes_for_ukrainian_profile():
    r = apply_filters(opp("Ukraine or EU only."), prof())
    assert r.verdict == "pass"


def test_canada_or_us_only_skips_for_ukrainian_profile():
    r = apply_filters(opp("Canada or US only."), prof())
    assert r.verdict == "skip" and r.reasons[0].rule == "geo_excluded"


def test_dotted_us_residents_only_skips():
    r = apply_filters(opp("Remote worldwide. U.S. residents only."), prof())
    assert r.verdict == "skip" and "U.S. residents only" in r.reasons[0].quote


def test_abbreviations_do_not_split_sentences():
    r = apply_filters(opp("Remote worldwide. Acme Inc. says: must be located in the U.S. e.g. Austin."), prof())
    assert r.verdict == "skip" and r.reasons[0].quote.startswith("Acme Inc. says")


def test_negated_requirement_is_not_a_skip():
    for t in ("Unreal Engine is not required.", "No Unreal Engine experience needed.",
              "You can join without Unreal Engine."):
        r = apply_filters(opp("Remote worldwide. " + t), prof())
        assert r.verdict == "verify", t
        assert r.reasons[0].rule == "skill_gap"


def test_skill_gap_skip_cites_profile_fact():
    r = apply_filters(opp("Remote worldwide. You have 3 years of Unreal Engine experience."), prof())
    assert r.reasons[0].profile_fact == "profile skills do not include: unreal engine"


def test_eur_salary_is_not_compared_as_usd():
    r = apply_filters(opp("Remote worldwide. Salary: EUR 2,000 per month.", salary_min=2000, salary_max=2000,
                          salary_currency="EUR", salary_period="month"), prof())
    assert r.verdict == "verify" and r.reasons[0].rule == "salary_unverifiable"


def test_already_applied_posting_is_skipped():
    from hunter.filters import apply_filters
    from hunter.models import Opportunity
    o = Opportunity(id="x", title="QA Lead", company="Acme", source_url="u", text="Remote QA Lead.", applied=True)
    r = apply_filters(o, prof())
    assert r.verdict == "skip" and [x.rule for x in r.reasons] == ["already_applied"]

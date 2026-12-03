from hunter.dedupe import dedupe, normalize_company, normalize_url
from hunter.models import Opportunity


def opp(title="Unity Developer", company="Acme", url="https://acme.com/jobs/1", text="", sources=None):
    return Opportunity(id="x", title=title, company=company, source_url=url, text=text, sources=sources or [])


def test_normalize_url_variants_equal():
    a = normalize_url("http://www.Example.com/jobs/1/?utm_source=x&ref=y&gclid=z#top")
    b = normalize_url("https://example.com/jobs/1")
    assert a == b == "https://example.com/jobs/1"


def test_dedupe_merges_same_vacancy_two_sources():
    a = opp(text="short", sources=["djinni"])
    b = opp(url="http://www.acme.com/jobs/2", text="a much longer text", sources=["dou"])
    out = dedupe([a, b])
    assert len(out) == 1
    assert out[0].text == "a much longer text"
    assert out[0].sources == ["djinni", "dou"]


def test_dedupe_merges_across_hosts():
    a = opp(url="https://djinni.co/jobs/1", sources=["djinni"])
    b = opp(url="https://jobs.dou.ua/vacancies/9", sources=["dou"])
    out = dedupe([a, b])
    assert len(out) == 1 and out[0].sources == ["djinni", "dou"]


def test_dedupe_keeps_different_locations():
    a = opp()
    b = opp()
    b.location_terms = "Poland"
    assert len(dedupe([a, b])) == 2


def test_dedupe_keeps_different_titles():
    assert len(dedupe([opp(title="Unity Developer"), opp(title="Game Designer")])) == 2


def test_dedupe_same_title_different_company():
    assert len(dedupe([opp(company="Acme"), opp(company="Other")])) == 2


def test_dedupe_empty_list():
    assert dedupe([]) == []


def test_dedupe_idempotent():
    items = [opp(sources=["a"]), opp(text="longer", sources=["b"]), opp(title="Other")]
    once = dedupe(items)
    assert [o.to_dict() for o in dedupe(once)] == [o.to_dict() for o in once]


def test_normalize_company_ltd_suffix_and_case():
    assert normalize_company("Acme Games Ltd.") == normalize_company("ACME games")


def test_normalize_url_never_raises():
    assert normalize_url("  http://[bad/x ") == "http://[bad/x"
    assert normalize_url("") == ""


def test_blank_title_and_company_do_not_merge():
    a = opp(title="", company="", url="https://acme.com/jobs/1")
    b = opp(title="", company="", url="https://acme.com/jobs/2")
    assert len(dedupe([a, b])) == 2
    assert len(dedupe([a, opp(title="", company="", url="https://www.acme.com/jobs/1/")])) == 1


def test_blank_without_url_keys_on_id():
    a = Opportunity(id="1", title="", company="", source_url="")
    b = Opportunity(id="2", title="", company="", source_url="")
    assert len(dedupe([a, b])) == 2


def test_normalize_url_sorts_query_and_strips_default_ports():
    assert normalize_url("https://a.com:443/x?b=2&a=1") == normalize_url("http://a.com:80/x?a=1&b=2") == "https://a.com/x?a=1&b=2"


def test_normalize_company_keeps_coop_strips_trailing_suffix():
    assert normalize_company("Green Co-op") == "green co op"
    assert normalize_company("Acme Co.") == "acme"
    assert normalize_company("Acme Games Inc") == "acme games"

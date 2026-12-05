import json
from pathlib import Path

import pytest

from hunter import ats

FX = Path(__file__).parent / "fixtures" / "ats"


def load(name):
    return json.loads((FX / f"{name.replace('-eu', '')}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("url,expected", [
    ("https://boards.greenhouse.io/my-studio", ("greenhouse", "my-studio")),
    ("https://job-boards.greenhouse.io/examplegames/jobs/4001", ("greenhouse", "examplegames")),
    ("https://job-boards.eu.greenhouse.io/keensoftwarehouseas", ("greenhouse", "keensoftwarehouseas")),
    ("https://jobs.lever.co/example-studio/0a1b", ("lever", "example-studio")),
    ("https://jobs.ashbyhq.com/SecondDinner", ("ashby", "SecondDinner")),
    ("https://careers.smartrecruiters.com/Ubisoft2?page=1", ("smartrecruiters", "Ubisoft2")),
    ("https://jobs.smartrecruiters.com/Gameloft/123", ("smartrecruiters", "Gameloft")),
    ("https://apply.workable.com/homa-games/", ("workable", "homa-games")),
    ("https://jobs.eu.lever.co/innogames/?workplaceType=hybrid", ("lever-eu", "innogames")),
])
def test_detect_each_ats(url, expected):
    assert ats.detect_ats(url) == expected


@pytest.mark.parametrize("url", [
    "https://example.com/careers", "http://jobs.lever.co/x", "https://jobs.lever.co/", "not a url", "",
    "https://evil.com/jobs.lever.co/x", "https://jobs.lever.co.evil.com/x",
])
def test_detect_unknown_is_none(url):
    assert ats.detect_ats(url) is None


def test_api_url_each():
    assert ats.api_url("greenhouse", "a-b") == "https://boards-api.greenhouse.io/v1/boards/a-b/jobs?content=true"
    assert ats.api_url("lever", "a") == "https://api.lever.co/v0/postings/a?mode=json"
    assert ats.api_url("ashby", "a") == "https://api.ashbyhq.com/posting-api/job-board/a"
    assert ats.api_url("smartrecruiters", "a") == "https://api.smartrecruiters.com/v1/companies/a/postings"
    assert ats.api_url("workable", "a") == "https://apply.workable.com/api/v1/widget/accounts/a"
    assert ats.api_url("lever-eu", "a") == "https://api.eu.lever.co/v0/postings/a?mode=json"
    with pytest.raises(ValueError):
        ats.api_url("greenhouse", "../x")
    with pytest.raises(ValueError):
        ats.api_url("nope", "a")


@pytest.mark.parametrize("kind", ["greenhouse", "lever", "lever-eu", "ashby", "smartrecruiters", "workable"])
def test_parse_each_fixture(kind):
    jobs = ats.parse_jobs(kind, load(kind), company="Example")
    assert len(jobs) == 2
    for o in jobs:
        assert o.company and o.title and o.source_url.startswith("https://") and o.id.startswith(kind + "-")
    assert len({o.id for o in jobs}) == 2


def test_parse_details():
    g = ats.parse_jobs("greenhouse", load("greenhouse"), company="Example")[0]
    assert g.company == "Example Games" and g.location_terms == "Remote - Europe" and g.published.startswith("2026-11-20")
    assert "Build gameplay systems" in g.text and "<" not in g.text
    lv = ats.parse_jobs("lever", load("lever"), company="Example")
    assert lv[0].work_mode == "remote" and lv[0].location_terms == "Warsaw; Kyiv" and lv[0].published.startswith("2026-")
    assert lv[1].work_mode == "onsite"
    a = ats.parse_jobs("ashby", load("ashby"), company="Example")
    assert a[0].work_mode == "remote" and a[0].location_terms == "Germany - Remote; Poland - Remote" and "tools" in a[0].text
    assert a[1].work_mode == "onsite"
    s = ats.parse_jobs("smartrecruiters", load("smartrecruiters"), company="")
    assert s[0].company == "Example Studio GmbH" and s[0].work_mode == "remote" and s[0].location_terms == "Berlin, Germany"
    assert s[0].source_url == "https://jobs.smartrecruiters.com/ExampleStudioGmbH/743999867023681"
    w = ats.parse_jobs("workable", load("workable"), company="Example Games")
    assert w[0].work_mode == "remote" and w[0].location_terms == "Amsterdam, North Holland, Netherlands" and "Balance" in w[0].text
    assert w[1].work_mode == "unknown"


def test_parse_malformed_payloads():
    for kind in ("greenhouse", "lever", "ashby", "smartrecruiters", "workable"):
        for bad in (None, 5, "x", {}, [], {"jobs": "no"}, {"content": 3}):
            assert ats.parse_jobs(kind, bad, company="E") == []
    jobs = ats.parse_jobs("lever", [{"text": "No url"}, "junk", {"text": "Bad", "hostedUrl": "http://x/y", "id": "1"},
                                    {"id": "2", "text": "Ok", "hostedUrl": "https://jobs.lever.co/e/2"}], company="E")
    assert [o.title for o in jobs] == ["Ok"]
    assert ats.parse_jobs("lever", [{"id": "2", "text": "Ok", "hostedUrl": "https://jobs.lever.co/e/2"}], company="") == []
    with pytest.raises(ValueError):
        ats.parse_jobs("nope", [], company="E")


def test_lever_epoch_overflow_gives_no_date():
    j = [{"id": "1", "text": "T", "hostedUrl": "https://jobs.lever.co/e/1", "createdAt": 1e30}]
    assert ats.parse_jobs("lever", j, company="E")[0].published is None


def test_parse_jobs_drops_non_public_posting_urls():
    j = [{"id": str(i), "text": "T", "hostedUrl": u} for i, u in enumerate(
        ["https://127.0.0.1/x", "https://a@evil.example/x", "https://studio.example/jobs/1"])]
    assert [o.source_url for o in ats.parse_jobs("lever", j, company="E")] == ["https://studio.example/jobs/1"]

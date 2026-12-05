import json
from pathlib import Path

import pytest

from hunter.factcheck import (CvUnavailable, Problem, check_cv, check_message, content_hash,
                              load_cv_text, norm, numbers)
from hunter.models import Profile

FIX = Path(__file__).parent / "fixtures"
POSTING = "Senior QA Engineer at Fable Studio. We are building a co-op action game on Unity. Remote within Europe."
UK_POSTING = "Шукаємо QA інженера у студію «Нова гра». Ми робимо кооперативний екшен на Unity. Віддалена робота."


def profile(cv_path):
    return Profile(country="UA", authorized_regions=[], relocation=False, min_salary_usd_month=None,
                   excluded_companies=[], critical_requirements=[], skills=[], target_roles=[],
                   cv_path=cv_path)


def draft(name):
    return json.loads((FIX / "drafts" / name).read_text(encoding="utf-8"))


CV = (FIX / "cv" / "cv-sample.md").read_text(encoding="utf-8")


def test_load_cv_missing_key():
    with pytest.raises(CvUnavailable, match="cv_path"):
        load_cv_text(profile(None))


def test_load_cv_missing_file(tmp_path):
    with pytest.raises(CvUnavailable, match="not found"):
        load_cv_text(profile(str(tmp_path / "nope.md")))


@pytest.mark.parametrize("name", ["cv.pdf", "cv.docx"])
def test_load_cv_pdf_refused(tmp_path, name):
    f = tmp_path / name
    f.write_bytes(b"x")
    with pytest.raises(CvUnavailable, match="export a .txt or .md copy"):
        load_cv_text(profile(str(f)))


def test_load_cv_cyrillic_path(tmp_path):
    d = tmp_path / "Тест dir"
    d.mkdir()
    f = d / "резюме.txt"
    f.write_text("QA Lead, 7 років", encoding="utf-8")
    assert "7 років" in load_cv_text(profile(str(f)))


def test_cv_good_has_no_problems():
    assert check_cv(draft("cv-good.json"), CV) == []


def test_cv_item_without_source_blocks():
    d = draft("cv-good.json")
    d["sections"][0]["items"][0]["source"] = ""
    ps = check_cv(d, CV)
    assert len(ps) == 1 and ps[0].severity == "block" and "items[0]" in ps[0].place


def test_cv_source_not_verbatim_blocks():
    d = draft("cv-good.json")
    d["sections"][0]["items"][1]["source"] = "Led a team of 5 senior QA engineers."
    assert [p.problem for p in check_cv(d, CV)] and all(p.severity == "block" for p in check_cv(d, CV))


def test_cv_whitespace_and_quote_differences_still_verbatim():
    d = draft("cv-good.json")
    d["sections"][0]["items"][0]["source"] = "QA  Lead,\nNorthwind Games (2019–2026)"
    assert check_cv(d, CV) == []


def test_letter_good_has_no_problems():
    assert check_message(draft("letter-good.json"), CV, POSTING) == []
    assert check_message(draft("email-good.json"), CV, POSTING) == []


def test_letter_team_of_10_vs_cv_5_blocks():
    ps = check_message(draft("letter-inflated.json"), CV, POSTING)
    assert len(ps) == 1 and "10" in ps[0].problem and "sentences[3]" in ps[0].place


def test_letter_rounded_percent_blocks():
    d = draft("letter-good.json")
    d["sentences"][4]["text"] = "I built 1,200 automated tests and cut regression time by 50%."
    assert any("50" in p.problem for p in check_message(d, CV, POSTING))


def test_number_word_counts():
    assert numbers("a team of five") == {"5"} == numbers("team of 5")
    assert numbers("1,200 tests, 40% faster, 10k users, 2.5 years") == {"1200", "40", "10000", "2.5"}
    d = draft("letter-good.json")
    d["sentences"][3]["text"] = "As QA Lead I led a team of five QA engineers on a multiplayer mobile title."
    assert check_message(d, CV, POSTING) == []


def test_none_sentence_with_number_blocks():
    d = draft("letter-good.json")
    d["sentences"][6]["text"] = "I can talk in 2 days."
    assert len(check_message(d, CV, POSTING)) == 1


def test_posting_kind_quote_checked_against_posting():
    d = draft("letter-good.json")
    d["sentences"][1]["source_kind"] = "cv"
    assert any("sentences[1]" in p.place for p in check_message(d, CV, POSTING))
    d = draft("letter-good.json")
    d["sentences"][1]["source"] = "We are building a puzzle game."
    assert any("sentences[1]" in p.place for p in check_message(d, CV, POSTING))


def test_ukrainian_posting_quote_verbatim_ok():
    d = draft("letter-good.json")
    d["sentences"] = [{"text": "I saw that you make a co-op action game on Unity.", "source_kind": "posting",
                       "source": "Ми робимо кооперативний екшен на Unity."}]
    assert check_message(d, CV, UK_POSTING) == []


def test_subject_numbers_must_be_in_cv_or_posting():
    d = draft("email-good.json")
    d["subject"] = "QA with 12 years of experience"
    assert any("subject" in p.place for p in check_message(d, CV, POSTING))


@pytest.mark.parametrize("doc", [None, [], "x", {}, {"sections": "x"}, {"sections": [1]},
                                 {"sections": [{"heading": "H", "items": [None, {"text": 5}]}]},
                                 {"sentences": [1, {"text": "a", "source_kind": "bogus"}]}])
def test_malformed_doc_reports_not_raises(doc):
    for fn in (lambda: check_cv(doc, CV), lambda: check_message(doc, CV, POSTING)):
        ps = fn()
        assert ps and all(isinstance(p, Problem) for p in ps)


def test_content_hash_changes_with_bytes(tmp_path):
    f = tmp_path / "a.json"
    f.write_text("{}", encoding="utf-8")
    h = content_hash(f)
    assert len(h) == 64
    f.write_text("{ }", encoding="utf-8")
    assert content_hash(f) != h


def test_norm():
    assert norm("  “Hello”— World ") == '"hello"- world'


SOURCES = ("Built puzzle prototypes for Alpha Beta", "Gamma Delta level design since 2019")


def test_quote_straddling_two_sources_refused():
    doc = {"sections": [{"heading": "Experience", "items": [{"text": "Alpha Beta Gamma", "source": "Beta Gamma"}]}]}
    assert any("not verbatim" in p.problem for p in check_cv(doc, SOURCES))
    msg = {"sentences": [{"text": "Beta Gamma.", "source_kind": "cv", "source": "Beta Gamma"}]}
    assert any("not verbatim" in p.problem for p in check_message(msg, SOURCES, POSTING))


def test_quote_inside_either_source_passes():
    for src in ("Built puzzle prototypes", "level design since 2019"):
        doc = {"sections": [{"heading": "Experience", "items": [{"text": src, "source": src}]}]}
        assert check_cv(doc, SOURCES) == []
    msg = {"subject": "Designer since 2019", "sentences": [{"text": "Since 2019.", "source_kind": "cv", "source": "since 2019"}]}
    assert check_message(msg, SOURCES, POSTING) == []  # numbers are checked against the union

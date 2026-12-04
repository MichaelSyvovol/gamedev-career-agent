from hunter.drafts import check_shape, sentences

ROLE, CO = "Gameplay Programmer", "Acme Games"
OK = ("I am applying for the Gameplay Programmer role at Acme Games. "
      "I build combat systems in Unity. I shipped two mobile titles. "
      "My latest project was a co-op shooter. I would like to discuss the role. "
      "Please let me know a good time.")


def run(text, **kw):
    return check_shape(text, kw.pop("role", ROLE), kw.pop("company", CO),
                       kw.pop("title", "Gameplay Programmer"), **kw)


def levels(ps):
    return {(p.severity, p.place) for p in ps}


def test_six_sentences_pass():
    assert run(OK) == []


def test_four_sentences_block():
    t = " ".join(sentences(OK)[:4])
    assert ("block", "sentence_count") in levels(run(t))


def test_eight_sentences_block():
    assert ("block", "sentence_count") in levels(run(OK + " One more. Another one."))


def test_abbreviation_not_split():
    assert len(sentences("I use engines, e.g. Unity, daily. That is i.e. my job! Right?")) == 3


def test_missing_company_blocks():
    assert ("block", "company_missing") in levels(run(OK.replace("Acme Games", "the studio")))


def test_fan_phrase_blocks():
    assert ("block", "fan_phrase") in levels(run(OK + " I am a huge fan."))


def test_stock_phrase_blocks_case_insensitive():
    assert ("block", "stock_phrase") in levels(run(OK.replace("I build", "I am PASSIONATE. I build")))


def test_placeholder_blocks():
    assert ("block", "placeholder") in levels(run(OK + " [Name]"))


def test_translated_role_is_note_not_block():
    ps = run(OK.replace("Gameplay Programmer", "Head of QA"), role="Head of QA",
             title="Керівник відділу QA")
    assert levels(ps) == {("note", "role_translated")}


def test_ukrainian_stock_and_fan_phrases_blocked():
    from hunter.drafts import check_shape
    text = "Пишу щодо ролі QA Lead у Acme. Я командний гравець. Це компанія мрії. Маю 7 років досвіду. Можемо поговорити."
    codes = {p.place for p in check_shape(text, "QA Lead", "Acme", "QA Lead")}
    assert {"stock_phrase", "fan_phrase"} <= codes

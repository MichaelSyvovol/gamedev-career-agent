from hunter import render

CV = {"sections": [
    {"heading": "Experience", "items": [{"text": "Led a team of 5 on a mobile game", "source": "x"}]},
    {"heading": "Skills", "items": [{"text": "Unity, C#", "source": "y"}]},
]}


def cv_with(text, heading="Experience", extra=True):
    secs = [{"heading": heading, "items": [{"text": text, "source": "s"}]}]
    if extra:
        secs.append({"heading": "Skills", "items": [{"text": "C#", "source": "s"}]})
    return {"sections": secs}


def test_markdown_has_headings_and_bullets():
    md = render.to_markdown(CV)
    assert "## Experience" in md and "- Led a team of 5 on a mobile game" in md


def test_text_is_single_column_no_markup():
    t = render.to_text(CV)
    assert "EXPERIENCE" in t and "- Unity, C#" in t
    assert "## " not in t and "|" not in t and "\t" not in t


def test_html_escapes_injection():
    h = render.to_html(cv_with("<script>alert(1)</script>"), "CV")
    assert "<script" not in h and "&lt;script&gt;" in h


def test_html_has_no_external_resources():
    h = render.to_html(CV, "CV <x>")
    low = h.lower()
    assert "http" not in low and "<img" not in low and "<link" not in low and "<script" not in low
    assert "@page { size: A4 }" in h and "&lt;x&gt;" in h
    assert "display:none" not in low.replace(" ", "") and "#fff" not in low


def test_cyrillic_roundtrip_utf8():
    t = "Керував командою з 5 людей"
    for out in (render.to_markdown(cv_with(t)), render.to_text(cv_with(t)), render.to_html(cv_with(t), "Резюме")):
        assert t in out
        assert t in out.encode("utf-8").decode("utf-8")


def test_email_subject_first_line():
    msg = {"kind": "email", "subject": "Gameplay Programmer", "sentences": [
        {"text": "Hello."}, {"text": "I build games."}]}
    out = render.message_text(msg)
    assert out.splitlines()[0] == "Subject: Gameplay Programmer"
    assert "Hello. I build games." in out
    assert not render.message_text({"kind": "letter", "subject": None, "sentences": [{"text": "Hi."}]}).startswith("Subject")


def test_ats_warns_missing_skills_heading():
    w = render.ats_warnings(cv_with("a", extra=False))
    assert any("Skills" in x for x in w)
    assert any("Experience" in x for x in render.ats_warnings(cv_with("a", heading="Work")))
    assert render.ats_warnings(CV) == []


def test_ats_warns_emoji():
    assert any("emoji" in x.lower() for x in render.ats_warnings(cv_with("Shipped 🚀 game")))
    assert any("table" in x.lower() or "tab" in x.lower() for x in render.ats_warnings(cv_with("a | b")))
    assert any("300" in x for x in render.ats_warnings(cv_with("x" * 301)))

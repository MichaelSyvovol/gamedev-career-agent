import re
import zipfile

import pytest

import docx_fixtures as fx
from hunter import docx_template as dt


def cv_of(t, **changes):
    """cv dict mirroring the template; changes maps bullet id -> new text."""
    return {"sections": [
        {"heading": s["heading"],
         "blocks": [[{"id": b.id, "text": changes.get(b.id, b.text)} for b in block] for block in s["blocks"]]}
        for s in t.sections]}


def doc_xml(path):
    with zipfile.ZipFile(path) as z:
        return z.read("word/document.xml")


def test_read_sections_blocks(tmp_path):
    t = dt.read_template(fx.build(tmp_path / "t.docx"))
    assert [s["heading"] for s in t.sections] == ["Experience", "Skills"]
    first = t.sections[0]["blocks"][0]
    assert [b.id for b in first] == ["0.0.0", "0.0.1", "0.0.2"]
    assert first[0] == dt.Bullet("0.0.0", "Designed ten arena levels", True)
    assert [[b.id for b in blk] for blk in t.sections[0]["blocks"]][1] == ["0.1.0", "0.1.1"]
    assert [[b.text for b in blk] for blk in t.sections[1]["blocks"]] == [["Unreal Engine, Blueprints"]]
    all_text = [b.text for s in t.sections for blk in s["blocks"] for b in blk]
    assert "Senior Designer, Example Games, 2020-2024" not in all_text


def test_template_text_all_paragraphs_in_order(tmp_path):
    path = fx.build(tmp_path / "t.docx")
    lines = dt.template_text(dt.read_template(path), path).splitlines()
    assert lines[:4] == ["Alex Example, Level Designer", "Experience",
                         "Senior Designer, Example Games, 2020-2024", "Designed ten arena levels"]
    assert lines[-1] == "Unreal Engine, Blueprints"


def test_no_headings_refused(tmp_path):
    path = fx.build(tmp_path / "t.docx", [fx.fixed("Name"), fx.bullet("Did a thing")])
    with pytest.raises(ValueError, match="no headings found"):
        dt.read_template(path)


def test_reorder_within_block(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    t = dt.read_template(src)
    cv = cv_of(t)
    cv["sections"][0]["blocks"][0].reverse()
    assert dt.validate(t, cv) == []
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    out = dt.read_template(tmp_path / "out.docx")
    assert [b.text for b in out.sections[0]["blocks"][0]] == [
        "Wrote the level style guide", "Ran weekly playtests", "Designed ten arena levels"]
    assert [b.text for b in out.sections[0]["blocks"][1]] == ["Built puzzle prototypes", "Tuned enemy placement"]


def test_move_across_blocks_refused(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    t = dt.read_template(src)
    cv = cv_of(t)
    blocks = cv["sections"][0]["blocks"]
    blocks[1].append(blocks[0].pop())
    problems = dt.validate(t, cv)
    assert any("0.0.2" in p and "moved across blocks" in p for p in problems)
    with pytest.raises(ValueError, match="refused"):
        dt.write_tailored(src, cv, tmp_path / "out.docx")
    assert not (tmp_path / "out.docx").exists()


def test_add_or_remove_bullet_refused(tmp_path):
    t = dt.read_template(fx.build(tmp_path / "t.docx"))
    removed = cv_of(t)
    removed["sections"][0]["blocks"][0].pop()
    assert any("0.0.2" in p and "missing" in p for p in dt.validate(t, removed))
    added = cv_of(t)
    added["sections"][0]["blocks"][0].append({"id": "0.0.9", "text": "Invented extra"})
    assert any("0.0.9" in p and "unknown" in p for p in dt.validate(t, added))
    dup = cv_of(t)
    dup["sections"][0]["blocks"][0][1] = dict(dup["sections"][0]["blocks"][0][0])
    assert any("0.0.0" in p and "duplicate" in p for p in dt.validate(t, dup))


def test_heading_mismatch_and_bad_shape(tmp_path):
    t = dt.read_template(fx.build(tmp_path / "t.docx"))
    cv = cv_of(t)
    cv["sections"][1]["heading"] = "Tools"
    assert any("heading" in p for p in dt.validate(t, cv))
    assert dt.validate(t, {"sections": "x"}) != []
    assert dt.validate(t, []) != []
    bad = cv_of(t, **{"0.0.0": "line\nbreak"})
    assert any("0.0.0" in p for p in dt.validate(t, bad))


def test_text_replaced_keeps_first_run_props(tmp_path):
    body = [fx.heading("Experience"), fx.split_bullet("Shipped two ", "mobile titles"), fx.bullet("Other")]
    src = fx.build(tmp_path / "t.docx", body)
    t = dt.read_template(src)
    b = t.sections[0]["blocks"][0][0]
    assert b == dt.Bullet("0.0.0", "Shipped two mobile titles", True)
    new = " Shipped 2 titles & <3> patches"
    dt.write_tailored(src, cv_of(t, **{"0.0.0": new}), tmp_path / "out.docx")
    out = dt.read_template(tmp_path / "out.docx")
    assert out.sections[0]["blocks"][0][0].text == new
    p = re.search(rb"<w:p [^>]*>.*?</w:p>", doc_xml(tmp_path / "out.docx").split(b"Experience", 1)[1]).group(0)
    assert p.count(b"<w:r>") == 1
    assert fx.RPR.encode() in p
    assert b'xml:space="preserve"> Shipped 2 titles &amp; &lt;3&gt; patches</w:t>' in p


def test_mixed_runs_reorder_only(tmp_path):
    body = [fx.heading("Skills"), fx.mixed_bullet("Unity:", " shipped 3 games"), fx.bullet("Tooling")]
    src = fx.build(tmp_path / "t.docx", body)
    t = dt.read_template(src)
    assert t.sections[0]["blocks"][0][0] == dt.Bullet("0.0.0", "Unity: shipped 3 games", False)
    changed = cv_of(t, **{"0.0.0": "Unity: shipped 4 games"})
    assert any("0.0.0" in p and "non-editable" in p for p in dt.validate(t, changed))
    with pytest.raises(ValueError):
        dt.write_tailored(src, changed, tmp_path / "out.docx")
    cv = cv_of(t)
    cv["sections"][0]["blocks"][0].reverse()
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    assert [b.text for b in dt.read_template(tmp_path / "out.docx").sections[0]["blocks"][0]] == [
        "Tooling", "Unity: shipped 3 games"]
    assert b"<w:b/>" in doc_xml(tmp_path / "out.docx")


def test_hyperlink_bullet_reorder_only(tmp_path):
    body = [fx.heading("Projects"), fx.link_bullet("Demo at ", "example.com"), fx.bullet("Jam entry")]
    src = fx.build(tmp_path / "t.docx", body)
    t = dt.read_template(src)
    assert t.sections[0]["blocks"][0][0].editable is False
    assert dt.validate(t, cv_of(t, **{"0.0.0": "Demo elsewhere"})) != []
    cv = cv_of(t)
    cv["sections"][0]["blocks"][0].reverse()
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    xml = doc_xml(tmp_path / "out.docx")
    assert xml.index(b"Jam entry") < xml.index(b'<w:hyperlink r:id="rId9">')


def test_signature_unchanged_after_write(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    t = dt.read_template(src)
    cv = cv_of(t, **{"0.1.0": "Built twelve puzzle prototypes"})
    cv["sections"][0]["blocks"][0].reverse()
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    sig = dt.signature(src)
    assert sig == dt.signature(tmp_path / "out.docx")
    assert sig["bullets"] == [[3, 2], [1]]
    assert sig["fixed_styles"] == ["", "Heading1", "", "", "Heading1"]
    assert {"Arial", "Georgia", "Calibri"} <= set(sig["fonts"])
    assert sig["headers_footers"] and sig["media"] and sig["numbering"] and sig["sectPr"]


def test_other_zip_parts_byte_identical(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    t = dt.read_template(src)
    cv = cv_of(t, **{"0.0.0": "Designed eleven arena levels"})
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(tmp_path / "out.docx") as b:
        assert [i.filename for i in a.infolist()] == [i.filename for i in b.infolist()]
        assert [i.compress_type for i in a.infolist()] == [i.compress_type for i in b.infolist()]
        for name in a.namelist():
            if name != "word/document.xml":
                assert a.read(name) == b.read(name), name


def test_root_start_tag_and_outside_bullets_byte_identical(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    t = dt.read_template(src)
    cv = cv_of(t, **{"0.0.1": "Ran daily playtests"})
    cv["sections"][0]["blocks"][1].reverse()
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    before, after = doc_xml(src), doc_xml(tmp_path / "out.docx")
    head = (fx.DECL + fx.ROOT_START).encode()
    assert before.startswith(head) and after.startswith(head)
    assert b'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14"' in after
    tail = before[before.index(b"<w:p w:rsidR=\"00A1B2C3\"><w:pPr><w:pStyle w:val=\"ListBullet\"/>"):]
    assert after.endswith(tail)
    bullets = re.compile(rb'<w:p [^>]*><w:pPr><w:pStyle w:val="ListParagraph"/>.*?</w:p>')
    assert bullets.sub(b"", after) == bullets.sub(b"", before)
    assert fx.fixed("Designer, Sample Studio, 2017-2020").encode() in after


def test_spans_cover_empty_and_text_edge_cases():
    from xml.etree import ElementTree as ET
    data = b'<?xml version="1.0"?><a><b/><t>x/></t><c x="1" /><d></d></a>'
    root = ET.fromstring(data)
    got = [data[s:e] for s, e in dt._spans(data, root).values()]
    assert got == [data[data.index(b"<a>"):], b"<b/>", b"<t>x/></t>", b'<c x="1" />', b"<d></d>"]


def test_dtd_refused(tmp_path):
    src = fx.build(tmp_path / "t.docx")
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(tmp_path / "x.docx", "w") as b:
        for name in a.namelist():
            body = a.read(name)
            if name == "word/document.xml":
                body = body.replace(b"?>", b'?><!DOCTYPE w:document [<!ENTITY e "x">]>', 1)
            b.writestr(name, body)
    with pytest.raises(ValueError, match="DTD"):
        dt.read_template(tmp_path / "x.docx")
    (tmp_path / "notes.docx").write_bytes(b"plain text")
    with pytest.raises(ValueError, match="not a DOCX"):
        dt.read_template(tmp_path / "notes.docx")


def test_unchanged_empty_bullet_passes(tmp_path):
    body = [fx.heading("Experience"), fx.bullet("Led a jam team"), fx.para("", "ListParagraph", num=True)]
    src = fx.build(tmp_path / "t.docx", body)
    t = dt.read_template(src)
    assert t.sections[0]["blocks"][0][1] == dt.Bullet("0.0.1", "", False)
    cv = cv_of(t)
    assert dt.validate(t, cv) == []
    cv["sections"][0]["blocks"][0].reverse()
    dt.write_tailored(src, cv, tmp_path / "out.docx")
    assert [b.text for b in dt.read_template(tmp_path / "out.docx").sections[0]["blocks"][0]] == ["", "Led a jam team"]
    assert any("0.0.1" in p for p in dt.validate(t, cv_of(t, **{"0.0.1": "Filled in"})))


def test_non_string_id_is_a_problem(tmp_path):
    t = dt.read_template(fx.build(tmp_path / "t.docx"))
    cv = cv_of(t)
    cv["sections"][0]["blocks"][0][0]["id"] = ["x"]
    assert dt.validate(t, cv) == ['cv: expected {"sections": [{"heading", "blocks": [[{"id", "text"}]]}]}']


def test_custom_styles_with_numbering_or_heading_base(tmp_path):
    body = [fx.para(fx.run("Projects"), "SectionTitle"), fx.fixed("Side work"),
            fx.para(fx.run("Made a roguelike"), "CVBullet"), fx.para(fx.run("Ported a jam game"), "CVBullet")]
    t = dt.read_template(fx.build(tmp_path / "t.docx", body))
    assert t.sections[0]["heading"] == "Projects"
    assert [b.id for b in t.sections[0]["blocks"][0]] == ["0.0.0", "0.0.1"]


def test_oversized_part_refused(tmp_path, monkeypatch):
    src = fx.build(tmp_path / "t.docx")
    monkeypatch.setattr(dt, "MAX_PART", 100)
    with pytest.raises(ValueError, match="larger than"):
        dt.read_template(src)

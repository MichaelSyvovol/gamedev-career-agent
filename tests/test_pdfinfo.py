from pdf_fixtures import make_pdf
from hunter.pdfinfo import base_fonts, find_converter, page_count


def test_page_count_plain():
    assert page_count(make_pdf(2)) == 2


def test_page_count_object_stream():
    assert page_count(make_pdf(3, compressed=True)) == 3


def test_page_count_takes_max_of_nested_pages():
    data = b"1 0 obj << /Type /Pages /Count 1 >> endobj 2 0 obj << /Type /Pages /Count 4 >> endobj"
    assert page_count(data) == 4


def test_base_fonts_strip_subset():
    pdf = make_pdf(1, ("ABCDEF+Calibri-Bold", "XYZABC+Cambria", "GHIJKL+Open#20Sans-Regular"))
    assert base_fonts(pdf) == {"calibri", "cambria", "opensans"}
    assert base_fonts(make_pdf(1, ("ABCDEF+Calibri-BoldItalic",), compressed=True)) == {"calibri"}


def test_find_converter_override(tmp_path):
    f = tmp_path / "c.py"
    f.write_text("")
    assert find_converter({"CAREER_HUNTER_CONVERTER": str(f)}) == ("override", str(f))
    assert find_converter({"CAREER_HUNTER_CONVERTER": str(tmp_path / "no.py")}) is None

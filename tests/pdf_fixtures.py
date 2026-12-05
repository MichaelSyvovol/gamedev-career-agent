import zlib


def make_pdf(pages: int, fonts=("Helvetica",), compressed=False) -> bytes:
    font_objs = b"".join(b"<< /Type /Font /Subtype /Type1 /BaseFont /" + f.encode() + b" >>\n" for f in fonts)
    pages_obj = b"<< /Type /Pages /Kids [3 0 R] /Count %d /Resources << /Font << >> >> >>" % pages
    if compressed:
        body = zlib.compress(pages_obj + b"\n" + font_objs)
        return b"%PDF-1.5\n1 0 obj\n<< /Type /ObjStm /N 2 /Filter /FlateDecode >>\nstream\n" + body + b"\nendstream\nendobj\n%%EOF\n"
    return b"%PDF-1.4\n1 0 obj\n" + pages_obj + b"\nendobj\n2 0 obj\n" + font_objs + b"endobj\n%%EOF\n"

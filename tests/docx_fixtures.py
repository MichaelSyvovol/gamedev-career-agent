"""Invented DOCX packages for tests, built with zipfile. No real CV content."""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

# w14 is declared and listed in mc:Ignorable but used by no element: ElementTree would drop it.
ROOT_START = (
    '<w:document xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    f'xmlns:r="{R_NS}" xmlns:w="{W_NS}" '
    'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14">'
)
DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'

RPR = '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:sz w:val="20"/></w:rPr>'
BOLD = '<w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:b/><w:sz w:val="20"/></w:rPr>'
NUM = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>'
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(64))


def run(text: str, rpr: str = RPR) -> str:
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def para(inner: str, style: str | None = None, num: bool = False) -> str:
    ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + (NUM if num else "")
    return f'<w:p w:rsidR="00A1B2C3">{f"<w:pPr>{ppr}</w:pPr>" if ppr else ""}{inner}</w:p>'


def heading(text: str) -> str:
    return para(run(text, '<w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/></w:rPr>'), "Heading1")


def fixed(text: str) -> str:
    return para(run(text))


def bullet(text: str) -> str:
    return para(run(text), "ListParagraph", num=True)


def split_bullet(a: str, b: str) -> str:
    """Two runs with identical formatting, as Word writes after an edit."""
    return para(run(a) + '<w:proofErr w:type="spellStart"/>' + run(b), "ListParagraph", num=True)


def mixed_bullet(a: str, b: str) -> str:
    return para(run(a, BOLD) + run(b), "ListParagraph", num=True)


def link_bullet(a: str, b: str) -> str:
    return para(run(a) + f'<w:hyperlink r:id="rId9">{run(b)}</w:hyperlink>', "ListParagraph", num=True)


def default_body() -> list[str]:
    return [
        fixed("Alex Example, Level Designer"),
        heading("Experience"),
        fixed("Senior Designer, Example Games, 2020-2024"),
        bullet("Designed ten arena levels"),
        bullet("Ran weekly playtests"),
        bullet("Wrote the level style guide"),
        fixed("Designer, Sample Studio, 2017-2020"),
        bullet("Built puzzle prototypes"),
        bullet("Tuned enemy placement"),
        heading("Skills"),
        para(run("Unreal Engine, Blueprints"), "ListBullet"),
    ]


def build(path: Path, body: list[str] | None = None) -> Path:
    body = default_body() if body is None else body
    sect = ('<w:sectPr w:rsidR="00A1B2C3"><w:headerReference w:type="default" r:id="rId3"/>'
            '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
            'w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
    document = f"{DECL}{ROOT_START}<w:body>{''.join(body)}{sect}</w:body></w:document>"
    parts = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
            '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
            "</Types>"),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>"),
        "word/document.xml": document,
        "word/_rels/document.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
            '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
            '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.com/" TargetMode="External"/>'
            "</Relationships>"),
        "word/styles.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{W_NS}">'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
            '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/></w:rPr></w:style>'
            '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
            '<w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>'
            '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/></w:style>'
            '<w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/></w:style>'
            '<w:style w:type="paragraph" w:styleId="CVBullet"><w:name w:val="CV Bullet"/>'
            '<w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>'
            '<w:style w:type="paragraph" w:styleId="SectionTitle"><w:name w:val="Section Title"/>'
            '<w:basedOn w:val="Heading1"/></w:style>'
            "</w:styles>"),
        "word/numbering.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering xmlns:w="{W_NS}">'
            '<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/>'
            '<w:lvlText w:val="-"/></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
            "</w:numbering>"),
        "word/header1.xml": (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr xmlns:w="{W_NS}">'
            '<w:p><w:r><w:t>Invented header</w:t></w:r></w:p></w:hdr>'),
    }
    path = Path(path)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text.encode("utf-8"))
        z.writestr("word/media/image1.png", PNG, compress_type=zipfile.ZIP_STORED)
    return path

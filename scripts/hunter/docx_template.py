"""The owner's DOCX CV template: read its structure, write a tailored copy.

Structure: a section starts at a paragraph with a Heading*/Title style or an outline level.
A block is a run of consecutive list paragraphs (numPr or a List* style) under one parent
inside a section. Every other paragraph is fixed. Bullet ids are "<section>.<block>.<index>".

A bullet is editable when its runs share one rPr, hold only rPr and w:t, and the paragraph
has no hyperlink, field or tracked change; other bullets may only move within their block.

cv dict (input to validate / write_tailored):
    {"sections": [{"heading": str, "blocks": [[{"id": str, "text": str}, ...], ...]}, ...]}
Sections and headings must equal the template's; each block is a permutation of its bullets.

The writer never re-serialises XML (ElementTree drops unused namespace declarations that
mc:Ignorable needs). It splices the original bytes of bullet paragraphs; every other byte
of word/document.xml and every other zip member is copied unchanged.
"""
from __future__ import annotations

import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_PART = 50 * 1024 * 1024  # zipfile reads at most the declared size, so this bounds every read
DOC = "word/document.xml"  # shortcut: assumes the main part path Word and Google Docs write; read _rels/.rels if another producer differs
_P, _R, _T, _RPR, _PPR = W + "p", W + "r", W + "t", W + "rPr", W + "pPr"
_PARA_OK = {_PPR, _R, W + "proofErr", W + "bookmarkStart", W + "bookmarkEnd"}
_BAD_TEXT = re.compile(r"[\x00-\x1f\ufffe\uffff]")


@dataclass(frozen=True)
class Bullet:
    id: str
    text: str
    editable: bool


@dataclass
class Template:
    sections: list[dict]


def _spans(data: bytes, root: ET.Element) -> dict:
    """Byte range [start, end) of every element in data, keyed by the parsed element."""
    spans, stack, state = [], [], {"text": False}
    px = expat.ParserCreate()

    def start(_name, _attrs):
        stack.append(len(spans))
        spans.append([px.CurrentByteIndex, 0])
        state["text"] = False

    def end(_name):
        i, k = px.CurrentByteIndex, stack.pop()
        # expat reports an empty-element tag's end just after "/>", a normal end tag at its "</"
        empty = k == len(spans) - 1 and not state["text"] and data[i - 2:i] == b"/>"
        spans[k][1] = i if empty else data.index(b">", i) + 1

    def chars(_t):
        state["text"] = True

    px.StartElementHandler, px.EndElementHandler, px.CharacterDataHandler = start, end, chars
    px.Parse(data, True)
    elems = list(root.iter())
    if len(elems) != len(spans):
        raise ValueError("document.xml: element count mismatch")
    return {e: tuple(s) for e, s in zip(elems, spans)}


def _xml(data: bytes) -> ET.Element:
    # DOCX parts never carry a DTD; refusing one rules out entity expansion tricks
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("refused: XML part declares a DTD")
    return ET.fromstring(data)


def _style_kinds(z: zipfile.ZipFile) -> tuple[set, set]:
    heading, listy, parents = set(), set(), {}
    try:
        root = _xml(z.read("word/styles.xml"))
    except KeyError:
        return heading, listy
    for s in root.iter(W + "style"):
        if s.get(W + "type", "paragraph") != "paragraph":
            continue
        sid = s.get(W + "styleId", "")
        name = s.find(W + "name")
        keys = (sid, name.get(W + "val", "") if name is not None else "")
        lvl = s.find(f"{W}pPr/{W}outlineLvl")
        num = s.find(f"{W}pPr/{W}numPr/{W}numId")
        if any(_heading_name(k) for k in keys) or (lvl is not None and lvl.get(W + "val") != "9"):
            heading.add(sid)
        if any(k.lower().startswith("list") for k in keys) or (num is not None and num.get(W + "val") != "0"):
            listy.add(sid)
        based = s.find(W + "basedOn")
        if based is not None:
            parents[sid] = based.get(W + "val", "")
    for _ in parents:  # a style inherits the kind of the style it is based on
        heading |= {k for k, v in parents.items() if v in heading}
        listy |= {k for k, v in parents.items() if v in listy and k not in heading}
    return heading, listy


def _heading_name(name: str) -> bool:
    return name.lower().startswith("heading") or name.lower() == "title"


def _style(p) -> str:
    s = p.find(f"{_PPR}/{W}pStyle")
    return s.get(W + "val", "") if s is not None else ""


def _text(p) -> str:
    return "".join(t.text or "" for t in p.iter(_T))


def _top_paragraphs(root) -> list:
    # shortcut: paragraphs inside text boxes (nested in another paragraph) are ignored; handle them if a template needs it
    nested = {q for p in root.iter(_P) for q in p.iter(_P) if q is not p}
    return [p for p in root.iter(_P) if p not in nested]


def _editable(p, data: bytes, spans: dict) -> bool:
    if any(c.tag not in _PARA_OK for c in p):
        return False
    runs = [c for c in p if c.tag == _R]
    if not any(r.find(_T) is not None for r in runs):
        return False
    if any(k.tag not in (_RPR, _T) for r in runs for k in r):
        return False
    rprs = {data[slice(*spans[r.find(_RPR)])] if r.find(_RPR) is not None else b"" for r in runs}
    return len(rprs) == 1


def _scan(z: zipfile.ZipFile):
    """(Template, {bullet id: paragraph}, data, spans, paragraphs, bullet paragraph set)."""
    data = z.read(DOC)
    root = _xml(data)
    spans = _spans(data, root)
    heading_ids, list_ids = _style_kinds(z)
    parent = {c: p for p in root.iter() for c in p}
    paras = _top_paragraphs(root)
    sections, by_id, block, block_parent = [], {}, None, None
    for p in paras:
        style = _style(p)
        lvl = p.find(f"{_PPR}/{W}outlineLvl")
        if style in heading_ids or _heading_name(style) or (lvl is not None and lvl.get(W + "val") != "9"):
            sections.append({"heading": _text(p), "blocks": []})
            block = None
            continue
        num = p.find(f"{_PPR}/{W}numPr/{W}numId")
        is_list = (num is not None and num.get(W + "val") != "0") or style in list_ids \
            or style.lower().startswith("list")
        if not sections or not is_list:
            block = None
            continue
        if block is None or parent[p] is not block_parent:
            block, block_parent = [], parent[p]
            sections[-1]["blocks"].append(block)
        s, b = len(sections) - 1, len(sections[-1]["blocks"]) - 1
        bullet = Bullet(f"{s}.{b}.{len(block)}", _text(p), _editable(p, data, spans))
        block.append(bullet)
        by_id[bullet.id] = p
    if not sections:
        raise ValueError("no headings found")
    return Template(sections), by_id, data, spans, paras, set(by_id.values())


def _open(path: Path) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"not a DOCX file: {path}") from exc
    if DOC not in z.namelist():
        z.close()
        raise ValueError(f"not a DOCX file: {path}")
    if any(i.file_size > MAX_PART for i in z.infolist()):
        z.close()
        raise ValueError(f"refused: a part of {path} is larger than {MAX_PART} bytes")
    return z


def read_template(path: Path) -> Template:
    with _open(path) as z:
        return _scan(z)[0]


def template_text(t: Template, path: Path) -> str:
    """Text of every body paragraph in order (t is the parsed template; the text comes from path)."""
    with _open(path) as z:
        paras = _scan(z)[4]
    return "\n".join(_text(p) for p in paras) + "\n"


def validate(t: Template, cv: dict) -> list[str]:
    secs = cv.get("sections") if isinstance(cv, dict) else None
    if not isinstance(secs, list) or not all(
            isinstance(s, dict) and isinstance(s.get("blocks"), list)
            and all(isinstance(b, list) and all(isinstance(i, dict) and isinstance(i.get("id"), str) for i in b) for b in s["blocks"])
            for s in secs):
        return ['cv: expected {"sections": [{"heading", "blocks": [[{"id", "text"}]]}]}']
    problems = []
    if len(secs) != len(t.sections):
        problems.append(f"sections: {len(secs)} != template {len(t.sections)}")
    home = {b.id: (si, bi, b) for si, s in enumerate(t.sections)
            for bi, blk in enumerate(s["blocks"]) for b in blk}
    seen = set()
    for si, (got, want) in enumerate(zip(secs, t.sections)):
        if got.get("heading") != want["heading"]:
            problems.append(f"section {si}: heading {got.get('heading')!r} != {want['heading']!r}")
        if len(got["blocks"]) != len(want["blocks"]):
            problems.append(f"section {si}: blocks {len(got['blocks'])} != template {len(want['blocks'])}")
        for bi, blk in enumerate(got["blocks"]):
            for item in blk:
                bid, text = item.get("id"), item.get("text")
                if bid in seen:
                    problems.append(f"bullet {bid}: duplicate")
                    continue
                seen.add(bid)
                if bid not in home:
                    problems.append(f"bullet {bid}: unknown id")
                    continue
                hs, hb, bullet = home[bid]
                if (hs, hb) != (si, bi):
                    problems.append(f"bullet {bid}: moved across blocks (to {si}.{bi})")
                if text == bullet.text:
                    continue
                if not bullet.editable:
                    problems.append(f"bullet {bid}: text changed on a non-editable bullet")
                elif not isinstance(text, str) or not text.strip() or _BAD_TEXT.search(text):
                    problems.append(f"bullet {bid}: text must be one non-empty line")
    problems += [f"bullet {bid}: missing" for bid in home if bid not in seen]
    return problems


def _escape(text: str) -> bytes:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").encode("utf-8")


def _retext(p, text: str, data: bytes, spans: dict) -> bytes:
    """Paragraph bytes with text in the first w:t (its run keeps its rPr); other runs removed."""
    p0, p1 = spans[p]
    runs = [c for c in p if c.tag == _R]
    keep = next(r for r in runs if r.find(_T) is not None)
    first = keep.find(_T)
    t0 = spans[first][0]
    name = data[t0 + 1:t0 + 1 + re.match(rb"[^\s/>]+", data[t0 + 1:t0 + 80]).end()]
    space = b' xml:space="preserve"' if text != text.strip() or "  " in text else b""
    edits = [(*spans[first], b"<" + name + space + b">" + _escape(text) + b"</" + name + b">")]
    edits += [(*spans[t], b"") for t in keep.findall(_T) if t is not first]
    edits += [(*spans[r], b"") for r in runs if r is not keep]
    out = data[p0:p1]
    for s, e, new in sorted(edits, reverse=True):
        out = out[:s - p0] + new + out[e - p0:]
    return out


def write_tailored(template_path: Path, cv: dict, out: Path) -> None:
    with _open(template_path) as z:
        t, by_id, data, spans, _, _ = _scan(z)
        problems = validate(t, cv)
        if problems:
            raise ValueError("refused: " + "; ".join(problems))
        texts = {b.id: b.text for s in t.sections for blk in s["blocks"] for b in blk}
        edits = []
        for s_tpl, s_cv in zip(t.sections, cv["sections"]):
            for blk_tpl, blk_cv in zip(s_tpl["blocks"], s_cv["blocks"]):
                for slot, item in zip(blk_tpl, blk_cv):
                    p = by_id[item["id"]]
                    new = data[slice(*spans[p])] if item["text"] == texts[item["id"]] \
                        else _retext(p, item["text"], data, spans)
                    edits.append((*spans[by_id[slot.id]], new))
        doc = data
        for s, e, new in sorted(edits, reverse=True):
            doc = doc[:s] + new + doc[e:]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zout:
            for info in z.infolist():
                zout.writestr(info, doc if info.filename == DOC else z.read(info))
    Path(out).write_bytes(buf.getvalue())


def signature(path: Path) -> dict:
    """What must not change between the template and a tailored copy."""
    def sha(b: bytes) -> str:
        return hashlib.sha256(b).hexdigest()

    with _open(path) as z:
        t, _, data, spans, paras, bullets = _scan(z)
        root = next(iter(spans))
        names = z.namelist()
        fonts = set()
        for part in (DOC, "word/styles.xml"):
            if part in names:
                for f in _xml(z.read(part)).iter(W + "rFonts"):
                    fonts |= {v for k, v in f.attrib.items() if not k.endswith("Theme")}
        return {
            "fixed_styles": [_style(p) for p in paras if p not in bullets],
            "numbering": sha(z.read("word/numbering.xml")) if "word/numbering.xml" in names else None,
            "sectPr": [sha(data[slice(*spans[s])]) for s in root.iter(W + "sectPr")],
            "headers_footers": {n: sha(z.read(n)) for n in names
                                if re.fullmatch(r"word/(header|footer)\d*\.xml", n)},
            "media": {n: sha(z.read(n)) for n in names if n.startswith("word/media/")},
            "fonts": sorted(fonts),
            "bullets": [[len(blk) for blk in s["blocks"]] for s in t.sections],
        }

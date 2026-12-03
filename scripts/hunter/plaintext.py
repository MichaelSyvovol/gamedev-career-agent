import re
from html.parser import HTMLParser

_SKIP = {"script", "style", "iframe", "noscript", "template"}
_VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "area", "base", "col", "embed", "source", "track"}
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article", "header", "footer",
          "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote", "hr", "dt", "dd"}
_CELL = {"td", "th"}
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []  # (tag, hidden) for open non-void elements

    def _hidden(self):
        return any(h for _, h in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in _BLOCK and not self._hidden():
            self.parts.append("\n")
        elif tag in _CELL and not self._hidden():
            self.parts.append(" ")
        if tag in _VOID:
            return
        hidden = tag in _SKIP or "hidden" in a or bool(_HIDDEN_STYLE.search(a.get("style") or ""))
        self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in _BLOCK:
            self.parts.append("\n")
        elif tag in _CELL:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._hidden():
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _Extractor()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass  # shortcut: keep whatever was parsed before the error
    lines = (re.sub(r"[ \t\r\f\v\xa0]+", " ", l).strip() for l in "".join(p.parts).split("\n"))
    return "\n".join(l for l in lines if l)

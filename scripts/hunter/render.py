from __future__ import annotations

import html
import re

_EMOJI = re.compile("[←-⯿\U0001f000-\U0001faff☀-➿]")
_CSS = (
    "@page { size: A4 }"
    " body{font-family:Arial,Helvetica,sans-serif;font-size:11pt;color:#000;max-width:170mm;margin:auto}"
    " h2{font-size:12pt;border-bottom:1px solid #000;margin:14pt 0 4pt}"
    " ul{margin:0;padding-left:16pt}"
)


def _sections(cv: dict):
    for s in cv.get("sections", []):
        yield s.get("heading", ""), [i.get("text", "") for i in s.get("items", [])]


def to_markdown(cv: dict) -> str:
    out = []
    for h, items in _sections(cv):
        out += [f"## {h}", ""] + [f"- {t}" for t in items] + [""]
    return "\n".join(out).rstrip() + "\n"


def to_text(cv: dict) -> str:
    out = []
    for h, items in _sections(cv):
        out += [h.upper(), ""] + [f"- {t}" for t in items] + [""]
    return "\n".join(out).rstrip() + "\n"


def to_html(cv: dict, title: str) -> str:
    e = html.escape
    body = []
    for h, items in _sections(cv):
        body.append(f"<h2>{e(h)}</h2>\n<ul>")
        body += [f"<li>{e(t)}</li>" for t in items]
        body.append("</ul>")
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8">'
        f"<title>{e(title)}</title><style>{_CSS}</style></head>\n<body>\n"
        + "\n".join(body) + "\n</body></html>\n"
    )


def message_text(msg: dict) -> str:
    body = " ".join(s.get("text", "") for s in msg.get("sentences", []))
    if msg.get("kind") == "email":
        return f"Subject: {msg.get('subject') or ''}\n\n{body}\n"
    return body + "\n"


def ats_warnings(cv: dict) -> list[str]:
    heads = {h.strip().lower() for h, _ in _sections(cv)}
    w = [f"no '{n}' heading" for n in ("Experience", "Skills") if n.lower() not in heads]
    for h, items in _sections(cv):
        for t in items:
            if len(t) > 300:
                w.append(f"item over 300 characters in '{h}'")
            if _EMOJI.search(t):
                w.append(f"emoji in '{h}'")
            if "\t" in t or "|" in t:
                w.append(f"tab or table syntax in '{h}'")
    return w

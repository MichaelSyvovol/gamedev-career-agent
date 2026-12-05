from __future__ import annotations

import html as _html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from .models import Opportunity
from .plaintext import html_to_text
from .urls import public_https

_POST = re.compile(r'data-post="[^"/]+/(\d+)"')
_TIME = re.compile(r'<time[^>]*\bdatetime="([^"]+)"')
_TEXT = re.compile(r'<div class="[^"]*(?<![\w-])js-message_text(?![\w-])[^"]*"[^>]*>(.*?)</div>', re.S)

_ROLE = re.compile(
    r"developer|engineer|programmer|designer|artist|animator|producer|manager|\bqa\b|tester|analyst|\bdev\b|\blead\b|"
    r"розробник|розробниц|програміст|дизайнер|геймдизайнер|художни[кц]|аніматор|продюсер|менеджер|інженер|тестувальник|тестувальниц|"
    r"разработчик|программист|дизайнер|художник|аниматор|продюсер|менеджер|инженер|тестировщик",
    re.I,
)
_CUE = re.compile(
    r"hiring|vacanc|we are looking|looking for|\bapply\b|open position|job opening|"
    r"вакансі|шукаємо|шукає|запрошуємо|набираємо|потрібен|потрібна|потрібні|відкрита позиція|відкритий набір|"
    r"вакансия|ищем|ищет|приглашаем|требуется|набираем|нужен|нужна|нужны",
    re.I,
)
_SEEKER = re.compile(
    r"looking for (a )?(job|work)\b|шукаю (роботу|вакансію)|ищу (работу|вакансию)|#резюме|#шукаюроботу|#ищуработу|(?m:^\W*резюме\s*:)",
    re.I,
)
_JOB_HOST = ("lever.co", "greenhouse.io", "workable.com", "ashbyhq.com", "djinni.co", "work.ua", "jobs.dou.ua")
_JOB_PATH = re.compile(r"/(jobs?|careers?|vacanc\w*|positions?|apply|openings?)\b", re.I)
_TG_HOSTS = {"t.me", "telegram.me", "telegram.dog"}
_UK = re.compile("[іїєґІЇЄҐ]")
_RU = re.compile("[Ѐ-ӿ]")


def _host(u: str) -> str:
    return (urlparse(u).hostname or "").lower().removeprefix("www.")


def _is_job_link(u: str) -> bool:
    h = _host(u)
    return h not in _TG_HOSTS and (any(h == d or h.endswith("." + d) for d in _JOB_HOST) or bool(_JOB_PATH.search(urlparse(u).path)))


def _language(text: str) -> str:
    if _UK.search(text):
        return "uk"
    return "ru" if _RU.search(text) else "en"


def _lines(text: str) -> list[str]:
    return [l.strip() for l in text.split(chr(10)) if any(c.isalnum() for c in re.sub(r"#\S+", "", l))]


def slug_title(url: str) -> str | None:
    seg = [s for s in urlparse(url).path.split("/") if s][-1:]
    words = seg[0].split("-") if seg else []
    if len(words) < 2 or not all(words) or seg[0].isdigit():
        return None
    t = " ".join(words)
    return t[0].upper() + t[1:]


_OG = re.compile(r"<meta\b[^>]*>", re.I)


def og_title(html: str) -> str | None:
    for m in _OG.finditer(html):
        a = {k.lower(): d or q for k, d, q in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", m.group(0))}
        if a.get("property", "").lower() == "og:title" and a.get("content", "").strip():
            return _html.unescape(a["content"]).strip()[:120]
    return None


def _first_line_has_role(text: str) -> bool:
    ls = _lines(text)
    return bool(ls and _ROLE.search(ls[0]))


def title_needs_page(text: str, link: str | None) -> bool:
    return not _first_line_has_role(text) and not (link and slug_title(link))


def _title(text: str, link: str | None = None) -> str:
    ls = _lines(text)
    if _first_line_has_role(text):
        return ls[0][:120]
    slug = slug_title(link) if link else None
    if slug:
        return slug[:120]
    return next((l for l in ls if _ROLE.search(l)), ls[0] if ls else text)[:120]


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href") or ""
        if "&amp;" in href:
            href = _html.unescape(href)
        if tag == "a" and href.startswith(("http://", "https://")) and href not in self.links:
            self.links.append(href)


def parse_channel_html(html: str) -> list[dict]:
    """Posts from a t.me/s/<channel> preview: post_id, date, text, links. Text is untrusted data."""
    marks = list(_POST.finditer(html))
    posts = []
    for i, m in enumerate(marks):
        chunk = html[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(html)]
        # js-message_text only: the quoted parent of a reply is js-message_reply_text
        t = _TEXT.search(chunk)
        body = t.group(1) if t else ""
        lp = _Links()
        lp.feed(body)
        d = _TIME.search(chunk)
        posts.append({"post_id": m.group(1), "date": d.group(1) if d else None, "text": html_to_text(body), "links": lp.links})
    return posts


def _is_job(post: dict) -> bool:
    text = post["text"]
    if _SEEKER.search(text) or not _ROLE.search(text):
        return False
    return any(_is_job_link(u) for u in post["links"]) or bool(_CUE.search(text))


def posts_to_opportunities(channel: str, posts: list[dict], kind: str = "channel") -> list[Opportunity]:
    """kind is "channel" (public preview) or "group" (owner export); it only changes the placeholder company."""
    out = []
    for p in posts:
        if not _is_job(p):
            continue
        ext = [u for u in p["links"] if _host(u) not in _TG_HOSTS and public_https(u)]
        job = next((u for u in ext if _is_job_link(u)), ext[0] if ext else None)
        text = p["text"]
        placeholder = f"Unknown (telegram:{channel}/{p['post_id']})" if kind == "channel" else f"Unknown (group:{channel}/{p['post_id']})"
        out.append(Opportunity(
            id=f"telegram-{channel}-{p['post_id']}",
            title=_title(text, job),
            company=placeholder,
            source_url=job or f"https://t.me/{channel}/{p['post_id']}",
            published=p["date"],
            language=_language(text),
            text=text,
            sources=[f"telegram:{channel}"],
        ))
    return out

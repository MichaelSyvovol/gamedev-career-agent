from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from .models import Opportunity
from .plaintext import html_to_text

_POST = re.compile(r'data-post="[^"/]+/(\d+)"')
_TIME = re.compile(r'<time[^>]*\bdatetime="([^"]+)"')
_TEXT = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S)

_ROLE = re.compile(
    r"developer|engineer|programmer|designer|artist|animator|producer|manager|\bqa\b|tester|analyst|"
    r"розробник|програміст|дизайнер|художник|аніматор|продюсер|менеджер|інженер|тестувальник|"
    r"разработчик|программист|дизайнер|художник|аниматор|продюсер|менеджер|инженер|тестировщик",
    re.I,
)
_CUE = re.compile(
    r"hiring|vacanc|we are looking|looking for|\bapply\b|open position|job opening|"
    r"вакансі|шукаємо|шукає|запрошуємо|набираємо|"
    r"вакансия|ищем|ищет|приглашаем|требуется|набираем",
    re.I,
)
_JOB_URL = re.compile(r"/(jobs?|careers?|vacanc\w*|positions?|apply|openings?)\b|greenhouse\.io|lever\.co|workable\.com|ashbyhq\.com|djinni\.co|work\.ua|jobs\.dou\.ua", re.I)


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.startswith(("http://", "https://")) and href not in self.links:
            self.links.append(href)


def parse_channel_html(html: str) -> list[dict]:
    """Posts from a t.me/s/<channel> preview: post_id, date, text, links. Text is untrusted data."""
    marks = list(_POST.finditer(html))
    posts = []
    for i, m in enumerate(marks):
        chunk = html[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(html)]
        t = _TEXT.search(chunk)
        body = t.group(1) if t else ""
        lp = _Links()
        lp.feed(body)
        d = _TIME.search(chunk)
        posts.append({"post_id": m.group(1), "date": d.group(1) if d else None, "text": html_to_text(body), "links": lp.links})
    return posts


def _is_job(post: dict) -> bool:
    if any(_JOB_URL.search(u) and urlparse(u).hostname != "t.me" for u in post["links"]):
        return True
    return bool(_ROLE.search(post["text"]) and _CUE.search(post["text"]))


def posts_to_opportunities(channel: str, posts: list[dict]) -> list[Opportunity]:
    out = []
    for p in posts:
        if not _is_job(p):
            continue
        ext = [u for u in p["links"] if urlparse(u).hostname != "t.me"]
        job = next((u for u in ext if _JOB_URL.search(u)), ext[0] if ext else None)
        text = p["text"]
        out.append(Opportunity(
            id=f"telegram-{channel}-{p['post_id']}",
            title=text.split("\n", 1)[0][:120],
            company="",
            source_url=job or f"https://t.me/{channel}/{p['post_id']}",
            published=p["date"],
            text=text,
            sources=[f"telegram:{channel}"],
        ))
    return out

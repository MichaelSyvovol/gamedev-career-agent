import json
import subprocess
import sys
from pathlib import Path

from hunter.telegram_public import parse_channel_html, posts_to_opportunities

FIX = Path(__file__).parent / "fixtures" / "telegram" / "channel.html"
SCRIPT = Path(__file__).parents[1] / "scripts" / "telegram_jobs_import.py"


def _posts():
    return parse_channel_html(FIX.read_text(encoding="utf-8"))


def test_parse_channel_posts():
    posts = _posts()
    assert [p["post_id"] for p in posts] == ["101", "102", "103", "104", "105", "106", "107"]
    p = posts[0]
    assert p["date"] == "2026-11-30T09:15:00+00:00"
    assert p["text"].startswith("Unity Developer (remote, EU)")
    assert p["links"] == ["https://jobs.foobar.example/unity-dev?utm_source=tg"]


def test_post_without_text_and_multiple_links():
    posts = _posts()
    assert posts[4]["text"] == "" and posts[4]["links"] == []
    assert posts[2]["links"] == ["https://example-studio.example/careers/game-designer", "https://forms.example/apply"]


def test_non_job_posts_dropped():
    opps = posts_to_opportunities("examplejobs", _posts())
    assert [o.id for o in opps] == ["telegram-examplejobs-101", "telegram-examplejobs-103", "telegram-examplejobs-104", "telegram-examplejobs-106"]


def test_opportunity_shape_cyrillic_and_fallback_url():
    a, b, c, _ = posts_to_opportunities("examplejobs", _posts())
    assert a.source_url == "https://jobs.foobar.example/unity-dev?utm_source=tg"
    assert a.sources == ["telegram:examplejobs"] and a.published == "2026-11-30T09:15:00+00:00"
    assert b.source_url == "https://example-studio.example/careers/game-designer" and "Шукаємо" in b.text
    assert c.source_url == "https://t.me/examplejobs/104"


def test_import_group_export(tmp_path):
    export = {"name": "Private Jobs", "messages": [
        {"id": 7, "type": "message", "date": "2026-12-01T10:00:00", "from": "A",
         "text": ["We are hiring a ", {"type": "bold", "text": "Gameplay Programmer"}, ". Apply ", {"type": "link", "text": "https://jobs.bar.example/gp"}]},
        {"id": 8, "type": "message", "date": "2026-12-01T11:00:00", "from": "B", "text": "lunch?"},
        {"id": 9, "type": "service", "date": "2026-12-01T12:00:00", "text": ""},
        {"id": 10, "type": "message", "date": "2026-12-01T13:00:00", "from": "C", "text": "Вакансія: QA інженер, шукаємо в команду"},
    ]}
    f = tmp_path / "result.json"
    f.write_text(json.dumps(export), encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), "--export", str(f), "--group", "private-jobs"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert [o["id"] for o in out] == ["telegram-private-jobs-7", "telegram-private-jobs-10"]
    assert out[0]["source_url"] == "https://jobs.bar.example/gp"
    assert out[0]["sources"] == ["telegram:private-jobs"]
    assert out[1]["source_url"] == "https://t.me/private-jobs/10"


def test_html_mode_cli():
    r = subprocess.run([sys.executable, str(SCRIPT), "--html", str(FIX), "--group", "examplejobs"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert len(json.loads(r.stdout)) == 4


def test_reply_quote_not_taken_as_text():
    p = _posts()[5]
    assert p["text"].startswith("Нужен Lead Game Designer") and "Unity" not in p["text"]


def test_job_seeker_dropped_and_link_alone_not_enough():
    from hunter.telegram_public import _is_job
    assert not _is_job(_posts()[6])
    assert not _is_job({"text": "Great news today", "links": ["https://x.example/careers/1"]})
    assert not _is_job({"text": "Resume: Unity developer, looking for a job", "links": []})
    assert _is_job({"text": "Unity dev", "links": ["https://boards.greenhouse.io/foo/1"]})
    assert not _is_job({"text": "Unity dev", "links": ["https://evilgreenhouse.io.example/x"]})


def test_cues_and_roles():
    from hunter.telegram_public import _is_job
    for t in ("Потрібна художниця", "Відкритий набір: тестувальниця", "We're hiring a gameplay dev", "Нужен продюсер"):
        assert _is_job({"text": t, "links": []}), t


def test_telegram_hosts_not_source_url_and_language_title():
    posts = [{"post_id": "5", "date": None, "text": "#jobs\n\U0001f525\nШукаємо Game Designer", "links": ["https://www.t.me/x/1", "https://telegram.me/y"]},
             {"post_id": "6", "date": None, "text": "Ищем Unity developer", "links": []},
             {"post_id": "7", "date": None, "text": "Hiring a QA engineer", "links": []}]
    a, b, c = posts_to_opportunities("ch", posts)
    assert a.source_url == "https://t.me/ch/5" and a.language == "uk" and a.title == "Шукаємо Game Designer"
    assert (b.language, c.language) == ("ru", "en")


def test_company_placeholder_passes_pipeline_normalise():
    from hunter.pipeline import _normalise
    o = posts_to_opportunities("examplejobs", _posts())[0]
    assert o.company == "Unknown (telegram:examplejobs/101)"
    got, bad = _normalise(o.to_dict(), 0)
    assert bad is None and got.company == o.company


def test_group_placeholder_and_url_punctuation(tmp_path):
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"messages": [{"id": 1, "type": "message", "text": "Hiring QA engineer, apply at https://jobs.bar.example/qa."}]}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPT), "--export", str(f), "--group", "g"], capture_output=True, text=True, encoding="utf-8")
    o = json.loads(r.stdout)[0]
    assert o["company"] == "Unknown (group:g/1)" and o["source_url"] == "https://jobs.bar.example/qa"


def test_same_first_line_different_posts_stay_distinct():
    from hunter.dedupe import dedupe_key
    posts = [{"post_id": str(i), "date": None, "text": "Hiring Unity developer\nCompany %d" % i, "links": []} for i in (1, 2)]
    a, b = posts_to_opportunities("ch", posts)
    assert a.title == b.title and dedupe_key(a) != dedupe_key(b)


def test_seeker_needs_word_boundary():
    from hunter.telegram_public import _is_job
    assert _is_job({"text": "Looking for a Workflow engineer", "links": []})
    assert not _is_job({"text": "Unity dev looking for a job", "links": []})


def test_job_link_skips_non_public_hosts():
    post = {"post_id": 1, "date": "2026-12-01", "text": "Hiring a gameplay programmer",
            "links": ["https://127.0.0.1/jobs/1", "https://a@evil.example/jobs", "https://studio.example/jobs/1"]}
    assert posts_to_opportunities("ch", [post])[0].source_url == "https://studio.example/jobs/1"
    post["links"] = ["https://127.0.0.1/jobs/1"]
    assert posts_to_opportunities("ch", [post])[0].source_url == "https://t.me/ch/1"


PROMO = FIX.parent / "promo.html"
PAGE = FIX.parent / "page.html"


def _promo_opps():
    return posts_to_opportunities("promojobs", parse_channel_html(PROMO.read_text(encoding="utf-8")))


def test_promo_first_line_uses_slug():
    from hunter.telegram_public import _title
    assert _title("🔥 Hot job of the week 🔥\nWe hire.", "https://jobs.example.com/jobs/senior-unity-developer") == "Senior unity developer"
    assert _promo_opps()[0].title == "Junior qa specialist requirements team"


def test_role_first_line_kept():
    from hunter.telegram_public import _title
    assert _title("Unity Developer (remote)\nx", "https://jobs.example.com/jobs/some-other-slug") == "Unity Developer (remote)"


def test_numeric_slug_ignored():
    from hunter.telegram_public import slug_title
    assert slug_title("https://x.example/vacancies/12345/") is None
    assert _promo_opps()[2].title == "We are hiring a gameplay programmer."


def test_og_title_extracted():
    from hunter.telegram_public import og_title
    assert og_title(PAGE.read_text(encoding="utf-8")) == "Senior Tools & Engine Engineer"
    assert og_title("<html></html>") is None


def test_double_escaped_link_unescaped():
    assert _promo_opps()[1].source_url == "https://x.example/jobs?a=1&b=2"
    assert parse_channel_html(PROMO.read_text(encoding="utf-8"))[1]["links"] == ["https://x.example/jobs?a=1&b=2"]


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8")


def test_cli_og_title_of(tmp_path):
    r = _run("--og-title-of", str(PAGE))
    assert r.returncode == 0 and r.stdout.strip() == "Senior Tools & Engine Engineer"
    empty = tmp_path / "e.html"
    empty.write_text("<html></html>", encoding="utf-8")
    assert _run("--og-title-of", str(empty)).returncode == 1
    assert _run("--html", str(FIX), "--group", "examplejobs").returncode == 0


def test_title_needs_page_flag():
    out = json.loads(_run("--html", str(PROMO), "--group", "promojobs").stdout)
    assert [o.get("title_needs_page", False) for o in out] == [False, True, True]
    out = json.loads(_run("--html", str(FIX), "--group", "examplejobs").stdout)
    assert not any(o.get("title_needs_page") for o in out)


def test_og_title_quotes_in_pairs():
    from hunter.telegram_public import og_title
    assert og_title('<meta property="og:title" content="Studio\'s Senior Dev">') == "Studio's Senior Dev"
    assert og_title("<meta property='og:title' content='The \"Lead\" Artist'>") == 'The "Lead" Artist'

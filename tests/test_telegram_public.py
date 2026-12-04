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
    assert [p["post_id"] for p in posts] == ["101", "102", "103", "104", "105"]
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
    assert [o.id for o in opps] == ["telegram-examplejobs-101", "telegram-examplejobs-103", "telegram-examplejobs-104"]


def test_opportunity_shape_cyrillic_and_fallback_url():
    a, b, c = posts_to_opportunities("examplejobs", _posts())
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
    assert len(json.loads(r.stdout)) == 3

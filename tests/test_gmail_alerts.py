import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from hunter import gmail_alerts as g  # noqa: E402
import gmail_alerts as cli  # noqa: E402


def test_query_first_pass_30_days():
    q = g.search_query(None, None)
    assert "newer_than:30d" in q and "from:(" in q and "djinni.co" in q and "label:" not in q


def test_query_since_last_scan_and_label():
    q = g.search_query(date(2026, 12, 1), "Jobs")
    assert "after:2026/12/01" in q and "newer_than" not in q and 'label:"Jobs"' in q


def test_unwrap_redirects():
    assert g.unwrap("https://www.linkedin.com/comm/jobs/view/123456?trk=x&amp;refId=y") == "https://www.linkedin.com/jobs/view/123456/"
    assert g.unwrap("https://linkedin.com/jobs/view/senior-dev-99?utm_source=a") == "https://www.linkedin.com/jobs/view/99/"
    assert g.unwrap("https://uk.indeed.com/rc/clk?jk=abc123&fccid=z") == "https://www.indeed.com/viewjob?jk=abc123"
    assert g.unwrap("https://track.example.com/c?url=https%3A%2F%2Fdjinni.co%2Fjobs%2F5-x%2F&s=1") == "https://djinni.co/jobs/5-x/"
    assert g.unwrap("https://track.example.com/c?u=javascript:alert(1)") == "https://track.example.com/c?u=javascript:alert(1)"


def test_links_deduped_and_normalised():
    body = """<a href="https://djinni.co/jobs/5-unity/?utm_source=mail&amp;utm_medium=e">A</a>
    <a href="https://djinni.co/jobs/5-unity/?utm_campaign=z">dup</a>
    <a href="https://www.linkedin.com/comm/jobs/view/42?trk=a">L</a>
    <a href="https://www.linkedin.com/jobs/view/42/?trk=b">L2</a>
    <a href="https://djinni.co/unsubscribe?x=1">no</a>
    <a href="https://djinni.co/settings/">no</a>
    <a href="https://example.com/blog/post">not a job</a>
    <a href="mailto:a@b.c">m</a><a href="javascript:x()">j</a>
    plain text https://jobs.dou.ua/companies/x/vacancies/1/?utm_source=a end"""
    assert g.extract_job_links(body) == [
        "https://djinni.co/jobs/5-unity",
        "https://linkedin.com/jobs/view/42",
        "https://jobs.dou.ua/companies/x/vacancies/1",
    ]


def test_state_roundtrip_and_cli(tmp_path, capsys):
    assert g.last_scan(tmp_path) is None
    g.mark_scanned(tmp_path, datetime(2026, 12, 3, 8, tzinfo=timezone.utc))
    assert g.last_scan(tmp_path) == date(2026, 12, 3)
    assert not list(tmp_path.glob("*.tmp"))
    cli.main(["--data-dir", str(tmp_path), "query"])
    assert "after:2026/12/03" in capsys.readouterr().out
    f = tmp_path / "b.html"
    f.write_text('<a href="https://wellfound.com/jobs/77-dev">x</a>', encoding="utf-8")
    cli.main(["--data-dir", str(tmp_path), "links", "--body-file", str(f)])
    assert json.loads(capsys.readouterr().out) == ["https://wellfound.com/jobs/77-dev"]


def test_private_hosts_and_bad_redirects_dropped():
    body = """<a href="https://t.example.com/c?url=http://169.254.169.254/jobs/1">a</a>
    <a href="https://t.example.com/c?url=https://localhost:8080/jobs/a">b</a>
    <a href="http://10.0.0.5/jobs/2">c</a><a href="https://[::1]/jobs/3">d</a>
    <a href="https://printer.local/jobs/4">e</a>
    <a href="https://t.example.com/jobs/9?url=ftp://x/jobs/1">f</a>"""
    assert g.extract_job_links(body) == ["https://t.example.com/jobs/9?url=ftp%3A%2F%2Fx%2Fjobs%2F1"]


def test_unwrap_depth_guard():
    u = "https://djinni.co/jobs/1"
    for _ in range(8):
        u = "https://t.example.com/c?url=" + u.replace(":", "%3A").replace("/", "%2F")
    assert g.unwrap(u).startswith("https://t.example.com/c?url=")


def test_mark_scanned_uses_unique_temp_and_leaves_none(tmp_path):
    from hunter import gmail_alerts as g
    g.mark_scanned(tmp_path)
    g.mark_scanned(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == [g.FILE]

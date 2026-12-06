from hunter import report


def test_coverage_lists_failed_sources():
    out = report.coverage(
        [{"source": "djinni", "count": 12}],
        [{"source": "gamedev.jobs", "error": "HTTP 503"}],
        [{"source": "linkedin", "reason": "login wall"}],
    )
    assert "djinni" in out and "12" in out
    assert "gamedev.jobs" in out and "HTTP 503" in out
    assert "linkedin" in out and "login wall" in out
    assert "NO SOURCES READ" not in out


def test_digest_never_claims_none_found_without_sources():
    nothing = report.digest([])
    assert "NO SOURCES READ" in nothing
    assert "no suitable vacancy" not in nothing.lower()
    assert "NO SOURCES READ" in report.coverage([], [{"source": "a", "error": "e"}], [])
    assert "no suitable vacancy" not in report.coverage([], [], []).lower()
    read_but_empty = report.digest([], sources_read=[{"source": "x", "count": 1}])
    assert "NO SOURCES READ" not in read_but_empty
    assert "no suitable vacancy" not in read_but_empty.lower()


def test_digest_orders_by_score_desc():
    rows = [
        {"id": "1", "company": "Low", "title": "T", "score": 71, "band": "check"},
        {"id": "2", "company": "High", "title": "T", "score": 93, "band": "priority"},
        {"id": "3", "company": "Mid", "title": "T", "score": 84, "band": "prepare"},
        {"id": "4", "company": "Res", "title": "T", "score": 64, "band": "reserve", "reason": "salary unknown"},
        {"id": "5", "company": "Rej", "title": "T", "score": 20, "band": "reject", "reason": "excluded company"},
    ]
    out = report.digest(rows, top_n=2)
    assert out.index("High") < out.index("Mid") < out.find("Reserve")
    assert "Low" not in out
    assert "salary unknown" in out and "excluded company" in out


def test_pipe_escaped_in_cells():
    out = report.digest([{"id": "1", "company": "A|B", "title": "X | Y", "score": 90, "band": "priority"}])
    row = [l for l in out.splitlines() if l.startswith("| 1 ")][0]
    assert "A\\|B" in row and "X \\| Y" in row
    assert row.replace("\\|", "").count("|") == 8


def test_unscored_rows_listed_separately():
    rows = [
        {"id": "1", "company": "Scored", "title": "T", "score": 80, "band": "prepare"},
        {"id": "2", "company": "Nada", "title": "T", "score": None, "band": ""},
    ]
    out = report.digest(rows)
    table, _, rest = out.partition("## Needs verification")
    assert "Nada" not in table and "Scored" in table
    assert "Nada" in rest


def test_digest_table_has_sources_and_published_columns():
    rows = [{"id": "1", "company": "A", "title": "X", "score": 90, "band": "priority",
             "sources": "djinni;dou", "published": "2026-11-30"},
            {"id": "2", "company": "B", "title": "Y", "score": 85, "band": "prepare"}]
    lines = [l for l in report.digest(rows).splitlines() if l.startswith("|")]
    assert lines[0] == "| # | Score | Band | Company | Title | Sources | Published |"
    assert lines[2].endswith("| djinni;dou | 2026-11-30 |")
    assert lines[3].endswith("|  | date not stated |")


def test_digest_external_text_cannot_add_headings_or_rows():
    rows = [{"company": "A\n## Fake", "title": "T\n| x | y |", "band": "reserve", "score": 1,
             "reason": "r\n# H"}]
    out = report.digest(rows, sources_read=[{"source": "s\n## S", "count": 1}])
    assert "\n## Fake" not in out and "\n# H" not in out and "\n## S" not in out
    assert "A ## Fake" in out


def test_digest_table_and_needs_verification_resist_injection():
    rows = [{"company": "P\n## T", "title": "t\n| x | y |", "band": "priority", "score": 90},
            {"company": "U\n## V", "title": "u\n- item", "band": "check", "score": None}]
    out = report.digest(rows)
    assert "\n## T" not in out and "\n## V" not in out and "\n- item" not in out
    row = [l for l in out.splitlines() if l.startswith("| 1 |")][0]
    assert row.replace("\\|", "").count("|") == 8
    assert "- U ## V - u - item: no score" in out


def test_text_escapes_backslash_and_link_markup():
    rows = [{"company": "c", "title": "a\\|b", "band": "priority", "score": 90},
            {"company": "[x](http://e)", "title": "<b>", "band": "prepare", "score": 80}]
    out = report.digest(rows)
    assert "a\\\\\\|b" in out
    assert "\\[x\\](http://e)" in out and "\\<b>" in out


def test_text_escapes_leading_list_markers():
    for lead in ("1.", "12)"):
        rows = [{"company": f"{lead} item", "title": "t", "band": "reserve", "score": 1}]
        assert f"\\{lead} item" in report.digest(rows)


def test_digest_flattens_all_line_breaks():
    rows = [{"company": "A\r\nB\u2028C\tD", "title": "t", "band": "reserve", "score": 1}]
    assert "A B C D" in report.digest(rows)


def test_coverage_escapes_leading_markdown():
    out = report.coverage([{"source": "# big"}], [{"source": "x", "error": "- item"}], [])
    assert "- \\# big: ? postings" in out and "- x: \\- item" in out

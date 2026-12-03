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
    assert row.replace("\\|", "").count("|") == 6


def test_unscored_rows_listed_separately():
    rows = [
        {"id": "1", "company": "Scored", "title": "T", "score": 80, "band": "prepare"},
        {"id": "2", "company": "Nada", "title": "T", "score": None, "band": ""},
    ]
    out = report.digest(rows)
    table, _, rest = out.partition("## Needs verification")
    assert "Nada" not in table and "Scored" in table
    assert "Nada" in rest

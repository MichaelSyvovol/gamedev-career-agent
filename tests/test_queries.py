import json
from pathlib import Path

from hunter.queries import build_queries, record_run

PRESET = json.loads(
    (Path(__file__).parent.parent / "presets" / "gamedev" / "roles.json").read_text(encoding="utf-8")
)
GROUPS = [["Unity", "CI"], ["Python", "LLM"]]


def test_queries_combine_titles_and_keywords():
    qs = build_queries(["Head of QA"], GROUPS)
    assert qs == ['"Head of QA" Unity CI', '"Head of QA" Python LLM']


def test_no_title_only_queries():
    assert build_queries(["Head of QA"], []) == []
    assert build_queries(["Head of QA"], [[]]) == []


def test_retire_after_three_empty_runs():
    q = '"Head of QA" Unity CI'
    h = {}
    for _ in range(3):
        h = record_run(h, q, 0)
    assert q not in build_queries(["Head of QA"], GROUPS, h)
    assert record_run(h, q, 2)[q] == 0


def test_limit_respected():
    qs = build_queries(PRESET["target"], GROUPS, limit=5)
    assert len(qs) == 5


def test_adjacent_titles_included_without_qa_word():
    qs = build_queries(PRESET["target"] + PRESET["adjacent"], GROUPS, limit=100)
    assert any("AI-Native Engineering Lead" in q and "QA" not in q for q in qs)
    assert len(qs) == len(set(qs))


def test_productive_queries_rotate_past_limit():
    roles = ["A", "B"]
    h, ran = {}, set()
    for _ in range(2):
        qs = build_queries(roles, GROUPS, h, limit=2)
        ran.update(qs)
        for q in qs:
            h = record_run(h, q, 3)
    assert len(ran) == 4
    assert h["runs:" + sorted(ran)[0]] == 1

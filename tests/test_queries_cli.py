import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "queries.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, encoding="utf-8")


def write(p, obj):
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def test_prints_one_query_per_line_and_honours_limit(tmp_path):
    roles = write(tmp_path / "r.json", {"target": ["Head of QA"], "adjacent": ["Staff SDET"]})
    kw = write(tmp_path / "k.json", [["Unity", "CI"], ["Python", "LLM"]])
    r = run("--roles-file", roles, "--keywords-file", kw, "--history-file", tmp_path / "none.json", "--limit", 3)
    assert r.returncode == 0
    assert len(r.stdout.splitlines()) == 3
    assert '"Head of QA" Unity CI' in r.stdout.splitlines()


def test_retired_query_is_dropped(tmp_path):
    roles = write(tmp_path / "r.json", ["Head of QA"])
    kw = write(tmp_path / "k.json", [["Unity", "CI"], ["Python", "LLM"]])
    hist = write(tmp_path / "h.json", {'"Head of QA" Unity CI': 3})
    assert run("--roles-file", roles, "--keywords-file", kw, "--history-file", hist).stdout.splitlines() == ['"Head of QA" Python LLM']


def test_bad_input_exits_1(tmp_path):
    bad = tmp_path / "r.json"
    bad.write_text("{not json", encoding="utf-8")
    kw = write(tmp_path / "k.json", [["a"]])
    r = run("--roles-file", bad, "--keywords-file", kw)
    assert r.returncode == 1 and "cannot read inputs" in r.stderr


def test_record_updates_history_file(tmp_path):
    hist = tmp_path / "sub" / "h.json"
    q = '"Head of QA" Unity CI'
    assert run("record", "--history-file", hist, "--query", q, "--new-results", 0).returncode == 0
    assert json.loads(hist.read_text(encoding="utf-8")) == {q: 1, "runs:" + q: 1}
    assert run("record", "--history-file", hist, "--query", q, "--new-results", 0).returncode == 0
    assert json.loads(hist.read_text(encoding="utf-8")) == {q: 2, "runs:" + q: 2}
    assert run("record", "--history-file", hist, "--query", q, "--new-results", 4).returncode == 0
    assert json.loads(hist.read_text(encoding="utf-8")) == {q: 0, "runs:" + q: 3}


def test_record_rejects_bad_input(tmp_path):
    hist = tmp_path / "h.json"
    hist.write_text("[1]", encoding="utf-8")
    assert run("record", "--history-file", hist, "--query", "q", "--new-results", 1).returncode == 1
    hist.write_text("{}", encoding="utf-8")
    assert run("record", "--history-file", hist, "--query", "q", "--new-results", -1).returncode == 1
    assert run("record", "--history-file", hist, "--query", "q", "--new-results", "x").returncode != 0
    assert json.loads(hist.read_text(encoding="utf-8")) == {}


def test_history_defaults_to_the_data_folder(tmp_path):
    import os
    env = {**os.environ, "CAREER_HUNTER_DATA": str(tmp_path / "data")}
    q = '"Head of QA" Unity CI'
    r = subprocess.run([sys.executable, str(SCRIPT), "record", "--query", q, "--new-results", "0"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    assert json.loads((tmp_path / "data" / "queries-history.json").read_text(encoding="utf-8"))[q] == 1
    roles = write(tmp_path / "r.json", ["Head of QA"])
    kw = write(tmp_path / "k.json", [["Unity", "CI"]])
    for _ in range(2):
        subprocess.run([sys.executable, str(SCRIPT), "record", "--query", q, "--new-results", "0"], env=env)
    r = subprocess.run([sys.executable, str(SCRIPT), "--roles-file", roles, "--keywords-file", kw], capture_output=True,
                       text=True, env=env)
    assert r.returncode == 0 and q not in r.stdout  # retired by the default history file


def test_record_batch_file_takes_any_query_text(tmp_path):
    hist = tmp_path / "h.json"
    q = '"QA Automation Lead" (Python | C#) CI/CD'
    runs = tmp_path / "runs.json"
    runs.write_text(json.dumps([{"query": q, "new_results": 0}, {"query": "QA Lead", "new_results": 2}]), encoding="utf-8")
    assert run("record", "--history-file", hist, "--in", runs).returncode == 0
    h = json.loads(hist.read_text(encoding="utf-8"))
    assert h[q] == 1 and h["runs:" + q] == 1 and h["QA Lead"] == 0
    for bad in ([{"query": "", "new_results": 0}], [{"query": "q", "new_results": -1}], {"query": "q"},
                [{"query": "q", "new_results": True}]):
        runs.write_text(json.dumps(bad), encoding="utf-8")
        assert run("record", "--history-file", hist, "--in", runs).returncode == 1, bad
    assert json.loads(hist.read_text(encoding="utf-8")) == h  # nothing written on bad input
    assert run("record", "--history-file", hist, "--query", "q").returncode == 2

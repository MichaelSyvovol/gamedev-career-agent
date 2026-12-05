import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "backfill.py"


def post(i, company="Acme"):
    return {"id": i, "title": f"QA Lead {i}", "company": company, "source_url": f"https://x.example/{i}",
            "text": "invented text", "location_terms": "Remote"}


def run(runs):
    return subprocess.run([sys.executable, str(SCRIPT), "--runs", str(runs)], capture_output=True, text=True, encoding="utf-8")


def test_backfill_stores_all_runs_once(tmp_path):
    runs = tmp_path / "runs"
    for name, ids in (("2026-12-04", ["a1", "a2"]), ("20261204T024850171846Z", ["b1"]), ("2026-12-05", ["a2", "c1"])):
        (runs / name).mkdir(parents=True)
        (runs / name / "postings.json").write_text(json.dumps([post(i, f"Co{i}") for i in ids]), encoding="utf-8")
    (runs / "2026-12-04" / "digest.md").write_text("d", encoding="utf-8")
    (runs / "bad").mkdir()
    (runs / "bad" / "postings.json").write_text("{not json", encoding="utf-8")
    cp = run(runs)
    assert "stored 4, duplicates skipped 1, errors 1" in cp.stdout and "bad" in cp.stderr and cp.returncode == 1
    assert sorted(p.stem for p in (tmp_path / "postings").glob("*.json") if p.stem != "index") == ["a1", "a2", "b1", "c1"]
    links = json.loads((tmp_path / "backfill-links.json").read_text(encoding="utf-8"))
    assert links["a1"]["digest"].endswith("digest.md") and links["b1"]["digest"] is None and links["a2"]["run"] == "2026-12-04"
    cp = run(runs)
    assert "stored 0, duplicates skipped 5" in cp.stdout


def test_backfill_links_postings_already_stored(tmp_path):
    runs = tmp_path / "runs"
    (runs / "r1").mkdir(parents=True)
    (runs / "r1" / "postings.json").write_text(json.dumps([post("z1")]), encoding="utf-8")
    run(runs)
    (tmp_path / "backfill-links.json").unlink()
    run(runs)
    assert json.loads((tmp_path / "backfill-links.json").read_text(encoding="utf-8"))["z1"]["run"] == "r1"

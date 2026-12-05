import json
import subprocess
import sys
from pathlib import Path

from hunter import store, tracker
from hunter.models import Opportunity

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


def link(tmp_path, *args):
    return subprocess.run([sys.executable, str(SCRIPT), "link-drafts", "--data-dir", str(tmp_path), *args],
                          capture_output=True, text=True, encoding="utf-8")


def seed_job(tmp_path, folder, company, title, id_="djinni-1"):
    (tmp_path / "jobs" / folder).mkdir(parents=True)
    (tmp_path / "jobs" / folder / "posting.json").write_text(
        json.dumps({"id": folder, "company": company, "title": title}), encoding="utf-8")
    o = Opportunity(id=id_, title="QA Lead", company="Acme", source_url="https://x.example/1", text="invented")
    store.save(tmp_path, [o])
    tracker.upsert(tmp_path, o, "discovered")
    (tmp_path / "backfill-links.json").write_text(json.dumps({id_: {"run": "r1", "digest": None}}), encoding="utf-8")


def links_of(tmp_path):
    return json.loads((tmp_path / "backfill-links.json").read_text(encoding="utf-8"))


def test_link_drafts_links_exact_match_only(tmp_path):
    seed_job(tmp_path, "acme-qa", "Acme", "QA Lead")
    seed_job(tmp_path, "acme-qa2", "Acme", "QA Lead Senior")
    cp = link(tmp_path)
    assert links_of(tmp_path)["djinni-1"] == {"run": "r1", "digest": None, "job": "acme-qa"}
    assert "unmatched folder: acme-qa2" in cp.stdout
    assert (tmp_path / "jobs" / "acme-qa").is_dir()


def test_link_drafts_map_flag(tmp_path):
    seed_job(tmp_path, "weird", "Other", "Thing")
    cp = link(tmp_path, "--map", "djinni-1=weird")
    assert "linked djinni-1 -> jobs/weird" in cp.stdout and cp.returncode == 0
    assert links_of(tmp_path)["djinni-1"]["job"] == "weird" and links_of(tmp_path)["djinni-1"]["run"] == "r1"
    assert link(tmp_path, "--map", "djinni-1=missing").returncode == 1


def test_link_drafts_bad_map_folder_is_not_linked(tmp_path):
    seed_job(tmp_path, "weird", "Other", "Thing")
    for bad in ("../x", "bad/name"):
        cp = link(tmp_path, "--map", f"djinni-1={bad}")
        assert cp.returncode == 1 and "not linked: djinni-1" in cp.stdout and "Traceback" not in cp.stderr
    assert "job" not in links_of(tmp_path)["djinni-1"]


def test_link_drafts_refuses_another_tracked_ids_folder(tmp_path):
    seed_job(tmp_path, "djinni-2", "Acme", "QA Lead", id_="djinni-2")
    o = Opportunity(id="djinni-1", title="QA Lead", company="Acme", source_url="https://x.example/2", text="invented")
    store.save(tmp_path, [o])
    tracker.upsert(tmp_path, o, "discovered")
    cp = link(tmp_path, "--map", "djinni-1=djinni-2")
    assert cp.returncode == 1 and "not linked: djinni-1" in cp.stdout
    assert "job" not in links_of(tmp_path).get("djinni-1", {})

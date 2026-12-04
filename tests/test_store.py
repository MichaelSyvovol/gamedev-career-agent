import json
import subprocess
import sys
from pathlib import Path

import pytest

from hunter import store, tracker
from hunter.models import Opportunity

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def opp(i="a1", company="Acme", title="Gameplay Programmer", url=None):
    return Opportunity(id=i, title=title, company=company, source_url=url if url is not None else f"https://x.test/{i}", text="Full text")


def test_save_and_load_roundtrip(tmp_path):
    assert store.save(tmp_path, [opp()]) == ["a1"]
    assert store.load_posting(tmp_path, "a1") == opp()
    assert store.load_posting(tmp_path, "nope") is None
    with pytest.raises(ValueError):
        store.save(tmp_path, [opp(i="../evil")])


def test_split_new_skips_tracker_key(tmp_path):
    tracker.upsert(tmp_path, opp("t1"), "discovered")
    new, seen = store.split_new(tmp_path, [opp("t2"), opp("b1", "Other", "Artist")])
    assert [o.id for o in new] == ["b1"] and [o.id for o in seen] == ["t2"]


def test_same_title_other_city_is_new(tmp_path):
    def at(i, loc):
        return Opportunity(id=i, title="Artist", company="Acme", source_url="", location_terms=loc)
    store.save(tmp_path, [at("p1", "Warsaw")])
    new, seen = store.split_new(tmp_path, [at("p2", "Kyiv"), at("p3", "Warsaw; Remote")])
    assert [o.id for o in new] == ["p2"] and [o.id for o in seen] == ["p3"]


def test_malformed_input_and_corrupt_index(tmp_path, capsys):
    with pytest.raises(ValueError):
        store.save(tmp_path, [opp("ok1"), opp("bad/id")])
    assert not (tmp_path / "postings" / "ok1.json").exists()
    store.save(tmp_path, [opp()])
    (tmp_path / "postings" / "index.json").write_text("{oops", encoding="utf-8")
    assert store.split_new(tmp_path, [opp()])[0]
    assert "corrupt" in capsys.readouterr().err
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "store.py"), "--root", str(tmp_path), "save", "--in", str(bad)], capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr.startswith("refused:")


def test_split_new_skips_stored_key(tmp_path):
    store.save(tmp_path, [opp()])
    new, seen = store.split_new(tmp_path, [opp("zzz")])
    assert not new and len(seen) == 1


def test_split_new_matches_url_with_tracking_params(tmp_path):
    store.save(tmp_path, [opp("u1", "", "", "https://x.test/job/1")])
    new, seen = store.split_new(tmp_path, [opp("u2", "", "", "https://www.x.test/job/1/?utm_source=x")])
    assert not new and len(seen) == 1


def test_cli_new_counts(tmp_path):
    store.save(tmp_path, [opp()])
    src, out = tmp_path / "p.json", tmp_path / "new.json"
    src.write_text(json.dumps([opp("a2").to_dict(), opp("b1", "Other", "Artist").to_dict()]), encoding="utf-8")
    r = subprocess.run([sys.executable, str(SCRIPTS / "store.py"), "--root", str(tmp_path), "new", "--in", str(src), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "new 1, seen 1"
    assert [d["id"] for d in json.loads(out.read_text(encoding="utf-8"))] == ["b1"]
    r = subprocess.run([sys.executable, str(SCRIPTS / "store.py"), "--root", str(tmp_path), "save", "--in", str(src)], capture_output=True, text=True)
    assert r.returncode == 0 and store.load_posting(tmp_path, "b1") is not None

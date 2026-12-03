import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from hunter import tracker
from hunter.models import Opportunity

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def opp(i="a1", company="Acme", title="Gameplay Programmer"):
    return Opportunity(id=i, title=title, company=company, source_url=f"https://x.test/{i}")


def test_upsert_creates_tsv_and_history(tmp_path):
    tracker.upsert(tmp_path, opp(), "discovered")
    tracker.upsert(tmp_path, opp(), "scored", score=82.5, band="prepare", note="ok")
    rows = tracker.load(tmp_path)
    assert len(rows) == 1
    assert rows[0]["state"] == "scored" and rows[0]["score"] == 82.5 and rows[0]["band"] == "prepare"
    assert (tmp_path / "tracker.tsv").read_text(encoding="utf-8").splitlines()[0] == \
        "id\tcompany\ttitle\turl\tstate\tscore\tband\tupdated"
    hist = tracker.history(tmp_path, "a1")
    assert [(h["from"], h["to"]) for h in hist] == [(None, "discovered"), ("discovered", "scored")]
    assert hist[1]["note"] == "ok" and "ts" in hist[1]
    assert not (tmp_path / "tracker.lock").exists()


def test_state_transition_forbidden_backwards(tmp_path):
    tracker.upsert(tmp_path, opp(), "applied")
    with pytest.raises(ValueError):
        tracker.upsert(tmp_path, opp(), "scored")
    with pytest.raises(ValueError):
        tracker.upsert(tmp_path, opp("b"), "bogus")
    assert tracker.load(tmp_path)[0]["state"] == "applied"


def test_transition_to_closed_allowed(tmp_path):
    tracker.upsert(tmp_path, opp(), "interview")
    tracker.upsert(tmp_path, opp(), "closed")
    assert tracker.load(tmp_path)[0]["state"] == "closed"
    assert all("closed" in tracker.TRANSITIONS[s] for s in tracker.TRANSITIONS if s != "closed")


def test_two_processes_write_without_loss(tmp_path):
    code = (
        "import sys; from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from hunter import tracker\n"
        "from hunter.models import Opportunity\n"
        "w = sys.argv[3]\n"
        "for n in range(25):\n"
        "    tracker.upsert(Path(sys.argv[2]), Opportunity(id=f'{w}-{n}', title='T', company='C', source_url='https://x.test'), 'discovered')\n"
    )
    procs = [subprocess.Popen([sys.executable, "-c", code, str(SCRIPTS), str(tmp_path), f"w{k}"],
                              stderr=subprocess.PIPE) for k in range(4)]
    errs = [p.communicate()[1] for p in procs]
    assert [p.returncode for p in procs] == [0] * 4, errs
    assert len({r["id"] for r in tracker.load(tmp_path)}) == 100
    assert len(tracker.history(tmp_path)) == 100


def test_stale_lock_removed(tmp_path):
    lock = tmp_path / "tracker.lock"
    lock.write_text("x")
    old = time.time() - 120
    os.utime(lock, (old, old))
    tracker.upsert(tmp_path, opp(), "discovered")
    assert len(tracker.load(tmp_path)) == 1 and not lock.exists()


def test_fresh_lock_times_out(tmp_path, monkeypatch):
    (tmp_path / "tracker.lock").write_text("x")
    monkeypatch.setattr(tracker, "LOCK_TIMEOUT", 0.2)
    with pytest.raises(TimeoutError):
        tracker.upsert(tmp_path, opp(), "discovered")


def test_cyrillic_company_roundtrip(tmp_path):
    root = tmp_path / "дані з пробілом"
    tracker.upsert(root, opp(company="Студія «Ґрунт»", title="Гейм-дизайнер\tрівнів"), "discovered", note="примітка")
    row = tracker.load(root)[0]
    assert row["company"] == "Студія «Ґрунт»" and row["title"].startswith("Гейм-дизайнер")
    assert tracker.history(root)[0]["note"] == "примітка"


def test_upsert_retries_while_tsv_held_open(tmp_path):
    tracker.upsert(tmp_path, opp(), "discovered")
    code = (
        "import sys, time\n"
        "f = open(sys.argv[1], 'rb')\n"
        "print('ready', flush=True)\n"
        "time.sleep(1.0)\n"
        "f.close()\n"
    )
    p = subprocess.Popen([sys.executable, "-c", code, str(tmp_path / "tracker.tsv")], stdout=subprocess.PIPE)
    assert p.stdout.readline().strip() == b"ready"
    try:
        tracker.upsert(tmp_path, opp("b"), "discovered")
    finally:
        p.wait()
    assert {r["id"] for r in tracker.load(tmp_path)} == {"a1", "b"}


def test_load_retries_on_permission_error(tmp_path, monkeypatch):
    tracker.upsert(tmp_path, opp(), "discovered")
    real = Path.read_text
    calls = {"n": 0}

    def flaky(self, *a, **k):
        if self.name == "tracker.tsv" and calls["n"] < 2:
            calls["n"] += 1
            raise PermissionError("busy")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", flaky)
    assert len(tracker.load(tmp_path)) == 1 and calls["n"] == 2


def test_stale_check_does_not_steal_fresh_lock(tmp_path, monkeypatch):
    lock = tmp_path / "tracker.lock"
    lock.write_text("x")
    monkeypatch.setattr(tracker, "_is_stale", lambda p: True)
    monkeypatch.setattr(tracker, "LOCK_TIMEOUT", 0.2)
    with pytest.raises(TimeoutError):
        tracker.upsert(tmp_path, opp(), "discovered")
    assert lock.exists() and not list(tmp_path.glob("tracker.lock.*"))

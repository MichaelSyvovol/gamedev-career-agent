import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "browse_budget.py"


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args, "--data-dir", str(root)], capture_output=True, text=True, input="")


def optin(root, site="example.com"):
    (root / "browse-optin.json").write_text(json.dumps({"sites": {site: {"owner_accepted_terms_risk": True}}}), encoding="utf-8")


def test_check_refuses_site_without_owner_optin(tmp_path):
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 2 and "not opted in" in r.stderr


def test_optin_needs_a_terminal(tmp_path):
    r = run(tmp_path, "optin", "--site", "example.com")
    assert r.returncode == 2 and not (tmp_path / "browse-optin.json").exists()
    assert r.stderr.strip() == CONSOLE_REFUSAL


def test_yes_flag_does_not_bypass_the_terminal_check(tmp_path):
    r = run(tmp_path, "optin", "--site", "example.com", "--yes")
    assert r.returncode == 2 and not (tmp_path / "browse-optin.json").exists()


def test_check_waits_between_loads_and_counts(tmp_path):
    optin(tmp_path)
    assert run(tmp_path, "check", "--site", "example.com").returncode == 0
    run(tmp_path, "record", "--site", "example.com")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 0 and "wait" in r.stdout


def test_block_starts_a_cooldown(tmp_path):
    optin(tmp_path)
    run(tmp_path, "record", "--site", "example.com", "--status", "blocked")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 3 and "cooldown" in r.stderr


def test_daily_cap(tmp_path):
    optin(tmp_path)
    import time
    now = time.time()
    (tmp_path / "browse-log.jsonl").write_text("\n".join(json.dumps({"t": now - 1000 - i, "site": "example.com", "status": "ok"}) for i in range(40)), encoding="utf-8")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 3 and "cap" in r.stderr


def _log(root, site, times):
    (root / "browse-log.jsonl").write_text("\n".join(json.dumps({"t": t, "site": site, "status": "ok"}) for t in times), encoding="utf-8")


def test_linkedin_cap_is_8(tmp_path):
    import time
    optin(tmp_path, "linkedin.com")
    now = time.time()
    _log(tmp_path, "linkedin.com", [now - 1000 - i for i in range(8)])
    r = run(tmp_path, "check", "--site", "www.linkedin.com")
    assert r.returncode == 3 and "cap of 8" in r.stderr


def test_linkedin_gap_is_20(tmp_path):
    import time
    optin(tmp_path, "linkedin.com")
    _log(tmp_path, "linkedin.com", [time.time()])
    r = run(tmp_path, "check", "--site", "linkedin.com")
    assert r.returncode == 0
    assert 19 <= int(r.stdout.split("wait ")[1].split(" s")[0]) <= 28


def test_once_scope_expires_after_24h(tmp_path):
    import time
    (tmp_path / "browse-optin.json").write_text(json.dumps({"sites": {"example.com": {"scope": "once", "opted_in_at": time.time() - 25 * 3600}}}), encoding="utf-8")
    r = run(tmp_path, "check", "--site", "example.com")
    assert r.returncode == 2 and "expired" in r.stderr
    (tmp_path / "browse-optin.json").write_text(json.dumps({"sites": {"example.com": {"scope": "once", "opted_in_at": time.time() - 3600}}}), encoding="utf-8")
    assert run(tmp_path, "check", "--site", "example.com").returncode == 0


def _load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("bb", SCRIPT)
    bb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bb)
    return bb


def _optin_in_process(monkeypatch, root, *args):
    from hunter import datadir
    monkeypatch.setattr(datadir, "real_console", lambda: True)
    return _load().main([*args, "--data-dir", str(root)])


def test_multiple_sites_one_command(tmp_path, monkeypatch):
    assert _optin_in_process(monkeypatch, tmp_path, "optin", "--site", "a.com", "--site", "b.com", "--scope", "once", "--yes") == 0
    sites = json.loads((tmp_path / "browse-optin.json").read_text())["sites"]
    assert set(sites) == {"a.com", "b.com"} and sites["a.com"]["scope"] == "once" and "opted_in_at" in sites["a.com"]


def test_preset_optin_lists_public_sites_only(tmp_path, capsys, monkeypatch):
    assert _optin_in_process(monkeypatch, tmp_path, "optin", "--preset", "gamedev", "--yes") == 0
    out = capsys.readouterr().out
    sites = json.loads((tmp_path / "browse-optin.json").read_text())["sites"]
    assert "gamejobs.co" in sites and "sorcery.gg" in sites
    assert not {"djinni.co", "glassdoor.com", "indeed.com", "outscal.com", "dou.ua", "t.me"} & set(sites)
    assert not any("linkedin" in s or "facebook" in s for s in sites)
    assert "gamejobs.co" in out


def test_preset_skips_entries_marked_login(tmp_path):
    bb = _load()
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"sources": [{"entries": [{"url": "https://www.a.com/x", "access": "public-html"}, {"url": "https://b.com", "access": "login"}, {"url": "https://www.linkedin.com/jobs", "access": "public-html"}, {"url": "https://c.com"}, {"url": "https://t.me/s/x", "access": "telegram-public"}, {"url": "https://www.facebook.com/groups/1", "access": "facebook-group"}, {"url": "https://d.com", "access": "api"}]}]}), encoding="utf-8")
    assert bb.preset_sites(p) == ["a.com"]


def test_queue_add_next_done_status(tmp_path):
    run(tmp_path, "queue", "add", "--site", "x.com", "--url", "u1", "--url", "u2", "--url", "u1")
    run(tmp_path, "queue", "add", "--site", "x.com", "--url", "u3")
    assert run(tmp_path, "queue", "next", "--site", "x.com", "--n", "2").stdout.split() == ["u1", "u2"]
    run(tmp_path, "queue", "done", "--site", "x.com", "--url", "u1")
    run(tmp_path, "queue", "add", "--site", "x.com", "--url", "u1")
    assert run(tmp_path, "queue", "next", "--site", "x.com", "--n", "5").stdout.split() == ["u2", "u3"]
    assert json.loads(run(tmp_path, "queue", "status").stdout) == {"x.com": 2}


def fstring_quote_reuse(src):
    """Lines where an f-string replacement field reuses its own delimiter (SyntaxError before 3.12; ast.parse feature_version does not catch it)."""
    import io
    import tokenize
    stack, bad = [], []
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == getattr(tokenize, "FSTRING_END", -1):
            stack.pop()
            continue
        quote = None
        if t.type == getattr(tokenize, "FSTRING_START", -1) or (stack and t.type == tokenize.STRING):
            quote = t.string.lstrip("fFrRbBuU")[:3 if t.string.lstrip("fFrRbBuU")[:3] in ('"""', "'''") else 1]
        if stack and quote == stack[-1]:
            bad.append(t.start[0])
        if t.type == getattr(tokenize, "FSTRING_START", -1):
            stack.append(quote)
    return bad


def test_scripts_have_no_fstring_quote_reuse():
    for f in (SCRIPT.parent).glob("**/*.py"):
        assert fstring_quote_reuse(f.read_text(encoding="utf-8")) == [], f


def test_fstring_quote_reuse_detector_catches_old_line():
    if sys.version_info < (3, 12):
        return  # older Pythons reject the line at parse time
    assert fstring_quote_reuse('x = f"{", ".join(a)}"') == [1]
    assert fstring_quote_reuse("x = f\"{', '.join(a)}\"") == []


def test_notlinkedin_not_folded_and_www_stripped():
    bb = _load()
    assert bb._canon("notlinkedin.com") == "notlinkedin.com"
    assert bb._canon("www.example.com") == "example.com"
    assert bb._canon("m.linkedin.com") == "linkedin.com"
    assert bb.SITE_LIMITS.get(bb._canon("notlinkedin.com")) is None
    assert bb.SITE_LIMITS[bb._canon("www.linkedin.com")] == (8, 20)


def test_notlinkedin_gets_default_cap_in_check(tmp_path):
    import time
    optin(tmp_path, "notlinkedin.com")
    _log(tmp_path, "notlinkedin.com", [time.time() - 1000 - i for i in range(8)])
    assert run(tmp_path, "check", "--site", "notlinkedin.com").returncode == 0


def test_check_ignores_malformed_log_lines(tmp_path):
    optin(tmp_path)
    lines = ["[]", "5", '"x"', "null", json.dumps({"site": "example.com", "t": "abc"}),
             json.dumps({"site": "example.com", "t": None}), '{"site": "example.com", "t": NaN}',
             json.dumps({"site": "example.com", "t": 1e999}), json.dumps({"site": "example.com", "status": "blocked"})]
    (tmp_path / "browse-log.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert run(tmp_path, "check", "--site", "example.com").returncode == 0


def test_queue_and_optin_leave_no_temp_files(tmp_path):
    assert run(tmp_path, "queue", "add", "--site", "example.com", "--url", "https://example.com/a").returncode == 0
    assert json.loads((tmp_path / "browse-queue.json").read_text(encoding="utf-8"))["example.com"]["pending"]
    assert [p.name for p in tmp_path.glob("*.tmp")] == []


def _check(root, host):
    return run(root, "check", "--site", host)


def test_covers_helper_label_boundary():
    bb = _load()
    assert bb._covers("dou.ua", "jobs.dou.ua") and bb._covers("dou.ua", "dou.ua")
    assert not bb._covers("dou.ua", "notdou.ua")


def test_parent_consent_covers_subdomain(tmp_path):
    optin(tmp_path, "dou.ua")
    assert _check(tmp_path, "jobs.dou.ua").returncode == 0


def test_child_consent_does_not_cover_parent(tmp_path):
    optin(tmp_path, "jobs.dou.ua")
    assert _check(tmp_path, "dou.ua").returncode == 2


def test_no_sideways_cover(tmp_path):
    optin(tmp_path, "jobs.dou.ua")
    assert _check(tmp_path, "forum.dou.ua").returncode == 2


def test_label_boundary(tmp_path):
    optin(tmp_path, "dou.ua")
    assert _check(tmp_path, "notdou.ua").returncode == 2


def test_subdomain_loads_count_against_parent(tmp_path):
    import time
    optin(tmp_path, "dou.ua")
    now = time.time()
    _log(tmp_path, "jobs.dou.ua", [now - 1000 - i for i in range(40)])
    r = _check(tmp_path, "dou.ua")
    assert r.returncode == 3 and "daily cap" in r.stderr


def test_record_on_subdomain_logs_matched_key(tmp_path):
    optin(tmp_path, "dou.ua")
    run(tmp_path, "record", "--site", "jobs.dou.ua")
    assert json.loads((tmp_path / "browse-log.jsonl").read_text().splitlines()[0])["site"] == "dou.ua"


def test_optin_refuses_shared_suffix_and_single_label(tmp_path, monkeypatch):
    for s in ("com.ua", "ua"):
        assert _optin_in_process(monkeypatch, tmp_path, "optin", "--site", s, "--yes") == 1
    assert not (tmp_path / "browse-optin.json").exists()


def test_optin_refuses_null_device_stdin(tmp_path):
    # Windows: isatty() is True for NUL, so the agent could run optin --yes from a tool with stdin=DEVNULL
    r = subprocess.run([sys.executable, str(SCRIPT), "optin", "--site", "a.com", "--yes", "--data-dir", str(tmp_path)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 2 and not (tmp_path / "browse-optin.json").exists()
    assert r.stderr.strip() == CONSOLE_REFUSAL


CONSOLE_REFUSAL = "Refused: run this in your own terminal (a separate PowerShell or Terminal window, not ! in Claude Code); the script needs a real console."


# The gate's reservation
NOON = 1_800_000_000 - 1_800_000_000 % 86400 + 43200


def _reserve(root, now):
    sys.path.insert(0, str(SCRIPT.parent))
    import browse_budget
    return browse_budget.reserve(root, "example.com", now)


def _lines(root):
    return [json.loads(x) for x in (root / "browse-log.jsonl").read_text(encoding="utf-8").splitlines()]


def test_reserve_records_gate_event(tmp_path):
    optin(tmp_path)
    assert _reserve(tmp_path, NOON)[0] == 0
    assert _lines(tmp_path) == [{"t": NOON, "site": "example.com", "src": "gate"}]


def test_reserve_refuses_inside_gap(tmp_path):
    optin(tmp_path)
    _reserve(tmp_path, NOON)
    code, msg = _reserve(tmp_path, NOON + 5)
    assert code == 4 and msg.startswith("wait 7 s: at least 12 s between page loads on example.com")
    assert _reserve(tmp_path, NOON + 12)[0] == 0 and len(_lines(tmp_path)) == 2


def test_reserve_refuses_at_daily_cap(tmp_path):
    optin(tmp_path)
    _log(tmp_path, "example.com", [NOON - 3600 - i for i in range(40)])
    code, msg = _reserve(tmp_path, NOON)
    assert code == 3 and "cap" in msg and len(_lines(tmp_path)) == 40


def test_reserve_refuses_in_cooldown(tmp_path):
    optin(tmp_path)
    (tmp_path / "browse-log.jsonl").write_text(json.dumps({"t": NOON - 3600, "site": "example.com", "status": "blocked"}), encoding="utf-8")
    assert _reserve(tmp_path, NOON)[0] == 3


def test_reserve_refuses_site_without_optin(tmp_path):
    assert _reserve(tmp_path, NOON)[0] == 2 and not (tmp_path / "browse-log.jsonl").exists()


def test_record_after_gate_reservation_not_double_counted(tmp_path):
    import time
    optin(tmp_path)
    assert _reserve(tmp_path, time.time())[0] == 0
    r = run(tmp_path, "record", "--site", "example.com")
    assert r.returncode == 0 and "already recorded by the gate" in r.stdout
    assert len(_lines(tmp_path)) == 1


def test_record_blocked_always_written(tmp_path):
    import time
    optin(tmp_path)
    _reserve(tmp_path, time.time())
    assert run(tmp_path, "record", "--site", "example.com", "--status", "blocked").returncode == 0
    assert [e.get("status") for e in _lines(tmp_path)] == [None, "blocked"]


def _preset(tmp_path, entries):
    p = tmp_path / "preset.json"
    p.write_text(json.dumps({"sources": [{"category": "c", "entries": entries}]}), encoding="utf-8")
    return str(p)


def _entry(url, access="public-html"):
    return {"name": "x", "url": url, "access": access}


def _terms(root, *hosts, opted=True):
    sites = {h: {"opted_in": opted, "automated_access": "unclear" if opted else "forbidden"} for h in hosts}
    (root / "sources.json").write_text(json.dumps({"sites": sites}), encoding="utf-8")


def _queue_state(root):
    return json.loads((root / "browse-queue.json").read_text(encoding="utf-8"))


def test_queue_seed_only_consented_hosts_and_never_touches_consent(tmp_path):
    optin(tmp_path, "gamejobs.co")
    _terms(tmp_path, "gamejobs.co")
    before = (tmp_path / "browse-optin.json").read_bytes()
    preset = _preset(tmp_path, [_entry("https://gamejobs.co/jobs"), _entry("https://www.gamejobs.co/remote"),
                                _entry("https://other.example/jobs"), _entry(None), _entry("https://gamejobs.co/x", "paste")])
    r = run(tmp_path, "queue", "seed", "--preset-file", preset)
    assert r.returncode == 0, r.stderr
    assert _queue_state(tmp_path) == {"gamejobs.co": {"pending": ["https://gamejobs.co/jobs", "https://www.gamejobs.co/remote"], "done": []}}
    assert (tmp_path / "browse-optin.json").read_bytes() == before


def test_queue_seed_covers_subdomains_and_skips_sites_with_pending(tmp_path):
    optin(tmp_path, "example.com")
    _terms(tmp_path, "example.com")
    preset = _preset(tmp_path, [_entry("https://jobs.example.com/a"), _entry("https://example.com/b")])
    (tmp_path / "browse-queue.json").write_text(json.dumps({"jobs.example.com": {"pending": ["https://jobs.example.com/old"], "done": []}}), encoding="utf-8")
    assert run(tmp_path, "queue", "seed", "--preset-file", preset).returncode == 0
    q = _queue_state(tmp_path)
    assert q["jobs.example.com"]["pending"] == ["https://jobs.example.com/old"]
    assert q["example.com"]["pending"] == ["https://example.com/b"]


def test_queue_seed_rereads_done_listing_urls(tmp_path):
    optin(tmp_path, "example.com")
    _terms(tmp_path, "example.com")
    preset = _preset(tmp_path, [_entry("https://example.com/a"), _entry("https://example.com/b")])
    (tmp_path / "browse-queue.json").write_text(json.dumps({"example.com": {"pending": [], "done": [
        "https://example.com/a", "https://example.com/job/1"]}}), encoding="utf-8")
    assert run(tmp_path, "queue", "seed", "--preset-file", preset).returncode == 0
    assert _queue_state(tmp_path)["example.com"] == {"pending": ["https://example.com/a", "https://example.com/b"],
                                                     "done": ["https://example.com/job/1"]}


def test_queue_seed_without_consent_does_nothing(tmp_path):
    assert run(tmp_path, "queue", "seed", "--preset-file", _preset(tmp_path, [_entry("https://example.com/a")])).returncode == 0
    assert _queue_state(tmp_path) == {}
    assert not (tmp_path / "browse-optin.json").exists()


def test_queue_seed_needs_terms_record_and_drops_unchecked_preset_urls(tmp_path):
    (tmp_path / "browse-optin.json").write_text(json.dumps({"sites": {h: {"owner_accepted_terms_risk": True} for h in (
        "good.example", "bad.example", "none.example")}}), encoding="utf-8")
    _terms(tmp_path, "good.example")
    rec = json.loads((tmp_path / "sources.json").read_text(encoding="utf-8"))
    rec["sites"]["bad.example"] = {"opted_in": False, "automated_access": "forbidden"}
    (tmp_path / "sources.json").write_text(json.dumps(rec), encoding="utf-8")
    preset = _preset(tmp_path, [_entry("https://good.example/jobs"), _entry("https://bad.example/jobs"),
                                _entry("https://none.example/jobs")])
    (tmp_path / "browse-queue.json").write_text(json.dumps({
        "bad.example": {"pending": ["https://bad.example/jobs", "https://bad.example/owner-added"], "done": []},
        "none.example": {"pending": ["https://none.example/jobs"], "done": []}}), encoding="utf-8")
    r = run(tmp_path, "queue", "seed", "--preset-file", preset)
    assert r.returncode == 0 and "dropped 2" in r.stderr
    q = _queue_state(tmp_path)
    assert q["good.example"]["pending"] == ["https://good.example/jobs"]
    assert q["bad.example"]["pending"] == ["https://bad.example/owner-added"]  # not a preset URL: the owner's own
    assert q["none.example"]["pending"] == []


def test_check_refuses_preset_board_without_terms_record(tmp_path):
    optin(tmp_path, "board.example")
    preset = _preset(tmp_path, [_entry("https://jobs.board.example/list")])
    r = run(tmp_path, "check", "--site", "jobs.board.example", "--preset-file", preset)
    assert r.returncode == 2 and "terms record" in r.stderr
    assert run(tmp_path, "check", "--site", "careers.other.example", "--preset-file", preset).returncode == 2  # no consent
    _terms(tmp_path, "board.example")
    assert run(tmp_path, "check", "--site", "jobs.board.example", "--preset-file", preset).returncode == 0


def test_check_wait_sleeps_the_gap_capped(tmp_path, monkeypatch):
    sys.path.insert(0, str(SCRIPT.parent))
    import browse_budget
    optin(tmp_path)
    slept = []
    monkeypatch.setattr(browse_budget.time, "sleep", slept.append)
    (tmp_path / "browse-log.jsonl").write_text(json.dumps({"t": 1_000, "site": "example.com"}) + "\n", encoding="utf-8")
    code, msg = browse_budget.check(tmp_path, "example.com", 1_002, sleep=True)
    assert code == 0 and "waited" in msg and 10 <= slept[0] <= browse_budget.MAX_SLEEP_S
    assert browse_budget.check(tmp_path, "example.com", 1_002)[1].startswith("ok: wait") and len(slept) == 1

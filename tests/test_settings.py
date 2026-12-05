import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

import settings as cli  # noqa: E402
from hunter import settings as S  # noqa: E402

SCRIPT = Path(__file__).parents[1] / "scripts" / "settings.py"


def page(**kw):
    return kw


def test_defaults_match_spec():
    d = S.DEFAULTS
    assert d["routines"]["morning"] == {"enabled": True, "time": "09:00"}
    assert d["routines"]["gmail"]["every_hours"] == 6
    assert d["routines"]["nightly"]["time"] == "02:00"
    assert d["auto_drafts"] == "priority" and d["summary"] == {"telegram": True, "language": "uk"}
    assert d["telegram_chat_id"] is None and S.validate(d) == []


def test_settings_rejects_wider_band_and_unknown_keys(tmp_path):
    for bad in ({"auto_drafts": "all"}, {"auto_drafts": "strong"}, {"bogus": 1}, {"routines": {"x": {}}},
                {"routines": {"morning": {"enabled": True, "time": "09:00", "cmd": "rm"}}},
                {"summary": {"language": "fr"}}, {"scheduler_pending": False}):
        with pytest.raises(ValueError):
            S.apply(tmp_path, bad)
    assert not (tmp_path / "settings.json").exists()


def test_refused_apply_leaves_file_byte_identical(tmp_path):
    S.apply(tmp_path, {"auto_drafts": "off"})
    before = (tmp_path / "settings.json").read_bytes()
    with pytest.raises(ValueError):
        S.apply(tmp_path, {"auto_drafts": "off", "routines": {"morning": {"time": "25:00"}}})
    assert (tmp_path / "settings.json").read_bytes() == before


@pytest.mark.parametrize("t", ["9:00", "24:00", "09:60", "0900", "", 900, "0٩:30"])
def test_time_format(t):
    d = copy.deepcopy(S.DEFAULTS)
    d["routines"]["morning"]["time"] = t
    assert S.validate(d)


@pytest.mark.parametrize("h,ok", [(3, True), (4, True), (6, True), (8, True), (12, True), (5, False), (24, False), (True, False), ("6", False)])
def test_every_hours_allowed_values(h, ok):
    d = copy.deepcopy(S.DEFAULTS)
    d["routines"]["gmail"]["every_hours"] = h
    assert (S.validate(d) == []) is ok


def test_page_cannot_set_chat_id(tmp_path):
    r = S.apply(tmp_path, {"telegram_chat_id": "123", "auto_drafts": "off"})
    assert r["changed"] == ["auto_drafts"]
    assert S.load(tmp_path)["telegram_chat_id"] is None


def test_routine_change_sets_pending(tmp_path):
    r = S.apply(tmp_path, {"routines": {"morning": {"time": "08:30"}}})
    assert r == {"changed": ["routines"], "scheduler_change": True}
    assert S.load(tmp_path)["scheduler_pending"] is True
    assert S.load(tmp_path)["routines"]["gmail"]["every_hours"] == 6
    S.clear_pending(tmp_path)
    assert "scheduler_pending" not in S.load(tmp_path)
    r = S.apply(tmp_path, {"summary": {"language": "en"}})
    assert r == {"changed": ["summary"], "scheduler_change": False}
    assert "scheduler_pending" not in S.load(tmp_path)


def access(tmp_path, ids=("111",)):
    f = tmp_path / "access.json"
    f.write_text(json.dumps({"allowFrom": list(ids), "secret": "x"}), encoding="utf-8")
    return f


def run_cli(monkeypatch, tmp_path, *args, tty=True):
    from hunter import datadir
    monkeypatch.setattr(datadir, "real_console", lambda: tty)
    return cli.main(["--root", str(tmp_path / "data"), "set-chat", *args])


def test_set_chat_requires_allowfrom(tmp_path, monkeypatch):
    f = access(tmp_path)
    assert run_cli(monkeypatch, tmp_path, "--id", "111", "--yes", "--access-file", str(f)) == 0
    assert S.load(tmp_path / "data")["telegram_chat_id"] == "111"
    before = (tmp_path / "data" / "settings.json").read_bytes()
    assert run_cli(monkeypatch, tmp_path, "--id", "222", "--yes", "--access-file", str(f)) == 1
    assert (tmp_path / "data" / "settings.json").read_bytes() == before


def test_set_chat_missing_access_file_refused(tmp_path, monkeypatch):
    assert run_cli(monkeypatch, tmp_path, "--id", "111", "--yes", "--access-file", str(tmp_path / "none.json")) == 1
    assert not (tmp_path / "data" / "settings.json").exists()


def test_set_chat_needs_yes_or_terminal(tmp_path, monkeypatch):
    f = access(tmp_path)
    assert run_cli(monkeypatch, tmp_path, "--id", "111", "--access-file", str(f), tty=False) == 1
    assert run_cli(monkeypatch, tmp_path, "--id", "111", "--yes", "--access-file", str(f), tty=False) == 1
    monkeypatch.setattr("builtins.input", lambda *_: "no")
    assert run_cli(monkeypatch, tmp_path, "--id", "111", "--access-file", str(f)) == 1
    assert not (tmp_path / "data" / "settings.json").exists()


def test_set_chat_subprocess_refuses_without_tty(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp_path), "set-chat", "--id", "111", "--yes"],
                       capture_output=True, text=True, input="")
    assert r.returncode == 1 and not (tmp_path / "settings.json").exists()


def test_default_access_path_order():
    assert S.default_access_file({"TELEGRAM_STATE_DIR": "/s"}) == Path("/s/access.json")
    assert S.default_access_file({"CLAUDE_CONFIG_DIR": "/c"}) == Path("/c/channels/telegram/access.json")


def test_apply_cli_and_show(tmp_path, capsys):
    p = tmp_path / "in.json"
    p.write_text(json.dumps({"auto_drafts": "off"}), encoding="utf-8")
    assert cli.main(["--root", str(tmp_path), "apply", "--in", str(p)]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] == ["auto_drafts"]
    p.write_text(json.dumps({"auto_drafts": "all"}), encoding="utf-8")
    assert cli.main(["--root", str(tmp_path), "apply", "--in", str(p)]) == 1


@pytest.mark.parametrize("v", [True, 1.0])
def test_version_must_be_int_one(tmp_path, v):
    with pytest.raises(ValueError):
        S.apply(tmp_path, {"version": v})
    d = copy.deepcopy(S.DEFAULTS)
    d["version"] = v
    assert S.validate(d)


@pytest.mark.parametrize("cid", ["²", "١٢", "-5", ""])
def test_chat_id_ascii_digits_only(tmp_path, cid):
    f = access(tmp_path, ids=(cid,))
    with pytest.raises(ValueError):
        S.set_chat(tmp_path / "data", cid, f)


@pytest.mark.parametrize("content", ["{not json", "[1]", json.dumps({"auto_drafts": "all"}), json.dumps({"routines": 5}), "[" * 100000], ids=["corrupt", "nondict", "wide", "badtype", "deep"])
def test_bad_stored_settings_refused_untouched(tmp_path, content, capsys):
    f = tmp_path / "settings.json"
    f.write_text(content, encoding="utf-8")
    before = f.read_bytes()
    with pytest.raises(ValueError):
        S.load(tmp_path)
    p = tmp_path / "in.json"
    p.write_text(json.dumps({"auto_drafts": "off"}), encoding="utf-8")
    for argv in (["apply", "--in", str(p)], ["show"], ["clear-pending"]):
        assert cli.main(["--root", str(tmp_path), *argv]) == 1
    assert f.read_bytes() == before


def test_deeply_nested_page_refused(tmp_path):
    p = tmp_path / "in.json"
    p.write_text("[" * 100000, encoding="utf-8")
    assert cli.main(["--root", str(tmp_path), "apply", "--in", str(p)]) == 1
    assert not (tmp_path / "settings.json").exists()


def test_set_chat_env_access_override(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_HUNTER_TELEGRAM_ACCESS", str(access(tmp_path, ids=("333",))))
    assert run_cli(monkeypatch, tmp_path, "--id", "333", "--yes") == 0
    assert S.load(tmp_path / "data")["telegram_chat_id"] == "333"


def test_set_chat_refuses_null_device_stdin(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp_path), "set-chat", "--id", "111", "--yes"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and r.stderr.strip() == CONSOLE_REFUSAL and not (tmp_path / "settings.json").exists()


CONSOLE_REFUSAL = "Refused: run this in your own terminal (a separate PowerShell or Terminal window, not ! in Claude Code); the script needs a real console."

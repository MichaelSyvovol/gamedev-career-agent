from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from .datadir import write_atomic

DEFAULTS: dict = {
    "version": 1,
    "routines": {"morning": {"enabled": True, "time": "09:00"},
                 "gmail": {"enabled": True, "every_hours": 6},
                 "nightly": {"enabled": True, "time": "02:00"}},
    "auto_drafts": "priority",
    "summary": {"telegram": True, "language": "uk"},
    "telegram_chat_id": None,
}
EVERY_HOURS = (3, 4, 6, 8, 12)
_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
_SHAPE = {"morning": {"enabled", "time"}, "gmail": {"enabled", "every_hours"}, "nightly": {"enabled", "time"}}
_TOP = set(DEFAULTS) | {"scheduler_pending"}


def validate(data: dict) -> list[str]:
    """Problems with a full settings dict; empty list means valid. No value here can widen access."""
    if not isinstance(data, dict):
        return ["settings must be an object"]
    errs = [f"unknown key {k!r}" for k in data if k not in _TOP]
    if not (type(data.get("version")) is int and data["version"] == 1):
        errs.append("version must be 1")
    routines = data.get("routines")
    if not isinstance(routines, dict):
        errs.append("routines must be an object")
    else:
        errs += [f"unknown routine {k!r}" for k in routines if k not in _SHAPE]
        for name, keys in _SHAPE.items():
            r = routines.get(name)
            if not isinstance(r, dict):
                errs.append(f"routines.{name} must be an object")
                continue
            errs += [f"unknown key routines.{name}.{k}" for k in r if k not in keys]
            if not isinstance(r.get("enabled"), bool):
                errs.append(f"routines.{name}.enabled must be true or false")
            if "time" in keys and not (isinstance(r.get("time"), str) and _TIME.fullmatch(r["time"])):
                errs.append(f"routines.{name}.time must be HH:MM, 00:00-23:59")
            if "every_hours" in keys and not (type(r.get("every_hours")) is int and r["every_hours"] in EVERY_HOURS):
                errs.append(f"routines.{name}.every_hours must be one of {list(EVERY_HOURS)}")
    if data.get("auto_drafts") not in ("priority", "off"):
        errs.append("auto_drafts must be 'priority' or 'off'")
    s = data.get("summary")
    if not isinstance(s, dict):
        errs.append("summary must be an object")
    else:
        errs += [f"unknown key summary.{k}" for k in s if k not in ("telegram", "language")]
        if not isinstance(s.get("telegram"), bool):
            errs.append("summary.telegram must be true or false")
        if s.get("language") not in ("uk", "en"):
            errs.append("summary.language must be 'uk' or 'en'")
    c = data.get("telegram_chat_id")
    if c is not None and not (isinstance(c, str) and c.isascii() and c.isdigit()):
        errs.append("telegram_chat_id must be null or digits")
    if "scheduler_pending" in data and not isinstance(data["scheduler_pending"], bool):
        errs.append("scheduler_pending must be true or false")
    return errs


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def _path(root) -> Path:
    return Path(root) / "settings.json"


def load(root) -> dict:
    """Stored settings merged over DEFAULTS; a corrupt or invalid file raises ValueError."""
    try:
        stored = json.loads(_path(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)
    except (OSError, ValueError, RecursionError) as e:
        raise ValueError(f"settings.json unreadable: {e}")
    if not isinstance(stored, dict):
        raise ValueError("settings.json must be an object")
    merged = _merge(DEFAULTS, stored)
    errs = validate(merged)
    if errs:
        raise ValueError("settings.json invalid: " + "; ".join(errs))
    return merged


def _save(root, data: dict) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    write_atomic(_path(root), json.dumps(data, ensure_ascii=False, indent=2))


def apply(root, page: dict) -> dict:
    """Merge untrusted page settings. Raises ValueError (file untouched) on any problem."""
    if not isinstance(page, dict):
        raise ValueError("page settings must be an object")
    page = {k: v for k, v in page.items() if k != "telegram_chat_id"}
    bad = [k for k in page if k not in ("routines", "auto_drafts", "summary", "version")]
    if bad:
        raise ValueError("refused keys: " + ", ".join(sorted(bad)))
    cur = load(root)
    new = _merge(cur, page)
    errs = validate(new)
    if errs:
        raise ValueError("; ".join(errs))
    changed = [k for k in ("routines", "auto_drafts", "summary") if new[k] != cur[k]]
    sched = "routines" in changed
    if sched:
        new["scheduler_pending"] = True
    if changed:
        _save(root, new)
    return {"changed": changed, "scheduler_change": sched}


def clear_pending(root) -> None:
    data = load(root)
    data.pop("scheduler_pending", None)
    _save(root, data)


def default_access_file(env=None) -> Path:
    env = os.environ if env is None else env
    if env.get("TELEGRAM_STATE_DIR"):
        return Path(env["TELEGRAM_STATE_DIR"]) / "access.json"
    base = Path(env["CLAUDE_CONFIG_DIR"]) if env.get("CLAUDE_CONFIG_DIR") else Path.home() / ".claude"
    return base / "channels" / "telegram" / "access.json"


def in_allow_from(access_file: Path, chat_id: str) -> bool:
    """Reads only the allowFrom list; nothing else from the file is kept or shown."""
    try:
        allow = json.loads(Path(access_file).read_text(encoding="utf-8")).get("allowFrom")
    except (OSError, ValueError, AttributeError):
        raise ValueError(f"cannot read the Telegram access file {access_file}")
    return isinstance(allow, list) and chat_id in {str(x) for x in allow}


def set_chat(root, chat_id: str, access_file: Path) -> None:
    if not (isinstance(chat_id, str) and chat_id.isascii() and chat_id.isdigit()):
        raise ValueError("chat id must be digits")
    if not in_allow_from(access_file, chat_id):
        raise ValueError("that chat id is not in the Telegram plugin's allowFrom")
    data = load(root)
    data["telegram_chat_id"] = chat_id
    _save(root, data)

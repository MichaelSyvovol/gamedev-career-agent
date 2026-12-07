import argparse
import json
import math
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import datadir  # noqa: E402
from hunter.datadir import resolve_data_dir, write_atomic  # noqa: E402

MIN_GAP_S = 12
JITTER_S = 8
MAX_SLEEP_S = 60  # above every site's gap plus jitter
DAILY_CAP = 40
COOLDOWN_S = 24 * 3600
SITE_LIMITS = {"linkedin.com": (8, 20), "facebook.com": (8, 20)}  # (daily cap, min gap s)
ONCE_TTL_S = 24 * 3600
GATE_DEDUPE_S = 120
QUEUE_FILE = "browse-queue.json"
PRESET_FILE = Path(__file__).resolve().parent.parent / "presets" / "gamedev" / "sources.json"
OPTIN_FILE = "browse-optin.json"
LOG_FILE = "browse-log.jsonl"
TERMS_FILE = "sources.json"  # the discover terms-check record, in the data folder
SHARED_SUFFIXES = frozenset({"com.ua", "org.ua", "net.ua", "co.uk", "org.uk", "com.au", "github.io", "gitlab.io", "blogspot.com",
                             "pages.dev", "vercel.app", "netlify.app", "herokuapp.com", "web.app"})


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _covers(parent: str, host: str) -> bool:
    return host == parent or host.endswith("." + parent)


def _consentable(host: str) -> bool:
    return "." in host and host not in SHARED_SUFFIXES


def consent_key(sites: dict, host: str) -> str | None:
    if host in sites:
        return host
    return max((k for k in sites if _consentable(k) and _covers(k, host)), key=len, default=None)


def _canon(site: str) -> str:
    site = site.lower().removeprefix("www.")
    return next((k for k in SITE_LIMITS if _covers(k, site)), site)


def preset_sites(path: Path = PRESET_FILE) -> list[str]:
    # Only entries with access "public-html" are opted in; login, api, paste, telegram and facebook entries are never browsed.
    out = []
    for cat in _read_json(path, {}).get("sources", []):
        for e in cat.get("entries", []):
            host = (urlparse(e.get("url", "")).hostname or "").removeprefix("www.")
            if host and e.get("access") == "public-html" and _canon(host) not in SITE_LIMITS and host not in out:
                out.append(host)
    return out


def _terms_ok(root: Path, host: str) -> bool:
    """The terms check passed for this host or a parent: its <data>/sources.json record has opted_in true."""
    records = _read_json(root / TERMS_FILE, {})
    records = records.get("sites") if isinstance(records, dict) else None
    key = consent_key(records, host.lower().removeprefix("www.")) if isinstance(records, dict) else None
    return bool(key) and isinstance(records[key], dict) and records[key].get("opted_in") is True


def _preset_urls(preset: Path) -> dict[str, str]:
    """url -> host for every preset entry: all of them are job boards that need a terms record."""
    out = {}
    for cat in _read_json(preset, {}).get("sources", []):
        for e in cat.get("entries", []):
            host = (urlparse(e.get("url") or "").hostname or "").lower()
            if host:
                out[e["url"]] = host
    return out


def board_without_terms(root: Path, site: str, preset: Path = PRESET_FILE) -> bool:
    site = site.lower().removeprefix("www.")
    hosts = {h.removeprefix("www.") for h in _preset_urls(preset).values()}
    return any(_covers(h, site) for h in hosts) and not _terms_ok(root, site)


def _seed(root: Path, q: dict, path: Path, preset: Path) -> int:
    """Add the preset listing URLs of each consented, terms-checked site when it has nothing pending; drop pending
    preset URLs of sites without a terms record. Reads the opt-in and terms files, never writes them."""
    sites = _read_json(root / OPTIN_FILE, {}).get("sites", {})
    url_host = _preset_urls(preset)
    dropped = 0
    for v in q.values():
        keep = [u for u in v["pending"] if u not in url_host or _terms_ok(root, url_host[u])]
        dropped += len(v["pending"]) - len(keep)
        v["pending"] = keep
    if dropped:
        print(f"dropped {dropped} pending preset URL(s) of sites without a terms record opted in", file=sys.stderr)
    found: dict[str, list[str]] = {}
    for cat in _read_json(preset, {}).get("sources", []):
        for e in cat.get("entries", []):
            url = e.get("url")
            host = (urlparse(url or "").hostname or "").lower()
            if url and e.get("access") == "public-html" and host and consent_key(sites, host) and _terms_ok(root, host):
                found.setdefault(_canon(host), []).append(url)
    for site, urls in found.items():
        v = q.setdefault(site, {"pending": [], "done": []})
        if not v["pending"]:  # listing pages change daily, so a done listing URL is read again on the next seed
            v["pending"] = list(dict.fromkeys(urls))
            v["done"] = [u for u in v["done"] if u not in v["pending"]]
    root.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(q, ensure_ascii=False, indent=1))
    print(json.dumps({s: len(v["pending"]) for s, v in q.items()}))
    return 0


def _queue(root: Path, a) -> int:
    path = root / QUEUE_FILE
    q = _read_json(path, {})
    if a.sub == "seed":
        return _seed(root, q, path, a.preset_file or PRESET_FILE)
    site = _canon(a.site[0]) if a.site else None
    if a.sub == "status":
        print(json.dumps({s: len(v["pending"]) for s, v in q.items()}))
        return 0
    if not site:
        print("--site is required", file=sys.stderr)
        return 2
    e = q.setdefault(site, {"pending": [], "done": []})
    if a.sub == "add":
        for u in a.url:
            if u not in e["pending"] and u not in e["done"]:
                e["pending"].append(u)
    elif a.sub == "next":
        print("\n".join(e["pending"][: a.n]))
        return 0
    else:
        for u in a.url:
            if u in e["pending"]:
                e["pending"].remove(u)
            if u not in e["done"]:
                e["done"].append(u)
    root.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(q, ensure_ascii=False, indent=1))
    return 0


def _events(root: Path, key: str) -> list[dict]:
    try:
        lines = (root / LOG_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        t = e.get("t") if isinstance(e, dict) else None
        if isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) and isinstance(e.get("site"), str) and _covers(key, e["site"]):
            out.append(e)
    return out


def _verdict(root: Path, site: str, now: float, preset: Path = PRESET_FILE):
    """Consent, terms, cooldown and cap rules: (code, message, key, events today, cap, gap, last event time)."""
    sites = _read_json(root / OPTIN_FILE, {}).get("sites", {})
    key = consent_key(sites, site)
    entry = sites.get(key) if key else None
    if entry is None:
        return 2, f"{site} is not opted in; only the owner can opt in, in their own terminal (not ! in Claude Code): browse_budget.py optin --site {site} --yes", key, 0, 0, 0, 0
    if entry.get("scope") == "once" and now - entry.get("opted_in_at", 0) > ONCE_TTL_S:
        return 2, f"{site}: the one-time consent expired 24 h after opt-in; ask the owner to opt in again", key, 0, 0, 0, 0
    if board_without_terms(root, site, preset):
        return 2, f"{site} is a job board without a terms record opted in (<data>/{TERMS_FILE}); run the discover terms check first", key, 0, 0, 0, 0
    cap, gap = SITE_LIMITS.get(key, (DAILY_CAP, MIN_GAP_S))
    ev = _events(root, key)
    blocked = [e["t"] for e in ev if e.get("status") == "blocked"]
    today = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
    n = sum(1 for e in ev if datetime.fromtimestamp(e["t"], timezone.utc).date().isoformat() == today)
    last = max((e["t"] for e in ev), default=0)
    if blocked and now - max(blocked) < COOLDOWN_S:
        return 3, f"cooldown: the site blocked or challenged a read; stop for {int((COOLDOWN_S - (now - max(blocked))) / 3600) + 1} h", key, n, cap, gap, last
    if n >= cap:
        return 3, f"daily cap of {cap} page loads reached for {key}", key, n, cap, gap, last
    return 0, "", key, n, cap, gap, last


def check(root: Path, site: str, now: float, preset: Path = PRESET_FILE, sleep: bool = False) -> tuple[int, str]:
    code, msg, _, n, cap, gap, last = _verdict(root, site, now, preset)
    if code:
        return code, msg
    wait = max(0.0, last + gap + random.uniform(0, JITTER_S) - now)
    if sleep:  # headless runs have no shell sleep, so the wait happens here
        wait = min(wait, MAX_SLEEP_S)
        time.sleep(wait)
        return 0, f"ok: waited {wait:.0f} s, load the page now ({n}/{cap} today)"
    return 0, f"ok: wait {wait:.0f} s before the next page load ({n}/{cap} today)"


def reserve(root: Path, site: str, now: float) -> tuple[int, str]:
    """The gate's own page-load reservation: check's rules without jitter, then one log line."""
    code, msg, key, _, _, gap, last = _verdict(root, site, now)
    if code:
        return code, msg
    if now < last + gap:
        return 4, f"wait {last + gap - now:.0f} s: at least {gap} s between page loads on {key}"
    root.mkdir(parents=True, exist_ok=True)
    # shortcut: plain append without a lock, so two parallel loads can both pass the gap; add a lock file if parallel browser calls appear
    with open(root / LOG_FILE, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"t": now, "site": key, "src": "gate"}) + "\n")
    return 0, "reserved"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Per-site budget for slow browser reads. Opt-in is owner-only (terminal).")
    ap.add_argument("action", choices=("check", "record", "optin", "status", "queue"))
    ap.add_argument("sub", nargs="?", choices=("add", "next", "done", "status", "seed"))
    ap.add_argument("--site", action="append")
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--scope", choices=("always", "once"), default="always")
    ap.add_argument("--preset", choices=("gamedev",))
    ap.add_argument("--preset-file", type=Path, default=None, help="queue seed and check: sources file (default: the gamedev preset)")
    ap.add_argument("--status", choices=("ok", "blocked"), default="ok")
    ap.add_argument("--wait", action="store_true", help="check only: sleep the printed wait (at most 60 s) before returning")
    ap.add_argument("--yes", action="store_true", help="optin only: the owner accepts the risk without the typed prompt (still needs a terminal)")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    now = time.time()
    if a.action == "queue":
        if not a.sub:
            ap.error("queue needs add, next, done, status or seed")
        return _queue(root, a)
    sites = [_canon(x) for x in a.site or []]
    if a.action == "optin" and a.preset:
        sites += [s for s in preset_sites() if s not in sites]
    if not sites:
        ap.error("--site (or --preset for optin) is required")
    site = sites[0]
    if a.action == "check":
        code, msg = check(root, site, now, a.preset_file or PRESET_FILE, a.wait)
        print(msg, file=sys.stderr if code else sys.stdout)
        return code
    if a.action == "record":
        key = consent_key(_read_json(root / OPTIN_FILE, {}).get("sites", {}), site) or site
        if a.status == "ok" and any(e.get("src") == "gate" and now - e["t"] <= GATE_DEDUPE_S for e in _events(root, key)):
            print("already recorded by the gate")
            return 0
        root.mkdir(parents=True, exist_ok=True)
        with open(root / LOG_FILE, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"t": now, "site": key, "status": a.status}) + "\n")
        return 0
    if a.action == "status":
        print(json.dumps({"optin": _read_json(root / OPTIN_FILE, {}).get("sites", {}).get(site),
                          "events_today": check(root, site, now)[1]}, ensure_ascii=False))
        return 0
    bad = [x for x in sites if not _consentable(x)]
    if bad:
        print(f"Refused: {', '.join(bad)} is a shared suffix or a single label; opt in a specific site instead.", file=sys.stderr)
        return 1
    if not datadir.real_console():
        print(datadir.CONSOLE_REFUSAL, file=sys.stderr)
        return 2
    print(f"Sites: {', '.join(sites)}\nThis site's terms may forbid automated reading. Browsing it with a browser tool, even slowly, can still\n"
          f"break those terms and may get your IP blocked. Rules the plugin follows: public pages only, no login, read only, never\n"
          f"bypass a captcha, at least {MIN_GAP_S}s between page loads, at most {DAILY_CAP} loads a day, 24 h stop after any block.")
    if not a.yes:
        try:
            answer = input("Type yes to accept this risk for these sites: ").strip().lower()
        except EOFError:
            print("No input: run it in a terminal, or add --yes to accept the risk without the prompt.", file=sys.stderr)
            return 1
        if answer != "yes":
            print("Not opted in.")
            return 1
    data = _read_json(root / OPTIN_FILE, {})
    for s in sites:
        data.setdefault("sites", {})[s] = {"opted_in_on": datetime.now(timezone.utc).date().isoformat(), "opted_in_at": now, "scope": a.scope, "owner_accepted_terms_risk": True}
    root.mkdir(parents=True, exist_ok=True)
    write_atomic(root / OPTIN_FILE, json.dumps(data, ensure_ascii=False, indent=1))
    print("Opted in (" + a.scope + "): " + ", ".join(sites))
    return 0


if __name__ == "__main__":
    sys.exit(main())

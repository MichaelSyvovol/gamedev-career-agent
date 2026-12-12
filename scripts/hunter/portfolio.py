"""Portfolio sync: read the owner's public GitHub repos and check drafted portfolio entries against them.

Reads only the public GitHub REST API, unauthenticated, and writes only to <data>/portfolio/. Publishing is never done
here: the skill shows the drafts and the owner approves every write to a profile.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from .factcheck import Problem, numbers
from .urls import public_https

API = "https://api.github.com"
UA = "career-hunter/1.0"
MAX_BYTES = 4_000_000
README_CHARS = 12000
SHORT_CHARS = 220

# Upwork limits were read on support.upwork.com on 2026-12-11. LinkedIn Featured and Contra have no checked limits:
# their short version uses a house cap so one text fits both.
PLATFORMS = {
    "upwork": {"fields": {"title": 70, "role": 100, "description": 600}, "skills_max": 5, "image_required": True,
               "limits_source": "support.upwork.com, checked 2026-12-11",
               "publish": "Upwork connector, after the owner approves the preview"},
    "linkedin": {"fields": {"short": SHORT_CHARS}, "skills_max": 0, "image_required": False,
                 "limits_source": "house cap; LinkedIn's own limit not checked",
                 "publish": "the owner pastes it into LinkedIn Featured"},
    "contra": {"fields": {"short": SHORT_CHARS}, "skills_max": 0, "image_required": False,
               "limits_source": "house cap; Contra's own limit not checked",
               "publish": "the owner pastes it into a Contra project"},
}

_LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")
_TESTS = re.compile(r"\b\d[\d,]*\+?\s+(?:[a-z][a-z-]*\s+){0,2}tests?\b", re.I)
_URL = re.compile(r"https?://[^\s)>\]\"']+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"\+?\d[\d ()-]{8,}\d")


def folder(root: Path) -> Path:
    return Path(root) / "portfolio"


def _login(user: str) -> str:
    if not isinstance(user, str) or not _LOGIN.fullmatch(user) or "--" in user or user.endswith("-"):
        raise ValueError(f"invalid GitHub user name {user!r}")
    return user


def repo_name(name: str) -> str:
    if not isinstance(name, str) or not _REPO.fullmatch(name) or name in (".", ".."):
        raise ValueError(f"invalid repository name {name!r}")
    return name


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_https(newurl) or urlsplit(newurl).hostname != "api.github.com":
            raise urllib.error.HTTPError(req.full_url, code, "redirect away from api.github.com refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_HttpsOnlyRedirect)


def _get_json(url: str):
    """GET one api.github.com URL. Returns None on 404 (no release, no README)."""
    if not url.startswith(API + "/"):
        raise ValueError("only api.github.com is read")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json",
                                               "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with _opener.open(req, timeout=15) as r:
            body = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    if len(body) > MAX_BYTES:
        raise ValueError(f"response larger than {MAX_BYTES} bytes")
    return json.loads(body)


def _readme_text(payload) -> str:
    if not isinstance(payload, dict) or payload.get("encoding") != "base64":
        return ""
    try:
        text = base64.b64decode(payload.get("content") or "", validate=False).decode("utf-8", "replace")
    except (binascii.Error, ValueError):
        return ""
    return text


def test_claims(text: str) -> list[str]:
    """Phrases such as "102 mod tests" as the README states them (claims, not counted here)."""
    out: list[str] = []
    for m in _TESTS.finditer(text or ""):
        phrase = " ".join(m.group(0).split())
        if phrase.lower() not in (p.lower() for p in out):
            out.append(phrase)
    return out[:5]


def _str(v) -> str:
    return v if isinstance(v, str) else ""


def repo_facts(user: str, repo: dict, get=_get_json) -> dict:
    name = repo_name(repo.get("name"))
    base = f"{API}/repos/{quote(user)}/{quote(name)}"
    release = get(f"{base}/releases/latest")
    langs = get(f"{base}/languages") or {}
    readme = _readme_text(get(f"{base}/readme"))
    rel = None
    if isinstance(release, dict) and _str(release.get("tag_name")):
        rel = {"tag": release["tag_name"], "url": _str(release.get("html_url")),
               "published": _str(release.get("published_at"))[:10]}
    lic = repo.get("license") if isinstance(repo.get("license"), dict) else {}
    return {
        "name": name,
        "url": f"https://github.com/{user}/{name}",
        "description": _str(repo.get("description")),
        "topics": [t for t in repo.get("topics") or [] if isinstance(t, str)][:10],
        "languages": [k for k, _ in sorted(langs.items(), key=lambda kv: -kv[1]) if isinstance(k, str)][:5]
        if isinstance(langs, dict) else [],
        "license": _str(lic.get("spdx_id")),
        "pushed_at": _str(repo.get("pushed_at"))[:10],
        "release": rel,
        "test_claims": test_claims(readme),
        "readme": readme[:README_CHARS],
    }


def collect(root: Path, user: str, only: list[str] | None = None, get=_get_json, delay: float = 0.5) -> dict:
    """Read the owner's public, non-fork, non-archived repos and save their facts to portfolio/repos.json."""
    user = _login(user)
    want = {repo_name(n).lower() for n in only or []}
    listing, page = [], 1
    while page <= 10:
        batch = get(f"{API}/users/{quote(user)}/repos?type=owner&sort=pushed&per_page=100&page={page}")
        if not isinstance(batch, list) or not batch:
            break
        listing += batch
        if len(batch) < 100:
            break
        page += 1
    repos, skipped = [], []
    for r in listing:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str):
            continue
        if want and r["name"].lower() not in want:
            continue
        if r.get("fork") or r.get("archived") or r.get("private"):
            skipped.append(r["name"])
            continue
        repos.append(repo_facts(user, r, get))
        if delay:
            time.sleep(delay)
    data = {"user": user, "collected": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "repos": repos, "skipped": skipped,
            "missing": sorted(want - {r["name"].lower() for r in repos} - {s.lower() for s in skipped})}
    _write(folder(root) / "repos.json", data)
    return data


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def load_repos(root: Path) -> dict:
    return _read(folder(root) / "repos.json", {})


def load_listed(root: Path) -> dict:
    return _read(folder(root) / "listed.json", {})


def record(root: Path, platform: str, repo: str, release: str | None, url: str | None = None) -> dict:
    """Note that an entry for repo is live on platform. Called after the owner published or confirmed it."""
    if platform not in PLATFORMS:
        raise ValueError(f"unknown platform {platform!r}: use {', '.join(PLATFORMS)}")
    repo = repo_name(repo)
    if release is not None and (not isinstance(release, str) or not _REPO.fullmatch(release)):
        raise ValueError(f"invalid release tag {release!r}")
    if url is not None:
        u = urlsplit(url) if isinstance(url, str) else None
        if not u or not public_https(url) or u.query or u.fragment or len(url) > 300:
            raise ValueError("url must be a plain public https URL with no query or fragment")
    listed = load_listed(root)
    rows = [r for r in listed.get(platform, []) if isinstance(r, dict) and r.get("repo", "").lower() != repo.lower()]
    row = {"repo": repo, "release": release, "url": url, "date": datetime.now(timezone.utc).date().isoformat()}
    listed[platform] = sorted(rows + [row], key=lambda r: r["repo"].lower())
    _write(folder(root) / "listed.json", listed)
    return row


def plan(repos: dict, listed: dict) -> list[dict]:
    """Per repo and platform: new (not listed), stale (listed with an older release), current, or no-release."""
    out = []
    for r in repos.get("repos", []):
        tag = (r.get("release") or {}).get("tag")
        for platform in PLATFORMS:
            row = next((x for x in listed.get(platform, []) if isinstance(x, dict)
                        and str(x.get("repo", "")).lower() == r["name"].lower()), None)
            if row is None:
                status = "new" if tag else "no-release"
            elif tag and row.get("release") != tag:
                status = "stale"
            else:
                status = "current"
            out.append({"repo": r["name"], "platform": platform, "status": status, "release": tag,
                        "listed_release": row.get("release") if row else None})
    return out


def _source_text(facts: dict) -> str:
    rel = facts.get("release") or {}
    return "\n".join([facts.get("name", ""), facts.get("description", ""), " ".join(facts.get("topics", [])),
                      " ".join(facts.get("languages", [])), facts.get("license", ""), rel.get("tag", ""),
                      " ".join(facts.get("test_claims", [])), facts.get("readme", "")])


def _allowed_urls(user: str, facts: dict) -> list[str]:
    base = f"https://github.com/{user}/{facts['name']}".lower()
    rel = ((facts.get("release") or {}).get("url") or "").lower()
    return [base, rel] if rel else [base]


def _url_ok(url: str, allowed: list[str]) -> bool:
    u = url.rstrip("/.,;").lower()
    return any(u == a or (a and u.startswith(a + "/")) for a in allowed)


def check(draft: dict, repos: dict) -> list[Problem]:
    """Problems with one draft: limits, numbers not in the repo facts, foreign links, contact details."""
    if not isinstance(draft, dict) or not isinstance(draft.get("repo"), str):
        return [Problem("draft", "expected an object with a 'repo' name", "follow the draft schema in the skill")]
    facts = next((r for r in repos.get("repos", []) if r["name"].lower() == draft["repo"].lower()), None)
    if facts is None:
        return [Problem("repo", f"{draft['repo']!r} is not in repos.json", "run collect for this repo first")]
    out: list[Problem] = []
    tag = (facts.get("release") or {}).get("tag")
    if draft.get("release") != tag:
        out.append(Problem("release", f"draft names release {draft.get('release')!r}, latest is {tag!r}",
                           "use the latest release tag from repos.json", "block" if tag else "note"))
    source = _source_text(facts)
    src_numbers = numbers(source)
    allowed = _allowed_urls(repos.get("user", ""), facts)
    texts: list[tuple[str, str]] = []
    for platform, spec in PLATFORMS.items():
        if platform == "contra":
            continue  # LinkedIn and Contra share the one short text
        entry = draft.get(platform if platform == "upwork" else "short")
        if platform != "upwork":
            if entry is None:
                continue
            entry, platform = {"short": entry}, "short"
        if not isinstance(entry, dict):
            out.append(Problem(platform, "missing or not an object", "add the fields or leave the platform out"))
            continue
        for field_name, limit in spec["fields"].items():
            v = entry.get(field_name)
            place = field_name if platform == "short" else f"{platform}.{field_name}"
            if not isinstance(v, str) or not v.strip():
                out.append(Problem(place, "empty or missing", "write it"))
                continue
            if len(v) > limit:
                out.append(Problem(place, f"{len(v)} characters, limit {limit} ({spec['limits_source']})",
                                   f"cut it to {limit} characters or fewer"))
            texts.append((place, v))
        if spec["skills_max"]:
            skills = entry.get("skills")
            if not isinstance(skills, list) or not skills or not all(isinstance(s, str) and s.strip() for s in skills):
                out.append(Problem(f"{platform}.skills", "needs a non-empty list of skill names", "add 1 to 5 skills"))
            elif len(skills) > spec["skills_max"]:
                out.append(Problem(f"{platform}.skills", f"{len(skills)} skills, limit {spec['skills_max']}",
                                   "keep the most relevant ones"))
        if platform == "upwork":
            link = entry.get("link")
            if not isinstance(link, str) or not _url_ok(link, allowed):
                out.append(Problem("upwork.link", f"link must be the repo or its release page: {link!r}",
                                   f"use {allowed[0]}"))
            if spec["image_required"]:
                out.append(Problem("upwork.image", "Upwork needs an image for every entry",
                                   "the owner uploads it through the Upwork upload page", "note"))
    for place, text in texts:
        extra = numbers(text) - src_numbers
        if extra:
            out.append(Problem(place, f"number not in the repo facts: {', '.join(sorted(extra))}",
                               "use only numbers the README, release or repo metadata state"))
        for url in _URL.findall(text):
            if not _url_ok(url, allowed):
                out.append(Problem(place, f"link outside the repo: {url}", "remove it or link the repo itself"))
        if _EMAIL.search(text) or _PHONE.search(text):
            out.append(Problem(place, "contact details in an entry", "remove them; profiles carry contacts"))
    return out


def load_draft(root: Path, repo: str) -> dict:
    path = folder(root) / "drafts" / f"{repo_name(repo)}.json"
    return json.loads(path.read_text(encoding="utf-8"))

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import ensure_layout, resolve_data_dir, save_profile  # noqa: E402
from hunter.models import Profile  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PRESET_SCORING = ROOT / "presets" / "gamedev" / "scoring.json"
LISTS = ("authorized_regions", "excluded_companies", "critical_requirements", "skills", "target_roles")
PROFILE_KEYS = ("country", *LISTS, "relocation", "min_salary_usd_month", "cv_path", "cv_template", "community_sources")
PREF_LISTS = ("work_modes", "levels", "languages")
PREF_KEYS = (*PREF_LISTS, "timezone")
SUMMARY_ONLY = ("watchlist",)  # handed to watchlist.py add by the setup skill, not stored in the profile
COMMUNITY = {
    "telegram": re.compile(r"(https://)?t\.me/[A-Za-z0-9_+/\-]{3,}|@[A-Za-z][A-Za-z0-9_]{4,31}"),
    "facebook": re.compile(r"https://(www\.|m\.)?facebook\.com/groups/[\w.\-]+/?"),
}
SECRET = re.compile(r"password|token|secret|apikey", re.I)


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def _cv_errors(v) -> list[str]:
    if not (isinstance(v, str) and v.strip()):
        return ["cv_path must be a non-empty string"]
    path = Path(v).expanduser().resolve()
    if path.is_relative_to(ROOT):
        return ["cv_path must be outside the plugin folder (the CV stays private)"]
    return [] if path.is_file() else [f"cv_path is not a file: {v}"]


def _template_errors(v) -> list[str]:
    if isinstance(v, dict) and v.get("kind") == "gdoc" and set(v) == {"kind", "file_id"}:
        ok = isinstance(v["file_id"], str) and v["file_id"].strip()
        return [] if ok else ["cv_template.file_id must be a non-empty string"]
    if isinstance(v, dict) and v.get("kind") == "docx" and set(v) == {"kind", "path"}:
        if not (isinstance(v["path"], str) and v["path"].strip()):
            return ["cv_template.path must be a non-empty string"]
        path = Path(v["path"]).expanduser().resolve()
        if path.is_relative_to(ROOT):
            return ["cv_template.path must be outside the plugin folder (the CV stays private)"]
        if path.suffix.lower() != ".docx":
            return ["cv_template.path must end in .docx"]
        return [] if path.is_file() else [f"cv_template.path is not a file: {v['path']}"]
    return ['cv_template must be {"kind": "gdoc", "file_id": str} or {"kind": "docx", "path": str}']


def _watchlist_errors(v) -> list[str]:
    if not isinstance(v, list):
        return ["watchlist must be a list of {name, url?}"]
    errs = []
    for e in v:
        if not (isinstance(e, dict) and set(e) <= {"name", "url"} and isinstance(e.get("name"), str) and e["name"].strip()):
            errs.append(f"watchlist entry needs a name (and optional url): {e!r}")
        elif e.get("url") is not None and not (isinstance(e["url"], str) and e["url"].startswith("https://")):
            errs.append(f"watchlist url must be https: {e['url']!r}")
    return errs


def _community_errors(v) -> list[str]:
    if not (isinstance(v, dict) and set(v) <= set(COMMUNITY)):
        return ["community_sources must be an object with telegram and/or facebook lists"]
    errs = []
    for k, items in v.items():
        if not isinstance(items, list):
            errs.append(f"community_sources.{k} must be a list")
            continue
        errs += [f"invalid {k} link: {x!r}" for x in items if not (isinstance(x, str) and COMMUNITY[k].fullmatch(x.strip()))]
    return errs


def validate(a) -> list[str]:
    if not isinstance(a, dict):
        return ["answers must be a JSON object"]
    errs = [f"secret-like key rejected: {k}" for k in _keys(a) if SECRET.search(re.sub(r"[_\-\s]", "", k))]
    if errs:
        return errs
    errs = [f"unknown key: {k}" for k in a if k not in PROFILE_KEYS + PREF_KEYS + SUMMARY_ONLY]
    if not (isinstance(a.get("country"), str) and a["country"].strip()):
        errs.append("country is required (non-empty string)")
    for k in LISTS + PREF_LISTS:
        if k in a and not (isinstance(a[k], list) and all(isinstance(x, str) for x in a[k])):
            errs.append(f"{k} must be a list of strings")
    if "relocation" in a and not isinstance(a["relocation"], bool):
        errs.append("relocation must be true or false")
    m = a.get("min_salary_usd_month")
    if m is not None and (isinstance(m, bool) or not isinstance(m, int) or m < 0):
        errs.append("min_salary_usd_month must be a non-negative integer or null")
    if "timezone" in a and not isinstance(a["timezone"], str):
        errs.append("timezone must be a string")
    if "cv_path" in a:
        errs += _cv_errors(a["cv_path"])
    if "cv_template" in a:
        errs += _template_errors(a["cv_template"])
    if "watchlist" in a:
        errs += _watchlist_errors(a["watchlist"])
    if "community_sources" in a:
        errs += _community_errors(a["community_sources"])
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate setup answers and write profile, preferences and scoring files.")
    ap.add_argument("--answers", type=Path, required=True)
    ap.add_argument("--confirm", action="store_true", help="write the files (without it only a summary is shown)")
    ap.add_argument("--data-dir", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        answers = json.loads(a.answers.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"cannot read answers: {e}", file=sys.stderr)
        return 1
    errs = validate(answers)
    if errs:
        print("answers rejected:\n" + "\n".join(f"- {e}" for e in errs), file=sys.stderr)
        return 1
    profile = {"country": answers["country"], "authorized_regions": [], "relocation": False,
               "min_salary_usd_month": None, "excluded_companies": [], "critical_requirements": [],
               "skills": [], "target_roles": [], "cv_path": None,
               **{k: answers[k] for k in PROFILE_KEYS if k in answers}}
    root = a.data_dir or resolve_data_dir()
    if "cv_template" not in answers:  # a re-run without the answer keeps the imported template
        try:
            old = json.loads((root / "profile.json").read_text(encoding="utf-8")).get("cv_template")
        except (OSError, ValueError, AttributeError):
            old = None
        profile["cv_template"] = old
    if "community_sources" in answers:
        profile["community_sources"] = {k: [x.strip() for x in v] for k, v in answers["community_sources"].items()}
    prefs = {k: answers[k] for k in PREF_KEYS if k in answers}
    for k in PROFILE_KEYS + PREF_KEYS + SUMMARY_ONLY:
        v = profile.get(k) if k in profile else prefs.get(k, answers.get(k))
        shown = "unset" if k not in answers or v in (None, [], "") else json.dumps(v, ensure_ascii=False)
        print(f"{k}: {shown}")
    if not a.confirm:
        print("Nothing written. Re-run with --confirm after the owner has approved this summary.")
        return 2
    ensure_layout(root)
    save_profile(root, Profile.from_dict(profile))
    (root / "preferences.json").write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")
    preset = json.loads(PRESET_SCORING.read_text(encoding="utf-8"))
    (root / "scoring.json").write_text(
        json.dumps({"weights": preset["weights"], "min_known_share": preset["min_known_share"]}, indent=2),
        encoding="utf-8")
    print(f"Written to {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

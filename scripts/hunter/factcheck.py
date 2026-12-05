from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .models import Profile

SUPPORTED_CV = (".txt", ".md")
SOURCE_KINDS = ("cv", "posting", "none")

_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'",
                         "“": '"', "”": '"', "„": '"', "‟": '"',
                         "‐": "-", "‑": "-", "‒": "-", "–": "-",
                         "—": "-", "―": "-", "−": "-"})
# shortcut: English number words only, extend when Ukrainian drafts arrive
_WORDS = {w: str(i) for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split(), 1)}
_NUM = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?(k?)|\b(" + "|".join(_WORDS) + r")\b")


class CvUnavailable(ValueError):
    pass


@dataclass
class Problem:
    place: str
    problem: str
    fix: str
    severity: str = "block"  # block|note


def load_cv_text(profile: Profile) -> str:
    if not profile.cv_path:
        raise CvUnavailable("no cv_path in the profile; run setup to add the path to your CV")
    path = Path(profile.cv_path)
    if path.suffix.lower() not in SUPPORTED_CV:
        raise CvUnavailable(f"unsupported CV format {path.suffix or '(none)'}: export a .txt or .md copy")
    if not path.is_file():
        raise CvUnavailable(f"CV file not found: {path}")
    return path.read_text(encoding="utf-8-sig")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_QUOTES).casefold()
    return " ".join(s.split())


def numbers(s: str) -> set[str]:
    out = set()
    for m in _NUM.finditer(norm(s)):
        if m.group(2):
            out.add(_WORDS[m.group(2)])
            continue
        raw = m.group(0).replace(",", "")
        if m.group(1):
            raw = str(int(float(raw[:-1]) * 1000))
        out.add(raw)
    return out


def _texts(source_text: str | tuple[str, ...]) -> tuple[str, ...]:
    return (source_text,) if isinstance(source_text, str) else tuple(source_text)


def _check_quote(place: str, text, source, source_text: str | tuple[str, ...], label: str) -> list[Problem]:
    """source_text: one text, or several (template mode); a quote must lie wholly inside one of them."""
    if not isinstance(text, str) or not text.strip():
        return [Problem(place, "empty or missing text", "write the text or remove the entry")]
    if not isinstance(source, str) or not source.strip():
        return [Problem(place, f"no source quote for: {text[:60]}", f"add a verbatim quote from the {label}")]
    out = []
    if not any(norm(source) in norm(t) for t in _texts(source_text)):
        out.append(Problem(place, f"source quote is not verbatim in the {label}: {source[:60]}",
                           f"copy the quote exactly from the {label}"))
    extra = numbers(text) - numbers(source)
    if extra:
        out.append(Problem(place, f"number not in the source quote: {', '.join(sorted(extra))}",
                           "use the exact number from the source"))
    return out


def check_cv(doc: dict, cv_text: str | tuple[str, ...], bullets: dict[str, str] | None = None) -> list[Problem]:
    """bullets (template mode): bullet id -> template text; an item that keeps its bullet's text needs no quote."""
    if not isinstance(doc, dict) or not isinstance(doc.get("sections"), list) or not doc["sections"]:
        return [Problem("cv", "expected an object with a non-empty 'sections' list", "follow the cv.json schema")]
    out = []
    for i, sec in enumerate(doc["sections"]):
        where = f"sections[{i}]"
        if not isinstance(sec, dict) or not isinstance(sec.get("items"), list):
            out.append(Problem(where, "section must be an object with an 'items' list", "follow the cv.json schema"))
            continue
        if not isinstance(sec.get("heading"), str) or not sec["heading"].strip():
            out.append(Problem(where, "section has no heading", "add a heading"))
        for j, item in enumerate(sec["items"]):
            place = f"{where}.items[{j}]"
            if not isinstance(item, dict):
                out.append(Problem(place, "item must be an object with text and source", "follow the cv.json schema"))
                continue
            bid = item.get("bullet")
            if bullets and isinstance(bid, str) and bid in bullets and item.get("text") == bullets[bid]:
                continue
            out += _check_quote(place, item.get("text"), item.get("source"), cv_text, "CV")
    return out


def check_message(doc: dict, cv_text: str | tuple[str, ...], posting_text: str) -> list[Problem]:
    if not isinstance(doc, dict) or not isinstance(doc.get("sentences"), list) or not doc["sentences"]:
        return [Problem("message", "expected an object with a non-empty 'sentences' list", "follow the letter.json schema")]
    out = []
    subject = doc.get("subject")
    if subject is not None:
        if not isinstance(subject, str):
            out.append(Problem("subject", "subject must be a string or null", "fix the subject"))
        else:
            extra = numbers(subject) - set().union(*map(numbers, _texts(cv_text))) - numbers(posting_text)
            if extra:
                out.append(Problem("subject", f"number not in the CV or posting: {', '.join(sorted(extra))}",
                                   "use only numbers from the CV or posting"))
    for i, s in enumerate(doc["sentences"]):
        place = f"sentences[{i}]"
        if not isinstance(s, dict):
            out.append(Problem(place, "sentence must be an object", "follow the letter.json schema"))
            continue
        kind, text = s.get("source_kind"), s.get("text")
        if kind not in SOURCE_KINDS:
            out.append(Problem(place, f"source_kind must be one of {', '.join(SOURCE_KINDS)}", "fix source_kind"))
        elif kind == "none":
            if not isinstance(text, str) or not text.strip():
                out.append(Problem(place, "empty or missing text", "write the sentence or remove it"))
            elif numbers(text):
                out.append(Problem(place, "a sentence with source_kind none holds a number", "add a source quote or remove the number"))
        else:
            src_text, label = (cv_text, "CV") if kind == "cv" else (posting_text, "posting")
            out += _check_quote(place, text, s.get("source"), src_text, label)
    return out


def content_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

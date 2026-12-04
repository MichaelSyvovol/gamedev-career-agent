from __future__ import annotations

import re
from pathlib import Path

MIN_SAMPLES = 3
MIN_WORDS = 40
_PATTERNS = (r"[\w.+-]+@[\w-]+\.[\w.-]+", r"https?://\S+|www\.\S+", r"\+?\d[\d\s().-]{7,}\d")


def sample_files(root: Path, lang: str) -> list[Path]:
    d = root / "voice" / "samples" / lang
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.iterdir()):
        if p.suffix in (".txt", ".md") and p.is_file():
            if len(p.read_text(encoding="utf-8", errors="replace").split()) >= MIN_WORDS:
                out.append(p)
    return out


def inventory(root: Path) -> dict[str, int]:
    base = root / "voice" / "samples"
    if not base.is_dir():
        return {}
    counts = {d.name: len(sample_files(root, d.name)) for d in sorted(base.iterdir()) if d.is_dir()}
    return {k: v for k, v in counts.items() if v}


def status(n: int) -> str:
    if n < MIN_SAMPLES:
        return "neutral"
    return "tentative" if n < 5 else "provisional" if n < 8 else "reliable"


ORDER = ("neutral", "tentative", "provisional", "reliable")


def profile_cap(root: Path, lang: str) -> str | None:
    """Confidence the profile file itself declares; it may only lower the count-based status."""
    f = root / "voice" / f"profile-{lang}.md"
    try:
        m = re.search(r"^- Confidence:\s*(?:tentative;\s*)?(borrowed|tentative|provisional|reliable)", f.read_text(encoding="utf-8"), re.M | re.I)
    except OSError:
        return None
    return m.group(1).lower() if m else None


def effective_status(n: int, cap: str | None = None) -> str:
    st = status(n)
    return cap if cap in ORDER and ORDER.index(cap) < ORDER.index(st) else st


def label(lang: str, n: int, cap: str | None = None) -> str:
    if cap == "borrowed" and n < MIN_SAMPLES:
        return f"Voice: tentative profile borrowed from another language at the owner's instruction ({n} {lang} samples)"
    if n < MIN_SAMPLES:
        return f"Voice: neutral professional register ({n} {lang} samples; a voice profile needs {MIN_SAMPLES})"
    return f"Voice: {effective_status(n, cap)} profile ({n} {lang} samples)"


def _words(s: str) -> list[str]:
    return re.findall(r"\w+", s.casefold())


def leaks(profile_text: str, samples: list[str], n: int = 8) -> list[str]:
    found = [m.group(0) for p in _PATTERNS for m in re.finditer(p, profile_text)]
    pw = _words(profile_text)
    runs = {" ".join(pw[i:i + n]) for i in range(len(pw) - n + 1)}
    for s in samples:
        sw = _words(s)
        for i in range(len(sw) - n + 1):
            run = " ".join(sw[i:i + n])
            if run in runs:
                found.append(f"copied {n}-word run: {run}")
                runs.discard(run)
    return found

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.voice import MIN_WORDS  # noqa: E402
from telegram_import import flat  # noqa: E402

JOB_WORDS = re.compile(r"vacanc|position|recruit|resume|\bcv\b|hiring|\bjobs?\b|\brole\b|salary|interview|вакансі|позиці|резюме|рекрутер|зарплат|співбесід|собеседован|вакансию", re.I)


def rows(path: Path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _norm(s: str) -> str:
    return " ".join(flat(s).split()).casefold()


def owner_name(profile_csv: Path) -> str:
    r = rows(Path(profile_csv))
    return f"{r[0].get('First Name', '').strip()} {r[0].get('Last Name', '').strip()}".strip() if r else ""


def detect_lang(t: str) -> str:
    if re.search(r"[іїєґІЇЄҐ]", t):
        return "uk"
    return "ru" if re.search(r"[\u0400-\u04FF]", t) else "en"


def owner_texts(export_dir) -> list[dict]:
    d = Path(export_dir)
    me = _norm(owner_name(d / "Profile.csv"))
    out, seen = [], set()

    def add(text, kind, date=""):
        t = (text or "").strip()
        if t and (kind, t) not in seen:
            seen.add((kind, t))
            out.append({"text": t, "lang": detect_lang(t), "kind": kind, "date": date or ""})

    if me:
        mine = [r for r in rows(d / "messages.csv") if _norm(r.get("FROM", "")) == me and r.get("FOLDER", "").strip().upper() != "SPAM"]
        # FOLDER is the mailbox folder (INBOX/ARCHIVE), not sent/received, so identity comes from the sender profile URL
        url = Counter(r.get("SENDER PROFILE URL", "").strip() for r in mine if r.get("SENDER PROFILE URL", "").strip()).most_common(1)
        for r in mine:
            if url and r.get("SENDER PROFILE URL", "").strip() not in ("", url[0][0]):
                continue
            c = r.get("CONTENT", "")
            add(c, "job-message" if JOB_WORDS.search(f"{r.get('SUBJECT', '')} {r.get('CONVERSATION TITLE', '')} {c}") else "message", r.get("DATE"))
    for r in rows(d / "Profile.csv"):
        add(r.get("Summary"), "summary")
    for r in rows(d / "Profile Summary.csv"):
        add(r.get("Profile Summary"), "summary")
    for r in rows(d / "Positions.csv"):
        add(r.get("Description"), "position", r.get("Started On"))
    for r in rows(d / "Projects.csv"):
        add(r.get("Description"), "project", r.get("Started On"))
    for r in rows(d / "Recommendations_Given.csv"):
        add(r.get("Text"), "recommendation", r.get("Creation Date"))
    for p in (d / "Jobs" / "Job Applicant Saved Answers.csv", d / "Job Applicant Saved Screening Question Responses.csv"):
        for r in rows(p):
            add(r.get("Answer"), "application-answer")
    for r in rows(d / "Jobs" / "Job Applications.csv"):
        for part in (r.get("Question And Answers") or "").split(" | "):
            add(_scrub(part.partition(":")[2]), "application-answer", r.get("Application Date"))
    return _dedupe(out)


def _scrub(t: str) -> str:
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+|www\.\S+|\+?\d[\d\s().-]{7,}\d", "", t)


def _key(t: str) -> str:
    s = t.strip()
    body = s.split(chr(10), 1)[1] if chr(10) in s else s.split(" ", 1)[-1]
    return " ".join(re.sub(r"\d", "", body).casefold().split())


def _dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for i in items:
        k = _key(i["text"])
        if k not in seen:
            seen.add(k)
            out.append(i)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy your own texts from a LinkedIn data export into the voice sample folder. Texts written by others are never copied.")
    ap.add_argument("--export", type=Path, required=True, help="the unzipped LinkedIn export folder")
    ap.add_argument("--min-words", type=int, default=MIN_WORDS)
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true", help="only count")
    a = ap.parse_args(argv)
    if not (a.export / "Profile.csv").is_file():
        print("refused: Profile.csv not found in the export folder", file=sys.stderr)
        return 1
    keep = [t for t in owner_texts(a.export) if len(t["text"].split()) >= a.min_words]
    counts = Counter((t["lang"], t["kind"]) for t in keep)
    for (lang, kind), n in sorted(counts.items()):
        print(f"{lang} {kind}: {n}")
    print(f"total: {len(keep)} (min {a.min_words} words)")
    if a.dry_run:
        return 0
    base = (a.root or resolve_data_dir()) / "voice" / "samples"
    for t in keep:
        d = base / ("ru-structure" if t["lang"] == "ru" else t["lang"])
        d.mkdir(parents=True, exist_ok=True)
        i = 1
        while (d / f"linkedin-{i:03d}.txt").exists():
            i += 1
        (d / f"linkedin-{i:03d}.txt").write_text(t["text"], encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_folder, load_profile, resolve_data_dir  # noqa: E402
from hunter.drafts import check_shape  # noqa: E402
from hunter.factcheck import CvUnavailable, Problem, check_cv, check_message, content_hash, load_cv_text  # noqa: E402
from hunter.voice import inventory, label, profile_cap  # noqa: E402

DRAFTS = ("cv.json", "letter.json", "email.json")


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")), None
    except (OSError, ValueError) as e:
        return None, Problem(path.name, f"cannot read {path.name}: {e}", "write valid JSON")


def _message(name: str, doc, cv_text: str | tuple[str, ...], posting: dict) -> list[Problem]:
    out = check_message(doc, cv_text, posting["text"])
    if not isinstance(doc, dict):
        return out
    kind = name.removesuffix(".json")
    if doc.get("kind") != kind:
        out.append(Problem("kind", f"kind must be '{kind}'", "fix the kind"))
    if kind == "email" and not (isinstance(doc.get("subject"), str) and doc["subject"].strip()):
        out.append(Problem("subject", "an email needs a non-empty subject", "add a subject"))
    role, company, sents = doc.get("role"), doc.get("company"), doc.get("sentences")
    if not (isinstance(role, str) and role.strip() and isinstance(company, str) and company.strip()):
        out.append(Problem("role", "role and company must be non-empty strings", "name the role and the company"))
    elif isinstance(sents, list):
        text = " ".join(s["text"] for s in sents if isinstance(s, dict) and isinstance(s.get("text"), str))
        out += check_shape(text, role, company, posting["title"])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fact-check the drafts in one job folder (never sends anything).")
    ap.add_argument("--id", required=True, help="job id")
    ap.add_argument("--data-dir", type=Path, default=None)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    root = a.data_dir or resolve_data_dir()
    try:
        folder = job_folder(root, a.id)
        cv_text, bullets = load_cv_text(load_profile(root)), None
        tpl = root / "cv-template"
        if (tpl / "template.docx").exists():  # template mode: the template's own text is CV text too
            cv_text = (cv_text, (tpl / "template.txt").read_text(encoding="utf-8-sig"))  # quotes checked per text
            meta = json.loads((tpl / "template.json").read_text(encoding="utf-8"))
            bullets = {b["id"]: b["text"] for s in meta["sections"] for blk in s["blocks"] for b in blk}
        if not folder.is_dir():
            raise ValueError(f"no job folder {folder}")
        posting = json.loads((folder / "posting.json").read_text(encoding="utf-8-sig"))
        posting = {"title": str(posting["title"]), "company": str(posting["company"]), "text": str(posting["text"]), "language": str(posting.get("language", "en"))}
    except (OSError, ValueError, KeyError, TypeError) as e:  # CvUnavailable is a ValueError
        print(f"input error: {e}", file=sys.stderr)
        return 2
    present = [n for n in DRAFTS if (folder / n).is_file()]
    if not present:
        print("input error: no cv.json, letter.json or email.json in the job folder", file=sys.stderr)
        return 2
    lang = "uk" if posting.get("language") == "uk" else "en"
    problems: list[tuple[str, Problem]] = []
    for name in present:
        doc, err = _read(folder / name)
        found = [err] if err else check_cv(doc, cv_text, bullets) if name == "cv.json" else _message(name, doc, cv_text, posting)
        problems += [(name, p) for p in found]
    blocks = [(n, p) for n, p in problems if p.severity == "block"]
    notes = [(n, p) for n, p in problems if p.severity != "block"]
    row = lambda n, p: {"place": f"{n} {p.place}", "problem": p.problem, "fix": p.fix}  # noqa: E731
    result = {
        "verdict": "problems" if blocks else "clean",
        "problems": [row(n, p) for n, p in blocks],
        "notes": [row(n, p) for n, p in notes],
        "hashes": {n: content_hash(folder / n) for n in ("posting.json", *present)},
        "voice_label": label(lang, inventory(root).get(lang, 0), profile_cap(root, lang)),
    }
    (folder / "factcheck.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for prefix, items in (("", result["problems"]), ("note ", result["notes"])):
        for it in items:
            print(f"{prefix}place: {it['place']}\nproblem: {it['problem']}\nfix: {it['fix']}\n")
    print("VERDICT: clean" if not blocks else f"VERDICT: {len(blocks)} problems")
    return 1 if blocks else 0


if __name__ == "__main__":
    sys.exit(main())

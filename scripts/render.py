import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_folder, resolve_data_dir  # noqa: E402
from hunter.docx_template import read_template, validate, write_tailored  # noqa: E402
from hunter.factcheck import content_hash  # noqa: E402
from hunter.render import ats_warnings, message_text, to_html, to_markdown, to_text  # noqa: E402

DRAFTS = ("cv.json", "letter.json", "email.json")
PLUGIN_ROOT = Path(__file__).resolve().parent.parent


def _refusal(folder: Path) -> str | None:
    try:
        check = json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))
        hashes = check["hashes"]
        if check["verdict"] != "clean":
            return "the last factcheck found problems; fix them and run factcheck.py again"
        names = {n for n in DRAFTS if (folder / n).is_file()}
        stale = sorted(n for n in names | set(hashes) if n not in hashes or not (folder / n).is_file()
                       or content_hash(folder / n) != hashes[n])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "no usable factcheck.json; run factcheck.py first"
    return f"changed since the factcheck: {', '.join(stale)}; run factcheck.py again" if stale else None


def _template_plan(tpl: Path, cv: dict) -> tuple[dict | None, list[str]]:
    """cv.json items carry "bullet": "<id>"; group them into the template's blocks in cv.json order."""
    try:
        meta = json.loads((tpl.parent / "template.json").read_text(encoding="utf-8"))
        if meta["sha256"] != content_hash(tpl):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        return None, ["json and docx differ, re-import"]  # a failed re-import can leave them mixed
    try:
        t = read_template(tpl)
    except ValueError as e:
        return None, [str(e)]
    problems, secs = [], []
    for si, sec in enumerate(cv["sections"]):  # shape already checked by factcheck
        blocks = t.sections[si]["blocks"] if si < len(t.sections) else []
        home = {b.id: bi for bi, blk in enumerate(blocks) for b in blk}
        out, last = [[] for _ in blocks], -1
        for j, it in enumerate(sec["items"]):
            bid = it.get("bullet")
            if not (isinstance(bid, str) and bid in home):
                problems.append(f"sections[{si}].items[{j}]: bullet {bid!r} is not in section {si} of the template")
                continue
            if home[bid] < last:  # cv.md follows cv.json order, so blocks stay together and in template order
                problems.append(f"sections[{si}].items[{j}]: bullet {bid}: moved across blocks "
                                "(keep each block's items together, blocks in template order)")
            last = max(last, home[bid])
            out[home[bid]].append({"id": bid, "text": it.get("text")})
        secs.append({"heading": sec.get("heading"), "blocks": out})
    plan = {"sections": secs}
    return plan, problems + validate(t, plan)


def _next_md(check: dict, files: list[str], root: Path, docx: bool = False) -> str:
    pdf = (f"PDF: run `python \"{(PLUGIN_ROOT / 'scripts' / 'pdf.py').as_posix()}\" --id <id> --docx` (converts cv.docx "
           "with Word or LibreOffice and checks pages and fonts against your template); if it refuses on pages, ask "
           "the agent to shorten the bullets, fact-check and render again." if docx else
           f"PDF: run `python \"{(PLUGIN_ROOT / 'scripts' / 'pdf.py').as_posix()}\" --id <id>` (uses an installed Chrome or Edge, no new dependency); if it fails, open `cv.html` in a browser and print to PDF (A4).")
    # wording: board.py reads NEXT.md for its email-channel phrases (hunter.board._EMAIL_APPLY)
    use = ("Which file to use: `cv.docx` for an ATS upload form (parsers read DOCX text and headings more reliably "
           "than PDF); `cv.pdf` for a person who opens the file, or when the posting asks for a PDF." if docx else
           "Which file to use: a PDF for a person who opens the file. ATS upload forms read DOCX more reliably; a DOCX "
           "needs your own CV template (ask the agent to run setup, group 6). Until then paste `cv.txt` into the form fields.")
    approve = f'python "{(PLUGIN_ROOT / "scripts" / "approve.py").as_posix()}"'
    notes = [f"- {n['place']}: {n['problem']}" for n in check.get("notes", [])] or ["- none"]
    return "\n".join([
        "# Next steps", "", "Nothing was sent.", "",
        f"Fact-check. Verdict: {check['verdict']}",
        "Notes for the owner:", *notes, "", check.get("voice_label", ""), "",
        "Files in this folder:", *[f"- {f}" for f in files], "",
        use, "", pdf, "",
        "To send or apply: the agent does not send. Ask the agent to write the exact tool input to "
        f"`{(root / 'pending').as_posix()}/<n>.json`, then run this in your own terminal and type `yes` there:", "",
        f"    {approve} --tool <tool name> --input-file {(root / 'pending').as_posix()}/<n>.json", ""])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render fact-checked drafts into the job folder (never sends anything).")
    ap.add_argument("--id", required=True, help="job id")
    ap.add_argument("--data-dir", type=Path, default=None)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    root = a.data_dir or resolve_data_dir()
    try:
        folder = job_folder(root, a.id)
    except ValueError as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    reason = _refusal(folder) if folder.is_dir() else "no such job folder"
    if reason:
        print(f"refused: {reason}", file=sys.stderr)
        return 1
    check = json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))
    load = lambda n: json.loads((folder / n).read_text(encoding="utf-8-sig"))  # noqa: E731
    out, warnings, plan = {}, [], None
    tpl = root / "cv-template" / "template.docx"
    if (folder / "cv.json").is_file():
        cv = load("cv.json")
        if tpl.exists():  # template mode: the same test as pdf.py
            plan, problems = _template_plan(tpl, cv)
            if problems:
                print(f"refused: template: {'; '.join(problems)}", file=sys.stderr)
                return 1
        try:
            p = json.loads((folder / "posting.json").read_text(encoding="utf-8-sig"))
            title = f"CV for {p['title']}, {p['company']}"
        except (OSError, ValueError, KeyError):
            title = "CV"
        out |= {"cv.md": to_markdown(cv), "cv.txt": to_text(cv), "cv.html": to_html(cv, title)}
        warnings = ats_warnings(cv)
    for src, dst in (("letter.json", "cover-letter.txt"), ("email.json", "email.txt")):
        if (folder / src).is_file():
            out[dst] = message_text(load(src))
    out["NEXT.md"] = _next_md(check, [*out, *(["cv.docx"] if plan else []), "NEXT.md"], root, plan is not None)
    if plan:
        for stale in ("cv.pdf", "cv.pdf.json"):  # made from the previous cv.docx
            (folder / stale).unlink(missing_ok=True)
        write_tailored(tpl, plan, folder / "cv.docx")
        print(folder / "cv.docx")
    for name, text in out.items():
        (folder / name).write_bytes(text.encode("utf-8"))
        print(folder / name)
    for w in warnings:
        print(f"ATS warning: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

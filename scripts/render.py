import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_dir, resolve_data_dir  # noqa: E402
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


def _next_md(check: dict, files: list[str], root: Path) -> str:
    approve = f'python "{(PLUGIN_ROOT / "scripts" / "approve.py").as_posix()}"'
    notes = [f"- {n['place']}: {n['problem']}" for n in check.get("notes", [])] or ["- none"]
    return "\n".join([
        "# Next steps", "", "Nothing was sent.", "",
        f"Fact-check. Verdict: {check['verdict']}",
        "Notes for the owner:", *notes, "", check.get("voice_label", ""), "",
        "Files in this folder:", *[f"- {f}" for f in files], "",
        f"PDF: run `python \"{(PLUGIN_ROOT / 'scripts' / 'pdf.py').as_posix()}\" --id <id>` (uses an installed Chrome or Edge, no new dependency); if it fails, open `cv.html` in a browser and print to PDF (A4).", "",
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
        folder = job_dir(root, a.id, create=False)
    except ValueError as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    reason = _refusal(folder) if folder.is_dir() else "no such job folder"
    if reason:
        print(f"refused: {reason}", file=sys.stderr)
        return 1
    check = json.loads((folder / "factcheck.json").read_text(encoding="utf-8"))
    load = lambda n: json.loads((folder / n).read_text(encoding="utf-8-sig"))  # noqa: E731
    out, warnings = {}, []
    if (folder / "cv.json").is_file():
        cv = load("cv.json")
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
    out["NEXT.md"] = _next_md(check, [*out, "NEXT.md"], root)
    for name, text in out.items():
        (folder / name).write_bytes(text.encode("utf-8"))
        print(folder / name)
    for w in warnings:
        print(f"ATS warning: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

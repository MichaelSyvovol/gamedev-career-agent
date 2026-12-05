import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_folder, resolve_data_dir  # noqa: E402
from hunter.pdfinfo import base_fonts, convert, file_hash, find_converter, page_count  # noqa: E402

CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge", "microsoft-edge")


def find_browser(env=None) -> str | None:
    env = os.environ if env is None else env
    forced = env.get("CAREER_HUNTER_BROWSER")
    if forced:
        return forced if Path(forced).is_file() else None
    found = [c for c in CANDIDATES if Path(c).is_file()] + [p for n in NAMES if (p := shutil.which(n))]
    return found[0] if found else None


def docx_mode(root: Path, folder: Path) -> int:
    docx, template = folder / "cv.docx", root / "cv-template" / "template.docx"
    side = folder / "cv.pdf.json"  # {"docx_sha256"}: readiness counts cv.pdf only for the cv.docx named here
    for f in (folder / "cv.pdf", side):  # a refusal must leave neither
        f.unlink(missing_ok=True)
    for f in (docx, template):
        if not f.is_file():
            print(f"input error: missing {f.name}", file=sys.stderr)
            return 2
    conv = find_converter()
    if not conv:
        print("no Word or LibreOffice found: page count unverified, no PDF written (or set CAREER_HUNTER_CONVERTER)", file=sys.stderr)
        return 1
    tpl_pdf = template.parent / f"template-{conv[0]}-{file_hash(template)}.pdf"
    try:
        if not (tpl_pdf.is_file() and page_count(tpl_pdf.read_bytes()) > 0):
            convert(template, tpl_pdf, conv)
            for old in template.parent.glob("template-*.pdf"):
                if old != tpl_pdf:
                    old.unlink()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_pdf = Path(tmp, "cv.pdf")
            docx_sha = hashlib.sha256(docx.read_bytes()).hexdigest()
            convert(docx, tmp_pdf, conv)
            want, got = tpl_pdf.read_bytes(), tmp_pdf.read_bytes()
            pw, pg = page_count(want), page_count(got)
            if pw == 0 or pg == 0:
                print("refused: page count unreadable (unparseable or encrypted PDF)", file=sys.stderr)
                return 1
            if pw != pg:
                print(f"refused: pages {pg} != {pw}", file=sys.stderr)
                return 1
            fw = base_fonts(want)
            if not fw:
                print("refused: template fonts unreadable", file=sys.stderr)
                return 1
            if missing := sorted(fw - base_fonts(got)):
                print(f"refused: fonts missing: {', '.join(missing)}", file=sys.stderr)
                return 1
            shutil.move(str(tmp_pdf), folder / "cv.pdf")
            side.write_text(json.dumps({"docx_sha256": docx_sha}), encoding="utf-8")
    except (RuntimeError, OSError, MemoryError, ValueError, zlib.error) as e:
        print(f"refused: conversion or PDF check failed: {e}", file=sys.stderr)
        return 1
    print(f"wrote {folder / 'cv.pdf'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Print <job>/cv.html to cv.pdf with an installed Chrome or Edge (headless, no network).")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path)
    ap.add_argument("--id", required=True)
    ap.add_argument("--docx", action="store_true", help="convert cv.docx and check it against the owner's template")
    a = ap.parse_args()
    root = a.root or resolve_data_dir()
    try:
        folder = job_folder(root, a.id)
    except ValueError as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    if a.docx:
        return docx_mode(root, folder)
    if (root / "cv-template" / "template.docx").exists():
        for f in ("cv.pdf", "cv.pdf.json"):
            (folder / f).unlink(missing_ok=True)
        print("refused: template mode: use --docx", file=sys.stderr)
        return 1
    html = folder / "cv.html"
    if not html.is_file():
        print("input error: no cv.html; run render.py first", file=sys.stderr)
        return 2
    browser = find_browser()
    if not browser:
        print("no Chrome or Edge found: open cv.html in a browser and print to PDF (A4), or set CAREER_HUNTER_BROWSER", file=sys.stderr)
        return 1
    out = folder / "cv.pdf"
    with tempfile.TemporaryDirectory() as profile:
        cmd = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
               f"--print-to-pdf={out}", html.resolve().as_uri()]
        try:
            subprocess.run(cmd, capture_output=True, timeout=90, check=False)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"browser failed: {e}", file=sys.stderr)
            return 1
    if not out.is_file() or out.stat().st_size == 0:
        print("the browser produced no PDF: open cv.html and print to PDF (A4)", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

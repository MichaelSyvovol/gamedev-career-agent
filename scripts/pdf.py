import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_folder, resolve_data_dir  # noqa: E402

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


def main() -> int:
    ap = argparse.ArgumentParser(description="Print <job>/cv.html to cv.pdf with an installed Chrome or Edge (headless, no network).")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path)
    ap.add_argument("--id", required=True)
    a = ap.parse_args()
    try:
        folder = job_folder(a.root or resolve_data_dir(), a.id)
    except ValueError as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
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

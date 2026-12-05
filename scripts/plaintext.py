import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.plaintext import html_to_text

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="HTML to plain text on stdout.")
    ap.add_argument("--in", dest="src", type=Path, default=None, help="HTML file (default: stdin)")
    src = ap.parse_args().src
    try:
        raw = src.read_bytes() if src else sys.stdin.buffer.read()
    except OSError as e:
        print(f"cannot read {src}: {e.strerror or e}", file=sys.stderr)
        sys.exit(1)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(html_to_text(raw.decode("utf-8", errors="replace")) + "\n")

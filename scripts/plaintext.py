import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.plaintext import html_to_text

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(html_to_text(sys.stdin.buffer.read().decode("utf-8", errors="replace")) + "\n")

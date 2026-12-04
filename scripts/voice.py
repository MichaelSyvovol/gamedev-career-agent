import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.voice import effective_status, inventory, label, leaks, profile_cap, sample_files  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Voice sample status and profile leak check.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("status", "check"):
        p = sub.add_parser(name)
        p.add_argument("--data-dir")
        if name == "check":
            p.add_argument("--lang", required=True)
    a = ap.parse_args(argv)
    root = Path(a.data_dir) if a.data_dir else resolve_data_dir()
    if a.cmd == "status":
        out = {lang: {"count": n, "status": effective_status(n, profile_cap(root, lang)), "label": label(lang, n, profile_cap(root, lang))}
               for lang, n in inventory(root).items()}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    prof = root / "voice" / f"profile-{a.lang}.md"
    if not prof.is_file():
        print(f"no profile at {prof}", file=sys.stderr)
        return 2
    samples = [p.read_text(encoding="utf-8", errors="replace") for p in sample_files(root, a.lang)]
    found = leaks(prof.read_text(encoding="utf-8"), samples)
    for item in found:
        print(item)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

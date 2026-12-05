import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import job_folder, resolve_data_dir  # noqa: E402
from hunter.research import legitimacy, summarise  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Summarise salary observations per market and rate posting legitimacy. Writes research.json into the job folder.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None)
    ap.add_argument("--id", required=True, help="job id (folder under <data>/jobs)")
    ap.add_argument("--file", type=Path, required=True, help='JSON: {"observations": [...], "signals": [...]}')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        doc = json.loads(a.file.read_text(encoding="utf-8-sig"))
        folder = job_folder(a.root or resolve_data_dir(), a.id)
    except (OSError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    if not isinstance(doc, dict):
        print("refused: input must be a JSON object", file=sys.stderr)
        return 1
    out = {"salary": summarise(doc.get("observations", [])), "legitimacy": legitimacy(doc.get("signals", []))}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "research.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

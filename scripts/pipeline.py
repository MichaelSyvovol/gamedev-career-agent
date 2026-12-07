import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.models import Profile  # noqa: E402
from hunter.pipeline import run  # noqa: E402


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Normalise, dedupe, filter and score postings (never sends anything).")
    ap.add_argument("--postings", type=Path, required=True, help="JSON list of raw posting objects")
    ap.add_argument("--profile", type=Path, default=None, help="profile JSON (default: <data dir>/profile.json)")
    ap.add_argument("--subscores", type=Path, default=None, help="JSON: id -> {criterion: 0..1|null}")
    ap.add_argument("--source-status", type=Path, default=None,
                    help='JSON {"failed": [{source, error}], "skipped": [{source, reason}]} for the coverage section')
    ap.add_argument("--data-dir", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    data_dir = a.data_dir or resolve_data_dir()
    try:
        postings, profile = _load(a.postings), Profile.from_dict(_load(a.profile or data_dir / "profile.json"))
        subscores = _load(a.subscores) if a.subscores else {}
        status = _load(a.source_status) if a.source_status else {}
    except (OSError, ValueError, TypeError) as e:
        print(f"cannot read inputs: {e}", file=sys.stderr)
        return 1
    if not isinstance(postings, list) or not isinstance(subscores, dict):
        print("postings must be a JSON list and subscores a JSON object", file=sys.stderr)
        return 1
    res = run(postings, profile, subscores, data_dir,
              failed_sources=status.get("failed"), skipped_sources=status.get("skipped"))
    print(res["digest"])
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import resolve_data_dir  # noqa: E402
from hunter.queries import build_queries, record_run  # noqa: E402

HISTORY = "queries-history.json"


def _roles(data):
    if isinstance(data, dict):
        data = [r for k in ("target", "adjacent") for r in data.get(k, [])]
    if not isinstance(data, list) or not all(isinstance(r, str) for r in data):
        raise ValueError("roles must be a list of strings or an object with target/adjacent lists")
    return data


def _record(argv) -> int:
    ap = argparse.ArgumentParser(prog="queries.py record", description="Record the outcome of one query run.")
    ap.add_argument("--history-file", type=Path, default=None, help=f"default: <data>/{HISTORY}")
    ap.add_argument("--query", required=True)
    ap.add_argument("--new-results", type=int, required=True)
    a = ap.parse_args(argv)
    a.history_file = a.history_file or resolve_data_dir() / HISTORY
    try:
        if a.new_results < 0:
            raise ValueError("--new-results must be 0 or more")
        history = json.loads(a.history_file.read_text(encoding="utf-8")) if a.history_file.exists() else {}
        if not isinstance(history, dict):
            raise ValueError("history must be a JSON object")
        updated = record_run(history, a.query, a.new_results)
        a.history_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.history_file.with_name(a.history_file.name + ".tmp")
        tmp.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(a.history_file)
    except (OSError, ValueError) as e:
        print(f"cannot record: {e}", file=sys.stderr)
        return 1
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["record"]:
        return _record(argv[1:])
    ap = argparse.ArgumentParser(description="Print rotated search queries, one per line. "
                                 "Subcommand: record [--history-file F] --query Q --new-results N")
    ap.add_argument("--roles-file", type=Path, required=True, help="JSON list, or preset roles.json (target/adjacent)")
    ap.add_argument("--keywords-file", type=Path, required=True, help="JSON list of keyword lists")
    ap.add_argument("--history-file", type=Path, default=None,
                    help=f"JSON query history (missing file = empty; default: <data>/{HISTORY})")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)
    a.history_file = a.history_file or resolve_data_dir() / HISTORY
    try:
        roles = _roles(json.loads(a.roles_file.read_text(encoding="utf-8")))
        groups = json.loads(a.keywords_file.read_text(encoding="utf-8"))
        history = json.loads(a.history_file.read_text(encoding="utf-8")) if a.history_file.exists() else {}
        if not isinstance(groups, list) or not all(isinstance(g, list) for g in groups) or not isinstance(history, dict):
            raise ValueError("keywords must be a list of lists and history an object")
    except (OSError, ValueError) as e:
        print(f"cannot read inputs: {e}", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    for q in build_queries(roles, groups, history, a.limit):
        print(q)
    return 0


if __name__ == "__main__":
    sys.exit(main())

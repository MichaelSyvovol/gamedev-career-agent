import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import gmail_alerts  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Gmail job newsletters: build the search string, pull posting links out of a letter body, record a finished scan.")
    ap.add_argument("--data-dir", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("query").add_argument("--label")
    sub.add_parser("links").add_argument("--body-file", type=Path, required=True)
    sub.add_parser("mark-scanned")
    a = ap.parse_args(argv)
    d = a.data_dir or resolve_data_dir()
    if a.cmd == "query":
        print(gmail_alerts.search_query(gmail_alerts.last_scan(d), a.label))
    elif a.cmd == "links":
        body = a.body_file.read_text(encoding="utf-8", errors="replace")
        print(json.dumps(gmail_alerts.extract_job_links(body), indent=2))
    else:
        gmail_alerts.mark_scanned(d)
        print("last_scan recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import followup  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Career Hunter follow-ups: move cards only on saved evidence, with undo.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("query", help="Gmail search for company mail since the last scan (empty when no domains)")
    a = sub.add_parser("apply", help="validate and apply the follow-up agent's events")
    a.add_argument("--in", dest="inp", type=Path, required=True, help="JSON list of events")
    a.add_argument("--run", type=Path, required=True, help="<data>/runs/<run-id>; messages are in its followup/")
    u = sub.add_parser("undo", help="restore the state before a follow-up move")
    u.add_argument("--event", type=int, required=True)
    ls = sub.add_parser("list", help="the follow-up log")
    ls.add_argument("--json", action="store_true")
    sub.add_parser("mark-scanned", help="record now as the last scan")
    a = ap.parse_args(argv)
    root = resolve_data_dir()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "query":
        last = followup.last_scan(root)
        # one day of overlap: Gmail's after: is a whole date; used message ids stop repeats
        since = (last - timedelta(days=1)).date() if last else datetime.now(timezone.utc).date() - timedelta(days=30)
        print(followup.query(root, since))
    elif a.cmd == "apply":
        try:
            events = json.loads(a.inp.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"refused: cannot read events: {e}", file=sys.stderr)
            return 2
        if not isinstance(events, list):
            print("refused: events must be a JSON list", file=sys.stderr)
            return 2
        print(json.dumps(followup.apply(root, events, a.run), ensure_ascii=False, indent=2))
    elif a.cmd == "undo":
        reason = followup.undo(root, a.event)
        if reason:
            print(f"refused: {reason}", file=sys.stderr)
            return 1
        print(f"event {a.event} undone")
    elif a.cmd == "list":
        log, skipped = followup.read_log(root)
        if skipped:
            print(f"warning: skipped {skipped} unreadable line(s) in {followup.LOG}", file=sys.stderr)
        lines = [f"#{r['event_id']} {r['job_id']} {r['from']} -> {r['to']} {r['kind']}"
                 + (" (undone)" if r["undone"] else "") for r in log]
        print(json.dumps(log, ensure_ascii=False, indent=2) if a.json else "\n".join(lines))
    else:
        followup.mark_scanned(root)
        print("scan recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())

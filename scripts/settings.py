import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter import datadir  # noqa: E402
from hunter import settings as S  # noqa: E402
from hunter.datadir import resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validated settings.json: routines, auto-drafts, daily summary.")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None, help="data folder (default: CAREER_HUNTER_DATA)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ap_apply = sub.add_parser("apply", help="apply settings from the board page (untrusted)")
    ap_apply.add_argument("--in", dest="src", type=Path, required=True)
    sub.add_parser("show")
    sub.add_parser("clear-pending")
    sc = sub.add_parser("set-chat", help="owner only, in a terminal: save the Telegram chat id for the summary")
    sc.add_argument("--id", required=True)
    sc.add_argument("--yes", action="store_true", help="skip the typed prompt (still needs a terminal)")
    sc.add_argument("--access-file", type=Path, default=None)
    a = ap.parse_args(argv)
    root = a.root or resolve_data_dir()
    try:
        if a.cmd == "apply":
            print(json.dumps(S.apply(root, json.loads(a.src.read_text(encoding="utf-8"))), ensure_ascii=False))
        elif a.cmd == "show":
            print(json.dumps(S.load(root), ensure_ascii=False, indent=2))
        elif a.cmd == "clear-pending":
            S.clear_pending(root)
            print("cleared")
        else:
            if not datadir.real_console():
                print("Refused: set-chat must be run by the owner in a terminal.", file=sys.stderr)
                return 1
            access = a.access_file or (Path(os.environ["CAREER_HUNTER_TELEGRAM_ACCESS"]) if os.environ.get("CAREER_HUNTER_TELEGRAM_ACCESS") else S.default_access_file())
            if not a.yes:
                try:
                    answer = input(f"Send the daily summary to Telegram chat {a.id}? Type yes: ").strip().lower()
                except EOFError:
                    answer = ""
                if answer != "yes":
                    print("Not saved.")
                    return 1
            S.set_chat(root, a.id, access)
            print("Telegram chat saved.")
    except (OSError, ValueError, TypeError, RecursionError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

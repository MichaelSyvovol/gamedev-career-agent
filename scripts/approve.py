import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.approval import write_record  # noqa: E402
from hunter.datadir import ensure_layout, resolve_data_dir  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Owner-only approval of one exact outbound action.")
    ap.add_argument("--tool", required=True)
    ap.add_argument("--recipient", required=True)
    ap.add_argument("--content-file", type=Path, required=True)
    ap.add_argument("--attach", action="append", default=[])
    ap.add_argument("--assume-tty-for-tests", action="store_true")
    args = ap.parse_args(argv)

    test_mode = args.assume_tty_for_tests and os.environ.get("CAREER_HUNTER_TEST") == "1"
    if not test_mode and not sys.stdin.isatty():
        print("Refused: stdin is not a terminal. Run this command yourself in a terminal.", file=sys.stderr)
        return 2
    try:
        content = args.content_file.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"Cannot read content file: {e}", file=sys.stderr)
        return 2

    print(f"Tool:        {args.tool}")
    print(f"Recipient:   {args.recipient}")
    print(f"Attachments: {', '.join(args.attach) or '(none)'}")
    print("--- exact content ---")
    print(content)
    print("--- end ---")
    print("Type yes to approve this exact action (valid 15 minutes, single use): ", end="", flush=True)
    if sys.stdin.readline().strip() != "yes":
        print("Not approved.")
        return 1
    root = resolve_data_dir()
    ensure_layout(root)
    print(f"Approved: {write_record(root, args.tool, args.recipient, args.attach, content)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

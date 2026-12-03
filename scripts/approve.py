import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.approval import action_from_tool_input, write_record  # noqa: E402
from hunter.datadir import ensure_layout, resolve_data_dir  # noqa: E402


def escape_control(text: str) -> str:
    return "".join(
        c if c in "\n\t" or not (ord(c) < 32 or 0x7F <= ord(c) <= 0x9F) else f"\\x{ord(c):02x}" for c in text)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Owner-only approval of one exact outbound action.")
    ap.add_argument("--tool", required=True)
    ap.add_argument("--input-file", type=Path,
                    help="JSON file with the exact tool_input; the only form the hook gate accepts")
    ap.add_argument("--recipient")
    ap.add_argument("--content-file", type=Path)
    ap.add_argument("--attach", action="append", default=[])
    ap.add_argument("--assume-tty-for-tests", action="store_true")
    args = ap.parse_args(argv)
    if not args.input_file and (args.recipient is None or not args.content_file):
        ap.error("give --input-file, or --recipient with --content-file")

    sys.stdout.reconfigure(newline="\n")
    test_mode = args.assume_tty_for_tests and os.environ.get("CAREER_HUNTER_TEST") == "1"
    if not test_mode and not sys.stdin.isatty():
        print("Refused: stdin is not a terminal. Run this command yourself in a terminal.", file=sys.stderr)
        return 2
    fields = None
    try:
        if args.input_file:
            fields = json.loads(args.input_file.read_bytes().decode("utf-8"))
            if not isinstance(fields, dict):
                raise ValueError("input file must hold a JSON object")
            recipient, attachments, content = action_from_tool_input(fields)
        else:
            recipient, attachments = args.recipient, args.attach
            content = args.content_file.read_bytes().decode("utf-8")
    except (OSError, ValueError) as e:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        print(f"Cannot read input: {e}", file=sys.stderr)
        return 2

    print(f"Tool:        {escape_control(args.tool)}")
    print(f"Recipient:   {escape_control(recipient)}")
    print(f"Attachments: {escape_control(', '.join(attachments)) or '(none)'}")
    print("--- exact content ---")
    print(escape_control(content))
    if fields is not None:
        print("--- full tool input ---")
        print(escape_control(json.dumps(fields, sort_keys=True, ensure_ascii=False, indent=2)))
    print("--- end ---")
    print("Type yes to approve this exact action (valid 15 minutes, single use): ", end="", flush=True)
    if sys.stdin.readline().strip() != "yes":
        print("Not approved.")
        return 1
    root = resolve_data_dir()
    ensure_layout(root)
    print(f"Approved: {write_record(root, args.tool, recipient, attachments, content, fields=fields)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

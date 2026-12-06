import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.approval import action_from_tool_input, write_record  # noqa: E402
from hunter import datadir  # noqa: E402
from hunter.datadir import ensure_layout, resolve_data_dir  # noqa: E402


def _escape_char(c: str) -> str:
    n = ord(c)
    if c in "\n\t":
        return c
    if n < 32 or 0x7F <= n <= 0x9F:
        return f"\\x{n:02x}"
    if unicodedata.category(c) in ("Cf", "Zl", "Zp", "Co", "Cs", "Cn"):
        return f"\\u{n:04x}" if n <= 0xFFFF else f"\\U{n:08x}"
    return c


def escape_control(text: str) -> str:
    return "".join(map(_escape_char, text))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Owner-only approval of one exact outbound action.")
    ap.add_argument("--tool", required=True)
    ap.add_argument("--input-file", type=Path, required=True,
                    help="JSON file with the exact tool_input; the only form the hook gate accepts")
    ap.add_argument("--assume-tty-for-tests", action="store_true")
    args = ap.parse_args(argv)

    sys.stdout.reconfigure(newline="\n")
    test_mode = args.assume_tty_for_tests and os.environ.get("CAREER_HUNTER_TEST") == "1"
    if not test_mode and not datadir.real_console():
        print(datadir.CONSOLE_REFUSAL, file=sys.stderr)
        return 2
    try:
        fields = json.loads(args.input_file.read_bytes().decode("utf-8"))
        if not isinstance(fields, dict):
            raise ValueError("input file must hold a JSON object")
        recipient, attachments, content = action_from_tool_input(fields)
    except (OSError, ValueError) as e:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        print(f"Cannot read input: {e}", file=sys.stderr)
        return 2

    print(f"Tool:        {escape_control(args.tool)}")
    print(f"Recipient:   {escape_control(recipient)}")
    print(f"Attachments: {escape_control(', '.join(attachments)) or '(none)'}")
    print("--- exact content ---")
    print(escape_control(content))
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

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import resolve_data_dir  # noqa: E402

MIN_WORDS = 40


def flat(text) -> str:
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        return "".join(p if isinstance(p, str) else str(p.get("text", "")) for p in text if isinstance(p, (str, dict)))
    return ""


def pick(messages, sender: str, min_words: int = MIN_WORDS) -> list[str]:
    out = []
    for m in messages if isinstance(messages, list) else []:
        if isinstance(m, dict) and m.get("type") == "message" and m.get("from") == sender:
            t = flat(m.get("text")).strip()
            if len(t.split()) >= min_words:
                out.append(t)
    return out


def _message_lists(doc):
    """Single-chat export has top-level messages; a full export has chats.list[].messages."""
    if not isinstance(doc, dict):
        return []
    if isinstance(doc.get("messages"), list):
        return [doc["messages"]]
    chats = (doc.get("chats") or {}).get("list") if isinstance(doc.get("chats"), dict) else None
    return [c.get("messages") for c in chats if isinstance(c, dict)] if isinstance(chats, list) else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy your own long messages from a Telegram Desktop JSON export into the voice sample folder. Other people's messages are never copied.")
    ap.add_argument("--file", type=Path, required=True, help="result.json from Telegram Desktop export, or a folder with such files")
    ap.add_argument("--from-name", required=True, help="your display name exactly as it appears in the export")
    ap.add_argument("--lang", required=True, help="language folder: en or uk")
    ap.add_argument("--root", "--data-dir", dest="root", type=Path, default=None)
    ap.add_argument("--dry-run", action="store_true", help="only count")
    a = ap.parse_args(argv)
    if a.lang not in ("en", "uk"):
        print("refused: lang must be en or uk", file=sys.stderr)
        return 1
    files = sorted(a.file.rglob("*.json")) if a.file.is_dir() else [a.file]
    docs = []
    for f in files:
        try:
            docs.append(json.loads(f.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError) as e:
            print(f"refused: {f}: {e}", file=sys.stderr)
            return 1
    found = []
    for doc in docs:
        for msgs in _message_lists(doc):
            found += pick(msgs, a.from_name)
    print(f"{len(found)} messages of {MIN_WORDS}+ words from {a.from_name!r}")
    if a.dry_run:
        return 0
    d = (a.root or resolve_data_dir()) / "voice" / "samples" / a.lang
    d.mkdir(parents=True, exist_ok=True)
    i = 0
    for t in found:
        i += 1
        while (d / f"telegram-{i:03d}.txt").exists():
            i += 1
        (d / f"telegram-{i:03d}.txt").write_text(t, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

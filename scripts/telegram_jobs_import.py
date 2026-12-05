import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.telegram_public import og_title, parse_channel_html, posts_to_opportunities, title_needs_page  # noqa: E402
from telegram_import import _message_lists, flat  # noqa: E402

_URL = re.compile(r"https?://[^\s)>\]]+")


def export_posts(doc) -> list[dict]:
    posts = []
    for msgs in _message_lists(doc):
        for m in msgs if isinstance(msgs, list) else []:
            if not isinstance(m, dict) or m.get("type") != "message":
                continue
            raw = m.get("text")
            links = [str(e.get("href") or e.get("text")) for e in raw if isinstance(e, dict) and e.get("type") in ("link", "text_link")] if isinstance(raw, list) else []
            text = flat(raw).strip()
            links += [u.rstrip(".,;:!?)\"'") for u in _URL.findall(text)]
            posts.append({"post_id": str(m.get("id")), "date": m.get("date"), "text": text, "links": list(dict.fromkeys(l for l in links if l.startswith(("http://", "https://"))))})
    return posts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Turn a Telegram Desktop JSON export of a private group, or a saved t.me/s/<channel> page, into Opportunity JSON (job-shaped posts only).")
    ap.add_argument("--export", type=Path, help="result.json from Telegram Desktop")
    ap.add_argument("--group", help="short name used in the source label telegram:<group>")
    ap.add_argument("--html", type=Path, help="saved t.me/s/<channel> page (use with --group <channel>)")
    ap.add_argument("--og-title-of", type=Path, help="print the og:title of a saved job page, or exit 1")
    ap.add_argument("--out", type=Path, default=None, help="write JSON here instead of stdout")
    a = ap.parse_args(argv)
    if a.og_title_of:
        try:
            t = og_title(a.og_title_of.read_text(encoding="utf-8-sig", errors="replace"))
        except OSError as e:
            print(f"refused: {a.og_title_of}: {e}", file=sys.stderr)
            return 1
        if not t:
            return 1
        sys.stdout.reconfigure(encoding="utf-8")
        print(t)
        return 0
    src = a.export or a.html
    if not a.group or not src or (a.export and a.html):
        print("refused: give --group and exactly one of --export or --html", file=sys.stderr)
        return 1
    try:
        raw = src.read_text(encoding="utf-8-sig")
        posts = export_posts(json.loads(raw)) if a.export else parse_channel_html(raw)
    except (OSError, ValueError) as e:
        print(f"refused: {src}: {e}", file=sys.stderr)
        return 1
    opps = []
    for o in posts_to_opportunities(a.group, posts, kind="group" if a.export else "channel"):
        d = o.to_dict()
        if title_needs_page(o.text, o.source_url):
            d["title_needs_page"] = True
        opps.append(d)
    data = json.dumps(opps, ensure_ascii=False, indent=2)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(data, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())

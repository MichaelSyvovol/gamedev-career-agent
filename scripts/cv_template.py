import argparse
import base64
import binascii
import hashlib
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hunter.datadir import ensure_layout, resolve_data_dir, write_atomic  # noqa: E402
from hunter.docx_template import read_template, template_text  # noqa: E402

MAX_B64 = 70 * 1024 * 1024  # a bit above 50 MiB of DOCX once base64-encoded


def structure(sections) -> str:
    lines = []
    for s in sections:
        lines.append(f"# {s['heading']}")
        for i, block in enumerate(s["blocks"]):
            lines += [f"  [{b['id']}]{'' if b['editable'] else ' (move only)'} {b['text']}" for b in block]
            if i < len(s["blocks"]) - 1:
                lines.append("  --")
    return "\n".join(lines)


def do_import(root: Path, raw: bytes, source_modified) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "template.docx"
        probe.write_bytes(raw)
        t = read_template(probe)  # ValueError: not a DOCX, no headings, DTD, oversized
        text = template_text(t, probe)
    sections = [{"heading": s["heading"], "blocks": [[{"id": b.id, "text": b.text, "editable": b.editable} for b in blk]
                                                       for blk in s["blocks"]]} for s in t.sections]
    meta = {"sha256": hashlib.sha256(raw).hexdigest(), "imported_at": datetime.now(timezone.utc).isoformat(),
            "source_modified": source_modified, "sections": sections}
    ensure_layout(root)
    d = root / "cv-template"
    d.mkdir(exist_ok=True)
    # template.docx last: pdf.py enters template mode as soon as it exists
    write_atomic(d / "template.txt", text)
    write_atomic(d / "template.json", json.dumps(meta, ensure_ascii=False, indent=2))
    write_atomic(d / "template.docx", raw)
    print(structure(sections))
    print(f"Imported to {d}. The profile is not changed.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Import or show the owner's DOCX CV template.")
    ap.add_argument("--data-dir", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import")
    src = imp.add_mutually_exclusive_group(required=True)
    src.add_argument("--docx", type=Path)
    src.add_argument("--b64-file", type=Path, help="file with the base64 content from the Drive connector")
    sub.add_parser("show")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    root = a.data_dir or resolve_data_dir()
    try:
        if a.cmd == "show":
            meta = json.loads((root / "cv-template" / "template.json").read_text(encoding="utf-8"))
            print(structure(meta["sections"]))
            return 0
        if a.docx:
            raw = a.docx.read_bytes()
            mod = datetime.fromtimestamp(a.docx.stat().st_mtime, timezone.utc).isoformat()
        else:
            if a.b64_file.stat().st_size > MAX_B64:
                raise ValueError("base64 file too large")
            raw = base64.b64decode(b"".join(a.b64_file.read_bytes().split()), validate=True)
            mod = None
        return do_import(root, raw, mod)
    except (OSError, ValueError, binascii.Error, KeyError) as e:
        print(f"cannot {a.cmd} template: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

"""PDF facts and DOCX-to-PDF conversion for the template-mode CV.

Converter choice, in order: the CAREER_HUNTER_CONVERTER override, Microsoft Word (Windows, via PowerShell COM),
LibreOffice (soffice). Nothing touches the network.

Override format: CAREER_HUNTER_CONVERTER is a path to an executable or a .py script (run with sys.executable),
invoked as `<conv> <in.docx> <out.pdf>`; it must write out.pdf. Used by tests; the real converters run live only.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

try:
    import winreg
except ImportError:  # not Windows: skip the Word probe
    winreg = None

TIMEOUT = 120
SOFFICE_PATHS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
)
WORD_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "$w=New-Object -ComObject Word.Application;"
    "try{$w.Visible=$false;$w.DisplayAlerts=0;"
    "$d=$w.Documents.Open($env:CH_IN,$false,$true);"
    "try{$d.SaveAs2($env:CH_OUT,17)}finally{$d.Close(0)}"
    "}finally{$w.Quit()}"
)
_COUNT = re.compile(rb"/Count\s+(\d+)")
_PAGES = re.compile(rb"/Type\s*/Pages(?![A-Za-z])")
_BASEFONT = re.compile(rb"/BaseFont\s*/([^\s/\[\]<>()]+)")
_STYLE = re.compile(r"[-,](?:regular|bold|italic|oblique)+$")
STREAM_CAP = 16 * 1024 * 1024
TOTAL_CAP = 64 * 1024 * 1024


def _blobs(data: bytes) -> list[bytes]:
    """The file plus its inflated streams, with bounded output (a zlib bomb is truncated, not expanded)."""
    out, total, pos = [data], 0, 0
    while total < TOTAL_CAP and (i := data.find(b"stream", pos)) >= 0:
        pos = i + 6
        if data[max(0, i - 3):i] == b"end":
            continue
        start = pos + (2 if data[pos:pos + 2] == b"\r\n" else 1 if data[pos:pos + 1] == b"\n" else 0)
        end = data.find(b"endstream", start)
        if end < 0:
            break
        pos = end + 9
        try:
            chunk = zlib.decompressobj().decompress(data[start:end], min(STREAM_CAP, TOTAL_CAP - total))
        except zlib.error:
            continue
        total += len(chunk)
        out.append(chunk)
    return out


def _own_dicts(blob: bytes):
    """Yield each << >> dictionary with its nested dictionaries blanked out."""
    stack = []
    for m in re.finditer(rb"<<|>>", blob):
        if m.group() == b"<<":
            stack.append([m.start(), []])
        elif stack:
            start, kids = stack.pop()
            text, last = b"", start
            for ks, ke in kids:
                text += blob[last:ks]
                last = ke
            yield text + blob[last:m.end()]
            if stack:
                stack[-1][1].append((start, m.end()))


def page_count(data: bytes) -> int:
    counts = [int(c.group(1)) for blob in _blobs(data) for d in _own_dicts(blob)
              if _PAGES.search(d) and (c := _COUNT.search(d))]
    return max(counts, default=0)


def base_fonts(data: bytes) -> set[str]:
    names = set()
    for blob in _blobs(data):
        for m in _BASEFONT.finditer(blob):
            raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda h: bytes([int(h.group(1), 16)]), m.group(1)).decode("latin-1")
            name = re.sub(r"^[A-Z]{6}\+", "", raw).replace(" ", "").lower()
            while (stripped := _STYLE.sub("", name)) != name:
                name = stripped
            names.add(name)
    return names


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def find_converter(env=None) -> tuple[str, str] | None:
    env = os.environ if env is None else env
    forced = env.get("CAREER_HUNTER_CONVERTER")
    if forced:
        return ("override", forced) if Path(forced).is_file() else None
    if winreg is not None:
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
            ps = shutil.which("powershell") or shutil.which("pwsh")
            if ps:
                return ("word", ps)
        except OSError:
            pass
    soffice = shutil.which("soffice") or next((p for p in SOFFICE_PATHS if Path(p).is_file()), None)
    return ("soffice", soffice) if soffice else None


def _kill_tree(proc) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(proc.pid, 9)
        except OSError:
            pass
    proc.kill()


def _run(cmd, env=None) -> None:
    # DEVNULL: orphaned converter children must not hold our pipes open after a timeout
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=env, start_new_session=os.name != "nt")
    except OSError as e:
        raise RuntimeError(f"converter failed to start: {e}") from None
    try:
        code = proc.wait(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        proc.wait()
        raise RuntimeError(f"converter timed out after {TIMEOUT} s") from None
    if code != 0:
        raise RuntimeError(f"converter exited {code}")


def convert(docx: Path, out_pdf: Path, conv: tuple[str, str]) -> None:
    kind, path = conv
    docx, out_pdf = Path(docx).resolve(), Path(out_pdf).resolve()
    out_pdf.unlink(missing_ok=True)
    if kind == "override":
        head = [sys.executable] if path.endswith(".py") else []
        _run(head + [path, str(docx), str(out_pdf)])
    elif kind == "word":
        _run([path, "-NoProfile", "-NonInteractive", "-Command", WORD_SCRIPT],
             env={**os.environ, "CH_IN": str(docx), "CH_OUT": str(out_pdf)})
    elif kind == "soffice":
        with tempfile.TemporaryDirectory() as tmp:
            profile, outdir = Path(tmp, "profile"), Path(tmp, "out")
            outdir.mkdir()
            _run([path, "--headless", f"-env:UserInstallation={profile.as_uri()}", "--convert-to", "pdf",
                  "--outdir", str(outdir), str(docx)])
            made = outdir / (docx.stem + ".pdf")
            if made.is_file():
                shutil.move(str(made), out_pdf)
    else:
        raise RuntimeError(f"unknown converter {kind}")
    if not out_pdf.is_file() or out_pdf.stat().st_size == 0:
        raise RuntimeError("the converter produced no PDF")

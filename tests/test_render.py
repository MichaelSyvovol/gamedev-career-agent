from hunter import render

CV = {"sections": [
    {"heading": "Experience", "items": [{"text": "Led a team of 5 on a mobile game", "source": "x"}]},
    {"heading": "Skills", "items": [{"text": "Unity, C#", "source": "y"}]},
]}


def cv_with(text, heading="Experience", extra=True):
    secs = [{"heading": heading, "items": [{"text": text, "source": "s"}]}]
    if extra:
        secs.append({"heading": "Skills", "items": [{"text": "C#", "source": "s"}]})
    return {"sections": secs}


def test_markdown_has_headings_and_bullets():
    md = render.to_markdown(CV)
    assert "## Experience" in md and "- Led a team of 5 on a mobile game" in md


def test_text_is_single_column_no_markup():
    t = render.to_text(CV)
    assert "EXPERIENCE" in t and "- Unity, C#" in t
    assert "## " not in t and "|" not in t and "\t" not in t


def test_html_escapes_injection():
    h = render.to_html(cv_with("<script>alert(1)</script>"), "CV")
    assert "<script" not in h and "&lt;script&gt;" in h


def test_html_has_no_external_resources():
    h = render.to_html(CV, "CV <x>")
    low = h.lower()
    assert "http" not in low and "<img" not in low and "<link" not in low and "<script" not in low
    assert "@page { size: A4 }" in h and "&lt;x&gt;" in h
    assert "display:none" not in low.replace(" ", "") and "#fff" not in low


def test_cyrillic_roundtrip_utf8():
    t = "Керував командою з 5 людей"
    for out in (render.to_markdown(cv_with(t)), render.to_text(cv_with(t)), render.to_html(cv_with(t), "Резюме")):
        assert t in out
        assert t in out.encode("utf-8").decode("utf-8")


def test_email_subject_first_line():
    msg = {"kind": "email", "subject": "Gameplay Programmer", "sentences": [
        {"text": "Hello."}, {"text": "I build games."}]}
    out = render.message_text(msg)
    assert out.splitlines()[0] == "Subject: Gameplay Programmer"
    assert "Hello. I build games." in out
    assert not render.message_text({"kind": "letter", "subject": None, "sentences": [{"text": "Hi."}]}).startswith("Subject")


def test_ats_warns_missing_skills_heading():
    w = render.ats_warnings(cv_with("a", extra=False))
    assert any("Skills" in x for x in w)
    assert any("Experience" in x for x in render.ats_warnings(cv_with("a", heading="Work")))
    assert render.ats_warnings(CV) == []


def test_ats_warns_emoji():
    assert any("emoji" in x.lower() for x in render.ats_warnings(cv_with("Shipped 🚀 game")))
    assert any("table" in x.lower() or "tab" in x.lower() for x in render.ats_warnings(cv_with("a | b")))
    assert any("300" in x for x in render.ats_warnings(cv_with("x" * 301)))


# --- render.py CLI: template mode (DOCX) and the unchanged non-template path ---

import hashlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

import docx_fixtures as fx  # noqa: E402
from hunter import docx_template as dt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FX = Path(__file__).resolve().parent / "fixtures"
POSTING = {"id": "j1", "title": "Level Designer", "company": "Fable Studio",
           "text": "Level Designer at Fable Studio. Arena shooter on Unreal Engine. Remote."}


def script(name, data, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), "--data-dir", str(data), *args],
                          capture_output=True, text=True, encoding="utf-8")


def put(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def profile(data, cv_path):
    put(data / "profile.json", {**json.loads((FX / "profile.json").read_text(encoding="utf-8")), "cv_path": str(cv_path)})


def item(bullet, text, source=None):
    return {"bullet": bullet, "text": text, "source": source or text}


def plan(**text):
    """cv.json in template mode: Experience block 0 reordered, block 1 as is; text maps bullet id -> new text."""
    t = lambda b, s: item(b, text.get(b, s), s)  # noqa: E731
    return {"sections": [
        {"heading": "Experience", "items": [
            t("0.0.2", "Wrote the level style guide"), t("0.0.0", "Designed ten arena levels"),
            t("0.0.1", "Ran weekly playtests"), t("0.1.0", "Built puzzle prototypes"), t("0.1.1", "Tuned enemy placement")]},
        {"heading": "Skills", "items": [t("1.0.0", "Unreal Engine, Blueprints")]}]}


@pytest.fixture
def tdata(tmp_path):
    data = tmp_path / "data"
    src = fx.build(tmp_path / "owner.docx")
    cp = script("cv_template.py", data, "import", "--docx", str(src))
    assert cp.returncode == 0, cp.stderr
    profile(data, data / "cv-template" / "template.txt")  # template mode: the CV text is the template text
    put(data / "jobs" / "j1" / "posting.json", POSTING)
    return data


def checked(data, cv):
    put(data / "jobs" / "j1" / "cv.json", cv)
    r = script("factcheck.py", data, "--id", "j1")
    assert r.returncode == 0, r.stdout + r.stderr
    return data / "jobs" / "j1"


def paras(path):
    t = dt.read_template(path)
    return [[[b.text for b in blk] for blk in s["blocks"]] for s in t.sections]


def test_render_writes_docx_in_template_mode(tdata):
    folder = checked(tdata, plan(**{"0.0.0": "Designed ten arena levels for co-op play"}))
    r = script("render.py", tdata, "--id", "j1")
    assert r.returncode == 0, r.stderr
    assert paras(folder / "cv.docx") == [
        [["Wrote the level style guide", "Designed ten arena levels for co-op play", "Ran weekly playtests"],
         ["Built puzzle prototypes", "Tuned enemy placement"]],
        [["Unreal Engine, Blueprints"]]]
    assert (folder / "cv.md").is_file() and "--docx" in (folder / "NEXT.md").read_text(encoding="utf-8")


def test_render_keeps_signature(tdata):
    folder = checked(tdata, plan(**{"0.1.1": "Tuned enemy placement for arena flow"}))
    assert script("render.py", tdata, "--id", "j1").returncode == 0
    assert dt.signature(tdata / "cv-template" / "template.docx") == dt.signature(folder / "cv.docx")


def bad_plans():
    missing = plan()
    missing["sections"][0]["items"].pop()
    moved = plan()
    moved["sections"][1]["items"].append(moved["sections"][0]["items"].pop())
    nobullet = plan()
    del nobullet["sections"][1]["items"][0]["bullet"]
    heading = plan()
    heading["sections"][1]["heading"] = "Tools"
    return {"missing": (missing, "0.1.1: missing"), "moved": (moved, "0.1.1"),
            "no-bullet": (nobullet, "bullet"), "heading": (heading, "heading")}


@pytest.mark.parametrize("name", ["missing", "moved", "no-bullet", "heading"])
def test_render_refuses_invalid_plan(tdata, name):
    cv, why = bad_plans()[name]
    folder = checked(tdata, cv)
    (folder / "cv.pdf").write_bytes(b"old")
    r = script("render.py", tdata, "--id", "j1")
    assert r.returncode == 1 and "refused: template:" in r.stderr and why in r.stderr, r.stderr
    assert not any((folder / n).exists() for n in ("cv.docx", "cv.md", "NEXT.md"))


def test_render_refuses_text_change_on_fixed_bullet(tmp_path):
    data = tmp_path / "data"
    body = [fx.heading("Experience"), fx.mixed_bullet("Shipped ", "two games")]
    script("cv_template.py", data, "import", "--docx", str(fx.build(tmp_path / "o.docx", body)))
    profile(data, data / "cv-template" / "template.txt")
    put(data / "jobs" / "j1" / "posting.json", POSTING)
    folder = checked(data, {"sections": [{"heading": "Experience", "items": [item("0.0.0", "Shipped games", "Shipped two games")]}]})
    r = script("render.py", data, "--id", "j1")
    assert r.returncode == 1 and "non-editable" in r.stderr and not (folder / "cv.docx").exists()


def test_render_refuses_mixed_template(tdata):
    folder = checked(tdata, plan())
    meta = json.loads((tdata / "cv-template" / "template.json").read_text(encoding="utf-8"))
    put(tdata / "cv-template" / "template.json", {**meta, "sha256": "0" * 64})
    r = script("render.py", tdata, "--id", "j1")
    assert r.returncode == 1 and "refused: template: json and docx differ, re-import" in r.stderr
    assert not (folder / "cv.docx").exists() and not (folder / "cv.md").exists()


def test_render_template_mode_drops_stale_pdf(tdata):
    folder = checked(tdata, plan())
    (folder / "cv.pdf").write_bytes(b"made before this render")
    assert script("render.py", tdata, "--id", "j1").returncode == 0
    assert not (folder / "cv.pdf").exists()


QA_POSTING = {"id": "fable-1", "title": "Senior QA Engineer", "company": "Fable Studio",
              "text": "Senior QA Engineer at Fable Studio. We are building a co-op action game on Unity. Remote within Europe."}
# sha256 of each output from the pre-template render.py; paths replaced by <PLUGIN> and <DATA>.
GOLDEN = {
    "cv.md": "6f39223b795f9791ee560011dc19210bfaf9774b38a4d16393dd8c29d4205959",
    "cv.txt": "4506a0a0fe8c1eb4db77ee5b20dbe697708140d8f6b6a1ac1dfb9fbd14b8a4fd",
    "cv.html": "14ff021b294f60e244416a24625a52c0aff39267b18a11f37d70c9f9c29afadf",
    "cover-letter.txt": "d215575912a07c9e2bce383f010e227a8eb83b767f30129999b3aba7458d2c3f",
    "email.txt": "e3e25ec895ddc6056e4322f440d58062519a1d853109a8478be852641668ebd2",
    "NEXT.md": "2052f4994aecd4f0e06cca5da892209cec5b953e20a53273919858f30fa87a21",
}


def test_render_without_template_unchanged(tmp_path):
    data = tmp_path / "data"
    cv = tmp_path / "private" / "cv.md"
    cv.parent.mkdir()
    shutil.copy(FX / "cv" / "cv-sample.md", cv)
    profile(data, cv)
    put(data / "jobs" / "j1" / "posting.json", QA_POSTING)
    folder = data / "jobs" / "j1"
    for n in ("cv", "letter", "email"):
        put(folder / f"{n}.json", json.loads((FX / "drafts" / f"{n}-good.json").read_text(encoding="utf-8")))
    assert script("factcheck.py", data, "--id", "j1").returncode == 0
    (folder / "cv.pdf").write_bytes(b"html pdf")
    assert script("render.py", data, "--id", "j1").returncode == 0
    assert not (folder / "cv.docx").exists() and (folder / "cv.pdf").read_bytes() == b"html pdf"
    got = {}
    for n in ("cv.md", "cv.txt", "cv.html", "cover-letter.txt", "email.txt", "NEXT.md"):
        text = (folder / n).read_text(encoding="utf-8").replace(ROOT.as_posix(), "<PLUGIN>").replace(data.as_posix(), "<DATA>")
        got[n] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert got == GOLDEN

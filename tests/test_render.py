import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import docx_fixtures as fx
from hunter import board, docx_template as dt, render, store, tracker
from hunter.approval import board_approved
from hunter.models import Opportunity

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


def template(data, tmp_path, body=None, cv_path=None):
    cp = script("cv_template.py", data, "import", "--docx", str(fx.build(tmp_path / "owner.docx", body)))
    assert cp.returncode == 0, cp.stderr
    profile(data, cv_path or data / "cv-template" / "template.txt")
    put(data / "jobs" / "j1" / "posting.json", POSTING)
    return data


@pytest.fixture
def tdata(tmp_path):
    return template(tmp_path / "data", tmp_path)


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
    nxt = (folder / "NEXT.md").read_text(encoding="utf-8")
    assert (folder / "cv.md").is_file() and "--docx" in nxt and "`cv.docx` for an ATS upload form" in nxt
    assert not board._EMAIL_APPLY.search(nxt)  # NEXT.md wording must not turn the board channel into email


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
    interleaved = plan()
    exp = interleaved["sections"][0]["items"]
    exp.insert(0, exp.pop(3))  # 0.1.0, 0.0.2, 0.0.0, 0.0.1, 0.1.1
    earlier = plan()
    exp = earlier["sections"][0]["items"]
    exp[:] = exp[3:] + exp[:3]  # block 1 before block 0
    listed = plan()
    listed["sections"][1]["items"][0]["bullet"] = ["1.0.0"]
    keyed = plan()
    keyed["sections"][1]["items"][0]["bullet"] = {"id": "1.0.0"}
    return {"missing": (missing, "0.1.1: missing"), "moved": (moved, "0.1.1"),
            "no-bullet": (nobullet, "bullet"), "heading": (heading, "heading"),
            "interleaved": (interleaved, "moved across blocks"), "earlier-block": (earlier, "moved across blocks"),
            "list-bullet": (listed, "['1.0.0']"), "dict-bullet": (keyed, "{'id': '1.0.0'}")}


@pytest.mark.parametrize("name", ["missing", "moved", "no-bullet", "heading", "interleaved", "earlier-block",
                                  "list-bullet", "dict-bullet"])
def test_render_refuses_invalid_plan(tdata, name):
    cv, why = bad_plans()[name]
    folder = checked(tdata, cv)
    (folder / "cv.pdf").write_bytes(b"old")
    r = script("render.py", tdata, "--id", "j1")
    assert r.returncode == 1 and "refused: template:" in r.stderr and why in r.stderr, r.stderr
    assert "Traceback" not in r.stderr
    assert not any((folder / n).exists() for n in ("cv.docx", "cv.md", "NEXT.md"))


def test_render_refuses_text_change_on_fixed_bullet(tmp_path):
    data = tmp_path / "data"
    body = [fx.heading("Experience"), fx.mixed_bullet("Shipped ", "two games")]
    template(data, tmp_path, body)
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
    (folder / "cv.pdf.json").write_text("{}", encoding="utf-8")
    assert script("render.py", tdata, "--id", "j1").returncode == 0
    assert not (folder / "cv.pdf").exists() and not (folder / "cv.pdf.json").exists()


def test_approval_binds_rendered_docx(tdata):
    o = Opportunity(id="j1", title="Level Designer", company="Fable Studio", source_url="https://x.test/j1",
                    sources=["s"], text=POSTING["text"])
    store.save(tdata, [o])
    tracker.upsert(tdata, o, "discovered")
    tracker.upsert(tdata, o, "scored", score=7.0, band="good")
    tracker.upsert(tdata, o, "drafted")
    folder = checked(tdata, plan())
    assert script("render.py", tdata, "--id", "j1").returncode == 0
    for n in ("cover-letter.txt", "email.txt"):  # letter and email are not under test here
        (folder / n).write_text(n, encoding="utf-8")
    assert board.apply_moves(tdata, [{"id": "j1", "to": "approved", "draft_hash": board.draft_hash(folder)}])[0]["ok"]
    assert board_approved(tdata, "j1")
    md = (folder / "cv.md").read_bytes()
    dt.write_tailored(tdata / "cv-template" / "template.docx", {"sections": [
        {"heading": "Experience", "blocks": [[{"id": "0.0.0", "text": "Designed ten arena levels for co-op"},
                                              {"id": "0.0.1", "text": "Ran weekly playtests"},
                                              {"id": "0.0.2", "text": "Wrote the level style guide"}],
                                             [{"id": "0.1.0", "text": "Built puzzle prototypes"},
                                              {"id": "0.1.1", "text": "Tuned enemy placement"}]]},
        {"heading": "Skills", "blocks": [[{"id": "1.0.0", "text": "Unreal Engine, Blueprints"}]]}]}, folder / "cv.docx")
    assert (folder / "cv.md").read_bytes() == md and not board_approved(tdata, "j1")


def test_factcheck_template_mode_accepts_template_quotes(tmp_path):
    other = tmp_path / "private" / "cv.md"
    other.parent.mkdir()
    other.write_text("Alex Example. Level designer since 2017.\n", encoding="utf-8")
    data = template(tmp_path / "data", tmp_path, cv_path=other)
    cv = plan(**{"0.0.0": "Designed ten arena levels for co-op play"})
    items = cv["sections"][0]["items"] + cv["sections"][1]["items"]
    for it in items:
        if it["text"] == it["source"]:
            it.pop("source")  # unchanged bullets need no quote
    assert items[1] == item("0.0.0", "Designed ten arena levels for co-op play", "Designed ten arena levels")
    folder = checked(data, cv)  # the quote is only in template.txt, not in cv_path
    assert script("render.py", data, "--id", "j1").returncode == 0 and (folder / "cv.docx").is_file()
    items[1]["source"] = "Designed eleven arena levels"
    put(folder / "cv.json", cv)
    r = script("factcheck.py", data, "--id", "j1")
    assert r.returncode == 1 and "not verbatim" in r.stdout
    items[1].pop("source")
    put(folder / "cv.json", cv)
    r = script("factcheck.py", data, "--id", "j1")
    assert r.returncode == 1 and "no source quote" in r.stdout  # a changed bullet still needs a quote


def test_factcheck_refuses_quote_straddling_cv_and_template(tmp_path):
    other = tmp_path / "private" / "cv.md"
    other.parent.mkdir()
    other.write_text("Level designer since 2017.\n", encoding="utf-8")
    data = template(tmp_path / "data", tmp_path, cv_path=other)
    cv = plan()
    cv["sections"][0]["items"][1] = item("0.0.0", "Level designer since 2017", "since 2017. Alex Example")
    put(data / "jobs" / "j1" / "cv.json", cv)
    assert (data / "cv-template" / "template.txt").read_text(encoding="utf-8").startswith("Alex Example")
    r = script("factcheck.py", data, "--id", "j1")
    assert r.returncode == 1 and "not verbatim" in r.stdout
    cv["sections"][0]["items"][1]["source"] = "since 2017"  # wholly inside cv_path
    checked(data, cv)


def test_factcheck_and_render_unchanged_empty_bullet(tmp_path):
    body = [fx.heading("Experience"), fx.bullet("Designed ten arena levels"), fx.bullet("")]
    data = template(tmp_path / "data", tmp_path, body)
    cv = {"sections": [{"heading": "Experience", "items": [{"bullet": "0.0.1", "text": ""},
                                                           item("0.0.0", "Designed ten arena levels")]}]}
    folder = checked(data, cv)
    assert script("render.py", data, "--id", "j1").returncode == 0
    assert paras(folder / "cv.docx") == [[["", "Designed ten arena levels"]]]


QA_POSTING = {"id": "fable-1", "title": "Senior QA Engineer", "company": "Fable Studio",
              "text": "Senior QA Engineer at Fable Studio. We are building a co-op action game on Unity. Remote within Europe."}
# sha256 of each output from the pre-template render.py (NEXT.md: plus its "Which file to use" line); paths replaced by <PLUGIN> and <DATA>.
GOLDEN = {
    "cv.md": "6f39223b795f9791ee560011dc19210bfaf9774b38a4d16393dd8c29d4205959",
    "cv.txt": "4506a0a0fe8c1eb4db77ee5b20dbe697708140d8f6b6a1ac1dfb9fbd14b8a4fd",
    "cv.html": "14ff021b294f60e244416a24625a52c0aff39267b18a11f37d70c9f9c29afadf",
    "cover-letter.txt": "d215575912a07c9e2bce383f010e227a8eb83b767f30129999b3aba7458d2c3f",
    "email.txt": "e3e25ec895ddc6056e4322f440d58062519a1d853109a8478be852641668ebd2",
    "NEXT.md": "3d1713ae3432d30af1c59237c511488fbd8ab1788f6547cb122fd8110c7bba27",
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
    nxt = (folder / "NEXT.md").read_text(encoding="utf-8")
    assert "a DOCX needs your own CV template" in nxt and not board._EMAIL_APPLY.search(nxt)

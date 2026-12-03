from pathlib import Path

from hunter.datadir import ensure_layout, load_profile, resolve_data_dir, save_profile
from hunter.models import Opportunity, Profile, Reason


def make_profile():
    return Profile(
        country="UA",
        authorized_regions=["UA", "EU"],
        relocation=False,
        min_salary_usd_month=3000,
        excluded_companies=["Acme"],
        critical_requirements=["Unity"],
        skills=["C#", "Unity"],
        target_roles=["Gameplay Programmer"],
    )


def test_opportunity_roundtrip():
    o = Opportunity(id="1", title="Dev", company="Co", source_url="https://x.test/1",
                    requirements=["C#"], sources=["https://x.test/1"], salary_min=100)
    d = o.to_dict()
    assert Opportunity.from_dict(d) == o
    assert d["live"] == "live-unverified" and d["work_mode"] == "unknown"
    o.requirements.append("x")
    assert Opportunity(id="2", title="t", company="c", source_url="u").requirements == []


def test_profile_roundtrip():
    p = make_profile()
    assert Profile.from_dict(p.to_dict()) == p
    assert Reason("r", "q").rule == "r"


def test_resolve_data_dir_env_override(tmp_path):
    assert resolve_data_dir({"CAREER_HUNTER_DATA": str(tmp_path)}) == tmp_path


def test_resolve_data_dir_default_outside_plugin():
    p = resolve_data_dir({})
    assert p == Path.home() / ".career-hunter"
    repo = Path(__file__).resolve().parent.parent
    assert repo not in p.parents


def test_ensure_layout_creates_folders_idempotent(tmp_path):
    root = tmp_path / "data"
    ensure_layout(root)
    ensure_layout(root)
    for name in ("jobs", "runs", "approvals"):
        assert (root / name).is_dir()
    assert not (root / "profile.json").exists()


def test_save_load_profile_cyrillic_path(tmp_path):
    root = tmp_path / "Тест dir"
    ensure_layout(root)
    p = make_profile()
    p.target_roles = ["Геймплей програміст"]
    save_profile(root, p)
    assert load_profile(root) == p


def test_profile_cv_path_optional_and_roundtrips():
    assert make_profile().cv_path is None
    p = make_profile()
    p.cv_path = "C:/private/cv.md"
    assert Profile.from_dict(p.to_dict()) == p
    legacy = make_profile().to_dict()
    del legacy["cv_path"]
    assert Profile.from_dict(legacy).cv_path is None

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _readme_counts() -> dict:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"<!-- inventory:start -->(.*?)<!-- inventory:end -->", text, re.S)
    assert m, "README.md has no inventory block"
    return {k: int(v) for k, v in re.findall(r"^- ([a-z_]+): (\d+)\s*$", m.group(1), re.M)}


def _repo_counts() -> dict:
    hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    entries = [e for group in hooks.values() for e in group]
    return {
        "skills": len(list((ROOT / "skills").glob("*/SKILL.md"))),
        "agents": len(list((ROOT / "agents").glob("*.md"))),
        "hook_events": len(hooks),
        "hook_matchers": sum(1 for e in entries if e.get("matcher")),
        "eval_cases": len([p for p in (ROOT / "evals").iterdir() if (p / "prompt.md").is_file()]),  # local run output (evals/results/) is not a case
        "cli_scripts": len(list((ROOT / "scripts").glob("*.py"))),
        "library_modules": len([p for p in (ROOT / "scripts" / "hunter").glob("*.py") if p.name != "__init__.py"]),
        "test_files": len(list((ROOT / "tests").glob("test_*.py"))),
    }


def test_readme_inventory_matches_repo():
    assert _readme_counts() == _repo_counts()

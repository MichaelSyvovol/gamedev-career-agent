import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
MCP_TOOL = re.compile(r"^tool:\s*mcp__(.+?)__(\w+)\s*$", re.M)


def mcp_graders():
    for grader in sorted(EVALS.glob("*/graders/*.md")):
        text = grader.read_text(encoding="utf-8")
        if re.search(r"^type:\s*tool_used\s*$", text, re.M):
            for server, tool in MCP_TOOL.findall(text):
                yield grader.relative_to(EVALS).as_posix(), server, tool


def test_suite_has_mcp_graders():
    assert list(mcp_graders())


def test_every_mcp_grader_has_a_mock():
    # Eval runs start no real MCP server: a tool_used grader on an unmocked MCP tool can never fail.
    missing = [f"{g}: evals/mocks/{s}/{t}.md" for g, s, t in mcp_graders() if not (EVALS / "mocks" / s / f"{t}.md").is_file()]
    assert not missing, "add a mock for each:\n" + "\n".join(missing)

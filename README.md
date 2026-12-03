# Career Hunter

A Claude Code plugin that finds, filters and scores game-development job opportunities from sources the owner supplies. It never applies, sends or submits anything: the pipeline stops at drafts and the owner decides.

## Status: M1

Works (tested with invented fixtures, standard-library Python only):

- setup: profile, preferences and scoring files from an answers file
- discover from pasted postings and from Djinni
- filter (excluded companies, geography, salary, critical requirements) and dedupe
- score, with a ranked digest
- tracker: list and history of item states
- coverage report: what was read and what failed

Does not exist yet: tailoring, PDF output, apply-assist, ATS adapters, liveness checks, voice, follow-up drafting.

Skills are written against the interfaces in `scripts/`. Skill behaviour in a live Claude Code session is not covered by automated tests.

## Requirements

Python 3.10 or newer on `PATH` as `python`. No third-party packages at run time (`pytest` only for tests).

## Install

From the repo folder (or `owner/repo` once it is published):

```
claude plugin marketplace add <path or owner/repo>
claude plugin install career-hunter@career-hunter-local
```

Then run `python scripts/doctor.py` to check Python, the data folder and the manifest.

Review `hooks/` and `scripts/` before installing. The plugin registers a PreToolUse hook that runs on every tool call, and its scripts read and write files in your data folder.

## Data and privacy

Private data lives in the data folder, outside the repo: `CAREER_HUNTER_DATA`, default `~/.career-hunter` (`profile.json`, `preferences.json`, `scoring.json`, `tracker.tsv`, `history.jsonl`, and `jobs/`, `runs/`, `approvals/`). Nothing is uploaded by the plugin itself. Text you give Claude is processed by Claude as usual. The repo holds no personal data, CVs or employer material; fixtures are invented.

## Approval gate

Nothing outbound happens without the owner. Layers:

1. Skills instruct the agent to stop at drafts and refuse send/apply/submit requests. This is a prompt rule only.
2. A PreToolUse hook (`hooks/hooks.json`, `scripts/hook_gate.py`) denies gated outbound tools without an approval record, and answers `ask` (never `allow`) when a record exists. Browser submit-capable tools always get `ask`.
3. `scripts/approve.py` creates single-use records, needs a real terminal, and is run only by the owner. Intended to be unavailable to the model (`disable-model-invocation`), but no such command ships yet.

Unverified (see `docs/approval-hook-check.md`, status NOT RUN): whether the hook fires for MCP tools; whether `disable-model-invocation: true` blocks the model, so layer 3 is a soft guard; which shell runs plugin hooks on Windows and whether exit 2 blocks in a live session; the Windows Store `python` stub case; `ask` behaviour when the tool is already on the owner's allow list. Text matching of protected paths is a speed bump, not a sandbox. The gated-name list is a fixed list plus a name pattern; new outbound tools may pass until added.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) targets Windows, macOS and Linux with Python 3.10 and 3.13. It has not run: there is no remote yet.

## More

`SECURITY.md`, `LEGAL.md`, `LICENSE` (MIT).

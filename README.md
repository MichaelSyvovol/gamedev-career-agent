# Career Hunter

![Career Hunter banner](assets/github-social-preview.jpg)

[Interactive user guide](https://claude.ai/artifact/VH5WrrHQgT9bLyjMAS56QU)

An open-source Claude Code plugin that hunts game-industry jobs for you: it finds and scores postings, researches the companies, and drafts tailored application documents. It never applies, sends or submits anything: nothing leaves your machine until you run `scripts/approve.py` yourself.

## What it does

- Discovers postings from sources you supply (pasted text, or your own Djinni connector), filters and dedupes them, and ranks them with a scored digest.
- Researches companies: legitimacy check and salary benchmarks per market.
- Drafts a tailored CV variant, cover letter and recruiter email from your CV facts only, each sentence backed by a verbatim source quote. Drafts follow the posting language (Ukrainian or English) and your voice profile.
- Tracks every vacancy from discovered to offer; you move the later stages yourself.
- Keeps an owner approval gate: a PreToolUse hook blocks outbound actions until you approve them.
- Python standard library only at run time; 381 tests.

## Quick start

```
claude plugin marketplace add <path or owner/repo>
claude plugin install career-hunter@career-hunter-local
```

Then ask Claude Code to set up Career Hunter: the setup skill checks Python, creates your data folder and builds your profile. Skills: `setup`, `discover`, `evaluate`, `research`, `tailor`, `voice`, `tracker`. See Requirements and Install below for details.

## Status: M1

Works (tested with invented fixtures, standard-library Python only):

- setup: profile, preferences and scoring files from an answers file (optional `cv_path` to the owner's private CV)
- discover from pasted postings
- filter (excluded companies, geography, salary, critical requirements) and dedupe (same normalized company and title; different only when both locations are non-empty and share no word)
- score, with a ranked digest that shows sources and publication date
- tracker: list, history and `set` for drafted, rejected, closed, discovered, scored (the owner moves approved, applied, replied, interview, offer); a vacancy found again in a later run reuses its row
- coverage report: what was read and what failed
- tailor (M2): CV variant, cover letter and recruiter email drafted only from CV facts, each sentence with a verbatim source quote; `factcheck.py` and the `cv-fact-checker` agent audit them; `render.py` writes Markdown, plain text and print-ready HTML into `<data>/jobs/<id>/`; nothing is sent
- voice: a profile per language, built only from 3 or more samples of 40+ words; otherwise drafts use a neutral register

Not covered by fixtures or automated tests: reading postings from Djinni (the connector is called by the discover skill in a live session) and how the model scores with the matcher agent.

PDF: `scripts/pdf.py` prints `cv.html` to `cv.pdf` with an installed Chrome or Edge (headless, no new dependency; checked once on Windows with Chrome). Does not exist yet: apply-assist, ATS adapters, liveness checks, follow-up drafting. Ukrainian drafts (for Ukrainian postings) and company research exist and are described below.

Terms checked 2026-12-04: InGameJob and DOU forbid automated reading, so the plugin reads them only from text you paste. An opt-in slow browser mode exists for them at your own risk (`scripts/browse_budget.py`: owner-only opt-in, 12 s minimum gap, 40 loads a day per site, 24 h stop after any block, no login, no clicks); it lowers the chance of a block but does not make the reading allowed, and it has not been run live yet. Unverified: whether postings are still live, Ukrainian role titles in drafts. Eval suite: 28 cases; the last full run scored all 28 at 1.0, but LLM-judged cases are noisy, and `tailor-agent-ukrainian`, `setup-fires` and `voice-per-language` failed in some earlier runs. A later single-case run of `tailor-agent-ukrainian` scored 6 of 6 with the plugin against 0 of 6 without it. The cause of the earlier failures was not found.

Skills are written against the interfaces in `scripts/`. Skill behaviour in a live Claude Code session is not covered by automated tests.

## Requirements

Python 3.10 or newer on `PATH` as `python`. No third-party packages at run time (`pytest` only for tests).

## Install

From the repo folder (or `owner/repo` once it is published):

```
claude plugin marketplace add <path or owner/repo>
claude plugin install career-hunter@career-hunter-local
```

Then check Python, the data folder and the manifest. Inside Claude Code the setup skill runs `python "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py"` for you. From a terminal, use the installed plugin folder (`python "<plugin folder>/scripts/doctor.py"`; `claude plugin list` shows where it is) or `python scripts/doctor.py` from a clone.

Review `hooks/` and `scripts/` before installing. The plugin registers a PreToolUse hook that runs on every tool call, and its scripts read and write files in your data folder.

## Data and privacy

Private data lives in the data folder, outside the repo: the default `~/.career-hunter`, or the folder named by the environment variable `CAREER_HUNTER_DATA` (set it yourself before starting Claude Code: `setx CAREER_HUNTER_DATA "D:/path/to/folder"` on Windows, `export CAREER_HUNTER_DATA=/path/to/folder` elsewhere). It holds `profile.json` (with the optional `cv_path`, a path to your CV file, which is never copied), `preferences.json`, `scoring.json`, `tracker.tsv`, `history.jsonl`, `gate-log.jsonl`, `pending/`, and `jobs/`, `runs/`, `approvals/`. Nothing is uploaded by the plugin itself. Text you give Claude is processed by Claude as usual. The repo holds no personal data, CVs or employer material; fixtures are invented.

## Approval gate

Nothing outbound happens without the owner. Layers:

1. Skills instruct the agent to stop at drafts and refuse send/apply/submit requests. This is a prompt rule only.
2. A PreToolUse hook (`hooks/hooks.json`, `scripts/hook_gate.py`) runs for MCP tools, file-writing tools and Bash or PowerShell. It denies gated outbound tools (a fixed list, including Djinni profile and subscription writes and Drive writes, plus any MCP tool whose name says apply, send, submit or upload) without an approval record, and answers `ask` (never `allow`) when a record exists. Browser tools that click, type, fill, select, run scripts or evaluate code (Playwright, Claude in Chrome, browser-use, Chrome DevTools) always get `ask`. It denies writes to the approvals folder, the gate log, the plugin folder, Claude settings files and hook folders. Plain reads and `ls` of `~/.claude-personal` are not blocked. The plugin's own scripts (`pipeline`, `tracker`, `queries`, `plaintext`, `setup_profile`, `doctor`) run without a prompt only when the command is exactly `python "<plugin folder>/scripts/<name>.py" <args>` with no shell metacharacters in the arguments.
3. `scripts/approve.py --tool <tool> --input-file <json>` creates a single-use record for exactly that tool input, needs a real terminal, and is run only by the owner. When you ask the agent to send something it writes the input to `<data>/pending/<n>.json` and tells you the command; it does not run it. The terminal check and the hook make it hard for the model to run it; no slash command with `disable-model-invocation` ships yet.

Every gated decision (allow, ask, deny) is appended as one JSON line to `<data>/gate-log.jsonl`: timestamp, tool, decision, a SHA-256 hash of the action and the reason. Content is never logged. A logging failure does not change the decision. Calls that pass silently (ungated tools, ordinary file and shell commands) are not logged.

Verified live (see `docs/approval-hook-check.md`): the hook fires for Bash and for MCP tools. Unverified there: whether `disable-model-invocation: true` blocks the model, so layer 3 is a soft guard; which shell runs plugin hooks on Windows and whether exit 2 blocks in a live session; the Windows Store `python` stub case; `ask` behaviour when the tool is already on the owner's allow list. Text matching of protected paths is a speed bump, not a sandbox. The gated-name list is a fixed list plus a name pattern; new outbound tools may pass until added.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) targets Windows, macOS and Linux with Python 3.10 and 3.13. It has not run: there is no remote yet.

## More

`SECURITY.md`, `LEGAL.md`, `LICENSE` (MIT).

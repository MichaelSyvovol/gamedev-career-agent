# Career Hunter

![Career Hunter banner](assets/github-social-preview.jpg)

[Interactive user guide](https://claude.ai/artifact/VH5WrrHQgT9bLyjMAS56QU)

An open-source Claude Code plugin that hunts game-industry jobs for you: it finds and scores postings, researches the companies and salaries, shows everything on a kanban board, and drafts tailored application documents. It never applies, sends or submits on its own: every outbound action needs your approval, and a hook enforces that (see Approval gate).

## What it does

- Discovers postings from many sources (see Sources), skips anything seen in an earlier run, filters, dedupes and ranks with a scored digest.
- Shows every vacancy on a private kanban board (Claude artifact) for PC and phone.
- Researches companies (legitimacy) and salaries (market matrix with sources).
- Drafts a tailored CV variant, cover letter and recruiter email from your CV facts only, each sentence backed by a verbatim source quote, in the posting language (Ukrainian or English) and your voice.
- Prepares accounts on job sites, but stops before every step only you may do.
- Keeps an owner approval gate: a PreToolUse hook denies or asks before any outbound action.
- Python standard library only at run time; 980 tests.

## Quick start

```
claude plugin marketplace add <path or owner/repo>
claude plugin install career-hunter@career-hunter-local
```

Then ask Claude Code to set up Career Hunter: the setup skill checks Python, creates your data folder and builds your profile. Skills: `setup`, `discover`, `evaluate`, `research`, `tailor`, `voice`, `tracker`, `board`, `salaries`, `accounts`. See Requirements and Install below for details.

## Status: M3

M1 and M2 (discover, score, tracker, tailor, voice, company research) are described under Status: M1 below. M3 adds the board, more sources, consents, salaries, accounts, the watchlist and a stricter gate. All of it is tested with invented fixtures; skill behaviour in a live Claude Code session and the board page in real browsers are not covered by automated tests.

## Board

The `board` skill publishes one private Claude artifact (`skills/board/assets/board.html`) with tabs Board, Salaries, Sources & consents, Watchlist and Accounts. `tracker.tsv` stays the source of truth; the artifact's db is a UI copy synced at the start and end of a run.

- Columns run left to right: discovered, scored, drafted, approved, applied, replied, interview, offer, then rejected, closed and filtered-out. Cards show title, company, source, link, score and band, salary against the market, and draft readiness (CV, PDF, letter, email, fact check).
- Drag a card forward to Approved: a panel shows the exact payload (recipient, CV version, letter). Your click on Send is the trigger. An email goes from the page through your Gmail connector; form, ATS and Djinni applications record the approval, and the gate still asks at the final step. A row in the db alone never sends anything.
- Phone layout: one column per screen, swipe sideways; built for a 390 px wide screen, not yet tested on a real phone.
- If artifacts or the db are unavailable, `python scripts/board.py html --out <file>` writes a read-only `board.html`; moves made there are not saved.

## Sources

`presets/gamedev/sources.json` lists game-dev job boards, communities and industry reports, each with an access mode. `--preset gamedev` opts in only the entries marked public HTML; you can opt a single other site in by hand with `--site` (paste-only sites stay paste-first until you do). Pages behind a login are never used, and the agent never logs in.

- Preset boards and APIs: read through APIs, the Djinni connector, pasted text, or consented slow browser mode.
- Telegram public channels: `t.me/s/<channel>` pages, job-shaped posts only (`scripts/telegram_jobs_import.py`); private groups only from your own Desktop export. Needs consent for `t.me`.
- Facebook groups: slow browser mode in your own account, off by default, LinkedIn-level limits (8 loads a day, 20 s gap). No posting, joining or login by the agent. Account-ban risk is yours.
- Gmail job alerts: read-only (`search_threads`, `get_thread`). Only posting links are taken from letters (`scripts/gmail_alerts.py`); the posting itself is read from its source.
- Studio watchlist: your companies first, then a block of 50 preset studios that you can turn off (`presets/gamedev/studios.json`). Greenhouse, Lever, Ashby, SmartRecruiters and Workable are read through their public job APIs; unresolved companies are reported, not guessed. Manage with `scripts/watchlist.py` (`add`, `remove`, `list`, `enable`, `disable`, `preset-on`, `preset-off`, `fetch`); `list --json` prints the entries). Keep `--name` free of `& ( ) % $` and quotes, because the approval gate would not recognise the command. Watchlist postings get a star and rank higher; the score does not change.
- API sources page until a page holds only known postings. Browser sources keep per-site daily caps and a persistent read queue the next run continues; each report states the queue size.

## Browser consent

Reading a site in the browser needs your consent per site, in scope `always`, `once` (expires after 24 hours) or no consent. Defaults for every browsed site: at least 12 s between loads, 40 loads a day, 24 h stop after any block, no login, no captcha bypass; LinkedIn and Facebook are stricter. Consent lives in `browse-optin.json` in your data folder, which the agent cannot write (the gate denies it). You run the opt-in yourself, in a terminal or with `!` in Claude Code: `python scripts/browse_budget.py optin --site <site> --scope once --yes`, or `--preset gamedev` for the preset sites. The board's Sources & consents tab builds the command from your switches; a consent row in the page's db is not proof and is never copied by the agent. Consent does not make a site's terms allow automated reading: InGameJob and DOU forbid it, so they stay paste-first.

## Salaries

Salary research (skill `salaries`, `scripts/market.py`) builds `market/salaries.json`: role x level (junior to head) x market (Ukraine, remote EU, remote US) in USD per month. Sources, in order: Djinni salary stats, DOU reports, salaries in stored postings, reports from your guide, public levels.fyi and Glassdoor pages (consent needed, no login). Every point keeps source, link, date and sample size; a missing number stays empty and is never guessed. A cell counts distinct sources (the same source on several dates is one); with two or more the bar is P25 to P75 of the source medians, with one it shows that source's own range. Fewer than 2 sources or 3 samples is marked low confidence and never drives a card's below, within or above badge. Gross and net are kept apart and mixed cells are labeled. Refresh monthly. Exchange rates in `presets/fx.json` are approximate.

## Account assistant

The `accounts` skill and `account-assistant` agent prepare accounts only on allow-listed sites (Outscal, GameDev DOU, InGameJob, Hitmarker, Sorcery, Grackle HQ, Work With Indies), one explicit yes per site. The agent fills non-sensitive fields and stops. You type the password, the email code and the captcha, accept the terms and press Create. Never LinkedIn, Glassdoor, Indeed or Facebook. The profile fill shows the full change list and saves only after your yes; CV upload stays gated. `accounts.json` records site, status and profile URL, and refuses secret-like content.

## Voice from a LinkedIn export

Request your LinkedIn data archive, unzip it, and run `python scripts/linkedin_import.py --export <folder>` (add `--dry-run` first). It copies only texts you wrote, of 40 or more words, into voice samples in your data folder; received messages are never copied. Russian texts are used for structure only. Then `python scripts/voice.py status`.

## Setup

1. Install the plugin (Quick start) and ask Claude Code to set up Career Hunter. Quick start asks location, roles, level and salary, languages and your base CV path; Full also asks the optional groups below.
2. Optional groups: watched companies, Telegram channels and Facebook groups, site consents (the setup prints the `optin` commands for you to run), LinkedIn export, accounts, board.
3. Setup shows a summary and writes the profile only after your explicit yes, then runs `scripts/doctor.py`.
4. Ask for the board to create it and to run discover.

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

PDF: `scripts/pdf.py` prints `cv.html` to `cv.pdf` with an installed Chrome or Edge (headless, no new dependency; checked once on Windows with Chrome). Does not exist yet: apply-assist (no ATS form filling), liveness checks, follow-up drafting. Read-only ATS adapters (Greenhouse, Lever, Ashby, SmartRecruiters, Workable) exist for the company watchlist. Ukrainian drafts (for Ukrainian postings) and company research exist and are described below.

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

Review `hooks/` and `scripts/` before installing. The plugin registers a PreToolUse hook that runs on every tool call, a PostToolUse hook for MCP tools, and its scripts read and write files in your data folder.

## Data and privacy

Private data lives in the data folder, outside the repo: the default `~/.career-hunter`, or the folder named by the environment variable `CAREER_HUNTER_DATA` (set it yourself before starting Claude Code: `setx CAREER_HUNTER_DATA "D:/path/to/folder"` on Windows, `export CAREER_HUNTER_DATA=/path/to/folder` elsewhere). It holds `profile.json` (with the optional `cv_path`, a path to your CV file, which is never copied), `preferences.json`, `scoring.json`, `tracker.tsv`, `history.jsonl`, `gate-log.jsonl`, `pending/`, and `jobs/`, `runs/`, `approvals/`, `postings/` (stored postings and their index), `market/` (salary research), `watchlist.json` (your companies and preset toggles), `accounts.json` (which job sites you have an account on, never passwords), `browse-optin.json` (your browser consents, owner-written only), `board.json` (the board artifact's slug and URL, written by the board skill), `backfill-links.json` and `private/` (for example `private/linkedin-export/`). Nothing is uploaded by the plugin itself. Text you give Claude is processed by Claude as usual. The repo holds no personal data, CVs or employer material; fixtures are invented.

## Approval gate

Nothing outbound happens without the owner. Layers:

1. Skills instruct the agent to stop at drafts and refuse send/apply/submit requests. This is a prompt rule only.
2. A PreToolUse hook (`hooks/hooks.json`, `scripts/hook_gate.py`) runs for MCP tools, file-writing tools and Bash or PowerShell. It fails closed: a malformed event or an internal error is a deny.
   - Denied without an approval record: gated outbound tools (a fixed list covering Djinni writes, Gmail send, reply and forward, Upwork, Calendar writes and Drive writes, plus any MCP tool whose action name starts with apply, send, submit, upload, share, forward or invite, and browser file uploads). With a matching record, or a draft approved on the board, the answer is `ask`, never `allow`.
   - Always `ask`: browser tools that click, type, fill, select, run scripts or evaluate code; Gmail draft creation; MCP tools whose action starts with reply, post, publish, comment, respond, propose, accept or rsvp; shell commands that can send data off the machine (curl, wget, ssh, scp, git push, `gh` write commands, inline Python or Node with network words, web cmdlets in PowerShell).
   - Denied writes: the approvals folder, the gate log, `browse-optin.json`, the plugin folder, hook folders, Claude settings files, and running `approve.py`.
   - Read-only browser tools (navigate, read page text) pass, within the site consents above. Telegram replies to your own chat and artifacts (private to you) are exempt.
   - The plugin's own scripts run without a prompt only when the command is exactly `python "<plugin folder>/scripts/<name>.py" <args>` with no shell metacharacters in the arguments.
3. `scripts/approve.py --tool <tool> --input-file <json>` creates a single-use record for exactly that tool input, needs a real terminal, and is run only by the owner. The agent writes the input to `<data>/pending/<n>.json` and tells you the command; it does not run it. On the board, your Approve or Send click records the approval bound to a hash of the exact drafts, and the gate still asks at the final action.

Applied on a confirmed send: after a Gmail send or Djinni apply that maps to a board-approved job and returns a message or application id, or after an allowed browser click while exactly one fresh submit intent exists (`board.py submit-intent --id <job>`, valid 10 minutes; the gate then asks with `FINAL SUBMIT (allow only if this click submits the application): "<title>" at "<company>"`), a PostToolUse hook (`scripts/applied_hook.py`) moves the card from `approved` to `applied` and writes `<data>/approvals/applied-<id>.json`. Only a click or an Enter/Return key press on a known browser server counts as that final Submit; a form submitted by typing or by a script (evaluate, javascript, exec) moves no card, so you move it on the board. Open points: an owner allow-rule for a browser click skips the prompt, so the gate reason is not shown: unverified. The exact `tool_response` shapes of the Gmail and Djinni connectors (the hook needs an `id` in them): unverified.

The agent never auto-sends. Every gated decision (allow, ask, deny) is appended as one JSON line to `<data>/gate-log.jsonl`: timestamp, tool, decision, a SHA-256 hash of the action and the reason. Content is never logged. A logging failure does not change the decision.

Verified live (see `docs/approval-hook-check.md`): the hook fires for Bash and for MCP tools. Unverified there: whether `disable-model-invocation: true` blocks the model, so layer 3 is a soft guard; which shell runs plugin hooks on Windows and whether exit 2 blocks in a live session; the Windows Store `python` stub case; `ask` behaviour when the tool is already on your allow list. Text matching of protected paths and shell commands is a speed bump, not a sandbox. The gated-name list is a fixed list plus name patterns; new outbound tools may pass until added.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) targets Windows, macOS and Linux with Python 3.10 and 3.13. It runs on every push to `main` on GitHub; the last runs on 2026-12-04 passed.

## More

`SECURITY.md`, `LEGAL.md`, `LICENSE` (MIT).

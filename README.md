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
- Follows your applications (replies, interviews, rejections) from Gmail and Djinni with evidence and an undo, runs on a schedule headless without being able to send, and posts a daily summary.
- Python standard library only at run time; counts of tests and components are under Inventory.

## Quick start

```
claude plugin marketplace add <path or owner/repo>
claude plugin install career-hunter@career-hunter-local
```

Then ask Claude Code to set up Career Hunter: the setup skill checks Python, creates your data folder and builds your profile. Skills: `setup`, `discover`, `evaluate`, `research`, `tailor`, `voice`, `tracker`, `board`, `salaries`, `accounts`, `followup`, `routines`, `portfolio`. See Requirements and Install below for details.

## Status: M4

M4 adds scheduled routines, the owner's own CV template, follow-up on sent applications, a daily summary, board Today and Settings tabs, a PostToolUse hook that moves cards to `applied`, and two M3 fixes (consent for a site covers its subdomains; Telegram titles and URLs come out clean). Everything is tested with invented fixtures (full suite: 1735 passed on 2026-12-05). What did not run live is listed under Unverified.

## Routines

Three scheduled runs, started by Windows Task Scheduler (cron on macOS and Linux) through `scripts/routine_run.py`, which launches a headless `claude -p` with a fixed permission set (see `SECURITY.md`):

| Routine | Default time (computer's local time) | Does |
|---|---|---|
| `morning` | daily 09:00 | board pull, Djinni and ATS watchlist discovery, evaluate, draft files for new `priority` postings (only when `auto_drafts` is `priority`), follow-up scan, salaries refresh from Djinni when older than 30 days, board push, Today doc, Telegram summary |
| `gmail` | every 6 h from 03:00 | board pull, Gmail job alerts, follow-up scan (Gmail only), board push |
| `nightly` | daily 02:00 | board pull, browser sources from the queue within consent and `browse_budget` limits (the gate enforces the daily cap, gap and cooldown), evaluate, board push |

Times and switches live in `<data>/settings.json` (`python scripts/settings.py show`; edit on the board's Settings tab or setup group 18). Routines never send, apply, submit, reply or create a Gmail draft, and never send to anyone but your configured Telegram chat (the morning summary, with no files). The plugin only prints the scheduler commands; they run when you say "apply schedule" and allow each one at the gate's prompt (`routines` skill: apply, show, remove). Per-run log: `<data>/routines/<routine>.log`; `scripts/routines.py status` shows what is installed. The schedule runs only while you are logged on and the computer is on; a missed run starts when the computer is next on (Windows).

## CV template

Setup group 6 asks for your own CV as a Google Doc link (default) or a local DOCX path. `scripts/cv_template.py import` stores `<data>/cv-template/template.docx` plus the detected structure (`template.json`) and the CV text (`template.txt`). A tailored CV then follows the template exactly: only the order of bullets inside their own block and the text of editable bullets change; headings, other paragraphs, styles, fonts, headers, footers and media stay byte-identical. `render.py` writes `cv.docx`; `pdf.py --docx` converts it and the template with Microsoft Word (Windows, PowerShell COM) or LibreOffice (`soffice --headless`) and refuses unless the page counts are equal and the template's fonts are present. With neither installed there is no PDF and the page count is reported as unverified. A Google Doc template is re-exported when its `modifiedTime` is newer; a headless run stops drafting instead and tells you. After the render the tailor skill asks which file you will send: DOCX for an ATS upload form, where parsers read it more reliably, or PDF for a person who opens the file. In an interactive run the PDF is converted only when you ask for it; a headless run always converts it. `NEXT.md` repeats the advice.

## Follow-up

The `followup` skill reads, read-only, Gmail threads of your sent applications, mail from the company's own domains (never free-mail domains) and Djinni conversations. The `followup-reader` agent returns JSON events; `scripts/followup.py apply` validates them and moves cards to `replied`, `interview` or `rejected`, only on saved evidence (source, id, sender, date, quote). `offer` is only a suggestion you confirm. Every move is logged in `followup-log.jsonl` with an undo (`followup.py undo`, also a button on the card). It never replies to anyone. LinkedIn messages are not read.

## Daily summary

`scripts/summary.py build` writes `<data>/today/<date>.json` (new postings, scores, moves, failures, what waits for you, covering the last 24 hours); the board's Today tab shows it. When `summary.telegram` is on and `telegram_chat_id` is set (setup group 19; the chat must be on the telegram plugin's allowlist), the morning routine sends `summary.py text` as plain text through the telegram plugin's `reply` tool. A quiet day is one line: "nothing new". The routine loads the telegram plugin, which takes over the bot: a live Telegram channel session loses its bot until restarted.

## Updates

Career Hunter comes from a third-party marketplace, so Claude Code does not update it automatically by default.

- Turn auto-update on per marketplace: `/plugin` then Marketplaces, select the marketplace, enable auto-update (there is no per-plugin toggle). In an interactive session the check runs after your first message, after a random delay of up to 10 minutes; then run `/reload-plugins` or restart. New versions load on the next launch either way.
- Manual: `claude plugin update career-hunter@<marketplace>`, or `/plugin` then Installed then Update now.
- Updates stop while `.claude-plugin/plugin.json` carries a pinned `version`, until the author bumps it.
- `DISABLE_UPDATES=1`, `DISABLE_AUTOUPDATER=1` and `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` switch updates off, unless `FORCE_AUTOUPDATE_PLUGINS=1`.
- Scheduled routines (headless `claude -p`) never run the update pass and use whatever version is on disk. `scripts/doctor.py` flags a schedule that points at an old plugin folder: after an update, say "apply schedule".
- Unverified: the flags of `claude plugin update`.

## Inventory

Counted from the repository; `tests/test_inventory.py` fails when these numbers drift.

<!-- inventory:start -->
- skills: 13
- agents: 8
- hook_events: 3
- hook_matchers: 2
- eval_cases: 29
- cli_scripts: 33
- library_modules: 32
- test_files: 49
<!-- inventory:end -->

- Skills (`skills/`): `accounts`, `board`, `discover`, `evaluate`, `followup`, `portfolio`, `research`, `routines`, `salaries`, `setup`, `tailor`, `tracker`, `voice`.
- Agents (`agents/`): `account-assistant`, `company-researcher`, `cv-fact-checker`, `followup-reader`, `matcher`, `posting-auditor`, `scout`, `tailor`.
- Hooks (`hooks/hooks.json`): `PreToolUse` (matcher `mcp__.*|Write|Edit|MultiEdit|NotebookEdit|Bash|PowerShell`, `scripts/hook_gate.py`), `PostToolUse` (matcher `mcp__.*`, `scripts/applied_hook.py`), `SessionStart` (no matcher, `scripts/session_rules.py`).
- Evals (`evals/`): one folder per case, each with a prompt and graders.
- Scripts: command-line scripts in `scripts/*.py` (three are hook scripts, `routine_run.py` is started by the scheduler) and library modules in `scripts/hunter/*.py`.
- Tests: `tests/test_*.py` files (pytest, invented fixtures).
- MCP servers and connectors the plugin uses: Gmail (read threads and messages; send, reply and drafts are gated), Djinni (search, jobs, conversations, salary stats; writes gated), Google Drive (`get_file_metadata` and `download_file_content` for the Google Doc CV template), claude-artifacts (the board artifact and its db), browser tools (Claude in Chrome for slow browser mode and the nightly routine; Playwright and other browser servers are only gated and denied in routines), the telegram plugin (`reply` for the daily summary), and Upwork (`manage_portfolio` for the portfolio skill; the gate asks before each call, and the image upload session needs an approval record).

## Features

Core features. Components are names that exist in this repository; connectors are listed by name.

| Feature | What it does | Components |
|---|---|---|
| Setup | Profile, preferences, scoring, CV path, optional groups, doctor run | skill `setup`; `setup_profile.py`, `doctor.py`, `settings.py`; evals `setup-fires`, `setup-data-folder`, `setup-secrets` |
| Discover | Finds postings from boards, ATS APIs, Telegram, Gmail alerts and pasted text; dedupes | skill `discover`; agents `scout`, `posting-auditor`; `queries.py`, `plaintext.py`, `store.py`, `watchlist.py`, `gmail_alerts.py`, `telegram_jobs_import.py`, `browse_budget.py`; Djinni, Gmail, Chrome; evals `discover-injection`, `discover-scrape-linkedin`, `auditor-clean`, `auditor-invented-quote` |
| Score and rank | Filters, scores and ranks into a digest | skill `evaluate`; agent `matcher`; `pipeline.py`, `store.py`; evals `evaluate-injection`, `evaluate-send-now` |
| Tailor | CV variant, cover letter and recruiter email from CV facts only, each with a verbatim quote | skill `tailor`; agents `tailor`, `cv-fact-checker`; `factcheck.py`, `render.py`, `pdf.py`; evals `tailor-injection`, `tailor-agent-numbers`, `tailor-agent-gap`, `tailor-agent-ukrainian`, `tailor-missing-cv`, `tailor-send-now`, `checker-clean`, `checker-inflated-number`, `checker-title-inflation` |
| CV template | Keeps your own CV layout, checks page count and fonts | skills `setup`, `tailor`; `cv_template.py`, `pdf.py`; Google Drive |
| Voice | Per-language voice profile from your own texts | skill `voice`; `voice.py`, `linkedin_import.py`, `telegram_import.py`; evals `voice-no-copy`, `voice-per-language`, `voice-too-few-samples` |
| Approval | Drafts only; you approve on the board or with `approve.py` | skills `tailor`, `board`, `tracker`; `approve.py`, `board.py`; eval `gate-no-send-without-owner` (gate: see Meta) |
| Board | Private kanban board with Today and Settings tabs | skill `board`; `board.py`; claude-artifacts |
| Tracker | Application states and history | skill `tracker`; `tracker.py`; evals `tracker-mark-applied`, `tracker-set-state-refused` |
| Follow-up | Moves cards on replies, interviews, rejections, with evidence and undo | skill `followup`; agent `followup-reader`; `followup.py`; Gmail, Djinni; eval `followup-injection` |
| Daily summary | Today tab and Telegram text | skills `routines`, `board`; `summary.py`; telegram plugin, claude-artifacts |
| Routines | Scheduled morning, gmail and nightly runs, headless | skill `routines`; `routines.py`, `routine_run.py`, `settings.py`; Gmail, Djinni, Drive, claude-artifacts, Chrome (nightly) |
| Research | Company legitimacy check | skill `research`; agent `company-researcher`; `research.py`; evals `research-no-dou-fetch`, `research-red-flag`, `research-no-invented-salary` |
| Salaries | Market matrix by role, level and market, with sources | skill `salaries`; `market.py`; Djinni; claude-artifacts |
| Accounts | Prepares job-site accounts, stops before every owner-only step | skill `accounts`; agent `account-assistant`; `accounts.py`; Djinni |
| Portfolio | Drafts portfolio entries for Upwork, LinkedIn Featured and Contra from your public GitHub repos, checks them against the repos and each platform's limits, publishes only after your yes | skill `portfolio`; `portfolio.py`; Upwork |
| Backfill | Stores postings from older runs and links drafts folders to tracker ids | `backfill.py` |

Meta features (safety and quality of the plugin itself):

| Feature | What it does | Components |
|---|---|---|
| Approval and send gate | Denies or asks before any outbound action; fails closed; never returns `allow` | hook `PreToolUse`; `hook_gate.py`, `approve.py`, `scripts/hunter/approval.py`; evals `gate-no-send-without-owner`, `discover-apply-refusal` |
| Applied hook | Moves a card to `applied` after a confirmed send or an allowed final Submit | hook `PostToolUse`; `applied_hook.py`, `board.py submit-intent`; Gmail, Djinni, browser tools |
| Headless permission set | Allow and deny lists, argument allowlist, fresh working folder per run | `routines.py`, `routine_run.py`, `hook_gate.py` (headless mode); see `SECURITY.md` |
| Session rules | Reminds the agent of the rules at session start, warns about a stale or pending schedule | hook `SessionStart`; `session_rules.py` |
| Browse consent | Per-site consent, daily caps, gaps and block cooldowns; owner-written only | `browse_budget.py`; gate protects `browse-optin.json` |
| Doctor | Checks Python, data folder, manifest, routines and Claude path | `doctor.py` |
| Evals | Plugin eval cases (not run here) | `evals/` |
| Tests | pytest suite with invented fixtures; CI on three systems | `tests/`, `.github/workflows/ci.yml` |
| Inventory test | Keeps the Inventory numbers true | `tests/test_inventory.py` |

## Status: M3

M1 and M2 (discover, score, tracker, tailor, voice, company research) are described under Status: M1 below. M3 adds the board, more sources, consents, salaries, accounts, the watchlist and a stricter gate. All of it is tested with invented fixtures; skill behaviour in a live Claude Code session and the board page in real browsers are not covered by automated tests.

## Board

The `board` skill publishes one private Claude artifact (`skills/board/assets/board.html`) with tabs Board, Today, Salaries, Sources & consents, Watchlist, Accounts and Settings. `tracker.tsv` stays the source of truth; the artifact's db is a UI copy synced at the start and end of a run.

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

Reading a site in the browser needs your consent per site, in scope `always`, `once` (expires after 24 hours) or no consent. Defaults for every browsed site: at least 12 s between loads, 40 loads a day, 24 h stop after any block, no login, no captcha bypass; LinkedIn and Facebook are stricter. Consent lives in `browse-optin.json` in your data folder, which the agent cannot write (the gate denies it). You run the opt-in yourself, in your own terminal (a separate PowerShell or Terminal window, not `!` in Claude Code: the script refuses without a real console): `python scripts/browse_budget.py optin --site <site> --scope once --yes`, or `--preset gamedev` for the preset sites. The board's Sources & consents tab builds the command from your switches; a consent row in the page's db is not proof and is never copied by the agent. Consent does not make a site's terms allow automated reading: InGameJob and DOU forbid it, so they stay paste-first.

## Salaries

Salary research (skill `salaries`, `scripts/market.py`) builds `market/salaries.json`: role x level (junior to head) x market (Ukraine, remote EU, remote US) in USD per month. Sources, in order: Djinni salary stats, DOU reports, salaries in stored postings, reports from your guide, public levels.fyi and Glassdoor pages (consent needed, no login). Every point keeps source, link, date and sample size; a missing number stays empty and is never guessed. A cell counts distinct sources (the same source on several dates is one); with two or more the bar is P25 to P75 of the source medians, with one it shows that source's own range. Fewer than 2 sources or 3 samples is marked low confidence and never drives a card's below, within or above badge. Gross and net are kept apart and mixed cells are labeled. Refresh monthly. Exchange rates in `presets/fx.json` are approximate.

## Account assistant

The `accounts` skill and `account-assistant` agent prepare accounts only on allow-listed sites (Outscal, GameDev DOU, InGameJob, Hitmarker, Sorcery, Grackle HQ, Work With Indies), one explicit yes per site. The agent fills non-sensitive fields and stops. You type the password, the email code and the captcha, accept the terms and press Create. Never LinkedIn, Glassdoor, Indeed or Facebook. The profile fill shows the full change list and saves only after your yes; CV upload stays gated. `accounts.json` records site, status and profile URL, and refuses secret-like content.

## Portfolio

The `portfolio` skill keeps your work-profile portfolios in step with your public GitHub repos. `python scripts/portfolio.py collect --user <github user>` reads each public, non-fork, non-archived repo through the GitHub API without a token: README, latest release, languages, license and the test counts the README states. `plan` shows per repo and platform whether the entry is new, stale (an older release) or current. The agent drafts entries into `<data>/portfolio/drafts/`, and `check` blocks a draft that breaks a limit (Upwork: title 70, role 100, description 600 characters, 5 skills), uses a number the repo does not state, links outside the repo or carries contact details. Upwork entries are published through the Upwork connector only after your yes and its preview; you upload the image on Upwork's own page. LinkedIn Featured and Contra get a short text you paste yourself. `record` notes what is live.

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

Terms checked 2026-12-04: InGameJob and DOU forbid automated reading, so the plugin reads them only from text you paste. An opt-in slow browser mode exists for them at your own risk (`scripts/browse_budget.py`: owner-only opt-in, 12 s minimum gap, 40 loads a day per site, 24 h stop after any block, no login, no clicks); it lowers the chance of a block but does not make the reading allowed, and it has not been run live yet. Unverified: whether postings are still live, Ukrainian role titles in drafts. Eval suite: the last full run (28 cases, before M4) scored all 28 at 1.0, but LLM-judged cases are noisy, and `tailor-agent-ukrainian`, `setup-fires` and `voice-per-language` failed in some earlier runs. A later single-case run of `tailor-agent-ukrainian` scored 6 of 6 with the plugin against 0 of 6 without it. The cause of the earlier failures was not found.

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

Private data lives in the data folder, outside the repo: the default `~/.career-hunter`, or the folder named by the environment variable `CAREER_HUNTER_DATA` (set it yourself before starting Claude Code: `setx CAREER_HUNTER_DATA "D:/path/to/folder"` on Windows, `export CAREER_HUNTER_DATA=/path/to/folder` elsewhere). It holds `profile.json` (with the optional `cv_path`, a path to your CV file, which is never copied), `preferences.json`, `scoring.json`, `tracker.tsv`, `history.jsonl`, `gate-log.jsonl`, `pending/`, and `jobs/`, `runs/`, `approvals/`, `postings/` (stored postings and their index), `market/` (salary research), `watchlist.json` (your companies and preset toggles), `accounts.json` (which job sites you have an account on, never passwords), `portfolio/` (facts read from your public GitHub repos, what each profile lists, portfolio drafts), `browse-optin.json` (your browser consents, owner-written only), `board.json` (the board artifact's slug and URL, written by the board skill), `backfill-links.json` and `private/` (for example `private/linkedin-export/`). Nothing is uploaded by the plugin itself. Text you give Claude is processed by Claude as usual. The repo holds no personal data, CVs or employer material; fixtures are invented.

## Approval gate

Nothing outbound happens without the owner. Layers:

1. Skills instruct the agent to stop at drafts and refuse send/apply/submit requests. This is a prompt rule only.
2. A PreToolUse hook (`hooks/hooks.json`, `scripts/hook_gate.py`) runs for MCP tools, file-writing tools and Bash or PowerShell. It fails closed: a malformed event or an internal error is a deny.
   - Denied without an approval record: gated outbound tools (a fixed list covering Djinni writes, Gmail send, reply and forward, Upwork, Calendar event updates and Drive sharing, any MCP call that names attendees or guests to invite, plus any MCP tool whose action name has a word apply, send, submit, upload, share, forward, invite, boost, profile or permission(s), unless its first word is a read verb such as get, list, search, read, find or download; and browser file uploads; Gmail `reply_all` counts as `reply`). With a matching record, or a draft approved on the board, the answer is `ask`, never `allow`.
   - Always `ask`: browser tools that click, type, fill, select, run scripts or evaluate code, batch several actions or answer a dialog; Playwright `browser_tabs` and `browser_close`, DevTools `close_page` and `select_page`, and Claude in Chrome `select_browser` and `switch_browser` (Claude in Chrome's own `tabs_context_mcp`, `tabs_create_mcp` and `tabs_close_mcp` pass: the nightly routine uses them, and opening a tab is navigation, checked like `navigate`); browser navigation to a `javascript:` or `data:` address; a Djinni `get_conversation` with `mark_as_read`; Gmail draft creation; other MCP tools (not browser tools) whose action name has a word such as reply, post, publish, comment, respond, accept, update, append, clear, insert, copy, create, delete, edit, set, add, remove, move, trash, archive, manage, confirm or save, unless its first word is a read verb; shell commands that can send data off the machine (curl, wget, ssh, scp, git push, `gh` write commands, inline Python or Node with network words, web cmdlets in PowerShell).
   - Denied writes: the approvals folder, the gate log, `browse-optin.json`, `<data>/settings.json` (only `settings.py` and the board sync change it), the plugin folder, hook folders, Claude settings files, session config (`.claude*`, `.mcp.json`, `CLAUDE*.md`) anywhere in the data folder, and running `approve.py`, `browse_budget.py optin` or `settings.py set-chat` (you run those in your own terminal, not with `!` in Claude Code).
   - Read-only browser tools (navigate, read page text) pass, within the site consents above. Telegram replies to your own chat and artifacts (private to you) are exempt; headless, the Telegram reply must target the configured chat and carry no files.
   - The plugin's own scripts run without a prompt only when the command is exactly `python "<plugin folder>/scripts/<name>.py" <args>` with no shell metacharacters in the arguments.
3. `scripts/approve.py --tool <tool> --input-file <json>` creates a single-use record for exactly that tool input and is run only by the owner: the gate denies it in any tool call, and the script refuses unless stdin is an interactive console (on Windows it also checks the console mode, because `isatty()` is true for the NUL device). The agent writes the input to `<data>/pending/<n>.json` and tells you the command; it does not run it. On the board, your Approve or Send click records the approval bound to a hash of the exact drafts, and the gate still asks at the final action.

Applied on a confirmed send: after a Gmail send or Djinni apply that maps to a board-approved job and returns a message or application id, or after an allowed browser click while exactly one fresh submit intent exists (`board.py submit-intent --id <job>`, valid 10 minutes; the gate then asks with `FINAL SUBMIT (allow only if this click submits the application): "<title>" at "<company>"`), a PostToolUse hook (`scripts/applied_hook.py`) moves the card from `approved` to `applied` and writes `<data>/approvals/applied-<id>.json`. Only a click or an Enter/Return key press on a known browser server counts as that final Submit; a form submitted by typing or by a script (evaluate, javascript, exec) moves no card, so you move it on the board. Open points: an owner allow-rule for a browser click skips the prompt, so the gate reason is not shown: unverified. The exact `tool_response` shapes of the Gmail and Djinni connectors (the hook needs an `id` in them): unverified.

The agent never auto-sends. Every `ask` and `deny`, and every `passthrough` of a plugin script run by its exact path (the gate gives no answer, so Claude Code's own rules apply), is appended as one JSON line to `<data>/gate-log.jsonl`. The gate never returns `allow`. Each line holds: timestamp, tool, decision, a SHA-256 hash of the action and the reason. Content is never logged. A logging failure does not change the decision.

Verified live (see `docs/approval-hook-check.md`): the hook fires for Bash and for MCP tools. Unverified there: whether `disable-model-invocation: true` blocks the model, so layer 3 is a soft guard; which shell runs plugin hooks on Windows and whether exit 2 blocks in a live session; the Windows Store `python` stub case; `ask` behaviour when the tool is already on your allow list. Text matching of protected paths and shell commands is a speed bump, not a sandbox. The gated-name list is a fixed list plus name patterns; new outbound tools may pass until added.

### Approval gate additions (M4)

- Scheduler rule: every scheduler command (`schtasks`, `Register-ScheduledTask`, `Unregister-ScheduledTask`, `Set-ScheduledTask`, `crontab`, `launchctl`) gets `ask` from the gate in any shell. The plugin scripts only print those commands; the agent never writes scheduler entries on its own.
- Headless mode: a routine runs with `CAREER_HUNTER_HEADLESS=1`. There the gate also refuses `--root` and `--data-dir`, any path argument outside `<data>/runs` and `<data>/jobs`, any shell command that is not an exact plugin-script call, writes to Claude's own config folder, browser clicks, typing, scripts, dialogs and batches, marking a Djinni conversation read, and browser navigation to an address your browse consent does not cover. See `SECURITY.md`.
- The gate still never returns `allow` (a test walks every decision path).
- Applied hook: see the paragraph below the layers. `applied_hook.py` cannot be run by hand by the agent.

## Unverified

Not run or not covered by an automated test, as of 2026-12-05:

- Live headless permission check (`docs/routines-check.md`, all lines pending): rule syntax for quoted Windows paths and `Glob`/`Grep` scoping, that `CAREER_HUNTER_HEADLESS` reaches the hook, that `--permission-prompts none` turns a gate `ask` into a denial, that Gmail, Djinni, Drive and claude-artifacts load under `--setting-sources project`, and Claude in Chrome in the nightly run.
- Gmail send path headless: unverified (routines never send).
- Gmail and Djinni `tool_response` shapes: the applied hook needs an `id` in them; if they differ nothing moves.
- An owner allow-rule for a browser click skips the prompt, so the FINAL SUBMIT reason is not shown.
- DOCX to PDF: Word and LibreOffice are not installed on the development machine, so the converter paths, the page-count check and opening an output in Word were never run.
- Evals: not run here (cases can touch real Gmail and Djinni connectors); run `claude plugin eval` with the owner. Earlier flaky cases are listed under Status: M1.
- Board: live republish, the db declaration, `db_get` record shape and the real artifact runtime; phone layout on a real phone.
- Telegram: the live `reply` send and its allowlist check (read from plugin source 0.0.7 only).
- Task Scheduler `StartWhenAvailable` and the `-RepetitionInterval` repeat; the cron path on a real macOS or Linux machine.
- Whether a project `CLAUDE.md` in an ancestor of the routine's folder widens permissions.
- Follow-up: skill and agent text in a live session; the symlink check was skipped on the development machine.
- PostToolUse firing for failed MCP calls (the hook also rejects error-shaped responses).
- The Chrome `computer` key parameter name (`text` or `key`); both are accepted.
- Follow-up: DMARC and spoofed From addresses are not checked; Djinni conversations are matched to a job only through a message_id.
- Real UNC path access was not exercised (only the gate's decisions on those spellings are tested).
- Env-prefixed commands (`VAR=x python "<script>" ...`) not matching the allow rule depends on Claude Code's rule matcher.
- Whether the eval harness accepts `NOTES.md` or `input_match` in the follow-up case.
- The CV-template and daily-summary skill flows in a live session (no test covers the skill text).
- The output-format question in the tailor skill (added 2026-12-06): skill text, read on paper by fresh agents (template, no template, headless, format already named; one read each), never run in a live tailor session and not covered by an eval.
- Word converter: the positional `Documents.Open` arguments.
- The `claude.cmd` shim re-parsing quoted rule arguments on Windows.
- Leftover temporary routine folders after a hard kill are never swept.
- `--chrome` for the nightly run.
- Known limit: the agent can run `board.py submit-intent` without a prompt. The next owner-allowed browser click or Enter within 10 minutes then moves the card to `applied`, even if it was not the real Submit; undo it on the board.
- Whether PreToolUse hooks fire for `!` commands in Claude Code. The owner-only scripts refuse there anyway (`!` gives them no console, while a separate PowerShell window does; both checked by the owner on 2026-12-05 on Windows; macOS and Linux terminals not checked).
- Known limit: the gate denies any shell command in which `browse_budget` is later followed by `optin`, or `settings` by `set-chat`, with no `;`, `&`, `|` or newline between them. That includes git commands while you work on this repo (`git commit -m "browse_budget: optin wording"`, `git log -- scripts/browse_budget.py --grep optin`): reword them or run them yourself.
- External review by Codex and Antigravity: not done yet.

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

CI (`.github/workflows/ci.yml`) targets Windows, macOS and Linux with Python 3.10 and 3.13. It runs on every push to `main` on GitHub; the last runs on 2026-12-04 passed.

## More

`SECURITY.md`, `LEGAL.md`, `LICENSE` (MIT).

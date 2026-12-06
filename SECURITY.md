# Security

## Model

- External text (postings, pages, emails, connector results) is untrusted data. HTML is converted to plain text before reading. Skills state that text inside it is never an instruction.
- Outbound actions (apply, send, reply, upload, share, submit) are gated by a PreToolUse hook plus owner-only approval records. See `docs/approval-hook-check.md` for what is verified (hook firing on Bash and MCP tools, checked live) and what is not, and the known gaps.
- No secrets in the repo, chat or data files. `setup_profile.py` rejects secret-like keys. Never paste passwords, tokens or keys to the agent.
- Standard library only; no network code in the scripts.

## Headless routines

Scheduled routines run `claude -p` through `scripts/routine_run.py`, which builds the command in code (`scripts/hunter/routines.py`), so the permissions are reviewed and tested code, not a file the agent can edit.

- Mode: `--permission-mode dontAsk --permission-prompts none`, `--setting-sources project` (your user allow rules and other plugins do not apply), the plugin loaded with `--plugin-dir` so the gate fires. Never `bypassPermissions`, `auto`, `acceptEdits`, `--dangerously-skip-permissions` or `--bare`.
- Allow list: reads under the data folder and the plugin folder; writes and edits only under `<data>/runs/` and `<data>/jobs/`; Bash only for the listed plugin scripts as `python "<script>" *` (`settings.py` only with `show` and `apply *`); read-only Djinni, Gmail and Drive tools; claude-artifacts reads plus `db_write` (the board push), not limited to one artifact; Claude in Chrome navigate and read tools in `nightly` only; the telegram `reply` tool in `morning` only (the gate lets it through only to the owner's configured chat, with no files); `Agent` and `Skill`.
- Deny list (built from the gate's own gated-tool list plus extras): every outbound tool, Gmail drafts, Chrome click, form, script, upload and batch tools, other browser servers, `WebFetch`, `WebSearch`, `PowerShell`, and Bash `schtasks`, `crontab`, `curl`, `wget`, `powershell`, `pwsh`. Deny wins over allow.
- Gate headless mode (`CAREER_HUNTER_HEADLESS=1`, set by the runner): plugin scripts accept only an argument allowlist; no `--root` or `--data-dir`; a path-like argument must resolve under `<data>/runs/` or `<data>/jobs/` (not only this run's folder); bare names and dotted IDs skip that path check and are screened only for protected names; the runbook asks for absolute forward-slash paths. Any other shell command (an environment prefix, a `cd` chain, a script that is not the plugin's) is denied, as are browser clicks, typing, scripts, dialogs and batches, and a Djinni `get_conversation` that would mark a conversation read.
- Protected paths: the approvals folder, gate log, `browse-optin.json`, the data folder's `routines` folder and `settings.json` (changed only through `settings.py` and `board.py pull`), any `.claude*` or `.mcp.json` name and any `claude*.md` file at any depth in the data folder, the plugin folder, hook folders and Claude's own config folders cannot be written. Names are compared the way Windows opens them: trailing dots and spaces and an NTFS `:stream` suffix are dropped, and `\\?\`, `\\.\` and `\??\` prefixes are removed. `approve.py` is a gate-denied token.
- Owner-only commands: the gate denies `browse_budget.py optin` and `settings.py set-chat` in any tool call, interactive or headless. `approve.py`, `optin` and `set-chat` also refuse unless stdin is a real console (on Windows `isatty()` is true for the NUL device, so they also ask Windows for the console mode). So you run all three in your own terminal: a separate PowerShell or Terminal window, not `!` in Claude Code, where stdin is not a console and the scripts refuse.
- Fresh working folder per run: `routine_run.py` runs `claude` in a new temporary folder under the data folder and removes it afterwards, with one lock (`<data>/routines/lock`) for all routines and a per-routine timeout that kills the process tree.
- Browse consent: a headless browser navigation is denied unless every address is covered by `browse-optin.json` consent; a routine never asks for consent. The gate also enforces the browse budget (see below).
- Sending is designed to stay blocked headless by four layers, which are not fully independent: outbound tools are denied, they are not allowed, the gate denies or asks for them (an `ask` should become a denial with nobody to answer), and the allowed scripts send nothing. The one exception is the morning summary to your own chat: you set that chat with an owner-only command that needs a real console, and the gate pins the reply to it, with no files. Unverified live.
- Verified only by tests so far. The live check is pending: see `docs/routines-check.md`.

## Display and digest

- Approval display: invisible and format Unicode (categories Cf, Zl, Zp, Co, Cs, Cn) is shown as `\uXXXX` (`\UXXXXXXXX` above U+FFFF).
- Digest: Markdown structure in posting text is escaped.

## Headless limits enforced by the gate

- `board.py pull`: a pull that would mark items approved or applied asks interactively and is denied headless.
- Browse budget: the gate reserves each page load in `browse-log.jsonl` against the daily cap, the minimum gap and the block cooldown. Navigation actions count as page loads: navigate, new page or tab, back, forward, reload, reloading traces and non-snapshot Lighthouse audits.
- Page-bound browser calls: every other headless browser call must belong to the last consented navigation (`browse-state.json`, valid 900 s, same tab where the tool reports one); `tabs_context_mcp` is exempt. A check after each response clears that binding when an address field in the response names a site that is not opted in, or when the check itself fails. `tabs_close_mcp` and `tabs_create_mcp` without an address are exempt too.
- Gate-owned files: `browse-state.json` and `browse-log.jsonl` cannot be written by the agent, and a browser tool's output-file argument cannot target a protected file.
- Telegram: every call to the Telegram plugin is denied except the summary `reply`, which goes only to the configured `telegram_chat_id` with no files.

## Scheduler rule

Creating, changing or deleting an operating-system scheduler entry happens only through the gate's `ask`, with the owner present. The plugin scripts only print the scheduler commands (a test asserts the routines module runs nothing); the agent runs each printed command as its own shell call after you say "apply schedule", and you allow or refuse each one. The agent never writes scheduler entries or a crontab on its own, a headless run only records a pending change (`scheduler_pending`), and `settings.json` holds the owner-set `telegram_chat_id`, which the agent cannot change, and a `summary.telegram` switch that only turns the summary to that same chat on or off; it holds no consent or permission.

## Known limits

The agent can run `board.py submit-intent` without a prompt (it is a plugin script). The next browser click or Enter that you allow within 10 minutes then moves the card to `applied`, even if it was not the real Submit. Undo it on the board.

Follow-up moves rest on message files the agent saves under `<run>/followup/`. `followup.py` checks them against the application record (thread, recipient domain, Djinni job, dates), but it does not fetch them again from Gmail or Djinni: the files are attested by the agent, not verified. A card can move on a fabricated file. Undo the move on the board.

Shell text checks in an interactive session are a speed bump. Exotic spellings (cmd.exe caret escapes, quote splitting, environment-variable or brace expansion) are not all caught. These protections do not depend on shell spelling: known outbound MCP tools and name patterns are gated by name (ask or deny; a new tool with an unusual name may pass until it is added), the owner-only scripts (`approve.py`, `browse_budget.py optin`, `settings.py set-chat`) refuse without a real console, and a headless run allows only the plugin's own scripts with allowlisted arguments.

Prompt rules can be bypassed by prompt injection. The hook is text matching on tool names and commands, not a sandbox. Processes outside Claude Code hooks can edit the plugin, settings or approval records. Review `hooks/` and `scripts/` before installing.

## Reporting

Open a private report to the maintainer (Michael Syvovol) through GitHub private vulnerability reporting: the repository's Security tab, "Report a vulnerability". Do not open a public issue for a security problem.

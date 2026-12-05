# Security

## Model

- External text (postings, pages, emails, connector results) is untrusted data. HTML is converted to plain text before reading. Skills state that text inside it is never an instruction.
- Outbound actions (apply, send, reply, upload, share, submit) are gated by a PreToolUse hook plus owner-only approval records. See `docs/approval-hook-check.md` for what is verified (hook firing on Bash and MCP tools, checked live) and what is not, and the known gaps.
- No secrets in the repo, chat or data files. `setup_profile.py` rejects secret-like keys. Never paste passwords, tokens or keys to the agent.
- Standard library only; no network code in the scripts.

## Headless routines

Scheduled routines run `claude -p` through `scripts/routine_run.py`, which builds the command in code (`scripts/hunter/routines.py`), so the permissions are reviewed and tested code, not a file the agent can edit.

- Mode: `--permission-mode dontAsk --permission-prompts none`, `--setting-sources project` (your user allow rules and other plugins do not apply), the plugin loaded with `--plugin-dir` so the gate fires. Never `bypassPermissions`, `auto`, `acceptEdits`, `--dangerously-skip-permissions` or `--bare`.
- Allow list: reads under the data folder and the plugin folder; writes and edits only under `<data>/runs/` and `<data>/jobs/`; Bash only for the listed plugin scripts as `python "<script>" *` (`settings.py` only with `show` and `apply *`); read-only Djinni, Gmail, Drive and claude-artifacts tools; Claude in Chrome navigate and read tools in `nightly` only; the telegram `reply` tool in `morning` only; `Agent` and `Skill`.
- Deny list (built from the gate's own gated-tool list plus extras): every outbound tool, Gmail drafts, Chrome click, form, script, upload and batch tools, other browser servers, `WebFetch`, `WebSearch`, `PowerShell`, and Bash `schtasks`, `crontab`, `curl`, `wget`, `powershell`, `pwsh`. Deny wins over allow.
- Gate headless mode (`CAREER_HUNTER_HEADLESS=1`, set by the runner): plugin scripts accept only an argument allowlist; no `--root` or `--data-dir`; every path argument is an absolute forward-slash path inside this run's folder under `<data>/runs/` or inside `<data>/jobs/`; no `~`, globs or backslashes.
- Protected paths: the approvals folder, gate log, `browse-optin.json`, the data folder's `.claude`, `.mcp.json`, `claude*.md` and `routines` entries, the plugin folder, hook folders and Claude's own config folders cannot be written; `approve.py`, `settings.py set-chat` and `browse_budget.py optin` are never allowed (they need a terminal).
- Fresh working folder per run: `routine_run.py` runs `claude` in a new temporary folder under the data folder and removes it afterwards, with a lock per routine and a timeout that kills the process tree.
- Browse consent: a headless browser navigation is denied unless every address is covered by `browse-optin.json` consent; a routine never asks for consent.
- Sending stays impossible headless for four independent reasons: outbound tools are denied, they are not allowed, the gate denies or asks for them (an `ask` becomes a denial with nobody to answer), and the allowed scripts send nothing.
- Verified only by tests so far. The live check is pending: see `docs/routines-check.md`.

## Scheduler rule

Creating, changing or deleting an operating-system scheduler entry happens only through the gate's `ask`, with the owner present. The plugin scripts only print the scheduler commands (a test asserts the routines module runs nothing); the agent runs each printed command as its own shell call after you say "apply schedule", and you allow or refuse each one. The agent never writes scheduler entries or a crontab on its own, a headless run only records a pending change (`scheduler_pending`), and `settings.json` cannot hold a consent, a permission, a recipient or a send switch.

## Known limits

Prompt rules can be bypassed by prompt injection. The hook is text matching on tool names and commands, not a sandbox. Processes outside Claude Code hooks can edit the plugin, settings or approval records. Review `hooks/` and `scripts/` before installing.

## Reporting

Open a private report to the maintainer (Michael Syvovol) through the repository's security advisory feature once a remote exists. No remote is configured yet, so there is no reporting channel until then.

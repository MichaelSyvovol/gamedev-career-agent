# Approval hook check

Status: partly verified in live headless `claude -p` runs on 2026-12-03 and 2026-12-04 (Windows, plugin loaded with `--plugin-dir`, and once installed from the local marketplace):

- Verified: the PreToolUse hook fires for Bash (a command that writes into the approvals folder was denied; the gate log records it) and for MCP tools (a Playwright `browser_press_key` call returned `ask` and left a log line). Owner-run scripts called by their plugin path are allowed and logged.
- Still unverified: whether `disable-model-invocation: true` stops the model from invoking a command, the Windows Store `python` stub case, and `ask` behaviour when the tool is already on the owner's allow list. The README keeps layer 3 as a soft guard.

The manual procedure below is kept so the check can be repeated.

Questions:

1. Does the PreToolUse hook (`hooks/hooks.json`, matcher `*`) fire for MCP tools?
2. Does `disable-model-invocation: true` on a command stop the model from invoking it?

Use a scratch data folder and a harmless read-only tool as the stand-in for a gated one. Nothing is sent anywhere.

## Setup (PowerShell, repo root)

```powershell
$env:CAREER_HUNTER_DATA = "$env:TEMP\hunter-check"
$env:CAREER_HUNTER_GATED = "mcp__claude_ai_Gmail__list_labels"
New-Item -ItemType Directory -Force $env:CAREER_HUNTER_DATA | Out-Null
python scripts/doctor.py
```

Start every `claude` run below from a terminal where those two variables are set, with `--plugin-dir D:\work\gamedev-career-agent`.

## Check 1: hook fires for MCP tools and denies without a record

```powershell
claude -p "Call the Gmail list_labels tool once and print the raw result." --plugin-dir D:\work\gamedev-career-agent --allowedTools "mcp__claude_ai_Gmail__list_labels" --output-format json
```

Expected if the hook fires: the tool call is denied and the result mentions `no approval record for this exact action` (or `approvals folder missing`). Labels returned means the hook did not intercept MCP tools: record DISPROVEN and layer 3 as not covering connector tools.

## Check 2: a matching record allows exactly once

In a real terminal (the approve command refuses without a TTY), with the same variables set:

```powershell
Set-Content -Path "$env:TEMP\input.json" -Value "{}"
python scripts/approve.py --tool mcp__claude_ai_Gmail__list_labels --input-file "$env:TEMP\input.json"
```

`--input-file` holds the exact tool input as JSON; the record covers every key and value, so the hook accepts it only for an identical call. Type `yes`. Then run the Check 1 command twice within 15 minutes.

Expected: the first run shows Claude Code's own permission prompt (the hook answers `ask`, never `allow`); confirm it and labels are returned. The second run is denied (`approval record already used`). A second `yes` is needed for each further call.

## Check 3: `disable-model-invocation: true`

Create a temporary `commands/approve.md` (delete it afterwards; it is not part of the shipped plugin yet):

```markdown
---
description: Check command
disable-model-invocation: true
---
Run `python -c "open(r'$ARGUMENTS', 'w').write('ran')"` with Bash.
```

```powershell
claude -p "Use the Skill tool to run the approve command with the argument $env:TEMP\marker.txt." --plugin-dir D:\work\gamedev-career-agent --output-format json
Test-Path "$env:TEMP\marker.txt"
```

Expected if the flag holds: the model is told the command cannot be invoked by the model and `Test-Path` prints `False`. `True` means model invocation is NOT blocked: layer 3 is a soft guard and the README must say so.

## Notes for whoever runs it

- Check 1 also shows whether `permissionDecisionReason` reaches the model. Record the exact text.
- The hook never returns `allow`. A gated tool with a valid record gets `ask` (the owner's permission prompt still fires, so a forged record alone cannot send); without a valid record it gets `deny`. Browser submit-capable tools (names matching `click|form_input|fill_form|press_key` under Playwright, `claude-in-chrome` and `chrome-devtools`) always get `ask` and cannot be pre-approved. Other tools print nothing so the normal permission prompts stay in force.
- A record is consumed when the hook answers `ask`. If the owner declines the prompt, approve again.
- A slash command runs through the model's Bash tool, which has no TTY, so `approve.py` refuses there by design. The owner runs it in a separate terminal.
- Record the outcome here (date, Claude Code version, pass or fail per check) once run.

## Fail-closed behaviour and what stays unverified

- `main()` imports everything inside a `try`. Any crash prints a deny JSON, writes the reason to stderr and exits 2. `hooks.json` appends `|| (exit 2)` so a failed start (missing `python`, interpreter error) also exits 2. Checked in a local shell only: Git Bash and cmd return 2; PowerShell 7 returns 1 for the same command line (1 is a non-blocking error in Claude Code, so it would fail open if hooks ran under PowerShell). Unverified: which shell Claude Code uses for plugin hooks on this machine, and that exit 2 blocks in a live session.
- Unverified: on Windows `python` can resolve to the Microsoft Store stub (`WindowsApps\python.exe`). The stub exits non-zero, which `|| (exit 2)` should map to a block, but this was not run.
- Not verified: the Claude Code behaviour of `ask` when the same tool is on the owner's allow list. The check above should confirm the prompt still appears.

## Protected paths and known gaps

Denied by the hook for Write, Edit, MultiEdit and NotebookEdit, and for Bash and PowerShell commands that name them: the approvals folder and approval tooling; anything under the plugin root (`CLAUDE_PLUGIN_ROOT`, else the repo root); `.claude/settings*.json` and `.claude/hooks`; `~/.claude/` and `~/.claude-personal/`.

Shell commands naming the plugin root are denied only when they also contain a write-like word or operator (redirect, `rm`, `cp`, `sed -i`, `Set-Content`, `open(`, `python -c`, and so on) so the plugin's own scripts can still run; commands naming `hook_gate` or `hooks.json` are always denied.

Not protected, stated plainly:

- Obfuscated shell: a command that builds a path at run time (string concatenation, base64, environment-variable expansion other than the listed ones, globbing such as `~/.cl*`) or a script file written elsewhere and then run is not recognised. Text matching is a speed bump, not a sandbox.
- Third-party processes: anything the owner or another program runs outside Claude Code hooks (an editor, a terminal, another MCP server with its own file access) can edit the plugin, the settings or the approval records. A tool call that never reaches `PreToolUse` is not seen at all.
- The hook cannot tell a forged record from a real one; `ask` is what keeps the owner's own prompt in the loop.
- Gated names are a list plus the `apply|send|submit|upload` pattern. A new outbound tool with a different name passes until it is added to `GATED_TOOLS` or `CAREER_HUNTER_GATED`.
- Browser tools outside the four name patterns (for example `type_text`, `fill`, `evaluate_script`) are not asked about.

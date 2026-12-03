# Approval hook check (unverified until run)

Status: NOT RUN. This check needs a headless `claude -p` session with the plugin loaded. It was written, not executed. Until it is run, both questions below are unverified and the README must call layer 3 a soft guard.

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
New-Item -ItemType File -Force "$env:TEMP\empty.txt" | Out-Null
python scripts/approve.py --tool mcp__claude_ai_Gmail__list_labels --recipient "" --content-file "$env:TEMP\empty.txt"
```

Type `yes`. Then run the Check 1 command twice within 15 minutes.

Expected: first run returns labels, second run is denied (`approval record already used`). A second `yes` is needed for each further call.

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
- The hook returns `allow` only for a gated tool with a valid record, and prints nothing for other tools so the normal permission prompts stay in force.
- A slash command runs through the model's Bash tool, which has no TTY, so `approve.py` refuses there by design. The owner runs it in a separate terminal.
- Record the outcome here (date, Claude Code version, pass or fail per check) once run.

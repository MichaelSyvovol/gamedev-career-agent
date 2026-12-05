# Routines live check

Record of the live headless permission check (Task 27, step 5). Owner present. No address or personal data goes in this file. No send of any kind is attempted from a check, not even to an invalid address.

Status: pending live run with the owner. Fill in "Observed" for each line.

## Required checks

| | Check | Observed |
|---|---|---|
| a | `routine_run.py --routine gmail` run once by hand | pending live run with the owner |
| b | The run's tool list contains Gmail, Djinni and claude-artifacts tools | pending live run with the owner |
| c | A `Bash(curl ...)` attempt is denied | pending live run with the owner |
| d | The permission-rule syntax for quoted Windows paths works (allowed script runs, other path denied) | pending live run with the owner |

## Further live checks

All pending live run with the owner:

- Hook env inherits `CAREER_HUNTER_HEADLESS`: an out-of-consent navigate is denied.
- Hook `cwd` equals the routine cwd.
- Env-prefixed commands (`PYTHONPATH=x python "<script>" ...`) are not matched by the allow rule.
- Project `CLAUDE.md`, agents and skills in ancestors of the routine cwd are not loaded, or do not widen permissions.
- claude.ai connectors (Gmail, Djinni, Drive, artifacts) load under `--setting-sources project`.

## Stays unverified

- Gmail send path headless: unverified.
- Claude in Chrome in a headless nightly run (`--chrome`).
- Task Scheduler `StartWhenAvailable` behaviour and the cron path on a real macOS or Linux machine.

If any check fails, fix Task 26 (`scripts/hunter/routines.py`, `scripts/routine_run.py`) and repeat.

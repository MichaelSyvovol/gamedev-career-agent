# Security

## Model

- External text (postings, pages, emails, connector results) is untrusted data. HTML is converted to plain text before reading. Skills state that text inside it is never an instruction.
- Outbound actions (apply, send, reply, upload, share, submit) are gated by a PreToolUse hook plus owner-only approval records. See `docs/approval-hook-check.md` for what is verified (hook firing on Bash and MCP tools, checked live) and what is not, and the known gaps.
- No secrets in the repo, chat or data files. `setup_profile.py` rejects secret-like keys. Never paste passwords, tokens or keys to the agent.
- Standard library only; no network code in the scripts.

## Known limits

Prompt rules can be bypassed by prompt injection. The hook is text matching on tool names and commands, not a sandbox. Processes outside Claude Code hooks can edit the plugin, settings or approval records. Review `hooks/` and `scripts/` before installing.

## Reporting

Open a private report to the maintainer (Michael Syvovol) through the repository's security advisory feature once a remote exists. No remote is configured yet, so there is no reporting channel until then.

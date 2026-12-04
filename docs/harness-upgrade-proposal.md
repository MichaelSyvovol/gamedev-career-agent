# Harness upgrade proposal

**Status:** items 1 and 2 are implemented (`posting-auditor` agent; `references/` and Ukrainian triggers in the skills); items 3 to 6 are still proposals for the owner's decision. Written 2026-12-03 after a read-only look at the structure of a mature reference harness the owner pointed to. Only structural practices are described here. No content, names, paths or wording from that harness are copied into this repository.

## Why the current plugin looks thin

M1 put the exact logic into tested Python scripts (filters, scoring, dedupe, tracker, gate), so the four skills are short on purpose. Measured against the reference, it is still thin in six places: skill depth, agent roles, slash commands, hooks, onboarding and governance. Evals cover 8 cases.

## What the reference does, and what we do now

| Practice in the reference harness | Career Hunter today |
|---|---|
| Many narrow subagents, each with one role, a stated input contract, a reading order, a fixed report shape (place, problem, fix), and explicit "never edits, never asks" limits | 2 agents (scout, matcher) |
| An independent auditor that did not write the artifact, plus verifier, consensus and fixer roles for review | none; the matcher's scores are checked only by script rules |
| Skills with `references/` and `scripts/` per skill, descriptions with many trigger phrases, explicit "this is not a X" boundaries, grounding in named standards | 4 skills, little reference material, English triggers only |
| Slash commands for whole workflows | none |
| Several single-purpose hooks, each documented in the hooks file, each with an environment switch to turn it off, tests for hooks, a session-start banner | one gate hook, no banner, no switches |
| Layered `CLAUDE.md` per area, onboarding guide, harness self-update check | one root `AGENTS.md`, README |
| Cost and delegation governance: advisor for model and effort, scorecard of delegation | none |
| Lifecycle coverage: intake, triage, review, handoff, retest | discover, evaluate, tracker only |

## Proposed upgrades, in order of value

1. **Auditor agent (M1.5).** `posting-auditor`: read-only, receives one posting, the matcher's sub-scores and evidence, and reports every quote that is not verbatim in the posting, every 0 without evidence of absence, and every score a reader would doubt, in the shape place / problem / fix. It never edits. Cost: one extra mid-tier call per shortlist item; benefit: catches the matcher's invented evidence before the owner sees a score.
2. **Skill depth.** Add `references/` for scoring anchors (what 0, 0.5, 1 mean per criterion), hard-filter rules with examples in English and Ukrainian, digest format, source registry and terms-check procedure. Add Ukrainian trigger phrases and "this is not" boundaries to every description. New skills: `sources` (registry and terms check), `report` (digest and coverage), `doctor` wrapper.
3. **Slash commands.** `run` (daily orchestration: discover, evaluate, digest), `setup`, `doctor`, and `approve-help` (prints the exact command the owner runs in their own terminal). Cost: small.
4. **Hooks.** SessionStart banner (data folder, doctor result, last run, pending approvals, gate log tail) with an off switch. Document every hook and its environment switch inside the hooks file. A PostToolUse scorecard (tokens and calls per run) for cost governance. Keep the gate fail-closed.
5. **Onboarding and layering.** `ONBOARDING.md` (first hour), a `CLAUDE.md` in `scripts/`, `skills/` and `evals/` stating that area's rules, a `CHANGELOG.md`, and a version check that tells the user when the installed plugin is behind.
6. **Evals as a gate.** Three or more cases per skill and agent, a `gate` suite, results compared against the no-plugin baseline, a threshold in CI. Today 8 cases and no baseline file.
7. **Later lifecycle (M2 to M5, already planned):** tailor, cv-fact-checker, voice-reviewer, apply-assist (stops before Submit), follow-up, interview, calibrate. Reuse the author / auditor / verifier split for each.

## Decisions needed from the owner

- Go for items 1 to 4 now (M1.5), or keep M1 as is and start M2?
- Is the extra auditor call per shortlist item acceptable in cost?
- Hook switches and a banner: yes or no?

## Not verified

- Whether a SessionStart hook can print a banner in the host as the reference does is unverified for this plugin; it needs a live run.
- Everything above is proposed from structure only; nothing was run.

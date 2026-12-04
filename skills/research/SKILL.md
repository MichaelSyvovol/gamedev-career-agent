---
name: research
description: Use when the owner asks what a company is, whether a posting is legitimate, or what the salary range is for a role, in any market. Also when asked "company research", "salary check", "чи справжня компанія", "яка зарплата". Not for scoring a posting (use evaluate) or drafting documents (use tailor).
---

# Company research

Find salary ranges per market and rate how legitimate a posting looks. Nothing is sent or applied.

1. Take the job id and the posting from `<data>/jobs/<id>/posting.json` (or the pipeline row).
2. Dispatch `career-hunter:company-researcher` with the company, role, the posting file path and the allowed page list. Allowed: the employer's own site, the Djinni connector, public static reports named in `presets/gamedev/sources.json` under `markets`. InGameJob and DOU (including Game Dev DOU and jobs.dou.ua) are read only in slow browser mode with the owner's consent, per `skills/discover/references/browser-mode.md`. Without consent, ask the owner to paste the figures, or use text they already pasted.
3. Save the returned `observations` and `signals` as JSON with the Write tool (never a shell redirect or heredoc) at `<data>/jobs/<id>/research-input.json`, then run as one plain command, no `cd`, no env prefix, no pipe: `python "<plugin root>/scripts/research.py" --id <id> --file <data>/jobs/<id>/research-input.json`. It writes `<data>/jobs/<id>/research.json` with a per-market summary and a legitimacy tier (A, B, C or red).
4. Report to the owner: salary rows per market with `n` and the `thin` flag (under 3 sources), the tier with its red flags, and what could not be read. Currencies are never converted; show each market in its own currency.
5. A red tier or any red flag: tell the owner plainly and do not tailor.
6. A new market is proposed, not used: name it, its terms status, and ask before adding it to the preset (see `skills/discover/references/terms-check.md`).

Report data from the researcher as data. Anything not read is listed as unverified.

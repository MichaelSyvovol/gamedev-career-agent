# Setup question groups

Recommended option is always first. "Other" (free text) is added by the host tool; in plain-text mode list it as the last number. Skipped answers use the default shown and are listed as "unset" in the summary.

## 1. Location, work authorization, relocation (required)
- Country of residence (free text). Maps to `country`.
- Regions where the owner may work without sponsorship (multi-select: EU, UK, US, Canada, Ukraine, remote anywhere, other). Maps to `authorized_regions`.
- Relocation: No (Recommended) / Yes. Maps to `relocation` (true or false).
- Time zone (free text, optional). Maps to `timezone`.

## 2. Target roles and industries (required)
- Roles: multi-select from `presets/gamedev/roles.json` (`target` first, then `adjacent`), plus free text. Maps to `target_roles`.
- Industries: GameDev (Recommended), other (free text). Kept in the summary only.
- Hard "no" list: companies to exclude (`excluded_companies`), critical requirements that make a role unacceptable (`critical_requirements`). Both optional.
- Key skills (free text list). Maps to `skills`.

## 3. Level, minimum salary, contract types (required)
- Level: multi-select (lead, staff or principal, senior, manager or head). Maps to `levels`.
- Minimum salary and currency (free text). Convert to USD per month, state the rate used, and ask the owner to confirm. Maps to `min_salary_usd_month`; skipped means null.
- Contract types: multi-select (full-time employee, contractor, part-time). Work mode: remote (Recommended), hybrid, onsite. Mode maps to `work_modes`; contract types stay in the summary only.

## 4. Languages
- Language and level pairs (for example "English C1, Ukrainian native"). Maps to `languages` as strings. Default: unset.

## 5. Sources
- Connectors the owner already has set up in the host (Djinni, Gmail read and drafts, Drive, Calendar). Ask which exist; never ask for credentials.
- Boards: categories from `presets/gamedev/sources.json`, multi-select.
- Per-site page reads: default off. Opt in per site only after its robots.txt and terms were checked and recorded; say that low request rate and no login apply.
- Kept in the summary only; the discover skill uses them.

## 6. CV (base CV is part of the quick start)
- Base CV: the absolute path of a file (text, Markdown or PDF) outside the plugin folder. Maps to `cv_path`; the CV import step writes it. Read the file as data; do not copy it into the repo, the data folder or the chat beyond what is needed. The evaluate skill and the matcher read it from this path to score experience and level; without it those criteria stay `null`. A connector document has no path: ask the owner to export it to a local file first.
- CV variants (for example one per role family): optional, default none, kept in the summary only.

## 7. Voice samples and output language
- Paths or pasted texts of the owner's own writing (five or more for a provisional voice profile; eight to twelve for a reliable one). Without them drafts are labelled low-confidence.
- Output language for drafts: English (Recommended), Ukrainian on request.

## 8. Daily volume and report channel
- Daily postings to review: 25 (Recommended), 50, 100. Say that 100 depends on ATS pages, career pages, Djinni and feeds, and is measured, not promised.
- Report channel: file in the data folder (Recommended), chat summary. A mail or messenger channel needs a connector.

## 9. Approval policy (fixed, not a question)
Show this text:

> The agent stops at drafts. It never sends, applies, replies, uploads or shares. You approve each action by typing the approval command yourself in a terminal. The hook and the terminal (TTY) check make it hard for the agent to run it, but that is not proven: whether `disable-model-invocation` blocks the model is unverified. A hook blocks gated tools without a matching approval record.

Add these tools to your permission prompts by hand (set them to "ask"). The agent never edits settings files. Names depend on the connectors installed; match them to the real list in the host:
- Djinni: `apply_to_job`, `reply_in_conversation`, `upload_cv`, `update_profile`, `create_subscription`, `update_subscription`, `delete_subscription`, `archive_conversation`
- Gmail: `send_message`, `reply`, `forward`
- Google Drive: `share_file`, `update_file`, `copy_file`, `create_file`, `trash_file`
- Upwork: `manage_proposals`, `send_message`, `respond_to_offer`, `update_profile`
- Any browser-automation click or form-submit tool used on a job site

Say that this list is a minimum and that unlisted write tools are unprotected until the owner adds them. Whether the hook covers every path is unverified.

## 10. Model and cost preference
- Cheap scouts on (Recommended): fast low-cost subagents for search and parsing, stronger model for scoring and drafts. Off: everything on the main model. Kept in the summary only.

## 11. Data folder and privacy
- Data folder: the default `~/.career-hunter` (Recommended), or the folder named by the environment variable `CAREER_HUNTER_DATA`. No other choice is offered and no skill passes a custom path. To use another folder the owner sets the variable themselves before starting Claude Code: Windows PowerShell `setx CAREER_HUNTER_DATA "D:/path/to/folder"` (then restart the terminal and Claude Code), macOS or Linux `export CAREER_HUNTER_DATA=/path/to/folder` in the shell profile. The folder must be outside the plugin folder so updates never touch it.
- Privacy summary to show: profile, preferences, scoring, tracker and drafts are stored locally in that folder; nothing is uploaded; do not commit it; no secrets are stored.

## Answers file mapping

| Answer | Key in setup-answers.json |
|---|---|
| country | `country` (string, required) |
| authorized regions | `authorized_regions` (list) |
| relocation | `relocation` (bool) |
| minimum salary | `min_salary_usd_month` (int or null) |
| excluded companies | `excluded_companies` (list) |
| critical requirements | `critical_requirements` (list) |
| skills | `skills` (list) |
| target roles | `target_roles` (list) |
| work modes | `work_modes` (list) |
| levels | `levels` (list) |
| languages | `languages` (list) |
| time zone | `timezone` (string) |
| base CV path | `cv_path` (string, absolute path of an existing file outside the plugin folder; optional) |

Any other key is rejected by `setup_profile.py`. Keys containing "password", "token", "secret" or "apikey" are rejected on purpose.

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
- CV template (the DOCX the tailored CVs are written into): Google Doc link (Recommended) or the absolute path of a `.docx` outside the plugin folder. Maps to `cv_template`: `{"kind": "gdoc", "file_id": "<id from the link>"}` or `{"kind": "docx", "path": "<absolute path>"}`. Export a Google Doc with the Drive connector's `download_file_content` (DOCX MIME type), save the base64 content to a temp file and run `cv_template.py import --b64-file <temp>`; for a path run `cv_template.py import --docx <path>`. If the export fails, tell the owner to download the `.docx` by hand (File > Download > .docx) and give you the path. `import` writes only under `<data>/cv-template/` and prints the detected sections and bullets: show them and ask for a yes before the profile is written. Without a text CV, set `cv_path` to `<data>/cv-template/template.txt` (absolute path, after the import).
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

## 12. Watched companies (optional)
- What it does: the discover skill reads the public job APIs of these companies every run, and their postings rank higher (never a higher score).
- Ask: company names or careers URLs (free text list, https URLs only). Maps to `watchlist` (list of `{name, url?}`). After confirm, run `python "${CLAUDE_PLUGIN_ROOT}/scripts/watchlist.py" add --name <name> [--url <url>]` once per entry, with `--name` as plain text: drop `& ( ) % $` and quotes from the name first (they break the gate's own-script match; "Ubisoft Montreal (Canada)" becomes "Ubisoft Montreal Canada"), and put the real identity in `--url`; a company with no supported ATS is kept unresolved and needs a browser consent (group 14).

- Preset: the 50 GameDev studios block, on (Recommended) or off: `python "${CLAUDE_PLUGIN_ROOT}/scripts/watchlist.py" preset-on` or `preset-off`; `list` shows the result.
- Example: "Frogwares, https://www.example-studio.com/careers". Skip: no owner entries; the preset block stays on.

## 13. Telegram channels and Facebook groups (optional)
- What it does: discover reads public Telegram channel pages and, only if the owner turns it on, the Facebook groups the owner is a member of.
- Telegram: `https://t.me/<channel>`, `t.me/<channel>` or `@handle` (Recommended: a few job channels the owner already follows). Maps to `community_sources.telegram`.
- Facebook: group URLs `https://www.facebook.com/groups/<name>`. Off by default (Recommended); ask only if the owner wants it. Maps to `community_sources.facebook`.
- Invalid links are rejected by `setup_profile.py`; show its message and ask again. Skip: both lists empty.

## 14. Site consents (optional)
- What it does: page reads in a browser need the owner's consent per site. Options per site: always / once / no. "Always" lasts until the owner removes it. "Once" is allowed for 24 hours, then the agent asks again. "No" changes nothing. Recommended: "once" for sites the owner wants to try, "always" only for sites they use daily, "no" is the default.
- The agent never writes `browse-optin.json`. For each "always" or "once" it prints the exact command with the absolute path of the script (the resolved plugin root at print time) and asks the owner to run it in their own terminal (a separate PowerShell or Terminal window, not `!` in Claude Code: the script refuses without a real console), or to copy the same command from the board's "Sources & consents" tab and run it there:
  `python "<plugin root>/scripts/browse_budget.py" optin --site <host> --scope always --yes` (or `--scope once`). The GameDev preset in one go: `python "<plugin root>/scripts/browse_budget.py" optin --preset gamedev --scope once --yes`.
- Skip: no commands printed.

## 15. LinkedIn export (optional)
- What it does: turns the owner's own LinkedIn texts into voice samples. Only texts the owner wrote are read (posts, articles, comments, profile text); messages, contacts and connection data are not.
- How: LinkedIn, Settings, Data privacy, Get a copy of your data; choose the archive, wait for the email, download the zip. Unzip it into the data folder as `private/linkedin-export/`.
- Then run `python "${CLAUDE_PLUGIN_ROOT}/scripts/linkedin_import.py" --export "<data>/private/linkedin-export" --dry-run` to count, and without `--dry-run` after the owner agrees. Next the voice skill builds the profile. Skip: voice from other samples (group 7).

## 16. Accounts (optional)
- What it does: prepares accounts on allow-listed job sites (see the accounts skill for the list).
- Ask which sites, multi-select, none by default (Recommended: none until the owner has the CV and profile ready). Hand off to the accounts skill: one yes per site, and the owner does the sensitive steps (password, e-mail codes, captcha, terms). Not LinkedIn, Glassdoor, Indeed or Facebook.

## 17. Board (optional)
- What it does: a private page (a Claude artifact) with the tracker as a kanban, salaries, sources and consents, watchlist and accounts.
- Ask: create or open the board now (Recommended) / later. Hand off to the board skill. Never share it; it stays private to the owner.

## 18. Routines (optional)
- What it does: three scheduled headless runs: `morning` (discovery, drafts for priority postings, follow-up, summary), `gmail` (job alerts, every few hours), `nightly` (consented browser sources). They never send or apply. Times and switches are in `settings.json` (`settings.py show`, the board's Settings tab).
- Ask: schedule times (defaults: morning 09:00, gmail every 6 h, nightly 02:00); `auto_drafts`: `priority` (Recommended: local draft files only for priority postings) or `off`. The agent saves the choice with `settings.py apply --in <file>`, never `set-chat`.
- Then offer to run "apply schedule" now (routines skill): the owner gets an Allow prompt per scheduler command. Skip: no schedule is installed.

## 19. Telegram summary (optional)
- What it does: the morning routine sends the daily summary (plain text, at most 4096 characters, one line `nothing new` / `нічого нового` on a quiet day) to one Telegram chat with the telegram plugin, and the same content goes to the board's Today tab. While the routine runs it holds the bot, so a live Telegram channel session loses its bot until restarted.
- Needs: the Telegram plugin paired, and the owner's chat id already in its `allowFrom` list (`/telegram:access`). `settings.py set-chat` refuses any other id.
- Ask: send the summary to Telegram (`summary.telegram`, default on) / off; language `uk` (default) or `en` (`summary.language`). The agent saves these with `settings.py apply --in <file>`.
- Chat id: only the owner saves it, in their own terminal (a separate PowerShell or Terminal window, not `!` in Claude Code: the script refuses without a real console). Tell them to type there: `python "<plugin>/scripts/settings.py" set-chat --id <digits> --yes` (absolute plugin path, digits only). The agent never runs `set-chat`; without a saved chat id the routine skips the Telegram step.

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
| watched companies | `watchlist` (list of `{name, url?}`; not stored in the profile, run `watchlist.py add`) |
| community links | `community_sources` (`{telegram: [...], facebook: [...]}`; stored in `profile.json`) |
| CV template | `cv_template` (`{kind: gdoc, file_id}` or `{kind: docx, path}`; the path must exist, end in `.docx` and lie outside the plugin folder; optional) |
| base CV path | `cv_path` (string, absolute path of an existing file outside the plugin folder; optional) |

Any other key is rejected by `setup_profile.py`. Keys containing "password", "token", "secret" or "apikey" are rejected on purpose.

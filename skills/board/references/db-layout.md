# Board db layout

The board artifact's `db` is a UI copy. `tracker.tsv` and `history.jsonl` in the data folder stay the source of truth. "Agent" below means Claude running the `board` skill with the claude-artifacts `db_*` tools; it writes as the artifact's owner. "Page" means `assets/board.html` running in the owner's browser.

## Declaration

Pass this whole object to `declare_capabilities` after the first publish (and again only if it changes):

```json
{
  "db": {"rules": [
    {"path": "cards", "read": "view", "write": "admin"},
    {"path": "sources", "read": "view", "write": "admin"},
    {"path": "accounts", "read": "view", "write": "admin"},
    {"path": "salaries", "read": "view", "write": "admin"},
    {"path": "meta", "read": "view", "write": "admin"},
    {"path": "settings", "read": "view", "write": "admin"},
    {"path": "today", "read": "view", "write": "admin"},
    {"path": "followups", "read": "view", "write": "admin"},
    {"path": "undo", "read": "admin", "write": "admin"},
    {"path": "moves", "read": "admin", "write": "admin"},
    {"path": "watchlist", "read": "admin", "write": "admin"},
    {"path": "consents", "read": "view", "write": "self"},
    {"path": "consents/{self}", "read": "view", "write": "interact"}
  ]},
  "user": {},
  "mcp": {"servers": [{"server": "Gmail", "tools": ["send_message"]}]}
}
```

## Paths

| Path | Writer | Reader | Fields |
|---|---|---|---|
| `cards/{id}` | agent (sync push) | page | Every field of one `board.py export` card, unchanged: `id`, `title`, `company`, `source`, `url`, `score`, `band`, `known`, `summary`, `state`, `readiness{cv,pdf,cover_letter,email,factcheck}`, `applied`, `star`, `market`, `salary` (range text or ""), `salary_compare` (`below`, `within`, `above`, `basis_differs` or `unknown`; a low-confidence cell gives `unknown`: the card's range in USD per month against the market cell's p25-p75; the cell is picked by a whole-word role name in the title, the level, and a market that location and work mode state clearly; anything else is `unknown`), `local` (the job folder when any draft exists, else null), `draft_hash` (null unless `cv.md`, `cover-letter.txt` and `email.txt` all exist), `payload` (below, null without `draft_hash`), `payload_hash`. |
| `moves/{id}` | page (owner's drag, "Move to…", Approve or Send) | agent (sync pull) | `to`, `from`, `at`; `draft_hash`, `payload_hash` and, for the email channel, `recipient` (the one address the owner typed, or the draft's `To:`) when `to` is `approved`; `sent{via:"gmail", message_id, to, at}` when the page sent the email. The page never overwrites a move that has `sent`. The agent deletes each move after `board.py pull` and reports refusals in `meta/sync.results`. |
| `consents/{self}` | page (owner's switches); the agent can also write it, because it writes as the owner | page | `sites{<host>: "always"|"once"|"no"}`, `updated_at`. Display only: see "Consent rows" below. |
| `sources/{host}` | agent | page | `name`, `url`, `group`, `region`, `risk`, `rules`, `active`. One per preset entry with a URL; `{host}` is the URL host without `www.` (LinkedIn and Facebook subdomains fold to `linkedin.com` / `facebook.com`). |
| `watchlist/{id}` | page (owner adds or removes) and agent (resolution results) | agent, page | `name` (company name or careers URL as typed), `added_at`, `by` (`page` or `agent`); the agent adds `careers_url`, `ats`, `status` (`resolved` or `unresolved: needs browser consent`) from `watchlist.py list --json` (owner rows only). `{id}` is the page's slug of the name: lowercase, `https://` removed, runs of non-`[a-z0-9]` become `-`, at most 80 characters. The agent applies page additions with `watchlist.py add` and page deletions (ids in `meta/sync.watchlist` that vanished) with `watchlist.py remove`. |
| `accounts/{site}` | agent | page | One row of `accounts.py list --json`: `site` (slug), `registered`, `profile_filled`, `date`, `profile_url`. Never a password. |
| `salaries/{cell}` | agent | page | One cell of `market.py export` (`cells[*]`, USD per month, ids like `qa-lead~senior~ua`): `role`, `level` (`junior`..`head`), `market` (`ua`, `remote-eu`, `remote-us`), `median`, `p25`, `p75` (null with one source), `range_low`, `range_high`, `range_source` (the single source's own range, else null), `n_samples`, `low_confidence` (fewer than 2 distinct sources or n_samples < 3), `basis` (`gross`, `net`, `unknown`, `mixed`), `sources[{source, url, date, n}]` (distinct sources, latest point each). |
| `meta/market` | agent | page | `fx_date`, `currency` (`USD`), `period` (`month`) from the same export; the page shows the rate date next to the matrix. |
| `today/{date}` | agent (sync push) | page (Today tab) | One `<data>/today/<date>.json` doc from `summary.py build`, unchanged (`date`, `new`, `drafted`, `followups`, `suggestions`, `applied`, `scheduler_pending`, `errors`; list entries carry `id`, `title`, `company`, `score`, `band`, `star`, and for follow-ups `event_id`, `to`, `quote`). The 14 newest dates from `board.py export-tabs`; older docs are deleted. |
| `followups/{event}` | agent (sync push) | page (Today tab) | One `followup-log.jsonl` record of the last 14 days from `board.py export-tabs`: `event_id`, `ts`, `job_id`, `from`, `to`, `kind` (`move` or `suggestion`), `undone`, `evidence{source, from, date, subject, quote}` (message ids stay local). The Today tab offers Undo for moves made after the shown summary; each Board card shows the quote and Undo of its latest follow-up move that is not undone. |
| `undo/{event}` | page (owner's Undo button) | agent (sync pull) | `event_id` (integer), `at`. The agent passes `{"undo": <event id>}` to `board.py pull`, which runs `followup.undo` (refused unless the card is still where the event put it), then deletes the doc; refusals go to `meta/sync.results` as `undo/<n>`. |
| `settings/current` | agent (sync push, `by: "agent"`); page (Settings tab, `by: "page"`) | agent, page | `routines{morning{enabled,time}, gmail{enabled,every_hours}, nightly{enabled,time}}`, `auto_drafts`, `summary{telegram,language}`, `by`, `at`; the agent's copy adds `version` and `scheduler_pending`, or only `error` when `settings.json` is invalid. Never `telegram_chat_id`. A `by: "page"` record goes to `board.py pull` as `{"settings": <record>}`. Pull refuses a record that is not `by: "page"` or has any key other than `routines`, `auto_drafts`, `summary`, `by`, `at`; `telegram_chat_id` is dropped and listed in the result; `settings.apply` validates the rest (a bad value refuses the whole record, with the reason in `meta/sync.results`). Push replaces the record only when `board.py export-tabs --db-settings` returns `settings` (not null): a page record that `settings.json` does not reflect stays, and the Settings tab shows the refusal next to the form. Schedule changes set `scheduler_pending`; the OS schedule changes only through the `routines` skill and the owner's Allow. |
| `meta/sync` | agent | page | `at` (UTC ISO time of the sync), `plugin_root` (the plugin folder, used by the page's copy command), `cards` (count), `results` (the `board.py pull` result lines of the last pull: `{id, ok, reason}`; `id` is `undo/<n>` or `settings/current` for those entries), `watchlist` (ids of the `watchlist/{id}` docs pushed, to tell a page deletion from a never-pushed row). |

### `payload`

Built by `board.py export` from the job folder: `{channel, to, subject, body, cv_link}`.

- `channel`: `email` when the posting text or `NEXT.md` names an address or asks for applications by email (a heuristic); otherwise `djinni` for Djinni postings and `form` for the rest.
- `to`: the `To:` line of `email.txt` when it has one, else null. `render.py` writes only `Subject:`, so for email the page asks the owner to type the recipient (also for "Approve only"); the page puts it in the move as `recipient`. `board.py pull` validates it as exactly one plain address (and equal to a `To:` line when the draft has one) and stores it in the job's `approved.json`; the Gmail gate compares the call's `to` with that recipient, falling back to the `To:` line of `email.txt`.
- `subject`, `body`: from `email.txt` (header lines split off) for email; `body` is `cover-letter.txt` otherwise.
- `cv_link`: `cv_link` from `profile.json` when it starts with `https://`, else null.

`payload_hash` is SHA-256 of the payload as canonical JSON (keys sorted, no spaces, UTF-8, non-ASCII unescaped). The page recomputes it from the payload it shows and refuses Approve or Send on a mismatch, and refuses both when `draft_hash` is null. Send uses the payload fields untouched (plus the typed recipient when `to` is null) and records `draft_hash`, `payload_hash` and `recipient` in the move.

## Field rules

- Document ids must match `[A-Za-z0-9_.~:@+-]+`, at most 200 bytes. Tracker ids already do; skip and report any card whose id does not.
- Every op on an existing document needs `ifVersion`: read versions with `db_list` first. At most 50 ops per `db_write`, one call at a time, 2 s between large calls.
- The page treats every value as text (mail quotes, titles and company names included) and links only `https://` URLs.

## Consent rows

The `self` rule stops other viewers from writing someone's consent row, but it does not stop the agent: the agent writes with the owner's identity, and a test `db_write` to `consents/<owner id>` was accepted (2026-12-05). So a consent row is not proof of the owner's choice. The agent never copies `consents/*` into `browse-optin.json`. The Sources tab instead builds the `browse_budget.py optin` command from the owner's switches, and the owner runs it once in their own terminal (a separate PowerShell or Terminal window, not `!` in Claude Code: the script refuses without a real console).

## Who may send

Only the page sends email, and only from the owner's click on "Send from Gmail" (Gmail connector `send_message` through the `mcp` capability). The agent never sends because of a `moves/{id}` row: a row with `to: "approved"` only records the approval through `board.py pull`, which checks `draft_hash` against the current drafts. Form, ATS and Djinni applications still go through the normal gated flow afterwards.

# Task 12 report: salary market data

Status: DONE (with concerns). Commit 3497310 `feat: salary market matrix with sources`.

Files: scripts/hunter/market.py, scripts/market.py (CLI add/build/export), presets/fx.json (dated 2026-12-05, approximate, source note), skills/salaries/SKILL.md, tests/test_market.py (8 tests), scripts/hunter/board.py (card `salary_compare`), skills/board/assets/board.html (Salaries tab + card badge), skills/board/SKILL.md (push step), skills/board/references/db-layout.md.

Tests: 8 new; full suite 523 passed.
Screenshots: %TEMP%/salaries-390.png, %TEMP%/salaries-1280.png (stub page at http://localhost, no page-level horizontal scroll at 390 or 1280; table scrolls inside its container; card badges verified in DOM text). Live artifact NOT republished.

Design: range bars P25-P75 with median tick, dashed hatched bar + "low confidence" text for n<3, per-market segmented control and role select, "median by market" comparison with direct labels, details table with source links (safeUrl, https only), role="img" aria-labels. Badge text plus symbol (below/within/above).

Controller TODO: add `market` to OWN_SCRIPTS in scripts/hook_gate.py (not touched).

Unverified: market block is delivered as `salaries/{id}` docs + `meta/market` (via `market.py export`), not as a change to `board.py export` output (kept a list); page only tested against a stub db, not the real artifact db; arrays of objects in `sources` inside db docs untested; Djinni/DOU research flow in the skill never run; fx rates are hand-entered approximations.
Concerns: card role/level/market matching is a heuristic (role name in title, level keywords, location text); percentiles are spread of source medians, not raw samples. hook_gate.py/linkedin changes in working tree belong to other tasks.

## Fix round 1
Commit: `fix: salary matching by words, honest source stats, gross/net basis`.
- Whole-word role and level matching; equal-length role ties and several levels in one title give unknown.
- Market only when location and work mode state it (on-site/hybrid Ukraine -> ua; remote + EU/Europe/Ukraine -> remote-eu; US -> remote-us); else unknown.
- Cells count distinct sources (same source on several dates = latest point); `n_samples` replaces `n`; `low_confidence` = under 2 sources or under 3 samples. One source: own range (`range_low/high/source`), no P25/P75; median only: a dot.
- `Point.basis` (gross|net|unknown), cell basis (mixed when sources differ); compare returns `basis_differs` when both bases are known and differ (postings carry no basis, so cards pass unknown). Low-confidence cell -> unknown. Missing salary period -> unknown.
- Page: labels per chart kind, focus restored after market/role switch, `Object.hasOwn` on CMP, basis note and column. `market.py add --file`; skill uses it.
- Tests for each; suite result below. Screenshots refreshed in %TEMP% (390 and 1280, no page-level overflow).
Unverified: the page still runs only against a stub db; focus restore is done by re-focusing after a full tab re-render, not a partial re-render.

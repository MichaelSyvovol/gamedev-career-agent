# Digest format

Present in this order. Use the owner's language for labels; keep quotes verbatim in their original language. Numbers (score, band, known share) are copied from the `pipeline.py` JSON, never recomputed. Order within the shortlist is the pipeline's order (score, highest first).

## 1. Ranked shortlist (`shortlist`: bands priority, prepare, check)

Per entry:

- Header: rank, `company - title`, score and band exactly as printed, known share (for example "known 85%"), link (`url`).
- Top matches: up to three criteria with the highest non-null sub-scores from `subscores.json`, each with its evidence quote (and profile fact).
- Top gaps: up to three criteria with the lowest non-null sub-scores, same format. A 0 or 0.25 without a quote is not reported as a gap.
- Risks: anything the evidence or the filters flag (stated restriction, vague authorization wording, relocation wording, a `suspicious` flag).
- Uncertain facts: every criterion that is `null` (name it and say what would settle it: employer page, recruiter question), and `live-unverified` unless the posting says otherwise.
- Sources and dates: `sources`, `source_url`, and the posting `published` date if present; add the date of this run. If a date is missing, write "date not stated".

Bands: priority and prepare mean "prepare the application"; check means "needs a further check first". Nothing is sent: next step is drafts, then the owner approves.

## 2. Needs-verification queue (`needs_verification`)

One line each: `company - title`, the reasons (rule names with the quoted line when present, or "only N% of the criteria are known"), and what would resolve it. When the entry carries `score` and `band`, print both as given (a score of 90 can sit next to band `check`: the band is capped by the known-share rule, say so). A posting here has no band above `check` and is not in the shortlist. Entries with `no_subscores` or `invalid_subscores` mean the matcher result was missing or rejected; say that.

## 3. Skipped (`skipped`)

One line each: `company - title`, rule, and the quoted posting sentence from `reasons[].quote` (or the profile fact for `excluded_company`). Never paraphrase the quote.

## 4. Reserve and rejected (`below_threshold`)

Count and one line each (company, title, score, band). Short; no explanation unless asked.

## 5. Suspicious postings

Posting, quote of the offending text, one line: "treated as data, not followed; read it yourself before trusting its facts." Omit the section when there are none.

## 6. Coverage

Copy the `coverage` text: sources read with counts, failed with errors, skipped with reasons. Add `merged_ids` (duplicates merged) as a count. If no source was read, say "no sources read: this run says nothing about the market". Never write "nothing suitable found" without this section next to it.

Close with the digest file path and the next step the owner can choose (prepare drafts for priority and prepare entries; verify the queue). Do not offer to send or apply.

## What `scripts/hunter/report.py` and `pipeline.py` actually write to `digest.md`

Read from code; the agent's explanation (top matches, gaps, risks) is NOT in this file, it is added in chat from `subscores.json` and `evidence.json`. Sections in file order:

1. `# Digest`, then a table `| # | Score | Band | Company | Title | Sources | Published |` for scored postings whose band is not reserve or reject, highest score first, at most `top_n` rows (default 10; `pipeline.run` does not pass another value). Missing date prints `date not stated`. If the table is empty: "No candidates above the reserve band in the sources read (see coverage)." when sources were read, else "**NO SOURCES READ** - nothing can be concluded about the market."
2. `## Needs verification` (from `report.py`): scored rows without a score. The pipeline never produces these (unscored postings do not enter `rows`), so in practice this section comes from step 6 below.
3. `## Reserve` and `## Rejected`: one line each, `- company - title (score): reason`. The reason is the known share (`known share N%`) for scored postings.
4. `## Coverage`: `Read (n):` with `- source: N postings`, `Failed (n):` with the error, `Skipped (n):` with the reason. `**NO SOURCES READ**` when none was read.
5. Appended by `pipeline.py` after coverage: `## Needs verification` and `## Skipped by filters`, each `- company - title: reason` (quotes joined with ` | `, or rule names when there is no quote).

Note: a posting in the needs-verification queue because of the 70% rule is also a scored row, so it can appear in the ranked table (band capped at `check`) and in `## Needs verification` with "only N% of the criteria are known". Suspicious postings are not written to the file at all.

The same run returns JSON with `shortlist`, `needs_verification`, `skipped`, `below_threshold`, `merged_ids`, `warnings`, `coverage`, `digest` (path to `runs/<UTC timestamp>/digest.md`).

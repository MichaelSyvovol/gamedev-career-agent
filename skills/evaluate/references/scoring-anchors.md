# Scoring anchors

Sub-scores are 0 to 1 per criterion. The matcher gives them; `scripts/hunter/scoring.py` computes the total and band. Never sum or band by hand.

## What 0, 0.5, 1 and null mean

- `1`: clear match, with a posting quote and a profile fact.
- `0.5`: partial match (some requirements met, some not, or the evidence is indirect).
- `0`: evidence of absence. Needs both a posting quote and a profile fact; otherwise use `null`.
- `null`: the posting or the profile does not say. Unknown is not zero.
- Values between (0.25, 0.75) are allowed; any value outside 0..1 is rejected by `scoring.py`.
- A non-null score without a verbatim quote from the posting is demoted to `null` (see evaluate SKILL.md step 3).

## Anchors per criterion (default weights)

| Criterion | Weight | 0 | 0.5 | 1 |
|---|---:|---|---|---|
| technical | 25 | Required stack is absent from the profile | Some required skills match, others missing or only theoretical | Required skills are in the profile with evidence |
| level | 20 | Clearly too junior, or far above the owner's level | One step off (slightly under- or over-qualified) | Title and seniority match the owner's target level |
| experience | 20 | Required experience or achievements are absent from the profile facts | Related experience, not the same scope | Verified achievements match the posting's asks |
| domain | 10 | Unrelated industry | Adjacent (for example tools or platform work for games) | The owner's target domain (GameDev in the preset) |
| ai | 10 | No AI or agentic content in the role | AI is mentioned as a side duty | AI or agentic engineering is the core of the role |
| geography | 10 | Posting limits hiring to a region that excludes the owner | Region unclear or hybrid with conditions | Remote worldwide, or explicitly hireable from the owner's country |
| salary | 5 | Stated pay is below the owner's minimum | Stated pay is near the minimum | Stated pay meets or exceeds the minimum |

Anchors are paraphrased from `job-search-algorithm.md` section 7 (0 = no evidence, 0.5 = partial, 1 = clear match). The per-criterion wording above is this project's reading of it and is not enforced by code: unverified against the owner's calibration (algorithm section 8). Level match penalizes both under-qualified and clearly below-level roles. Salary and geography are usually `null` when the posting states nothing.

## Unknown rule and the 70% rule (from `scoring.py`)

- Total = 100 * sum(weight * score over known criteria) / sum(weight over known criteria), rounded to 1 decimal. Unknown criteria are left out and the remaining weights renormalised.
- Known share = known weight / total weight. If it is below `min_known_share` (default 0.70, from `<data>/scoring.json`), the posting goes to the `needs-verification` queue instead of `shortlist`.
- In that queue, a total of 80 or more is capped to band `check`. A posting with a total below 80 keeps its own band.
- All criteria `null`: total is `None`, band `unknown`, queue needs-verification.
- Unknown criterion names or values outside 0..1 raise an error; the pipeline lists that posting as `invalid_subscores`.
- Bands: 90+ priority, 80+ prepare, 70+ check, 60+ reserve, else reject. Thresholds are hardcoded in `scoring.py`; `bands` in `presets/gamedev/scoring.json` is not read by it (unverified whether anything else reads it).
- Weights come from `<data>/scoring.json` (`weights`, `min_known_share`); the preset copy is at `presets/gamedev/scoring.json`.

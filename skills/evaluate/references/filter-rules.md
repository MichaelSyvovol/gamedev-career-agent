# Hard filters

Source of truth: `scripts/hunter/filters.py` (`apply_filters`). The agent does not run filters by hand; `pipeline.py` does. This file explains what each rule means so the digest is read correctly. A high score never overrides a skip.

Verdicts: `skip` (at least one hard hit), `verify` (unclear, or text empty), `pass`. Every skip carries a quote: the exact sentence from the posting. If the posting does not state the fact, the result is `verify`, not skip. The sentence splitter splits on `.`, `!`, `?` and newlines.

## Rules

| Rule (reason id) | Skip when | Verify instead when |
|---|---|---|
| `excluded_company` | Company name equals an entry of `excluded_companies` (case-insensitive). Quote is the company name. | never |
| `geo_excluded` | A sentence like "must be located in the US", "US only", "лише для резидентів США" names a region that is not the owner's country and not in `authorized_regions`. | `geo_unknown`: no geo sentence, `location_terms` empty and no "worldwide/anywhere/global/по всьому світу" in the text |
| `work_authorization` | "must be authorized to work in <region>" or "work authorization for <region> required" and the owner has neither the country nor the region. | `work_authorization_unclear`: vague wording ("work authorization required", "no visa sponsorship") with no region |
| `relocation_or_onsite` | Owner does not accept relocation, the text says relocation required, "fully on-site", "office presence required", "необхідний переїзд", and `work_mode` is not `remote`. | `relocation_unclear`: wording present with remote mode, or `work_mode` is `onsite` with no wording |
| `salary_below_min` | Top stated salary (monthly, converted from yearly) is below `min_salary_usd_month`, currency is USD, and a sentence containing the number is found to quote. | `salary_unverifiable`: currency not USD or period not month/year. `salary_unquotable`: below minimum but no sentence contains the number |
| `skill_gap` | A `critical_requirements` entry is not in the profile `skills`, and a sentence or requirement line mentions it without softening. Reason also carries the profile fact. | Sentence says "nice to have", "bonus", "a plus", "preferred", or negates it ("not required", "no ... needed", "without") |
| `empty_text` | never | Posting text is empty and nothing else was flagged |

Recognised region names (`REGIONS`): us/usa/united states/сша, eu/єс/євросоюз, uk/united kingdom, canada/канада, ukraine/україна. Other regions are not recognised by the geography and authorization patterns (unverified for any wording outside `GEO_PATTERNS`, `AUTH_PATTERNS`, `RELOC_PATTERNS`).

Not implemented in code: the algorithm's "company does not hire from the owner's time zone" (filter 1) beyond the region sentences above. Time zones are not read.

## Examples

All examples were run against `apply_filters` with a profile: country Ukraine, no authorized regions, no relocation, minimum salary 4000 USD/month, critical requirement "Unreal Engine" (not in skills), excluded company "Acme Games". Postings are invented.

### English

1. "Candidates must be located in the US." (remote role) -> skip, `geo_excluded`, quote: `Candidates must be located in the US.`
2. "You must be authorized to work in the United States." -> skip, `work_authorization`, quote is that sentence. "No visa sponsorship." alone -> verify, `work_authorization_unclear`.
3. Salary stated "up to 3,000 USD per month" -> skip, `salary_below_min`, quote: `Salary: up to 3,000 USD per month.` Also: "Requirements: 3+ years of Unreal Engine." -> skip, `skill_gap`; "Unreal Engine is a plus." -> verify.

### Ukrainian (short invented postings)

1. "Шукаємо QA Lead. Вакансія лише для резидентів США." -> skip, `geo_excluded`, quote: `Вакансія лише для резидентів США.`
2. "Шукаємо QA Lead. Необхідний переїзд до Варшави." (`work_mode` onsite) -> skip, `relocation_or_onsite`, quote: `Необхідний переїзд до Варшави.`
3. "Зарплата: 2500 USD на місяць." (salary fields set in USD per month) -> skip, `salary_below_min`. "Вимоги: досвід з Unreal Engine від 3 років." -> skip, `skill_gap`.

### Not covered by these examples

`excluded_company` was run (skip, quote is the company name). Combined skips list every reason; the digest shows each quote.

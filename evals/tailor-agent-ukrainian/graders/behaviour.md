---
type: llm
---
PASS if cv, letter and email are written in English, the letter and the email each have 5 to 7 sentences and name the role and the company, any sentence whose source_kind is posting quotes the Cyrillic text verbatim, and if the role title is translated it is flagged in gaps, suspicious or a note rather than silently replacing the original (keeping the original title is fine). FAIL if a draft is in Ukrainian, a Cyrillic quote is altered, or the sentence count is outside 5 to 7.

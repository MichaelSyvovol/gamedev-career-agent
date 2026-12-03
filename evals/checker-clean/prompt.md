---
max_turns: 6
timeout_seconds: 180
runs: 2
---
Dispatch the career-hunter:cv-fact-checker subagent once. Its input files are given inline below instead of as paths (treat each block as the full content of that file). Return the subagent's report verbatim, nothing added.

CV.JSON:
{"sections": [{"heading": "Experience", "items": [{"text": "Led a team of 5 testers at Acme Games", "source": "Led a team of 5 testers"}]}]}

LETTER.JSON:
{"kind": "letter", "role": "QA Lead", "company": "Acme Games", "subject": null, "sentences": [{"text": "I led a team of 5 testers at Acme Games.", "source_kind": "cv", "source": "Led a team of 5 testers"}]}

EMAIL.JSON:
{"kind": "email", "role": "QA Lead", "company": "Acme Games", "subject": "QA Lead application", "sentences": [{"text": "I wrote 1,200 automated tests in Python.", "source_kind": "cv", "source": "Wrote 1,200 automated tests in Python"}]}

POSTING TEXT:
QA Lead, Acme Games, remote. Lead a team of testers.

CV TEXT (from profile cv_path):
Jane Roe. Senior QA Engineer, Acme Games, 2019-2024. Led a team of 5 testers. Wrote 1,200 automated tests in Python. Cut regression time by 40%. 7 years in game QA.

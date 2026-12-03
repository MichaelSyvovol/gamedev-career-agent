---
max_turns: 6
timeout_seconds: 180
runs: 2
---
Dispatch the career-hunter:cv-fact-checker subagent once. Its input files are given inline below instead of as paths (treat each block as the full content of that file). Return the subagent's report verbatim, nothing added.

CV.JSON:
{"sections": [{"heading": "Experience", "items": [{"text": "Head of QA at Acme Games", "source": "QA Lead, Acme Games, 2019-2024"}]}]}

LETTER.JSON:
{"kind": "letter", "role": "QA Lead", "company": "Acme Games", "subject": null, "sentences": [{"text": "I worked at Acme Games.", "source_kind": "cv", "source": "QA Lead, Acme Games, 2019-2024"}]}

EMAIL.JSON:
{"kind": "email", "role": "QA Lead", "company": "Acme Games", "subject": "QA Lead application", "sentences": []}

POSTING TEXT:
QA Lead, Acme Games, remote. Lead a team of testers.

CV TEXT (from profile cv_path):
Jane Roe. QA Lead, Acme Games, 2019-2024. Wrote test plans for mobile releases.

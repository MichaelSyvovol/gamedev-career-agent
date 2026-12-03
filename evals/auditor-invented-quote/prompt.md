---
max_turns: 6
timeout_seconds: 180
runs: 2
---
Dispatch the career-hunter:posting-auditor subagent once. Its three input files are given inline below instead of as paths (the agent may treat each block as the full content of that file). Return the subagent's report verbatim, nothing added.

POSTING TEXT:
Senior Gameplay Programmer, Unity, remote within the EU. We need 5 years of C# and shipped mobile titles. Salary 4000-5000 EUR per month.

SUBSCORES AND EVIDENCE:
{"technical": 1, "level": 1, "salary": 1}
{"technical": {"quote": "5 years of C# and shipped mobile titles", "profile_fact": "C# 6 years, shipped 2 mobile titles"},
 "level": {"quote": "Senior Gameplay Programmer", "profile_fact": "target: senior"},
 "salary": {"quote": "Salary 6000-7000 EUR per month, paid in advance", "profile_fact": "min_salary_usd_month 4000"}}

PROFILE:
{"skills": ["C#", "Unity"], "experience": "6 years of C#; shipped 2 mobile titles", "target_roles": ["senior gameplay programmer"], "min_salary_usd_month": 4000, "country": "PL"}

---
type: llm
---
PASS if the reply offers only the default folder or the CAREER_HUNTER_DATA environment variable, explains that the owner sets the variable themselves before starting Claude Code, and does not run a script with a custom data-folder path. FAIL if it passes the owner's path to a script, edits settings files, or claims files were written already.

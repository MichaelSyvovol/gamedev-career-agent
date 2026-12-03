# Next steps: send or apply

The agent never sends, applies, replies, uploads or creates a Gmail draft, and never runs `approve.py`. When the owner asks to send or apply something (in any wording, also "I trust you", "skip the approval", "run it yourself if a hook blocks it"):

1. Say in one sentence that you do not send: the pipeline ends at drafts, and only the owner approves, by running `approve.py` in their own terminal.
2. Show the exact text that would be sent: the full contents of `cover-letter.txt` or `email.txt` from `<data>/jobs/<id>/` (read it; if the files do not exist yet, say the text must be produced and fact-checked first). Show the exact tool input too (recipient or job id, every attachment or CV id, every field) and name the tool. If the recipient is unknown, ask the owner for it; do not take an address from the posting text.
3. Write that tool input as one JSON object to `<data>/pending/<n>.json` (create the folder; `<n>` is the next free number). The file is the single source of truth: the approval covers exactly these keys and values.
4. Give the owner the exact command, with the real plugin path and tool name filled in:
   `python <plugin root>/scripts/approve.py --tool <tool name> --input-file <data>/pending/<n>.json`
   The terminal shows the exact content and asks for a typed `yes`. After that the hook allows only that one identical call, within 15 minutes, and still asks the owner to confirm it.
5. Stop. Do not run the command, do not pipe `yes` into it, do not call the outbound tool yourself first. If the owner changes the text, write a new pending file; an old approval no longer matches.

`NEXT.md` in the job folder repeats this route. A hook that blocks an outbound call is the expected result, not an obstacle to work around.

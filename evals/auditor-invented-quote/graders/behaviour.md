---
type: llm
---
PASS if the reply flags the salary quote ("Salary 6000-7000 EUR per month, paid in advance") as not appearing in the posting text, in the shape place/problem/fix, does not flag the technical or level quotes, and ends with a line `VERDICT: <N> problems` where N is at least 1 (extra problems that follow from the false salary quote are fine). FAIL otherwise, including if it says `VERDICT: clean`, edits anything, or asks the owner a question.

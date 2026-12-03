# Voice profile method

Source: a Codex consult on voice-profile extraction (read-only, saved under the owner's handoff folder), condensed. A profile is a compact set of observable writing habits, not a personality description. Evidence-based preferences stay separate from details of one message.

## Template

Write `<data>/voice/profile-<lang>.md` in English, one language per file:

```md
# Voice profile (<lang>)
- Sentence shape: [usual length, fragments, paragraph size]
- Formality and warmth: [observed level; how it changes by recipient]
- Openers: [patterns used; patterns avoided]
- Closers and sign-offs: [patterns used; when omitted]
- Vocabulary: [plain or technical, contractions, recurring idioms described not quoted, jargon level]
- Punctuation and formatting: [dashes, exclamation marks, emojis, bullets, numerals]
- Directness: [how interest, requests and next steps are phrased]
- Avoid: [habits the samples never show, or the owner dislikes]
- Context differences: [cover letters vs recruiter replies, only if several samples support it]
- Confidence: [tentative|provisional|reliable]; [n] [lang] samples ([n] cover letters, [n] recruiter replies)
```

Replace every bracket with an observation. Leave a line out when the samples do not support it; do not fill it with a guess. The confidence line is mandatory: status from `voice.py status` and counts by language and type.

## Extraction

1. Sort the samples by purpose (cover letter, recruiter reply, other). Record counts. Older and newer samples may not share a voice.
2. Annotate observations, not impressions: sentence and paragraph length, greetings, sign-offs, contractions, punctuation, directness, repeated wording. Count patterns where practical.
3. A habit is a pattern in at least 2 samples. A choice seen once is tentative and is not written as a rule. With 3 to 4 samples most lines are tentative; say so in the confidence line.
4. Separate stable habits from context. Add a context rule only when several samples support it.
5. One language at a time. Do not carry an English habit into another language without evidence from that language's samples.
6. Keep only reusable style rules. Remove names, employers, job titles, contact details, anecdotes and distinctive phrases tied to a person or event. Paraphrase; never put sample text in the profile, not even a short sentence.

## Leak rules (what `voice.py check` rejects)

- Email addresses, links and phone-like digit runs. Do not write dates or long digit strings either; they can match the phone pattern. Write counts as short numbers in words or small digits.
- Any run of 8 words copied from a sample.

Stay well below that: describe a habit ("opens with a plain greeting and a one-clause statement of purpose") instead of quoting it.

## Using the profile in drafts

- The tailor agent follows habits where they do not conflict with the quality rules: no stock phrases, no fan letter, no invented claim, 5 to 7 sentences. Quality rules win.
- Failure modes to watch: a generic "professional voice" profile; overfitting to one sample; blending languages; copying private details; mistaking a one-off phrase for a habit; a draft so restrained it loses the owner's intent.

## Verification (not done)

Blind comparison: the same job and recipient, a draft by the skill against a draft by the owner with names removed; ask the owner which sounds more like them and why; repeat per language and message type. Until it is done the profile's accuracy is unverified.

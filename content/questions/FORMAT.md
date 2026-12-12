# Question file format

Files `*.txt` in this folder are loaded by `backend/app/content_loader.py`. Each question:

```
=== D1-001
objective: 1.1
difficulty: easy|medium|hard
type: single|multi
scenario: Customer Support Resolution Agent     (optional; one of the six exam scenarios)
Q:
Stem text (one or more lines; markdown allowed).
A) Option text || Why this option is right/wrong
B*) Correct option (asterisk marks correct) || Why it's correct
C) ...
D) ...
EXPLAIN: Overall explanation (may continue on following lines).
TRAP: The common trap this question tests.
```

Rules: at least 4 options; `single` = exactly one `*`; `multi` = two or more `*` (the UI tells the learner how many to choose). IDs are unique across all files. All questions are original and written against the published objectives — never copy real exam items.

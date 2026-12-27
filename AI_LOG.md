# AI log

Tool: an AI coding assistant. The instruction files (PROJECT.md, SCORING.md, the working rules and the prompts) were also written with AI.

## Checkpoint 1: understand the data (27 December 2026)

**Written by AI:** `profile_data.py`, `DATA_NOTES.md`, `DECISIONS.md`, `.gitignore`, `requirements.txt`, this log.

**From the project owner:** the seven amendments at the top of `DECISIONS.md`, including the order of the removal rules.

**What AI got wrong**

1. The first version of the profile printed row counts below 10 for rare drugs. Fewer than 10 rows means fewer than 10 patients, which our own privacy rule forbids. AI noticed it on reading the output. The output was never committed. Small counts now print as "fewer than 10".
2. The second version still printed a few small counts, in the checks for shared SSNs, repeated rows and rare text results. Found the same way and fixed the same way.

**Where the AI-written plan was wrong**

1. PROJECT.md said to remove rows with a blank unit or a result that isn't a number. On this data that would delete 108,308 good text results. The rule now covers numeric results only.
2. PROJECT.md said a lab test with no written rule keeps its most common unit. For globulin the most common label is wrong on 12,773 rows. It now has its own rule.

**Changed or rejected by the project owner:** nothing yet beyond the amendments.

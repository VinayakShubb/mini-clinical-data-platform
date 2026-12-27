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

## Checkpoints 2 to 5: build (27 December 2026)

**Written by AI:** all code in `pipeline/`, `run.py`, `ask.py`, `api.py`, `check_answer.py`, `demo_bad_inputs.py`, `page.html`, the files in `rules/` and `questions/`, all tests, `README.md`, and the first draft of `ONE_PAGE.md`.

**From the project owner:** the go-ahead to build all steps in one go, the request to build in small steps with a commit for each, the request for heavy testing, and the question of what to show at the end, which led to the web page.

**What AI got wrong**

1. **A missing birth date became age 90.** DuckDB's `least(90, NULL)` returns 90, so a patient of unknown age counted as an adult. Found by the test that compares the pipeline with `check_answer.py`. The real files have no missing birth dates, so the real answer was never affected.
2. **The real and the made-up ID had the same column name.** SQL ignores case, so `patient` and `PATIENT` clashed. DuckDB stopped with an error before anything was stored. The new column is now called `made_up_id`.
3. **A date test was too weak.** It still passed when the format check was removed. `break_rules.py` found it. The test now includes dates such as 2010/03/10 that DuckDB would accept.
4. **The search for leaked names missed names with an apostrophe.** It could find only 3,495 of 3,539 last names in the raw file. The test now has to find every value in the raw file before it searches the output.
5. **The API crashed on NaN as a lab limit.** The framework's error message repeated the bad value. The API now sends its own message, which never repeats what was typed.
6. **An apostrophe in a folder name stopped the run**, because paths were written into the SQL text. They are now passed as values. Found by trying odd folder names.
7. **The random-data test proved almost nothing at first.** Most random folders had no matching patient, so both methods agreed on 0. It now starts from matching patients and fails if a folder has none.
8. **AI assumed Windows would block a new run while the API was open.** It doesn't. A test run with an empty folder replaced the generated output, and the API then showed a new report next to an old store. The output was rebuilt, and the API now reads both together at the start.
9. A file that isn't UTF-8 and a missing question file gave raw error dumps. Both now give a clear message.
10. The page first wrote numbers as 3,71,210 where the brief writes 371,210.

**Where the AI-written plan was wrong**

- `LIVE_CALL.md` gives 38341003 as the code for hypertension. This data uses 59621000.
- PROJECT.md planned a separate message for similar questions. That would have been a hint, so there is now one message for every refusal.

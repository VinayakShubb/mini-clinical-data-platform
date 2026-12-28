# AI log

Tool: an AI coding assistant. The plan (`PROJECT.md`), our private checklist, the working rules and the prompts were also written with AI.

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

**Written by AI:** all code in `pipeline/`, `run.py`, `ask.py`, `api.py`, `check_answer.py`, `demo_bad_inputs.py`, the first page, the files in `rules/` and `questions/`, all tests, `README.md`, and the first draft of `ONE_PAGE.md`.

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

## Attacking our own system (27 December 2026)

**Written by AI:** `pipeline/guard.py`, `attack.py`, `tests/long_sessions.py`, their tests, and the new page.

**From the project owner:** the request for harder testing, and for something that other teams won't have. The ideas for the attacks, the equations and the ECG page came from AI.

**What AI got wrong**

1. **Our own privacy protection could be beaten.** It compared two counts at a time, so four or eight questions together could still give a small group away. The README listed this as a limit but nobody had measured it. `attack.py` won 7 of 1,200 attacks against it. All counts are now solved together.
2. **Our own report leaked by subtraction.** It hid a removal count of 1 to 9 but still showed rows read and rows kept. The real data has no such count. Found by reading the code with the attack in mind.
3. The README said that two people comparing notes could get around the history. That was wrong: everyone on one server shares it.
4. The first fix still missed 4 small groups in 12 hostile sessions. Solving in a second order closed them.
5. A more complete version of the fix was far too slow and was thrown away.
6. After the change, `demo_bad_inputs.py` was committed with a missing import and crashed. No test ran it. One does now.
7. `attack.py` crashed on data where nobody has two diagnoses. Its own test found it.
8. Five of the new deliberate breaks went unnoticed at first, because two checks covered for each other. The tests now hold the sessions that need each check.
9. The first versions of three attack scripts ran for minutes, because they asked the database the same thing again and again.

## Choosing a folder on the page (28 December 2026)

**Written by AI:** `new_folder.py`, the two new addresses in `api.py`, their tests, and the new part of the page.

**From the project owner:** the idea. They saw in the brief that the judges may use another folder, and asked why people couldn't just select one.

**What AI got wrong**

1. After a new run from the command line, the page would have shown the attack results of the earlier folder next to the new answer. This was there before the button. A new run now deletes them.
2. `demo_bad_inputs.py` crashed on a folder with no metformin, diabetes or HbA1c rows. It now says what is missing.
3. Parts of the page that were marked as hidden would still have been shown, because of their layout rules.
4. Two of the first tests used made-up patients who were all alike, so there was nothing to remember and nothing to attack. The patients now differ.
5. No test noticed when the attack results of the earlier folder stayed on the page. `tests/break_rules.py` found that, and one does now.

## Typed questions (28 December 2026)

**Written by AI:** `pipeline/understand.py`, `rules/everyday_words.csv`, their tests, and the chat on the page.

**From the project owner:** the idea of a chat box. They first thought of using AI in it. AI advised against that, because of the internet, the key and wrong readings, and the owner agreed.

**What AI got wrong**

1. The first draft of `understand.py` was too tangled to explain and was rewritten before it was used.
2. Clicking a suggestion for "without asthma" would have dropped "without" and counted the opposite group.
3. "US patients" was read as "patients", because "us" was on the list of small words.
4. An earlier question sent by hand could show the unit of a rare lab test, which tells that somebody had it.
5. One pattern could have become very slow on a sentence that repeats a word.

Numbers 2 to 5 were found by reading the code again, before the first commit. Tests now cover 2, 3 and 4.

## Judging our own project (28 December 2026)

**From the project owner:** the request for a strict review without new features.

**How:** AI acted as a judge and wrote new checks that share no code with the project. 581 random questions were counted again from the raw files, and all matched. Every store value and output was searched for real names, IDs and addresses, and none were found. The project also ran on Linux, on Python 3.11, and on a scrambled folder of other patients.

**What AI had got wrong**

1. **The privacy protection still leaked.** The long attack never tried lab limits, so "gave away none" was true only for the questions it asked. Every sum of up to four counts is now tried.
2. **The README claimed more than was tested.** The search was said to try every sum of four, but it never tried one count less three others.
3. **Closing the window during a run left raw patient rows on the disk.** One such folder, from an earlier test, was found on this laptop.
4. **The bad input demo showed a group of 1 to 9 patients on a very small folder.**
5. **A blank field was skipped, or crashed the API.**
6. The one page said that the project owner had set the privacy limits. The brief and the AI-written plan did.
7. The README didn't explain the cleaning rules with their row counts, which the brief asks for.
8. A new test passed even without the check it was written for. `tests/break_rules.py` found that.
9. On a folder that already held bad rows, `demo_bad_inputs.py` copied one of them as its example and reported "MISSED", although the rows were removed for another reason. Found by planting 437 bad rows in a folder of other patients. The pipeline counted every kind exactly, and the answer didn't change.

## Medicine names and the new page (28 December 2026)

**From the project owner:** the question why a hand-written brand list is needed at all, the idea to use the RxNorm dictionary instead, and the request to check every name online. Also the design of the page: choose data, watch the pipeline and its files, see the answer, then chat. The ECG drawing, which was AI's idea, was rejected because it was hard to understand.

**Written by AI:** the lookup in `pipeline/drug_names.py`, `update_drug_names.py`, the files in `page/`, and their tests.

**What AI got wrong**

1. AI had said that a drug the project had never seen would work. That was tested with one easy name. On 17,669 official names, only 77% were read well: "sodium fluoride" became "fluoride". The official list fixed most of it.
2. `check_answer.py` looked only for the word "metformin". A patient whose record says "Glucophage" would have been missed by the second method.
3. The first version of the new lookup turned "sodium hyaluronate" into "sodium". Comparing with RxNorm's answers found it.
4. In the new chat, two quick questions could get their answers in the wrong order.
5. The page counted 8 new files where there are 7, because the bad input demo also reported the files of its own copies. Found by running a fresh copy of the project.
6. An unknown drug name lowered the answer without any warning. AI had written this down as a limit and left it there. The project owner asked what happens when the judges use other data, and the test for that question showed it: 57 instead of 66.
7. The first version of the warning told people to add the name to our own list, but `check_answer.py` didn't read that list. Following the advice would have made the two methods disagree. Found by following it.
8. The new warning crashed on a report without that rule. An older privacy test found it.
9. AI's first fix for an unknown name was only a warning. The owner said that 57 is still a wrong answer and asked for a real fix. The drug code had been in the data all along.
10. A medication row with a blank name was kept without any warning. Found while adding the code.
11. "Tab Metformin", as many hospitals write it, was not read as metformin, and neither was one official US name. The rule looked only at the first word.
12. The page drew a tiny bar for a hidden step. The project owner read it as "fewer than 10", which is wrong: a hidden step is always 10 or more. It now has words in place of a bar.
13. The chat knew that paracetamol is acetaminophen, but the cleaning did not. The project owner used paracetamol as an example while explaining the project, and trying it showed the gap. Paracetamol and salbutamol are now in our own list. The given data uses neither name, so no count changed.

**Checked after this change:** a separate count from the raw files gave the same number for all 152 diagnoses, all 134 drugs, all 117 lab tests and 579 random questions.

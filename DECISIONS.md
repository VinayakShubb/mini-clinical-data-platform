# Decisions

Each entry says what was chosen, what was turned down, and the count behind it.

## Amendments to PROJECT.md, given by the project owner on 27 December 2026

These win over PROJECT.md where they differ.

1. Files in `questions/` follow section 6 of PROJECT.md exactly. `metformin_hba1c.json` is written and shown before checkpoint 5.
2. `demo_bad_inputs.py` copies whole patients: all their rows in all four files. Otherwise the copy would hold accidental "unknown patient" rows.
3. The row counts in the brief apply only to the real folder. Any other folder needs only rows read = rows kept + rows removed. The numbers never go into code, tests or config.
4. `check_answer.py` reads the CSV files line by line with the `csv` module and never holds a whole file in memory.
5. Removal rules run in this order and the first match wins: exact duplicate; blank patient ID, code or start date; unknown patient; duplicate patient ID in patients.csv; impossible or unreadable date; before birth or in the future; blank or non-numeric result; unit rules; HbA1c out of range.
6. `requirements.txt` pins exact versions from the start.
7. DeepSeek is optional and cut first. If used: model name and endpoint checked in the live documentation, no real API call in tests, a hard spending cap.

## Decisions from the data (checkpoint 1)

**1. Number and unit rules apply only where TYPE is numeric.** PROJECT.md says to remove blank units and results that aren't numbers. Applied to every row, that would delete 108,308 good text results, 51,831 of them with a blank unit.

**2. Globulin (10834-0) labelled g/L is relabelled g/dL, with the number unchanged, when the value is below 10.** 12,773 rows run from 2.0 to 3.5, which is normal in g/dL and not believable in g/L. A g/L value of 10 or more is divided by 10. Turned down: keeping g/L as the most common unit, because it would turn the 10 correct rows into wrong ones.

**3. Two spellings of one unit are relabelled, not converted.** [iU]/L becomes U/L for three liver tests (10 rows each). mL/min becomes mL/min/{1.73_m2} for eGFR (14,640 rows), because the lab code itself is defined per 1.73 m2. Turned down: removing the less common label, which would lose 14,640 good rows.

**4. Rows after death are kept.** 141 medication rows and 2,081 observation rows. Most are cause of death, which is recorded afterwards. Turned down: removing them as impossible, which would delete 1,502 correct cause of death rows.

**5. A STOP before START is blanked and the row kept.** 70 medication rows, none of them metformin. This is the rule already in PROJECT.md, now with its count.

**6. Rows sharing patient, date and code but differing elsewhere are kept.** 17,005 medication rows and 19,638 observation rows. We can't tell which one is wrong, and counting patients is not affected.

**7. People are told apart by patient ID only.** Fewer than 10 SSNs are shared, by people whose name or birth date differs. Merging on SSN would join different people.

**8. A line with the wrong number of columns is removed first, before the rules in amendment 5.** Its values can't be matched to columns, so no other rule can be checked. The real files have 0 such lines. Amendment 5 doesn't mention this case, and section 8 of PROJECT.md needs it.

**9. A project virtual environment, not the shared conda one.** Pinned versions can't then clash with other packages. `requirements.txt` holds the exact versions that were installed.

## Decisions while building (checkpoints 2 to 5)

**10. Python's csv module reads the files, DuckDB does the rest.** It takes about 7 seconds for 1,480,409 rows and gives every row its spreadsheet row number, even after a broken line. Turned down: DuckDB's own reader, whose row numbers go wrong after a line it rejects.

**11. An unclosed quote stops the run.** Skipping it would silently swallow every row up to the next quote. The message names the file and line.

**12. Ages are worked out by comparing month and day, not with DuckDB's date_sub.** date_sub says that someone born on 29 February turns 18 on 28 February. We count from 1 March.

**13. Kept rows are counted in the finished clean store.** Rows read = rows kept + rows removed then also proves that nothing was lost while writing the store.

**14. All insulins are stored as "insulin".** Researchers ask about insulin users, and the data has two products. Turned down: one name per type, which would need a question with several drugs.

**15. Only gender is kept from patients.csv.** No question uses race, ethnicity or place, and each one makes a person easier to find.

**16. One refusal message for every reason.** PROJECT.md's demo table has a separate message for similar questions. A separate message would tell an attacker that the group has 10 or more patients and is close to an earlier one.

**17. The steps shown follow the same rule as the questions.** Each step is a group that has been counted. One function decides both, and it treats "all patients" as already counted.

**18. The question history belongs to the API.** `ask.py` is for the data owner, who has the raw files anyway. At first the history was only in memory; entry 25 changed that.

**19. The secret key is ours to lose.** Without the key the same patients get new IDs in the next run. If it leaks, anyone who also has the raw patient IDs can match them to the made-up ones.

**20. One plain web page was added.** (Replaced by entry 43.) PROJECT.md section 12 left it out. The project owner asked what to show at the end, and the page makes the demo easier to follow. It is one HTML file with no framework, and it shows only what the API already returns.

**21. The API reads the store and the report together when it starts.** Windows lets an open DuckDB file be deleted, so a new run can't be blocked while the API runs. Reading both at once stops a new report from appearing next to an old store.

## Decisions after attacking our own system

**22. All counts shown are solved together as equations.** Our first version compared two groups at a time. `attack.py` beat it 7 times in 1,200, with four and eight questions. The new one lost 0. Turned down: random noise on counts, because the brief asks for an exact answer.

**23. The check of two counts at a time stays.** (Replaced by entry 38.) It looks redundant next to the equations, but without it 14 of 150 made-up sessions gave a small group away. With both checks, none did.

**24. The equations are solved in two orders.** (Replaced by entry 38.) One order can hide a small group behind another. With one order, 12 hostile sessions gave away 4 small groups. With two orders, 36 sessions gave away none. Turned down: checking every possible combination, which took over 4 seconds for one question after 44 questions.

**25. Answered questions are saved, so a restart doesn't clear the history.** The file holds only questions that got an answer, never a count or a refused question.

**26. A file with a removal count of 1 to 9 hides its other counts too, for researchers.** Rows read less rows kept gives the hidden number. This is the same subtraction attack, and our own report was open to it. The real data has no such count. `report.md` stays exact, because it is for the data owner.

**27. The clean store is not for publishing.** Gender and two diagnoses with ages single out a patient 74% of the time. Turned down: removing ages and exact dates, because the research question needs both.

**28. The page is drawn as ECG paper.** (Replaced by entry 43.) The falling line is the count after each condition, to scale. Each small square is one attack, and an inked square is an attack that won. Turned down: a chart library, which would need an internet connection or another package.

## Decisions after adding the folder button

**29. A folder can be chosen on the page.** The brief says the judges may use another folder, and the button saves typing a path. It runs `run.py` itself, so the page and the command line can't give different answers. Turned down: sending the files through the browser, which would copy 340 MB of raw patient records.

**30. The folder window is opened by Python, not by the web page.** So no web address accepts a path, and nobody can use the API to look around the disk. It works only on the computer that runs `api.py`.

**31. New results replace the old ones only after a run succeeds.** A wrong folder shows a message and changes nothing.

**32. The question history is kept if the new folder shares any patient with the old one.** Otherwise, choosing the same folder again would clear the history, and someone could then ask the other half of a subtraction. Made-up IDs stay the same between runs, so shared patients can be found. Counts taken from two versions of the same data can still be compared by hand.

**33. A new run deletes the attack and bad input results of the earlier one.** They describe other data.

## Decisions after adding typed questions

**34. Typed questions are read with word lists and patterns, not with AI.** It works without internet or a secret key, and nothing typed leaves the laptop. Turned down: a language model. It understands freer sentences, but it can misread one and still sound sure.

**35. A word that isn't understood stops the question.** Skipping it could reverse the meaning. The price is that some good sentences must be typed again in simpler words.

**36. Reading and counting are separate.** `/understand` never sees a count, so there is still only one door to the numbers, and `guard.py` stands at it.

**37. "Over 60" starts at 61, and "60 or over" at 60.** The page shows which one it used.

## Decisions after judging our own project

**38. Every sum of up to four counts is tried directly, before the equations.** Our own long attack had never used lab limits. With them, the equations alone let 4 small groups through in 60 sessions. Now none. Turned down: solving in more orders (up to six didn't stop the one longer sum we know of, so one order is left), and equations over blocks of patients (14 small groups got through).

**39. A run deletes raw rows that a killed run left behind, once they are an hour old.** A program that is killed can't clean up. Younger folders may belong to a run that is still busy.

**40. A blank field is an error.** `{"drug": " ", "lab": "4548-4"}` used to count everyone with the lab test, which is another question.

**41. The bad input demo needs at least 10 patients on metformin.** It adds one bad row per patient, so "Removed 5 of 5 rows" would show a group of 5.

## Medicine names and the new page

**42. Drug names are looked up in RxNorm, the official US list, saved as a file.** Our own list of 20 names was written by AI, and our word rules read only 77% of 17,669 official names into official ingredients. Now it is 97%, and a judge can check the source. Turned down: asking RxNorm during a run (needs internet), letting AI guess (a wrong guess gives a wrong count), and taking ingredients from RxNorm's product names in one request (wrong for about 1 brand in 60).

**43. The page has one screen per step: data, pipeline, answer, chat, proof.** The project owner found the ECG drawing confusing and asked for this order. The pipeline screen shows the real steps, which `run.py` prints, and never exact counts. Turned down: a framework such as React, because the judges would have to install Node.js, and sending the files to the server, because that makes a second copy of raw patient data.

**44. An unknown drug name gives a warning, and the pipeline doesn't guess.** Two unknown names planted on 47 metformin patients lowered the answer from 66 to 57 and nothing said so. Both methods read the same lists, so they agreed on 57. Now the run and the page say it, and one line in `rules/our_drug_names.csv` fixes it. Turned down: taking the closest spelling, because many drug names differ by one or two letters.

**45. The drug's name goes first, then its code, then a warning.** The project owner asked how to fix a wrong 57 instead of only warning about it. Every medication row has an RxNorm code, so a misspelled name doesn't have to be guessed. With 123,766 names misspelled the answer stayed 66. Turned down: using the code first, because code 833036 in the given data means another drug than the name on its 175 rows.

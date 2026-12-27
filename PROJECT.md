# The plan, written before the build

AI wrote this file before any code existed, and it is kept as it was. Where the project differs, `DECISIONS.md` says why.

Dumroo Hackathon 2026, Problem 3. Deadline: 28 Dec 2026, 7:00 PM IST. Finish by 6:00 PM.

This file says what to build and why.

## 1. The job

Turn four raw patient CSV files into one clean, private dataset that researchers can query, and show it answering this question:

> How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

The brief fixes these rules. They are not open to interpretation:

| Term | Meaning |
|---|---|
| Type 2 diabetes | A condition row with SNOMED code `44054006`. It is called just "Diabetes" in the data. A diagnosis from any date counts, even after metformin. |
| First metformin date | The earliest START date of any metformin row for that patient. |
| Age | Age on the first metformin date, 18 or over. Not age today and not age at a later prescription. |
| HbA1c | LOINC code `4548-4`, measured in %. Strictly above 5.7. |
| After | Taken on a later calendar day than the first metformin date. The same day does not count, whatever the time. |
| Dates | Use the calendar dates as written in the files. No time zone conversion. |
| The count | Patients, not rows. Each patient counts once. |

## 2. The data is already on this laptop

The dataset is downloaded and unzipped. It is about 340 MB, in a folder named `coherent-clinical-data-csv`. Do not ask for it to be uploaded and do not download it again.

Find the folder first: look in this project folder, then Downloads, Desktop and Documents. If it isn't there, ask for the path. The data stays outside the submission, and its path is always passed in with `--data`.

All patients are synthetic. The brief describes the files like this:

| File | Rows | Holds |
|---|---|---|
| patients.csv | 3,539 | one row per patient: name, birth date, address, ID numbers and more |
| conditions.csv | 35,874 | diagnoses, SNOMED codes, start and stop dates |
| medications.csv | 371,210 | prescriptions, RxNorm codes, drug names, start and stop times |
| observations.csv | 1,480,409 | lab results and measurements, LOINC codes, values and units |

`PATIENT` in the other three files matches `Id` in patients.csv. Some files store dates and others full timestamps. Some rows are repeated. Some fields are blank.

### Understand the data before writing the pipeline

Write a small profiling script, run it on the real folder, and record what it shows in `DATA_NOTES.md` with real counts. **No pipeline code before this file exists.** Answer all of these:

1. Do the row counts match the table above? What are the exact column names in each file?
2. Which date format does each date column use? How many values don't fit it?
3. How many blanks are in each column? What does a blank mean there? (For example, a blank STOP means the condition or drug is still active.)
4. How many rows are exact repeats, per file? How many rows share patient, date and code but differ elsewhere?
5. Does any patient ID repeat in patients.csv? Does any record point to an unknown patient?
6. Which distinct drug names contain "metformin"? List them all. Are there combination drugs?
7. For code `4548-4`: which units, how many blanks, what are the lowest and highest values?
8. Which lab codes arrive in more than one unit? List code, unit and rows.
9. Which results are numbers and which are text? Is there a column that says so?
10. Are there events before birth, after death or in the future? Is any STOP before its START?

Then write one line per finding: "so the pipeline will ...". If the data disagrees with this file, the data wins. Record the change in `DECISIONS.md`.

`DATA_NOTES.md` goes in the submission, so it holds column names, formats and row counts, never a patient ID, name, address, or a count of fewer than 10 patients.

## 3. Approach

Python and DuckDB. DuckDB reads large CSV files quickly, needs no server and keeps memory low, so it suits this laptop. The cleaning rules are plain SQL, which is short and easy to explain. FastAPI serves the query API.

```
four CSV files
   |  load.py      read as text, number every row
   v
staging database   temporary, deleted at the end
   |  clean.py     one reason per removed row; dates, drug names, units
   |  privacy.py   made-up IDs, ages, shifted dates
   v
clean store        output/clean.duckdb, nothing identifying in it
   |  query.py     counts only, refuses groups under 10
   v
run.py (answer and report)     api.py (researchers)
```

One command does everything:

```
python run.py --data "C:\path\to\coherent-clinical-data-csv"
```

It must work on any folder with the same layout and different patients. No patient IDs, no answers and no folder paths in the code. The research question lives in a small JSON file, `questions/metformin_hba1c.json`, and goes through the same query code as every other question.

Aim for about 7 small files that can each be explained in two minutes. Suggested: `run.py`, `ask.py`, `api.py`, `check_answer.py`, `demo_bad_inputs.py`, `pipeline/` (load, clean, drug_names, privacy, query, report), `rules/` (lab units, brand names), `questions/`, `tests/`.

## 4. Data rules

Each removed row gets exactly one reason, the first rule it breaks. For every file, `rows read = rows kept + rows removed`, and the pipeline stops with an error if that is not true.

| Case | What to do | Why |
|---|---|---|
| Row repeated in every column | Keep the first, remove the rest, log each | The same event exported twice is still one event |
| Same patient, date and code, but another column differs | Keep both | We can't tell which is wrong, and counting patients is not affected |
| Blank patient ID, code or start date | Remove, log | The row can't be linked or placed in time |
| Patient not in patients.csv | Remove, log "unknown patient" | Age is unknown and the person can't be counted |
| Patient ID used twice in patients.csv | Keep the first, log the others | One person must not count twice |
| Impossible date (30 February) or other format (03/04/2019) | Remove, log | 03/04 could be March or April, and guessing changes answers |
| Event before birth or in the future | Remove, log | It can't have happened. If the real data has many, look closer first |
| Timestamp | Keep its first 10 characters as the date | The brief says calendar dates as written |
| Blank STOP | Keep, still active | Normal, not an error |
| STOP before START, or unreadable | Keep the row, blank the STOP | START is still good and is what the question uses |
| Missing birth date | Keep the patient, age unknown | They still count in questions that don't ask for age |
| Blank result | Remove, log | There is no measurement |
| Numeric result that isn't a number | Remove, log | Same |
| Known other unit (HbA1c in mmol/mol) | Convert: % = 0.0915 x mmol/mol + 2.15 | One unit per lab test |
| Unknown or blank unit | Remove, log | A guess could turn a normal result into a high one |
| HbA1c outside 2 to 25 % | Remove, log "likely wrong unit" | 48 labelled % is almost surely 48 mmol/mol, and we don't guess |

**Units:** conversions live in `rules/lab_rules.csv`. A lab test with no written rule keeps the unit it uses most often in that folder. Decide the final list from question 8 of the profile.

**Drug names:** use the generic ingredient name. "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet" becomes "metformin". Combination drugs list each ingredient, so metformin inside a combination counts as metformin. Match the ingredient, never a list of codes taken from this dataset. Write the full mapping to a file so it can be checked by eye.

**Removed rows log:** `removed_rows.csv` holds file, row number and reason. It never holds the bad value, because a bad value can itself be a name or a birth date.

**Report:** `report.md` shows rows read, kept and removed per file, then every rule with the number of rows it affected, including rules that kept a row but changed it.

## 5. Privacy design (25 points)

- **Made-up IDs.** `"P" + first 16 characters of HMAC-SHA256(secret key, patient ID)`. The same key gives the same ID on every run. A plain hash is not enough: anyone holding the raw file could hash every ID and match them. The key comes from the environment or is created on first run in a git-ignored folder. It is never printed or submitted.
- **One ID replaces everything.** The made-up patient ID stands in for the name, address, SSN, licence, passport and patient ID together. Separate tokens for each would only add ways to link people. Include a table in the README listing every source column and what happened to it: replaced, dropped, or kept.
- **Allow-list, not block-list.** Only named columns are copied to the clean store, so a new column in another folder can't leak.
- **No birth dates.** Store the age in whole years on each event instead. Store ages of 90 and over as 90.
- **Text results.** Free text can hold a name. Keep a text answer only if at least 10 patients gave the same one. Otherwise hide the text and count it in the report.
- **Staging is separate.** Raw rows go into a temporary database that is deleted at the end, even after an error. Deleting tables inside the final file is not enough, because old data can stay in unused parts of it.
- **Row order.** Write the clean tables sorted by made-up ID. The original order would let someone line them up with patients.csv.
- **Under 10 is refused**, including zero, always with the same message. "Fewer than 10" must never say how many, and an unknown drug must look the same as a rare one.

### Date shifting (bonus, do it)

Move all dates of one patient by the same number of days, chosen from the secret key, 1 to 180 days either way.

**The trap:** work out ages from the real dates *before* shifting. Someone who turns 18 on 1 February 2012 and starts metformin that day is 18. Move both dates 60 days later and the leap day drops out of the gap, so the age calculation says 17. Order and gaps between events stay the same, so everything else is safe.

Prove it: run once with shifting and once without, and show the same answer. Add a test with that birthday.

### Several queries that together reveal one person (written answer, required)

The explanation has to cover:

1. The attack. "Metformin patients: 57." "Metformin patients aged 19 or over: 56." Neither count is small, but the difference is one patient under 19.
2. Why the under-10 rule alone doesn't stop it.
3. What we built: the API remembers the groups it has counted and refuses a question whose group differs from an earlier one by 1 to 9 patients.
4. What that still misses: three or more questions combined, two people who compare notes across separate servers, and the fact that a refusal is itself a small hint.
5. What a real system would add: sign-in, one shared question history, a limit on questions per project, fixed age bands and lab limits in place of any number, small random noise on counts, and a person who reviews unusual patterns.

The brief says this part does not need code. The check in point 3 is about ten lines, so build it. It is the strongest candidate for **our own feature**.

## 6. Query API

`POST /count` takes any mix of these and returns a count or a refusal:

`diagnosis` (SNOMED code), `drug` (generic name), `min_age_at_first_drug`, `gender`, `lab` (LOINC code), `lab_above`, `lab_below`, `lab_after_first_drug`

- One Pydantic model describes a question. Unknown fields, such as `patient_id` or `name`, are rejected.
- All values go in as SQL parameters, never joined into the SQL text.
- The clean store is opened read-only. No endpoint returns rows or IDs.
- `run.py`, `ask.py` and the API all call the same function, so a new research question needs a new JSON file and no new code. This is what wins the live call.

**Show the working without showing a patient.** Print how many patients are left after each condition: diabetes, then metformin, then adult, and so on. The under-10 rule applies here too. Hide a step that is under 10, or that differs by 1 to 9 from the next step shown, because subtracting two steps reveals the difference.

## 7. Check the answer a second way

`check_answer.py` answers the research question again with plain Python and the `csv` module. It shares no code with the pipeline and doesn't use DuckDB. If the two numbers differ, stop and find out why before doing anything else.

There is no expected number in these files on purpose. Never type the answer into code, tests or a config file.

## 8. Break it on purpose

`demo_bad_inputs.py` copies some patients out of the data folder, makes a second copy with bad rows added, runs the same pipeline on both and prints what happened to each. The brief allows only the given data and test data made from it, so build the bad rows from a copy. This also proves the pipeline works on another folder. The small tests in `tests/` can use a few hand-made rows in the same layout.

| Bad input | Expected response |
|---|---|
| HbA1c of 48 labelled % | Removed, likely wrong unit |
| HbA1c in an unknown unit | Removed |
| Metformin started on 30 February | Removed, impossible date |
| Date written as 03/04/2019 | Removed, unreadable date |
| Diabetes for a patient not in patients.csv | Removed, unknown patient |
| A line with too many columns | Removed, logged with its row number |
| A question asking for one patient ID | Rejected |
| A question that matches very few patients | Refused, without saying how many |
| The same question with the limit moved slightly | Refused, too close to an earlier question |

The answer must be the same on both copies.

## 9. Optional: ask in plain English (DeepSeek)

Only after checkpoint 5 is finished. Everything must work with no key.

- The model does one thing: turn "How many women on metformin had an HbA1c over 8?" into the question model from section 6. It never writes SQL, never sees a patient row and never sees a count.
- Send only the typed question and a list of diagnosis, drug and lab names with their codes, limited to those shared by at least 10 patients.
- Validate the reply with the same Pydantic model, check that every code is on the list, and show "I understood this as ..." above the result. Then use the normal count function, with every refusal rule.
- If the key is missing, the call fails or the reply doesn't validate, say so and point to the JSON form.
- Key in `.env` as `DEEPSEEK_API_KEY`. `.env` is git-ignored, and `.env.example` has the name with no value. Never print the key.
- Model name also in `.env`. DeepSeek's documentation on 27 Dec 2026 lists `deepseek-flash` (cheaper, enough for this) and `deepseek-v4-pro`, at `https://api.deepseek.com`. Both can return JSON. Thinking mode is on by default, so check their documentation for how to turn it off for this small job.
- Tests use a fake reply, so they need no key and cost nothing.

## 10. Build order

Work in this order. Don't start a step until the one before it passes. Commit at each checkpoint.

| By | Checkpoint | Done when |
|---|---|---|
| 9:45 PM | 1. Understand the data | `DATA_NOTES.md` answers all ten questions with real counts |
| 11:45 PM | 2. Load and clean | Every row is kept or has a reason, and the totals add up for all four files |
| 1:15 AM | 3. Private store and answer | Both methods give the same number, with and without date shifting |
| 1:15 to 7:45 AM | Sleep | A tired person can't explain code |
| 10:00 AM | 4. Tests and bad inputs | One test per rule in section 4, and the demo catches every bad input |
| 11:30 AM | 5. API | Counts, refusals and rejected fields work from the `/docs` page |
| 1:00 PM | 6. Optional DeepSeek | Works, or is dropped at 1:00 PM without regret |
| 3:00 PM | 7. README and one page | A fresh copy in a new folder runs from the README alone. No new features after this |
| 5:00 PM | 8. Demo recorded | 3 to 4 minutes, watched back once |
| 6:00 PM | 9. Submitted | One hour spare |

If time runs short, cut in this order: DeepSeek, the similar-question check, extra unit rules. Never cut tests, the second method or the one page.

## 11. What to submit

1. **Working code with setup instructions.** README with exact commands for a clean machine, the one command, and how to run the tests. No data, no key, no output folder.
2. **A short demo**: the one command, the answer with the count after each condition, the second method agreeing, the bad inputs, two refused questions, and the same answer with date shifting on and off.
3. **One page**: the design, its limits, what was left out and why, and the AI log (what AI was used for, what it got wrong, what was changed or rejected). One page means one page.

Data credit for the README: Coherent Data Set, MITRE, CC BY 4.0.

## 12. Leave out

Docker, a web front end, sign-in, a workflow scheduler, a cloud database, dashboards, machine learning, and any class or setting that only one place uses. Say in the one page that they were left out, and why.

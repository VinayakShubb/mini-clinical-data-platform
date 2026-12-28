# Mini Clinical Data Platform

Turns four raw patient CSV files into one clean, private dataset, and answers research questions with counts of patients. It never returns a patient.

You need Python 3.12 (3.11 works too) and the four files: `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`.

## Run everything with one command

In PowerShell, from this folder:

```powershell
python start.py --data "C:\path\to\coherent-clinical-data-csv"
```

It installs the packages in this folder, runs the pipeline, answers the research question in two ways, tests the pipeline with bad inputs, attacks our own counts, and opens the page in your browser. The terminal shows the results as short tables. Then you can type your own questions or attacks there, or on the page. Without `--data` it asks you for the folder. On our laptop this took 2 minutes 24 seconds from a fresh download, 50 seconds of it for installing. Only the first run needs internet, to download the Python packages in `requirements.txt`. The medicine list is already in `rules/`. Type `stop` or press Ctrl+C to close the page. Nothing is uploaded.

On Linux or a Mac, write `python3 start.py`. We tested this command on Windows 11 only. The separate steps below were also tested on Ubuntu 24.04, but not on a Mac.

## Set up by hand

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On Linux or a Mac, use `python3 -m venv .venv`, and write `.venv/bin/python` wherever this page says `.venv\Scripts\python`.

## Run only the pipeline

```powershell
.venv\Scripts\python run.py --data "C:\path\to\coherent-clinical-data-csv"
```

This takes 40 seconds to 2 minutes on a laptop, depending on how much memory is free. It cleans the files, builds the private store, answers the research question, and answers it again with a second, separate program. It stops with an error if any row is unaccounted for or if the two answers differ.

Any folder with the same four files works. Extra columns are ignored.

**Or use the page.** Start `api.py`, open http://127.0.0.1:8000 and press "Choose a folder". The page runs the same command on that folder and shows each step and each new file while it happens. Then it shows the answer, opens a chat for your own questions, and runs the two demos below on the folder. The files are read where they are. Nothing is uploaded. If a run fails, the page says why and keeps the earlier results. The page needs a browser from 2023 or later, and nothing else to install.

```powershell
.venv\Scripts\python api.py
```

| Result in `output/` | Holds | For |
|---|---|---|
| `clean.duckdb` | the private store | the API |
| `report.md` | rows read, kept and removed, and what every rule did | the data owner |
| `removed_rows.csv` | file, row number and reason for each removed row, never the bad value | the data owner |
| `drug_names.csv` | each full drug name and code, its ingredients, and whether the name or the code gave them | the data owner |
| `results.json` | the answer and the report, with counts of 1 to 9 hidden | the page |
| `bad_inputs.json`, `attack.json` | results of the two demos below | the page |
| `questions_answered.jsonl` | the questions the API has answered, never the counts | the API |

## Cleaning rules

Every row that is removed gets one reason: the first rule in this list that it breaks. The counts are from the given data. `report.md` lists every rule for every file.

| Rule | What happens | Why | Rows |
|---|---|---|---|
| Wrong number of columns | removed | its values can't be matched to columns | 0 |
| Same as an earlier row in every column | removed | one event exported twice is still one event | 1,249 |
| Blank patient ID, code or start date | removed | can't be linked to a person or a day | 0 |
| Patient not in `patients.csv` | removed | the person and their age are unknown | 0 |
| Patient ID used twice in `patients.csv` | first one kept | one person must not count twice | 0 |
| Impossible date, or not year-month-day | removed | 03/04/2019 could be March or April, and we don't guess | 0 |
| Before birth or in the future | removed | it can't have happened | 0 |
| Blank result, or text where a number belongs | removed | there is no measurement | 0 |
| Blank unit, or one we have no rule for | removed | a guess could turn a normal result into a high one | 0 |
| HbA1c outside 2 to 25 % | removed | 48 labelled % is almost surely 48 mmol/mol | 0 |
| Timestamp | cut to its date | the brief says to use the dates as written | 1,850,370 |
| Drug name | replaced by its generic ingredients | brands and strengths hide that two drugs are the same | 371,210 |
| Wrong or differently spelled unit label | label corrected, number kept | see "Lab codes with more than one unit" in [DATA_NOTES.md](DATA_NOTES.md) | 27,443 |
| Known other unit, such as HbA1c in mmol/mol | converted | one unit per lab test | 0 |
| STOP before START | STOP left blank, row kept | START is still good | 70 |
| Text that fewer than 10 patients share | text hidden, row kept | free text can hold a name | 2,233 |
| Birth date blank or impossible | age unknown, patient kept | they still count in questions without an age | 0 |
| Age 90 or over | stored as 90 | very old patients are easy to recognise | 267,402 |

Blank STOP dates are normal: the illness or the drug continues. Rows that share patient, date and code but differ elsewhere are kept, because we can't tell which one is wrong.

The unit rules are in `rules/lab_rules.csv`. A lab test without a rule keeps the unit it uses most often in that folder.

**How a drug name is read.** `rules/rxnorm_names.csv` holds 20,523 ingredient and brand names from RxNorm, the official US list of medicines. We take out the strengths, look the name up, and drop the last word until it is found. If nothing is found, we start one word later, for names such as "Tab Metformin": "metformin hydrochloride extended release oral tablet" ends at "metformin", and "glucophage oral tablet" at the brand Glucophage, which is metformin. `rules/our_drug_names.csv` holds eight names that need our own rule, such as paracetamol, which the US list calls acetaminophen.

**If your folder has a name we don't know,** such as a spelling mistake or a brand sold only outside the US, we use the drug's code. `rules/rxnorm_codes.csv` holds the official name behind 28,162 codes. The name goes first, because one code in the given data belongs to another drug.

If the code is unknown too, we keep the name as written and don't guess. A count can then be too low, so the run prints `CHECK THIS` with the number of rows, and the page shows a warning beside the answer. Look for NOT FOUND in `drug_names.csv`, add a line such as `glycomet,metformin` to `rules/our_drug_names.csv`, and run again.

We tried both on copies of the given data. With a spelling mistake in 123,766 of the 371,210 medication rows the answer stayed 66. With the name and the code broken for 43 metformin patients it was 56, with the warning. The given data itself has no unknown names.

We checked the result against RxNorm's own answer for each drug code. Of the 164 names in the given data, 161 match. Two are insulins, which we group on purpose. In the third, the name says captopril and the code means another drug, and we go by the name. Of 300 random US medicines, 290 match. The rest are mostly vaccines and acids with a second name. Brands sold only outside the US, such as Crocin, are not in the list.

The given data breaks few rules, so it can't show that they work. `demo_bad_inputs.py` and the tests do that.

## Other commands

| Command (after `.venv\Scripts\python`) | What it does |
|---|---|
| `start.py --data "..."` | sets up, runs and tests everything, and opens the page |
| `check_answer.py --data "..."` | answers the question again with plain Python only |
| `run.py --data "..." --no-date-shift` | keeps real dates, to show the answer doesn't change |
| `demo_bad_inputs.py --data "..."` | adds bad rows to a copy of some patients and shows what happens. Needs 10 patients on metformin |
| `attack.py` | attacks our own counts 1,200 times and compares three defences, about 30 seconds |
| `ask.py questions\metformin_hba1c.json` | asks one question from a file |
| `api.py` | starts the API and the page at http://127.0.0.1:8000 |
| `update_drug_names.py` | gets the newest RxNorm names and codes. Needs internet and about 15 minutes. Nothing else here goes online |
| `-m pytest` | runs the tests |
| `-m pytest --data "..."` | also searches the real output for names, IDs, addresses and birth dates |
| `tests\break_rules.py` | breaks each rule on purpose and checks that a test notices |
| `tests\long_sessions.py` | asks 1,200 hostile questions and searches for what got through |

`start.py` runs these in the right order. By hand, run `demo_bad_inputs.py` and `attack.py` before `api.py` to see their results on the page. Stop the API with Ctrl+C. After a new run from the command line, start it again so that it reads the new store. Choosing a folder on the page does this by itself. To clear the question history, delete `output\questions_answered.jsonl`.

## Ask a question

`POST /count` takes any mix of these fields. Anything else, such as `patient_id`, is rejected.

| Field | Meaning |
|---|---|
| `diagnosis` | SNOMED code |
| `drug` | generic name |
| `min_age_at_first_drug` | youngest age on the first date of that drug, 0 to 90 |
| `gender` | `F` or `M` |
| `lab` | LOINC code |
| `lab_above`, `lab_below` | limits for one result, not included themselves |
| `lab_after_first_drug` | `true` if the test must be on a later day than the first date of the drug |

**Or type it.** The page has a box for questions such as "women with type 2 diabetes on metformin", and then "only 60 or older". `POST /understand` turns the words into the fields above, and `/count` answers under the same protection. No AI is used, and the typed sentence is not saved.

- It shows how it read the sentence, next to the count.
- Every word must be understood. "Patients without diabetes" is not answered, because skipping "without" would count the opposite group.
- A word with several meanings is asked about. The data has three glucose tests.
- It knows the names in the data, and the everyday words in `rules/everyday_words.csv`, such as "high blood pressure".
- It can't read "or", "not", an oldest age, or "the latest result". The question format has no field for those.

http://127.0.0.1:8000/docs has a form for trying it. That form needs an internet connection. The page at `/` doesn't.

## How it works

```
four CSV files
   |  load.py        read as text, number every row
   v
staging database     temporary, deleted when the run ends
   |  clean.py       one reason per removed row, one unit per lab test
   |  drug_names.py  generic ingredients
   |  privacy.py     made-up IDs, ages, shifted dates
   v
clean store
   |  query.py       counts only
   |  guard.py       refuses small groups, and counts that would give one away
   |  understand.py  turns typed words into a question, with number_words.py
   v
run.py, ask.py, api.py with the page in page/
```

## What happened to every source column

| File | Replaced or changed | Kept | Dropped |
|---|---|---|---|
| patients | Id (made-up ID), BIRTHDATE (age at each event) | GENDER | DEATHDATE, SSN, DRIVERS, PASSPORT, PREFIX, FIRST, LAST, SUFFIX, MAIDEN, MARITAL, RACE, ETHNICITY, BIRTHPLACE, ADDRESS, CITY, STATE, COUNTY, ZIP, LAT, LON, HEALTHCARE_EXPENSES, HEALTHCARE_COVERAGE |
| conditions | PATIENT (made-up ID), START and STOP (shifted), DESCRIPTION (one name per code, only when 10 or more patients share the code) | CODE | ENCOUNTER |
| medications | PATIENT (made-up ID), START and STOP (shifted dates), DESCRIPTION (ingredients) | | PAYER, ENCOUNTER, CODE, BASE_COST, PAYER_COVERAGE, DISPENSES, TOTALCOST, REASONCODE, REASONDESCRIPTION |
| observations | PATIENT (made-up ID), DATE (shifted), VALUE (number in one unit, or text shared by 10 or more patients), UNITS (one per test), DESCRIPTION (one name per code, as above) | CODE | ENCOUNTER, TYPE |

The made-up ID stands in for the name, address, SSN, licence, passport and patient ID together. It is made with HMAC-SHA256 and a secret key. The key is created on the first run in `secret/key.txt`, which git ignores, or read from the environment variable `CLINICAL_SECRET_KEY`. Keep the file: another key gives other IDs.

**Raw rows on the disk.** While a run is busy, a temporary folder named `clinical-raw-rows-...` holds the raw rows. It is deleted when the run ends, also after an error. If the program is killed, for example by closing its window, it can't do that. Then the next run that starts at least an hour later deletes the folder.

## Several questions that together reveal one person

**The attack.** "Patients on metformin: 57." "Patients on metformin who were 19 or over: 56." Neither count is small, but subtracting them shows that exactly one patient was under 19. Longer sums work too: all, less the older ones, less the women, plus the older women, leaves the younger men.

**What we built.** The API remembers every group it has counted, including the steps it shows, and checks a new count in two ways (`pipeline/guard.py`):

1. It tries every way to add and subtract up to four counts, the new one included. If one leaves 1 to 9 patients, the new count is refused.
2. For longer sums there are too many to try. So it treats all the counts as equations and solves them together, like school algebra. If a new count would leave a solved equation about 1 to 9 patients, it is refused.

The total number of patients counts as an earlier group too. Every refusal uses the same message. The history is shared by everyone who uses the server, and it survives a restart. Choosing the same patients again on the page doesn't clear it. A folder with none of the same patients starts a new one.

**How well it works.** `attack.py` runs 1,200 attacks on the real store. Each one aims at a group of 1 to 9 patients and wins if it learns the exact size.

| Defence | 2 questions | 4 questions | 8 questions | Attacks won |
|---|---|---|---|---|
| Refuse counts under 10 | 248 of 400 | 151 of 400 | 66 of 400 | 465 |
| Also refuse a count close to an earlier one (our first version) | 0 | 5 of 400 | 2 of 400 | 7 |
| Also solve all counts together | 0 | 0 | 0 | 0 |

`tests/long_sessions.py` is harsher. It asks 100 hostile questions in a row, lab limits included. Then a separate search tries every way to add and subtract up to four of the counts shown. In 36 such sessions (first seeds 0, 1000 and 2000), the under-10 rule alone gave away 6,076 small groups. Our protection gave away none.

**What it still misses.**

- Some sums of more than four counts. A second attacker, not in this repository, used every count of a session at once. It got one small group in 40 sessions of 100 hostile questions.
- What two equal counts say. Here 215 patients took metformin, and the same 215 have diabetes. So anyone known to take metformin is known to have diabetes. No small group is needed for that.
- Two servers with separate histories, or one count before and one after the data changes.
- A refusal is itself a small hint that something small is near.
- It also refuses some harmless questions, because it can't tell them apart from an attack. In 10 trial sessions of ordinary questions, the version before this one refused 4% of the groups of 10 or more. In 60 hostile sessions both versions showed almost the same number of counts (8,818 and 8,814).

**What a real system would add.** Sign-in, a limit on questions per person, fixed age bands and lab limits instead of any number, small random noise on counts, and a person who reviews unusual patterns.

`ask.py` and `run.py` are tools for the data owner, who already holds the raw files. They keep no history between runs.

## If the clean store were stolen

Made-up IDs and shifted dates are not enough to publish the store. `attack.py` measures why: gender and two diagnoses, each with an age, fit one patient only 74% of the time. Someone who knows that much about a person could find their row. So the store stays with the data owner, and researchers only get counts.

## More

- [DATA_NOTES.md](DATA_NOTES.md): what the real files hold

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. The data is not in this repository.

## Source of the medicine names

This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services. NLM is not responsible for the product and does not endorse or recommend this or any other product. The names are from RxNorm, version of 7 December 2026.

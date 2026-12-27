# Mini Clinical Data Platform

Turns four raw patient CSV files into one clean, private dataset, and answers research questions with counts of patients. It never returns a patient.

## Set up

You need Python 3.12 and the four files: `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## Run everything

```powershell
.venv\Scripts\python run.py --data "C:\path\to\coherent-clinical-data-csv"
```

This takes under a minute on a laptop. It cleans the files, builds the private store, answers the research question, and answers it again with a second, separate program. It stops with an error if any row is unaccounted for or if the two answers differ.

Any folder with the same four files works. Extra columns are ignored.

**Or choose the folder on the page.** Start `api.py`, open http://127.0.0.1:8000 and press "Choose a folder". The page runs the same command on that folder, shows its results, and then runs the two demos below on it. The files are read where they are. Nothing is uploaded. If a run fails, the page says why and keeps the earlier results.

```powershell
.venv\Scripts\python api.py
```

| Result in `output/` | Holds | For |
|---|---|---|
| `clean.duckdb` | the private store | the API |
| `report.md` | rows read, kept and removed, and what every rule did | the data owner |
| `removed_rows.csv` | file, row number and reason for each removed row, never the bad value | the data owner |
| `drug_names.csv` | each full drug name and its ingredients | the data owner |
| `results.json` | the answer and the report, with counts of 1 to 9 hidden | the page |
| `bad_inputs.json`, `attack.json` | results of the two demos below | the page |
| `questions_answered.jsonl` | the questions the API has answered, never the counts | the API |

## Other commands

| Command (after `.venv\Scripts\python`) | What it does |
|---|---|
| `check_answer.py --data "..."` | answers the question again with plain Python only |
| `run.py --data "..." --no-date-shift` | keeps real dates, to show the answer doesn't change |
| `demo_bad_inputs.py --data "..."` | adds bad rows to a copy of some patients and shows what happens |
| `attack.py` | attacks our own counts 1,200 times and compares three defences, about 30 seconds |
| `ask.py questions\metformin_hba1c.json` | asks one question from a file |
| `api.py` | starts the API and the page at http://127.0.0.1:8000 |
| `-m pytest` | runs the tests |
| `-m pytest --data "..."` | also searches the real output for names, IDs, addresses and birth dates |
| `tests\break_rules.py` | breaks each rule on purpose and checks that a test notices |
| `tests\long_sessions.py` | asks 1,200 hostile questions and searches for what got through |

Run `demo_bad_inputs.py` and `attack.py` before `api.py` to see their results on the page. Stop the API with Ctrl+C. After a new run from the command line, start it again so that it reads the new store. Choosing a folder on the page does this by itself. To clear the question history, delete `output\questions_answered.jsonl`.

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

**Or type it.** The page has a box for questions such as "women with type 2 diabetes on metformin", and then "only 60 or older". `POST /understand` turns the words into the fields above, and `/count` answers under the same protection. No AI is used and nothing typed is saved.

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
staging database     temporary, deleted at the end
   |  clean.py       one reason per removed row, one unit per lab test
   |  drug_names.py  generic ingredients
   |  privacy.py     made-up IDs, ages, shifted dates
   v
clean store
   |  query.py       counts only
   |  guard.py       refuses small groups, and counts that would give one away
   |  understand.py  turns typed words into a question
   v
run.py, ask.py, api.py
```

## What happened to every source column

| File | Replaced or changed | Kept | Dropped |
|---|---|---|---|
| patients | Id (made-up ID), BIRTHDATE (age at each event) | GENDER | DEATHDATE, SSN, DRIVERS, PASSPORT, PREFIX, FIRST, LAST, SUFFIX, MAIDEN, MARITAL, RACE, ETHNICITY, BIRTHPLACE, ADDRESS, CITY, STATE, COUNTY, ZIP, LAT, LON, HEALTHCARE_EXPENSES, HEALTHCARE_COVERAGE |
| conditions | PATIENT (made-up ID), START and STOP (shifted), DESCRIPTION (one name per code, only when 10 or more patients share the code) | CODE | ENCOUNTER |
| medications | PATIENT (made-up ID), START and STOP (shifted dates), DESCRIPTION (ingredients) | | PAYER, ENCOUNTER, CODE, BASE_COST, PAYER_COVERAGE, DISPENSES, TOTALCOST, REASONCODE, REASONDESCRIPTION |
| observations | PATIENT (made-up ID), DATE (shifted), VALUE (number in one unit, or text shared by 10 or more patients), UNITS (one per test), DESCRIPTION (one name per code, as above) | CODE | ENCOUNTER, TYPE |

The made-up ID stands in for the name, address, SSN, licence, passport and patient ID together. It is made with HMAC-SHA256 and a secret key. The key is created on the first run in `secret/key.txt`, which git ignores, or read from the environment variable `CLINICAL_SECRET_KEY`. Keep the file: another key gives other IDs.

## Several questions that together reveal one person

**The attack.** "Patients on metformin: 57." "Patients on metformin who were 19 or over: 56." Neither count is small, but subtracting them shows that exactly one patient was under 19. Longer sums work too: all, less the older ones, less the women, plus the older women, leaves the younger men.

**What we built.** The API remembers every group it has counted, including the steps it shows, and checks a new count in two ways (`pipeline/guard.py`):

1. It refuses a group that differs from an earlier one by 1 to 9 patients.
2. It treats all the counts as equations and solves them together, like school algebra. If a new count would leave a solved equation about 1 to 9 patients, it is refused.

The total number of patients counts as an earlier group too. Every refusal uses the same message. The history is shared by everyone who uses the server, and it survives a restart. Choosing the same patients again on the page doesn't clear it. A folder with none of the same patients starts a new one.

**How well it works.** `attack.py` runs 1,200 attacks on the real store. Each one aims at a group of 1 to 9 patients and wins if it learns the exact size.

| Defence | 2 questions | 4 questions | 8 questions | Attacks won |
|---|---|---|---|---|
| Refuse counts under 10 | 248 of 400 | 151 of 400 | 66 of 400 | 465 |
| Also refuse a count close to an earlier one (our first version) | 0 | 5 of 400 | 2 of 400 | 7 |
| Also solve all counts together | 0 | 0 | 0 | 0 |

`tests/long_sessions.py` is harsher. It asks 100 hostile questions in a row, then a separate search tries every way to add and subtract up to four of the counts shown. In 36 such sessions (first seeds 0, 1000 and 2000), the under-10 rule alone gave away 3,111 small groups. Our protection gave away none.

**What it still misses.**

- Very long attacks. In 5 sessions of 250 hostile questions, one small group got through. The under-10 rule alone gave away 6,096.
- Two servers with separate histories, or one count before and one after the data changes.
- A refusal is itself a small hint that something small is near.
- It also refuses some harmless questions, because it can't tell them apart from an attack. In 10 trial sessions of ordinary questions it refused 4% of the groups of 10 or more.

**What a real system would add.** Sign-in, a limit on questions per person, fixed age bands and lab limits instead of any number, small random noise on counts, and a person who reviews unusual patterns.

`ask.py` and `run.py` are tools for the data owner, who already holds the raw files. They keep no history between runs.

## If the clean store were stolen

Made-up IDs and shifted dates are not enough to publish the store. `attack.py` measures why: gender and two diagnoses, each with an age, fit one patient only 74% of the time. Someone who knows that much about a person could find their row. So the store stays with the data owner, and researchers only get counts.

## More

- [DATA_NOTES.md](DATA_NOTES.md): what the real files hold
- [DECISIONS.md](DECISIONS.md): each design choice and the reason
- [AI_LOG.md](AI_LOG.md): what AI did and what it got wrong

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. The data is not in this repository.

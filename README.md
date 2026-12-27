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

This takes about 30 seconds on a laptop. It cleans the files, builds the private store, answers the research question, and answers it again with a second, separate program. It stops with an error if any row is unaccounted for or if the two answers differ.

Any folder with the same four files works. Extra columns are ignored.

| Result in `output/` | Holds | For |
|---|---|---|
| `clean.duckdb` | the private store | the API |
| `report.md` | rows read, kept and removed, and what every rule did | the data owner |
| `removed_rows.csv` | file, row number and reason for each removed row, never the bad value | the data owner |
| `drug_names.csv` | each full drug name and its ingredients | the data owner |
| `results.json` | the answer and the report, with counts of 1 to 9 hidden | the page |

## Other commands

| Command (after `.venv\Scripts\python`) | What it does |
|---|---|
| `check_answer.py --data "..."` | answers the question again with plain Python only |
| `run.py --data "..." --no-date-shift` | keeps real dates, to show the answer doesn't change |
| `demo_bad_inputs.py --data "..."` | adds bad rows to a copy of some patients and shows what happens |
| `ask.py questions\metformin_hba1c.json` | asks one question from a file |
| `api.py` | starts the API and the page at http://127.0.0.1:8000 |
| `-m pytest` | runs the tests |
| `-m pytest --data "..."` | also searches the real output for names, IDs, addresses and birth dates |
| `tests\break_rules.py` | breaks each rule on purpose and checks that a test notices |

Stop the API with Ctrl+C. After a new run, start it again so that it reads the new store.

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
   |  query.py       counts only, refuses small groups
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

**The attack.** "Patients on metformin: 57." "Patients on metformin who were 19 or over: 56." Neither count is small, but subtracting them shows that exactly one patient was under 19.

**Why the under-10 rule doesn't stop it.** The rule looks at one count at a time, and both counts are well above 10.

**What we built.** The API remembers every group it has counted, including the steps it shows. It refuses a question whose group differs from an earlier one by 1 to 9 patients. The total number of patients counts as an earlier group too. Every refusal uses the same message, so it doesn't say which rule was broken.

**What it still misses.**

- Three or more questions combined. For example, all patients minus the women minus the men gives the number with no recorded gender.
- Two people who compare notes, or who use separate servers. The memory belongs to one running server, and a restart clears it.
- A refusal is itself a small hint. Moving a limit one step at a time shows where the refusals begin.
- It also refuses some harmless questions, because it can't tell them apart from an attack.

**What a real system would add.** Sign-in, one shared question history that survives restarts, a limit on questions per project, fixed age bands and lab limits instead of any number, small random noise on counts, and a person who reviews unusual patterns.

`ask.py` and `run.py` are tools for the data owner, who already holds the raw files. They apply the under-10 rule but keep no history between runs.

## More

- [DATA_NOTES.md](DATA_NOTES.md): what the real files hold
- [DECISIONS.md](DECISIONS.md): each design choice and the reason
- [AI_LOG.md](AI_LOG.md): what AI did and what it got wrong

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. The data is not in this repository.

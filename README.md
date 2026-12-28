# Mini Clinical Data Platform

Hospitals have data that could answer important questions. But that data is about real people, so they can't just hand it out.

This project sits in between. It cleans the patient records, hides who the patients are, and lets a researcher ask questions. The researcher gets a number. They never see a patient.

The question we were given:

> How many adults with type 2 diabetes had an HbA1c above 5.7% after they first took metformin?

**The answer is 66 patients.** HbA1c is a blood test that shows the average blood sugar of the last few months. Two separate programs count it in different ways, and both say 66.

## Run it

You need Python 3.11 or 3.12, and the folder with the four CSV files. This one command does everything:

```powershell
python start.py --data "C:\path\to\your\folder"
```

It will:

1. install what it needs, inside this folder only
2. clean the data and hide the patients
3. answer the question above
4. add wrong rows to a copy on purpose, and show that each one is caught
5. attack its own answers 1,200 times, to see if a small group leaks out
6. open a page in your browser, where you can ask your own questions

You can type questions in the terminal too, such as `women with high blood pressure on lisinopril`. Type `stop` when you are done.

The first run took us two and a half minutes, and nine minutes on the same laptop while a video editor was open. Only the first run needs internet.

Any folder with the same four files works: `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`. Nothing is uploaded. We tested this command on Windows 11 only. On Linux or a Mac, write `python3` instead of `python`.

## How it works

<img src="architecture.svg" alt="Four CSV files are read, cleaned and hidden into a clean store. A researcher's question is counted in that store, checked by the privacy guard, and answered with a number." width="100%">

The top half stays with the hospital. The bottom half is all a researcher can reach.

## Cleaning the data

- **A bad row is never fixed by guessing.** It is removed, and we write down why. The date 03/04/2019 could be March or April, so that row goes out.
- **No row gets lost.** Rows read must equal rows kept plus rows removed, or the run stops.
- **In the given data, 1,249 of 1,891,032 rows were removed.** All of them were exact copies of another row.
- **Brand names become the medicine inside.** Glucophage is metformin, so both count as metformin. We look the names up in RxNorm, the official US list.
- **One unit for each lab test.** An HbA1c of 48 mmol/mol is turned into %. But a "48 %" is removed, because the unit is almost surely wrong.

## Protecting the patients

- **Names, addresses and ID numbers are thrown away.** Each patient gets a made-up ID instead.
- **Dates are moved.** All dates of one patient move by the same number of days, so "after metformin" is still true.
- **Groups under 10 are refused.** If only a few people match, the number itself could point at someone.
- **Subtraction is refused too.** Here is a made-up example. You ask for women and get 50. You ask for men and get 60. Then you ask for everyone over 18 and get 108. Now you know that 2 people are 18 or younger. So we remember every answer, and refuse the one that would give a small group away.

We attacked our own answers 1,200 times to see which rule holds:

| Rule | Attacks that worked |
|---|---|
| Refuse groups under 10 | 465 |
| Also refuse a number close to an earlier one | 7 |
| Also check all the answers together | 0 |

## What it can't do

- There is no login. Everyone who uses the page shares one question history.
- Very long attacks can still get through. In 40 long attacks of 100 questions each, one small group leaked.
- The clean data must stay with the hospital. If someone stole it and already knew a lot about a patient, they could often find that patient's row.
- It can't read "or" and "not" in a question. It says so, and doesn't guess.

## More details

Open only what you need.

<details>
<summary><b>Every cleaning rule, and how many rows it touched</b></summary>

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

</details>

<details>
<summary><b>How medicine names are read</b></summary>

`rules/rxnorm_names.csv` holds 20,523 ingredient and brand names from RxNorm, the official US list of medicines. We take out the strengths, look the name up, and drop the last word until it is found. If nothing is found, we start one word later, for names such as "Tab Metformin": "metformin hydrochloride extended release oral tablet" ends at "metformin", and "glucophage oral tablet" at the brand Glucophage, which is metformin. `rules/our_drug_names.csv` holds eight names that need our own rule, such as paracetamol, which the US list calls acetaminophen.

**If your folder has a name we don't know,** such as a spelling mistake or a brand sold only outside the US, we use the drug's code. `rules/rxnorm_codes.csv` holds the official name behind 28,162 codes. The name goes first, because one code in the given data belongs to another drug.

If the code is unknown too, we keep the name as written and don't guess. A count can then be too low, so the run prints `CHECK THIS` with the number of rows, and the page shows a warning beside the answer. Look for NOT FOUND in `drug_names.csv`, add a line such as `glycomet,metformin` to `rules/our_drug_names.csv`, and run again.

We tried both on copies of the given data. With a spelling mistake in 123,766 of the 371,210 medication rows the answer stayed 66. With the name and the code broken for 43 metformin patients it was 56, with the warning. The given data itself has no unknown names.

We checked the result against RxNorm's own answer for each drug code. Of the 164 names in the given data, 161 match. Two are insulins, which we group on purpose. In the third, the name says captopril and the code means another drug, and we go by the name. Of 300 random US medicines, 290 match. The rest are mostly vaccines and acids with a second name. Brands sold only outside the US, such as Crocin, are not in the list.

</details>

<details>
<summary><b>What happened to every column</b></summary>

| File | Replaced or changed | Kept | Dropped |
|---|---|---|---|
| patients | Id (made-up ID), BIRTHDATE (age at each event) | GENDER | DEATHDATE, SSN, DRIVERS, PASSPORT, PREFIX, FIRST, LAST, SUFFIX, MAIDEN, MARITAL, RACE, ETHNICITY, BIRTHPLACE, ADDRESS, CITY, STATE, COUNTY, ZIP, LAT, LON, HEALTHCARE_EXPENSES, HEALTHCARE_COVERAGE |
| conditions | PATIENT (made-up ID), START and STOP (shifted), DESCRIPTION (one name per code, only when 10 or more patients share the code) | CODE | ENCOUNTER |
| medications | PATIENT (made-up ID), START and STOP (shifted dates), DESCRIPTION (ingredients) | | PAYER, ENCOUNTER, CODE, BASE_COST, PAYER_COVERAGE, DISPENSES, TOTALCOST, REASONCODE, REASONDESCRIPTION |
| observations | PATIENT (made-up ID), DATE (shifted), VALUE (number in one unit, or text shared by 10 or more patients), UNITS (one per test), DESCRIPTION (one name per code, as above) | CODE | ENCOUNTER, TYPE |

The made-up ID stands in for the name, address, SSN, licence, passport and patient ID together. It is made with HMAC-SHA256 and a secret key. The key is created on the first run in `secret/key.txt`, which git ignores, or read from the environment variable `CLINICAL_SECRET_KEY`. Keep the file: another key gives other IDs.

**Raw rows on the disk.** While a run is busy, a temporary folder named `clinical-raw-rows-...` holds the raw rows. It is deleted when the run ends, also after an error. If the program is killed, for example by closing its window, it can't do that. Then the next run that starts at least an hour later deletes the folder.

</details>

<details>
<summary><b>How the subtraction check works, and what it misses</b></summary>

The API remembers every group it has counted, including the steps it shows, and checks a new count in two ways (`pipeline/guard.py`):

1. It tries every way to add and subtract up to four counts, the new one included. If one leaves 1 to 9 patients, the new count is refused.
2. For longer sums there are too many to try. So it treats all the counts as equations and solves them together, like school algebra. If a new count would leave a solved equation about 1 to 9 patients, it is refused.

The total number of patients counts as an earlier group too. Every refusal uses the same message. The history is shared by everyone who uses the server, and it survives a restart. Choosing the same patients again on the page doesn't clear it. A folder with none of the same patients starts a new one.

`tests/long_sessions.py` is harsher than the 1,200 attacks above. It asks 100 hostile questions in a row, lab limits included. Then a separate search tries every way to add and subtract up to four of the counts shown. In 36 such sessions (first seeds 0, 1000 and 2000), the under-10 rule alone gave away 6,076 small groups. Our protection gave away none.

What it still misses:

- Some sums of more than four counts. A second attacker, not in this repository, used every count of a session at once. It got one small group in 40 sessions of 100 hostile questions.
- What two equal counts say. Here 215 patients took metformin, and the same 215 have diabetes. So anyone known to take metformin is known to have diabetes. No small group is needed for that.
- Two servers with separate histories, or one count before and one after the data changes.
- A refusal is itself a small hint that something small is near.
- It also refuses some harmless questions, because it can't tell them apart from an attack. In 10 trial sessions of ordinary questions, the version before this one refused 4% of the groups of 10 or more. In 60 hostile sessions both versions showed almost the same number of counts (8,818 and 8,814).

</details>

<details>
<summary><b>Asking from another program</b></summary>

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

`POST /understand` turns typed words into these fields. No AI is used, and the typed sentence is not saved. The page at http://127.0.0.1:8000/docs has a form for trying it.

</details>

<details>
<summary><b>The files it makes, and the tests</b></summary>

| Result in `output/` | Holds | For |
|---|---|---|
| `clean.duckdb` | the private store | the API |
| `report.md` | rows read, kept and removed, and what every rule did | the data owner |
| `removed_rows.csv` | file, row number and reason for each removed row, never the bad value | the data owner |
| `drug_names.csv` | each full drug name and code, its ingredients, and whether the name or the code gave them | the data owner |
| `results.json` | the answer and the report, with counts of 1 to 9 hidden | the page |
| `bad_inputs.json`, `attack.json` | results of the bad inputs and the attacks | the page |
| `questions_answered.jsonl` | the questions the API has answered, never the counts | the API |

`start.py` is all you need. After it has run once, you can also start one part alone. To clear the question history, delete `output\questions_answered.jsonl`.

| Part | Command |
|---|---|
| only the pipeline | `.venv\Scripts\python run.py --data "C:\path\to\your\folder"` |
| only the page | `.venv\Scripts\python api.py` |
| the tests | `.venv\Scripts\python -m pytest` |

</details>

## Sources

Data: Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic, and the data is not in this repository. [DATA_NOTES.md](DATA_NOTES.md) says what we found in the files.

This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services. NLM is not responsible for the product and does not endorse or recommend this or any other product. The names are from RxNorm, version of 7 December 2026.

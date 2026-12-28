# Data notes

What the four real files hold. Measured on 27 December 2026 with:

```
python profile_data.py --data "path\to\coherent-clinical-data-csv"
```

Row counts, column widths, blanks, date formats and exact repeats were also counted a second way, with plain Python and the `csv` module. Both ways agree. Counts from 1 to 9 are written as "fewer than 10".

## 1. Rows and columns

| File | Rows | Same as the brief | Columns |
|---|---|---|---|
| patients.csv | 3,539 | yes | Id, BIRTHDATE, DEATHDATE, SSN, DRIVERS, PASSPORT, PREFIX, FIRST, LAST, SUFFIX, MAIDEN, MARITAL, RACE, ETHNICITY, GENDER, BIRTHPLACE, ADDRESS, CITY, STATE, COUNTY, ZIP, LAT, LON, HEALTHCARE_EXPENSES, HEALTHCARE_COVERAGE |
| conditions.csv | 35,874 | yes | START, STOP, PATIENT, ENCOUNTER, CODE, DESCRIPTION |
| medications.csv | 371,210 | yes | START, STOP, PATIENT, PAYER, ENCOUNTER, CODE, DESCRIPTION, BASE_COST, PAYER_COVERAGE, DISPENSES, TOTALCOST, REASONCODE, REASONDESCRIPTION |
| observations.csv | 1,480,409 | yes | DATE, PATIENT, ENCOUNTER, CODE, DESCRIPTION, VALUE, UNITS, TYPE |

Every line has the right number of columns. No value has spaces around it.

**So the pipeline will** read every column as text and stop with a clear message if a needed column is missing.

## 2. Date formats

| Column | Format | Values that don't fit | Years |
|---|---|---|---|
| patients BIRTHDATE | 2000-12-31 | 0 | 1911 to 2003 |
| patients DEATHDATE | 2000-12-31 | 0 | 1916 to 2021 |
| conditions START, STOP | 2000-12-31 | 0 | 1912 to 2021 |
| medications START, STOP | 2000-12-31T23:59:59Z | 0 | 1912 to 2021 |
| observations DATE | 2000-12-31T23:59:59Z | 0 | 1911 to 2021 |

**So the pipeline will** keep the first 10 characters of a timestamp, and accept only these two formats.

## 3. Blanks

| Column | Blank rows | Meaning |
|---|---|---|
| patients DEATHDATE | 2,000 | no death recorded |
| patients ZIP | 1,660 | not recorded |
| patients MARITAL | 292 | not recorded |
| patients MAIDEN, SUFFIX | 2,424 and 3,477 | the person has none |
| patients PASSPORT, PREFIX, DRIVERS | 104, 60 and 55 | the person has none |
| conditions STOP | 22,007 | still active |
| medications STOP | 11,819 | still active |
| medications REASONCODE, REASONDESCRIPTION | 83,270 each | no reason recorded |
| observations ENCOUNTER | 69,531 | not tied to a visit |
| observations UNITS | 51,831 | all are text results, which need no unit |

All other columns have no blanks. That includes every patient ID, code, start date, birth date and result.

**So the pipeline will** keep a blank STOP as active, and ask for a unit only on numeric results.

## 4. Repeated rows

| File | Exact repeats | Groups sharing patient, date and code but differing elsewhere | Rows in those groups |
|---|---|---|---|
| patients.csv | 0 | not checked | not checked |
| conditions.csv | 0 | 0 | 0 |
| medications.csv | 0 | 8,456 | 17,005 |
| observations.csv | 1,249 | 9,173 | 19,638 |

- 1,239 of the 1,249 repeats are seven blood chemistry tests with 177 repeats each. That looks like whole test panels exported twice.
- In all 8,456 medication groups the STOP differs.
- In 8,840 of the 9,173 observation groups the value differs. 18 of the groups are HbA1c.

**So the pipeline will** remove the 1,249 exact repeats and keep the others.

## 5. Patient IDs

- Patient IDs used twice in patients.csv: 0.
- Rows that point to an unknown patient: 0 in all three files.
- People with the same first name, last name and birth date under two IDs: 0. Fewer than 10 SSNs are shared, by people whose name or birth date differs, so they are treated as different people.
- Patients with at least one row: 3,535 in conditions, 3,447 in medications, 3,539 in observations.

**So the pipeline will** use the patient ID, never the SSN, to tell people apart.

## 6. Drug names

- One name contains "metformin": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", 28,065 rows, 215 patients. No combination drug contains it.
- There are 164 distinct names and 161 codes. Three drugs differ only in upper and lower case, for example "PACLitaxel" and "Paclitaxel".
- Combination drugs do exist, mostly written with " / " between ingredients. One is written "Acetaminophen/Hydrocodone", with no spaces.
- Some names give only a brand: Camila, Errin, Estrostep Fe, Jolivette, Kyleena, Levora, Liletta, Mirena, Natazia, Norinyl, NuvaRing, Ortho Tri-Cyclen, Seasonique, Trinessa, Verzenio, Yaz.
- Some have extra text: "NDA020503 200 ACTUAT Albuterol ...", "Carbamazepine[Tegretol]", "Pulmozyme (Dornase Alfa)".

- One name and its code disagree. "Captopril 25 MG Oral Tablet" (175 rows) has code 833036, which RxNorm gives to acetaminophen with hydrocodone. We go by the name, and no question uses a drug code.

**So the pipeline will** ignore case, split on "/", strip strengths, and look each name up in the official US list of medicines.

## 7. HbA1c (4548-4)

- 31,234 rows from 1,786 patients. The only unit is %. Blank: 0. Not a number: 0.
- Lowest 2.3, highest 9.6. No value is outside 2 to 25.
- 168 rows are exactly 5.7, so "above" and "at or above" are different questions here.
- For metformin patients: 38 rows before the first metformin date, 17 on the same day, 9,563 after. None of the 17 has a later clock time than the metformin.

**So the pipeline will** compare calendar dates with "later than", and values with "greater than".

## 8. Lab codes with more than one unit

| Code | Test | Unit | Rows | Lowest | Middle | Highest |
|---|---|---|---|---|---|---|
| 10834-0 | Globulin | g/L | 12,773 | 2.0 | 2.7 | 3.5 |
| 10834-0 | Globulin | g/dL | 10 | 2.4 | 3.3 | 4.0 |
| 33914-3 | Kidney filtration rate (eGFR) | mL/min/{1.73_m2} | 17,164 | 1.0 | 25.3 | 161.0 |
| 33914-3 | Kidney filtration rate (eGFR) | mL/min | 14,640 | 4.0 | 71.0 | 160.5 |
| 1742-6 | ALT | U/L | 14,574 | 0.0 | 37.9 | 60.0 |
| 1742-6 | ALT | [iU]/L | 10 | 104.6 | 144.05 | 199.4 |
| 1920-8 | AST | U/L | 14,574 | 0.0 | 22.7 | 40.0 |
| 1920-8 | AST | [iU]/L | 10 | 100.3 | 125.9 | 194.7 |
| 6768-6 | Alkaline phosphatase | U/L | 14,574 | 20.0 | 80.0 | 140.0 |
| 6768-6 | Alkaline phosphatase | [iU]/L | 10 | 32.4 | 71.0 | 104.6 |

- **Globulin is labelled wrongly.** A normal globulin is about 2 to 3.5 g/dL, which is 20 to 35 g/L. The 12,773 "g/L" rows run from 2.0 to 3.5, so they are g/dL values with the wrong label. Converting them would make them ten times too small.
- U/L and [iU]/L are two spellings of one unit.
- Both eGFR labels carry a code that is defined per 1.73 m2, and one row name says so too. The number needs no change. The middles differ, probably because the two exports cover different patients. That was not checked.

**So the pipeline will** relabel these five codes and change no number in them.

## 9. Numbers and text

- The TYPE column says which is which, and it is always right: 1,372,101 "numeric" rows all hold numbers and all have a unit. 108,308 "text" rows never hold a plain number.
- No code has both types. 117 codes are numeric and 38 are text.
- Text results are mostly short answers that many patients share. One is not: code 29303009 (ECG) has 2,144 rows, each different, up to 25,620 characters long.

**So the pipeline will** test for "is it a number" and "has it a unit" only where TYPE is numeric, and hide text that fewer than 10 patients share. That hides every ECG text.

## 10. Impossible events

| Check | conditions | medications | observations |
|---|---|---|---|
| Before birth | 0 | 0 | 0 |
| In the future | 0 | 0 | 0 |
| After death | 0 | 141 | 2,081 |
| More than one day after death | 0 | 0 | 1,954 |
| STOP before START | 0 | 70 | no STOP column |

- After death: 1,502 of the 2,081 observation rows are "Cause of Death", which is written on the certificate later. Another 525 are the yearly scores QALY, DALY and QOLS.
- STOP before START: 33 patients, 11 drugs, 2 to 6 days early. None is metformin.
- Last event: 24 July 2021.

**So the pipeline will** keep rows after death, and blank the 70 bad STOP dates while keeping their rows.

## Other facts the question depends on

- Code 44054006 is named "Diabetes": 382 rows, 382 patients. Other names mention type 2 diabetes, such as "Neuropathy due to type 2 diabetes mellitus". The brief names one code, so only that code counts.
- No patient was under 18 at the first metformin date, and none was 90 or over.

## What this means for testing

On the real files only one removal rule fires: 1,249 exact repeats. Every other removal rule touches 0 rows. The real data therefore can't show that those rules work. Only the tests and `demo_bad_inputs.py` can.

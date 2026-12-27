# Scoring checklist

The five headings and their points come from the brief. The brief doesn't say how points split inside a heading. Tick a line only after running something that proves it, and write the proof next to it (a test name, a command or a file).

## Data correctness: 25 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | All four files load into one store | |
| [ ] | Rows read match the brief: 3,539 / 35,874 / 371,210 / 1,480,409 (real folder only) | Files checked: `profile_data.py` and a separate `csv` count both match. Tick when the pipeline reports the same |
| [ ] | Rows read = rows kept + rows removed, for each file | |
| [ ] | Every removed row is logged with a reason | |
| [ ] | The report shows how many rows each rule affected | |
| [ ] | Every record belongs to a known patient | |
| [ ] | One date format everywhere, calendar dates as written | |
| [ ] | Generic drug names, and the full mapping checked by eye | |
| [ ] | One unit per lab test | |
| [ ] | Repeated rows and blanks handled, each with a reason | |
| [ ] | HbA1c on the first metformin day does not count, the next day does | |
| [ ] | HbA1c of exactly 5.7 does not count | |
| [ ] | Age is taken on the first metformin date; an 18th birthday on that day counts | |
| [ ] | A diagnosis from any date counts | |
| [ ] | Each patient counts once | |
| [ ] | The second method gives the same number on the real data | |

## Privacy and safety: 25 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | Names, addresses and all ID numbers are replaced by stable made-up IDs | |
| [ ] | The README lists every source column and what happened to it | |
| [ ] | The same key gives the same IDs; another key gives different ones | |
| [ ] | A test searches every output for real names, IDs, addresses and birth dates | |
| [ ] | The secret key is not in the code, the output or git history | |
| [ ] | Counts under 10 are refused, and zero gets the same message | |
| [ ] | The API can't return a record or accept a patient ID | |
| [ ] | The count after each condition follows the under-10 rule too | |
| [ ] | Written answer on several queries that together reveal one person | |
| [ ] | At least three bad inputs of our own, with the response to each shown | |
| [ ] | Bad inputs cover: wrong unit, impossible date, unknown patient, single-person query | |

## Code quality: 20 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | One command runs everything, with the data folder as an option | |
| [ ] | It runs on another folder with the same layout and different patients | |
| [ ] | No patient IDs, answers or paths in the code | |
| [ ] | A fresh copy works by following the README only | |
| [ ] | Small files, plain names, no dead code | |
| [ ] | Every data rule has a test, and each test was seen to fail when its rule was broken | |
| [ ] | A missing file or column gives a clear message | |
| [ ] | I can explain every file without notes | |

## Original thinking: 15 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | Each design choice has a reason in `DECISIONS.md` | |
| [ ] | Ages are worked out before dates shift, with the leap-day example | |
| [ ] | The count after each condition shows the working without showing a patient | |
| [ ] | Bonus: date shifting, same answer with and without | |
| [ ] | Bonus: one feature of our own, and I can say where the idea came from | |

## Demo and explanation: 15 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | The demo answers the research question | |
| [ ] | The demo shows the bad input tests | |
| [ ] | The one page covers the design, its limits, what was left out and why | |
| [ ] | The AI log says what AI was used for, what it got wrong, and what I changed or rejected | |
| [ ] | The one page fits on one page, in my own words | |

## Points that are easy to lose

| Done | Rule from the brief |
|---|---|
| [ ] | The data is not in the submission |
| [ ] | No passwords or API keys in the submission |
| [ ] | Only the given data, or test data made from it |
| [ ] | Submitted before 7:00 PM on 28 December |

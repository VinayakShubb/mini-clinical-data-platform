# Scoring checklist

The five headings and their points come from the brief. The brief doesn't say how points split inside a heading. Tick a line only after running something that proves it, and write the proof next to it (a test name, a command or a file).

## Data correctness: 25 points

| Done | What must be true | Proof |
|---|---|---|
| [x] | All four files load into one store | `run.py`: patients, conditions, medications and observations in `output/clean.duckdb` |
| [x] | Rows read match the brief: 3,539 / 35,874 / 371,210 / 1,480,409 (real folder only) | `run.py` on the real folder prints all four numbers. `profile_data.py` and a separate `csv` count agree |
| [x] | Rows read = rows kept + rows removed, for each file | `check_totals` stops the run otherwise. `test_the_run_stops_when_rows_go_missing`, and 30 random folders in `test_random_data.py` |
| [x] | Every removed row is logged with a reason | `output/removed_rows.csv` has 1,249 rows on the real data. `test_every_removed_row_is_logged_once_with_its_row_number` |
| [x] | The report shows how many rows each rule affected | `output/report.md`: 48 rules, including those with 0 rows |
| [x] | Every record belongs to a known patient | Real data: 0 unknown. `test_a_record_of_an_unknown_patient_is_removed` |
| [x] | One date format everywhere, calendar dates as written | Date columns in the store have type DATE. `test_a_timestamp_keeps_the_calendar_date_as_written` |
| [ ] | Generic drug names, and the full mapping checked by eye | AI read all 164 mappings. **You still need to read `output/drug_names.csv`** |
| [x] | One unit per lab test | Checked on the real data: 0 codes with more than one unit. `test_clean.py` unit tests |
| [x] | Repeated rows and blanks handled, each with a reason | 1,249 repeats removed. One test per blank column in `test_clean.py` |
| [x] | HbA1c on the first metformin day does not count, the next day does | `test_only_a_test_on_a_later_day_than_the_first_metformin_counts` |
| [x] | HbA1c of exactly 5.7 does not count | `test_hba1c_must_be_strictly_above_the_limit` |
| [x] | Age is taken on the first metformin date; an 18th birthday on that day counts | `test_age_is_18_or_over_on_the_first_metformin_date`, `test_age_at_a_later_prescription_does_not_count` |
| [x] | A diagnosis from any date counts | `test_a_diagnosis_from_any_date_counts` |
| [x] | Each patient counts once | `test_a_patient_with_many_matching_rows_counts_once` |
| [x] | The second method gives the same number on the real data | `run.py` ends with "The second method (check_answer.py) gives the same answer" |

## Privacy and safety: 25 points

| Done | What must be true | Proof |
|---|---|---|
| [x] | Names, addresses and all ID numbers are replaced by stable made-up IDs | `test_ids_are_stable_for_one_key_and_different_for_another`, `test_the_store_holds_only_the_allowed_columns` |
| [x] | The README lists every source column and what happened to it | README, "What happened to every source column" |
| [x] | The same key gives the same IDs; another key gives different ones | Real data: 3,539 of 3,539 IDs equal with one key, 0 equal with another |
| [x] | A test searches every output for real names, IDs, addresses and birth dates | `pytest --data` on the real folder: 0 found, and the same search finds every value in the raw file |
| [ ] | The secret key is not in the code, the output or git history | Checked before submitting, on the final commit |
| [x] | Counts under 10 are refused, and zero gets the same message | `test_fewer_than_10_patients_are_refused_with_one_message`, `test_an_unknown_drug_looks_the_same_as_a_rare_one` |
| [x] | The API can't return a record or accept a patient ID | `test_no_address_returns_rows_or_ids`, `test_a_question_with_wrong_fields_is_rejected` |
| [x] | The count after each condition follows the under-10 rule too | `test_a_step_close_to_the_answer_is_hidden`. `tests/long_sessions.py`: 36 hostile sessions on the real data, 0 small groups found |
| [x] | Written answer on several queries that together reveal one person | README, "Several questions that together reveal one person". Also built and measured: `attack.py`, 0 of 1,200 attacks won |
| [x] | At least three bad inputs of our own, with the response to each shown | `demo_bad_inputs.py` on the real data: 11 of 11 caught, same answer on both copies |
| [x] | Bad inputs cover: wrong unit, impossible date, unknown patient, single-person query | `demo_bad_inputs.py`: all four are in the list |

## Code quality: 20 points

| Done | What must be true | Proof |
|---|---|---|
| [x] | One command runs everything, with the data folder as an option | `run.py --data`, under a minute |
| [x] | It runs on another folder with the same layout and different patients | Half of the real patients, chosen with the button on the page: 39, the same as `check_answer.py`. `demo_bad_inputs.py` runs it on 160 copied patients. `test_random_data.py` runs it on 30 random folders |
| [ ] | No patient IDs, answers or paths in the code | Checked before submitting, on the final commit |
| [x] | A fresh copy works by following the README only | Clean clone, new environment and new key on 27 December, with `attack.py`: same answer, demo, attacks and tests pass. Repeat on the final commit |
| [ ] | Small files, plain names, no dead code | For the strict review |
| [x] | Every data rule has a test, and each test was seen to fail when its rule was broken | `tests/break_rules.py`: 70 of 70 broken rules noticed |
| [x] | A missing file or column gives a clear message | `test_a_missing_file_is_named`, `test_a_missing_column_is_named` |
| [ ] | I can explain every file without notes | Yours to do |

## Original thinking: 15 points

| Done | What must be true | Proof |
|---|---|---|
| [x] | Each design choice has a reason in `DECISIONS.md` | `DECISIONS.md`, 37 entries |
| [x] | Ages are worked out before dates shift, with the leap-day example | `test_age_is_worked_out_before_dates_are_shifted` uses the leap-day example |
| [x] | The count after each condition shows the working without showing a patient | Printed by `run.py` and shown on the page |
| [x] | Bonus: date shifting, same answer with and without | Real data: same answer from `run.py` with and without `--no-date-shift` |
| [ ] | Bonus: one feature of our own, and I can say where the idea came from | Attacking our own counts: `attack.py`, `pipeline/guard.py`. **The idea came from AI, so say that, and say in your own words why it matters** |

## Demo and explanation: 15 points

| Done | What must be true | Proof |
|---|---|---|
| [ ] | The demo answers the research question | |
| [ ] | The demo shows the bad input tests | |
| [ ] | The one page covers the design, its limits, what was left out and why | Draft in `ONE_PAGE.md` |
| [ ] | The AI log says what AI was used for, what it got wrong, and what I changed or rejected | `AI_LOG.md` is kept up to date. **Add what you changed or rejected yourself** |
| [ ] | The one page fits on one page, in my own words | Draft is 591 words. **Rewrite it in your own words** |

## Points that are easy to lose

| Done | Rule from the brief |
|---|---|
| [ ] | The data is not in the submission |
| [ ] | No passwords or API keys in the submission |
| [ ] | Only the given data, or test data made from it |
| [ ] | Submitted before 7:00 PM on 28 December |

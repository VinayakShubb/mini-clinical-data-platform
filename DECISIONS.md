# Decisions

Each entry says what was chosen, what was turned down, and the count behind it.

## Amendments to PROJECT.md, given by the project owner on 27 December 2026

These win over PROJECT.md where they differ.

1. Files in `questions/` follow section 6 of PROJECT.md exactly. `metformin_hba1c.json` is written and shown before checkpoint 5.
2. `demo_bad_inputs.py` copies whole patients: all their rows in all four files. Otherwise the copy would hold accidental "unknown patient" rows.
3. The row counts in SCORING.md apply only to the real folder. Any other folder needs only rows read = rows kept + rows removed. The numbers never go into code, tests or config.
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

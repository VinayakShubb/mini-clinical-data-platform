# Mini Clinical Data Platform: the design on one page

**Result.** 66 patients aged 18 or over with type 2 diabetes had an HbA1c above 5.7 % after their first metformin date. The steps are 382 with diabetes, 215 of them on metformin, 215 adults, 66 with such a test. A second program that shares no code gives the same number, and so does a run without date shifting.

**Design.** One command reads four CSV files into a temporary database, gives every bad row one reason, writes a private store, and answers. SQL cleans the tables and Python does the rest. DuckDB needs no server and stays under 2 GB of memory. A new question is a small JSON file, not new code.

**What the data taught us.** The files are cleaner than we expected: 1,249 repeated rows were removed out of 1,891,032, and nothing else. So the real data can't prove the other rules. 178 tests do, and a script breaks 53 rules one at a time to check that a test notices each. The most useful finding was 12,773 globulin results labelled g/L whose values only make sense in g/dL. We correct the label and keep the number.

**Privacy.** Made-up IDs need a secret key. Names, addresses and birth dates never reach the store. Each patient's dates move by a secret 1 to 180 days, and ages are worked out before that, because a leap day can turn 18 into 17. Rare free text is hidden. Counts under 10 are refused, zero included.

**Our own feature.** Two allowed counts can be subtracted to expose one person. The API remembers each group it has shown and refuses one that differs by 1 to 9 patients. The count after each condition follows the same rule. The idea came from asking what someone could learn from two answers that are both allowed.

**Limits.** Three or more combined questions can still get through. So can two people comparing notes, or a server restart. A refusal is a small hint. The brand names we know are the ones in this data, so a new brand with no ingredient in its name would be missed. There is no sign-in.

**Left out, and why.** Docker, a cloud database, a scheduler and machine learning: one command on one laptop doesn't need them. Sign-in and noise on counts: a real system needs both, but they would hide the parts being judged.

**AI log.** An AI coding assistant wrote the code, tests and documents. The project owner set the rules, the order of the cleaning steps and the privacy limits. AI got these wrong, among others:

- A missing birth date became age 90, so the patient counted as an adult. Comparing both methods on the same test found it.
- The search for leaked names skipped names with an apostrophe. A check against the raw file found it.
- The first random-data test had almost no matching patients, so it proved little.
- The original plan would have deleted 108,308 good text results. Profiling the data first showed it.

The full list is in AI_LOG.md.

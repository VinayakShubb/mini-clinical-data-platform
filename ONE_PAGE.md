# Mini Clinical Data Platform: the design on one page

**Result.** 66 patients aged 18 or over with type 2 diabetes had an HbA1c above 5.7 % after their first metformin date. The steps are 382 with diabetes, 215 of them on metformin, 215 adults, 66 with such a test. A second program that shares no code gives the same number, and so does a run without date shifting.

**Design.** One command, or a button on the page, takes any folder. It reads four CSV files into a temporary database, gives every bad row one reason, writes a private store, and answers. SQL cleans the tables and Python does the rest. DuckDB needs no server and stays under 2 GB of memory. A new question is a small JSON file or a typed sentence, not new code. The page shows each step while it runs. It reads a typed sentence without AI, shows how it read it, and stops at any word it doesn't know. Drug names are looked up in RxNorm, the official US list, saved as a file: 161 of the 164 names match its own answer, and the other three are explained in the README. If a name is misspelled, the drug's code decides, and if that fails too, the run warns.

**What the data taught us.** The files are cleaner than we expected: 1,249 repeated rows were removed out of 1,891,032, and nothing else. So the real data can't prove the other rules. 365 tests do, and a script breaks 96 rules one at a time to check that a test notices each. The most useful finding was 12,773 globulin results labelled g/L whose values only make sense in g/dL. We correct the label and keep the number. The answer stayed the same when we shuffled every row, replaced every ID, or doubled all four files.

**Privacy.** Made-up IDs need a secret key. Names, addresses and birth dates never reach the store. Each patient's dates move by a secret 1 to 180 days, and ages are worked out before that, because a leap day can turn 18 into 17. Rare free text is hidden. Counts under 10 are refused, zero included.

**Our own feature: we attacked ourselves.** Allowed counts can be added and subtracted until a few patients are left. `attack.py` tries this 1,200 times. The usual under-10 rule lost 465 attacks. Our first version, which compared two counts at a time, lost 7. Our second treated every count as an equation and solved them together. It lost 0 of these, but a harsher attack with lab limits beat it. The API now also tries every sum of up to four counts. That harsher attack finds nothing, where the under-10 rule alone gives away 6,076 small groups.

**Limits.** A sum of more than four counts still got one small group through in 40 hostile sessions. A refusal is a small hint. If the clean store itself were stolen, gender and two diagnoses with ages would fit one patient only 74% of the time, so only counts leave the laptop. If a drug's name and code are both unknown, its count is too low, and the run says so. There is no sign-in.

**Left out, and why.** Docker, a cloud database, a scheduler and machine learning: one command on one laptop doesn't need them. Sign-in and noise on counts: a real system needs both, but they would hide the parts being judged.

**AI log.** An AI coding assistant wrote the plan, the code, the tests and the documents. The project owner set seven rules before the build, such as the order of the cleaning steps, and asked for harder testing, the folder button, typed questions, the official list of drug names and the design of the page. AI got these wrong, among others:

- Our first privacy protection could be beaten with four questions. Attacking it found that.
- A missing birth date became age 90, so the patient counted as an adult. Comparing both methods found it.
- Our own report hid a small number that could be worked out by subtraction.
- The original plan would have deleted 108,308 good text results. Profiling the data first showed it.

**Changed or rejected.** AI reading the typed questions: it can misread one and still sound sure. Noise on counts: the brief asks for an exact answer. Our first two privacy protections: we beat both. A brand list written by AI: the owner asked for an official one. The first page: the owner found it hard to follow.

The full list is in AI_LOG.md.

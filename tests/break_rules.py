"""Break each rule on purpose in a copy of the project, and check that a test notices.

Usage: python tests/break_rules.py
"""

import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT = Path(__file__).parent.parent
COPIES_AT_ONCE = 6

# What is broken, the file, the text to replace, the broken text, and the test file that must fail.
BREAKS = [
    ("wrong column count accepted", "pipeline/load.py", "len(values) == len(header)", "len(values) >= len(header)", "load"),
    ("row numbers start at 1", "pipeline/load.py", "start=2", "start=1", "load"),
    ("unclosed quote accepted", "pipeline/load.py", "strict=True", "strict=False", "load"),
    ("spaces kept", "pipeline/load.py", "value.strip()", "value", "load"),
    ("raw rows of a killed run kept", "pipeline/load.py", "time.time() - AN_HOUR", "0", "load"),
    ("raw rows of a busy run deleted", "pipeline/load.py", "time.time() - AN_HOUR", "time.time() + AN_HOUR", "load"),
    ("repeated events kept", "pipeline/clean.py", "WHEN copy_number > 1", "WHEN copy_number > 9", "clean"),
    ("repeated patients kept as repeats", "pipeline/clean.py", '"patients")} > 1', '"patients")} > 9', "clean"),
    ("blank patient ID kept", "pipeline/clean.py", "WHEN PATIENT IS NULL THEN 'blank patient ID'\n", "\n", "clean"),
    ("blank code kept", "pipeline/clean.py", "WHEN CODE IS NULL THEN 'blank code'\n", "\n", "clean"),
    ("blank start date not named", "pipeline/clean.py", "WHEN {date_column} IS NULL THEN 'blank start date'\n", "\n", "clean"),
    ("unknown patient kept", "pipeline/clean.py", "WHEN known_patients.Id IS NULL THEN 'unknown patient'\n", "\n", "clean"),
    ("patient ID used twice", "pipeline/clean.py", "PARTITION BY Id ORDER BY file_row) > 1", "PARTITION BY Id ORDER BY file_row) > 9", "clean"),
    ("impossible date kept", "pipeline/clean.py", "WHEN calendar_date({date_column}) IS NULL THEN 'impossible or unreadable date'\n", "\n", "clean"),
    ("other date formats accepted", "pipeline/clean.py", r"'\d{4}-\d{2}-\d{2}([T ].*)?'", "'.*'", "clean"),
    ("event before birth kept", "pipeline/clean.py", "< birth_date THEN", "< DATE '0001-01-01' THEN", "clean"),
    ("event on the birthday removed", "pipeline/clean.py", "< birth_date THEN", "<= birth_date THEN", "clean"),
    ("future event kept", "pipeline/clean.py", "> current_date THEN 'in", "> DATE '9999-01-01' THEN 'in", "clean"),
    ("future birth date used", "pipeline/clean.py", "calendar_date(BIRTHDATE) <= current_date", "true", "clean"),
    ("blank result kept", "pipeline/clean.py", "WHEN VALUE IS NULL THEN 'blank result'\n", "\n", "clean"),
    ("result that is not a number kept", "pipeline/clean.py", "WHEN raw_number IS NULL THEN 'result is not a number'\n", "\n", "clean"),
    ("blank unit kept", "pipeline/clean.py", "WHEN UNITS IS NULL THEN 'blank unit'\n", "\n", "clean"),
    ("unknown unit kept", "pipeline/clean.py", "WHEN clean_unit IS NULL THEN 'unknown unit'\n", "\n", "clean"),
    ("HbA1c of 48 % kept", "pipeline/clean.py", "BETWEEN 2 AND 25", "BETWEEN 2 AND 99", "clean"),
    ("text results need a unit", "pipeline/clean.py", "WHEN is_text THEN NULL\n", "\n", "clean"),
    ("rare unit wins", "pipeline/clean.py", "ORDER BY count(*) DESC", "ORDER BY count(*)", "clean"),
    ("two reasons swapped", "pipeline/clean.py", "WHEN reason IS NOT NULL THEN reason\n                WHEN VALUE IS NULL THEN 'blank result'", "WHEN VALUE IS NULL THEN 'blank result'\n                WHEN reason IS NOT NULL THEN reason", "clean"),
    ("mmol/mol not converted", "rules/lab_rules.csv", "mmol/mol,,,0.0915,2.15", "mmol/mol,,,1,0", "clean"),
    ("globulin divided by 10", "rules/lab_rules.csv", "g/L,,10,1,0", "g/L,,10,0.1,0", "clean"),
    ("combination drug not split", "pipeline/drug_names.py", 'without_strengths(drug_name).split("/")', "[without_strengths(drug_name)]", "drug_names"),
    ("our own names not used", "pipeline/drug_names.py", "return ingredients\n", "continue\n", "drug_names"),
    ("official names not used", "pipeline/drug_names.py", "if name in OFFICIAL_NAMES and", "if False and", "drug_names"),
    ("last words not dropped", "pipeline/drug_names.py", "range(len(words), first, -1)", "range(len(words), len(words) - 1, -1)", "drug_names"),
    ("salt taken for the medicine", "pipeline/drug_names.py", " and name not in EXTRA_WORDS:", ":", "drug_names"),
    ("letters of the maker kept", "pipeline/drug_names.py", 'name = MAKER_LETTERS.sub("", name)', "pass", "drug_names"),
    ("only the first word is tried", "pipeline/drug_names.py", "for first in range(len(words)):", "for first in range(1):", "drug_names"),
    ("code not used for an unknown name", "pipeline/drug_names.py", "if are_official(by_code):", "if False:", "drug_names"),
    ("code trusted more than the name", "pipeline/drug_names.py", "if are_official(by_name):", "if are_official(by_name) and code not in NAME_OF_CODE:", "drug_names"),
    ("blank drug name forgotten", "pipeline/clean.py", "WHERE CODE IS NOT NULL ORDER BY ALL", "WHERE DESCRIPTION IS NOT NULL ORDER BY ALL", "question"),
    ("unknown drug name not noticed", "pipeline/drug_names.py", "OFFICIAL_INGREDIENTS.issuperset(ingredients)", "True", "drug_names"),
    ("no warning about unknown drug names", "run.py", "    warn_about_unknown_drugs(rules)\n", "", "new_folder"),
    ("page not told about unknown drug names", "pipeline/report.py", "unknown_drug_rows(rules) > 0", "False", "new_folder"),
    ("brand with two meanings kept", "update_drug_names.py", "if len(found) == 1", "if found", "drug_names"),
    ("pills without medicine kept", "update_drug_names.py", ' if name != "inert ingredients"', "", "drug_names"),
    ("second method misses brands", "check_answer.py", 'if "metformin" in names[name]', 'if name == "metformin"', "question"),
    ("second method ignores the code", "check_answer.py", 'row["CODE"] in codes and', "False and", "question"),
    ("second method trusts the code more than the name", "check_answer.py", " and not every_part_is_known(name, names)", "", "question"),
    ("one known medicine in a tablet is enough", "check_answer.py", 'drug_name.split(" / ")', "[drug_name]", "question"),
    ("second method misses our own names", "check_answer.py", ', "our_drug_names.csv")', ",)", "question"),
    ("same day counts", "pipeline/query.py", "date > first_date", "date >= first_date", "question"),
    ("exactly 5.7 counts", "pipeline/query.py", "number > $above", "number >= $above", "question"),
    ("18th birthday does not count", "pipeline/query.py", "arg_min(age, start_date) >= ?", "arg_min(age, start_date) > ?", "question"),
    ("age at a later prescription", "pipeline/query.py", "arg_min(age, start_date)", "arg_max(age, start_date)", "question"),
    ("latest metformin date used", "pipeline/query.py", "min(start_date) AS first_date", "max(start_date) AS first_date", "question"),
    ("age taken after shifting", "pipeline/privacy.py", "age_on(birth_date, event_date) AS age\n        FROM medications", "age_on(birth_date + shift, event_date + shift) AS age\n        FROM medications", "question"),
    ("birthday ignored in ages", "pipeline/privacy.py", "THEN 1 ELSE 0 END) END", "THEN 0 ELSE 0 END) END", "question"),
    ("unknown age becomes 90", "pipeline/privacy.py", "WHEN birth_date IS NOT NULL THEN", "WHEN true THEN", "privacy"),
    ("ages over 90 stored", "pipeline/privacy.py", "OLDEST_AGE_SHOWN = 90", "OLDEST_AGE_SHOWN = 120", "privacy"),
    ("real IDs stored", "pipeline/privacy.py", 'return "P" + keyed_hash(key, patient_id)[:16]', "return patient_id", "privacy"),
    ("plain hash without the key", "pipeline/privacy.py", "hmac.new(key.encode()", "hmac.new(b'none'", "privacy"),
    ("a shift of 0 days possible", "pipeline/privacy.py", "MOST_DAYS_SHIFTED + 1", "MOST_DAYS_SHIFTED", "privacy"),
    ("rare text shown", "pipeline/privacy.py", "coalesce(common_answers.VALUE, 'hidden')", "observation.VALUE", "privacy"),
    ("one patient makes a text common", "pipeline/privacy.py", "GROUP BY CODE, VALUE HAVING count(DISTINCT PATIENT)", "GROUP BY CODE, VALUE HAVING 9 + count(DISTINCT PATIENT)", "privacy"),
    ("free text gender stored", "pipeline/privacy.py", "CASE WHEN GENDER IN ('F', 'M') THEN GENDER END", "GENDER", "privacy"),
    ("rare illness named", "pipeline/privacy.py", "GROUP BY CODE HAVING count(DISTINCT PATIENT) >= {SMALLEST_GROUP}\n        UNION ALL\n        SELECT 'lab'", "GROUP BY CODE\n        UNION ALL\n        SELECT 'lab'", "privacy"),
    ("file order kept", "pipeline/privacy.py", "ORDER BY made_up_id\n", "ORDER BY file_row\n", "privacy"),
    ("STOP before START kept", "pipeline/privacy.py", "calendar_date(STOP) >= event_date THEN calendar_date(STOP) + shift END AS stop_date,\n            age_on(birth_date, event_date) AS age\n        FROM conditions", "true THEN calendar_date(STOP) + shift END AS stop_date,\n            age_on(birth_date, event_date) AS age\n        FROM conditions", "privacy"),
    ("missing rows not noticed", "pipeline/report.py", 'total["read"] != total["kept"] + total["removed"]', "False", "privacy"),
    ("small count left to subtract", "pipeline/report.py", '"rows": HIDDEN if rule["file"] in hidden_files else', '"rows":', "privacy"),
    ("groups of 9 shown", "pipeline/privacy.py", "SMALLEST_GROUP = 10", "SMALLEST_GROUP = 9", "guard"),
    ("groups of 10 refused", "pipeline/guard.py", "if len(group) < SMALLEST_GROUP", "if len(group) <= SMALLEST_GROUP", "guard"),
    ("sums of four counts not tried", "pipeline/guard.py", "if a_sum_of_four_leaves_a_few(new, history):", "if False:", "guard"),
    ("counts not solved together", "pipeline/guard.py", "len(equation) < SMALLEST_GROUP", "False", "guard"),
    ("one count less three others not tried", "pipeline/guard.py", ", (new, shown), (shown, new))", ",)", "guard"),
    ("almost everyone counted", "pipeline/query.py", "new_history(everyone(store))", "new_history(frozenset([0]))", "query"),
    ("steps shown without the check", "pipeline/query.py", "len(group) if try_to_show(group, history) else HIDDEN", "len(group)", "query"),
    ("history lost at a restart", "api.py", "*read_answered_questions()", "", "api"),
    ("history cleared by choosing the same folder", "new_folder.py", "keep_history = old_store is not None and shares_a_patient(old_store, new_output / STORE_NAME)", "keep_history = False", "new_folder"),
    ("bad folder replaces good results", "api.py", "if problem:\n            return", "if False:\n            return", "new_folder"),
    ("old attack shown with a new folder", "new_folder.py", "for name in [*TEST_RESULTS, ", "for name in [", "new_folder"),
    ("crash text shown on the page", "new_folder.py", '"Traceback" in problem', "False", "new_folder"),
    ("words that were not understood are skipped", "pipeline/understand.py", "    if left_over:\n", "    if False:\n", "understand"),
    ("one of two meanings picked", "pipeline/understand.py", "if len(meanings) > 1:", "if False:", "understand"),
    ("over 60 includes 60", "pipeline/number_words.py", "int(over_age[1]) + 1", "int(over_age[1])", "understand"),
    ("a second illness dropped", "pipeline/understand.py", "if len(together) > 1:", "if len(values) > 1:", "understand"),
    ("short names read before long ones", "pipeline/understand.py", "sorted(known, key=len, reverse=True)", "sorted(known, key=len)", "understand"),
    ("unit not checked", "pipeline/number_words.py", 'rf"(?: {spaced_out(unit)})?" if unit else ""', '"(?: (?!after|#)\\S+)*"', "understand"),
    ("rare test in an earlier question", "pipeline/understand.py", "if any((kind, earlier[kind]) not in names", "if any(False", "understand"),
    ("the earlier limit kept for another test", "pipeline/understand.py", 'if changes and "lab" in chosen:', "if False:", "understand"),
    ("small group shown by the demo", "demo_bad_inputs.py", "if len(on_metformin) < SMALLEST_GROUP:", "if False:", "demo"),
    ("the demo trusts a bad example row", "demo_bad_inputs.py", ', "UNITS": "%", "TYPE": "numeric"}', "}", "demo"),
    ("exact counts of a run sent to the page", "new_folder.py", ' if line.startswith(("Step ", "Created "))', "", "new_folder"),
    ("progress of the earlier run stays", "api.py", "        app.state.progress = []\n        try:", "        try:", "new_folder"),
    ("steps of the test copies shown", "demo_bad_inputs.py", "with redirect_stdout(StringIO()):", "if True:", "new_folder"),
    ("blank field skipped", "pipeline/query.py", "strip_whitespace=True, min_length=1", "strip_whitespace=True", "api"),
    ("patient_id field accepted", "pipeline/query.py", 'extra="forbid"', 'extra="ignore"', "query"),
    ("page opened after a failed pipeline", "start.py", 'sys.exit("The pipeline stopped', 'print("The pipeline stopped', "start"),
    ("second page started over the first", "start.py", 'sys.exit(f"Something already', 'print(f"Something already', "start"),
    ("failure of a program not shown", "start.py", 'print("".join(said))', "pass", "start"),
    ("bad input that got through shown as caught", "start.py", '"   MISSED   "', '"   caught   "', "start"),
]


def notices(name, file, right, wrong, test):
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "project"
        shutil.copytree(PROJECT, copy, ignore=shutil.ignore_patterns(".*", "output", "secret", "__pycache__"))
        source = (copy / file).read_text(encoding="utf-8")
        if source.count(right) == 0:
            return f"OUT OF DATE  {name}: the text to replace is not in {file}"
        (copy / file).write_text(source.replace(right, wrong), encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", f"tests/test_{test}.py"],
                             cwd=copy, capture_output=True, text=True)
    # Exit code 1 means a test failed. Any other code means the tests could not run at all.
    failed_test = next((line for line in run.stdout.splitlines() if line.startswith("FAILED")), "")
    if run.returncode == 1 and failed_test:
        return f"noticed      {name}: {failed_test.split('::')[1].split(' - ')[0]}"
    return f"NOT NOTICED  {name}"


def main():
    with ThreadPoolExecutor(COPIES_AT_ONCE) as copies:
        outcomes = list(copies.map(lambda rule: notices(*rule), BREAKS))
    print("\n".join(outcomes))
    unnoticed = [outcome for outcome in outcomes if not outcome.startswith("noticed")]
    print(f"\n{len(outcomes) - len(unnoticed)} of {len(outcomes)} broken rules noticed by a test.")
    sys.exit(1 if unnoticed else 0)


if __name__ == "__main__":
    main()

"""Clean the four CSV files, build the private store, and answer the research question twice.

Usage: python run.py --data "path\\to\\folder"
"""

import argparse
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import duckdb

from check_answer import count_patients
from pipeline.clean import clean_files
from pipeline.load import load_files, raw_rows_folder
from pipeline.privacy import SMALLEST_GROUP, read_or_create_key, write_clean_store
from pipeline.query import Question, answer, open_store, start_history
from pipeline.report import (
    answer_as_text, check_totals, count_rows, count_rules, tell, tell_created, warn_about_unknown_drugs, write_report,
    write_row_files
)

PROJECT = Path(__file__).parent
RESEARCH_QUESTION = PROJECT / "questions" / "metformin_hba1c.json"
STORE_NAME = "clean.duckdb"
TEST_RESULTS = ["bad_inputs.json", "attack.json"]


def build_store(data_folder, output_folder, shift_dates=True):
    """Run the pipeline on one folder. Return the row totals and what each rule did."""
    output_folder.mkdir(parents=True, exist_ok=True)
    # The test results belong to the earlier run, so the page must not show them next to a new answer.
    for name in [STORE_NAME, *TEST_RESULTS]:
        (output_folder / name).unlink(missing_ok=True)
    key = read_or_create_key(PROJECT / "secret")
    # The raw rows live only in this temporary folder, which is deleted even after an error.
    with raw_rows_folder() as temporary_folder:
        temporary_folder = Path(temporary_folder)
        new_store = temporary_folder / STORE_NAME
        with duckdb.connect(str(temporary_folder / "staging.duckdb")) as staging:
            staging.execute("SET memory_limit = '2GB'")
            tell("Step 1 of 5: read the four files")
            load_files(staging, data_folder, temporary_folder)
            tell("Step 2 of 5: clean every row")
            clean_files(staging)
            tell("Step 3 of 5: hide who the patients are")
            write_clean_store(staging, new_store, key, shift_dates)
            tell("Step 4 of 5: check that no row is missing")
            totals = count_rows(staging, new_store)
            rules = count_rules(staging)
            check_totals(totals, rules)
            write_row_files(staging, output_folder)
        shutil.move(new_store, output_folder / STORE_NAME)
        tell_created(output_folder / STORE_NAME)
    return totals, rules


def answer_research_question(store_path):
    question = Question.model_validate_json(RESEARCH_QUESTION.read_text(encoding="utf-8"))
    with open_store(store_path) as store:
        return answer(store, question, start_history(store))


def same_answer(result, second_count):
    if result["count"] is None:
        return second_count < SMALLEST_GROUP
    return result["count"] == second_count


def main():
    parser = argparse.ArgumentParser(description="Clean the data and answer the research question.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    parser.add_argument("--output", type=Path, default=PROJECT / "output", help="folder for the results")
    parser.add_argument("--no-date-shift", action="store_true", help="keep real dates, to compare the answer")
    arguments = parser.parse_args()
    if not arguments.data.is_dir():
        sys.exit(f"There is no folder at {arguments.data}. Give the folder that holds the four CSV files.")

    with ProcessPoolExecutor(max_workers=1) as second_process:
        second_method = second_process.submit(count_patients, arguments.data)
        shift_dates = not arguments.no_date_shift
        totals, rules = build_store(arguments.data, arguments.output, shift_dates)
        tell("Step 5 of 5: answer the question in two ways")
        result = answer_research_question(arguments.output / STORE_NAME)
        agrees = same_answer(result, second_method.result())

    write_report(arguments.output, totals, rules, result, agrees, shift_dates)
    for total in totals:
        print(f"{total['file']}: {total['read']:,} rows read = {total['kept']:,} kept + {total['removed']:,} removed")
    print(answer_as_text(result))
    warn_about_unknown_drugs(rules)
    print(f"Dates shifted: {'yes' if shift_dates else 'no'}")
    print(f"Report: {arguments.output / 'report.md'}")
    if not agrees:
        sys.exit("The second method gives another number. Don't use this answer before finding out why.")
    print("The second method (check_answer.py) gives the same answer.")


if __name__ == "__main__":
    main()

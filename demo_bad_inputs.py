"""Copy some patients, add bad rows to a second copy, and show what the pipeline does with each one.

Usage: python demo_bad_inputs.py --data "path\\to\\folder"
"""

import argparse
import csv
import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from pydantic import ValidationError

from check_answer import count_patients
from pipeline.load import raw_rows_folder
from pipeline.privacy import SMALLEST_GROUP
from pipeline.query import Question, answer, open_store, start_history
from pipeline.report import hide_small, tell_created
from run import PROJECT, STORE_NAME, answer_research_question, build_store, same_answer

FILES = ["patients", "conditions", "medications", "observations"]
METFORMIN_PATIENTS = 120
OTHER_PATIENTS = 40


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        yield from csv.reader(file)


def read_whole_rows(path):
    """The header and the rows with the right number of columns, without spaces around values, as the pipeline reads them."""
    rows = read_rows(path)
    header = next(rows)
    yield header
    yield from ([value.strip() for value in row] for row in rows if len(row) == len(header))


def choose_patients(data_folder):
    """The first metformin patients in the data and the first others, so no ID is written in the code."""
    rows = read_whole_rows(data_folder / "patients.csv")
    id_column = next(rows).index("Id")
    known = dict.fromkeys(row[id_column] for row in rows if row[id_column])
    rows = read_whole_rows(data_folder / "medications.csv")
    header = next(rows)
    patient, drug = header.index("PATIENT"), header.index("DESCRIPTION")
    all_on_metformin = dict.fromkeys(row[patient] for row in rows if "metformin" in row[drug].lower() and row[patient] in known)
    others = [patient_id for patient_id in known if patient_id not in all_on_metformin]
    return list(all_on_metformin)[:METFORMIN_PATIENTS], others[:OTHER_PATIENTS]


def copy_patients(data_folder, chosen, target_folders):
    """Copy every row of each chosen patient, so that no copied record points to a missing patient."""
    for file in FILES:
        rows = read_whole_rows(data_folder / f"{file}.csv")
        header = next(rows)
        patient = header.index("Id" if file == "patients" else "PATIENT")
        kept = [header, *(row for row in rows if row[patient] in chosen)]
        for folder in target_folders:
            folder.mkdir(exist_ok=True)
            with open(folder / f"{file}.csv", "w", encoding="utf-8", newline="") as target:
                csv.writer(target).writerows(kept)


def example_row(folder, file, column, text):
    rows = read_rows(folder / f"{file}.csv")
    header = next(rows)
    for row in rows:
        if text in row[header.index(column)].lower():
            return dict(zip(header, row))
    sys.exit(f"The bad input tests need a patient with a row for {text} in {file}.csv. This folder has none.")


def bad_inputs(folder, patient_ids):
    """What is wrong, the file, the bad rows, and the reason they should be removed for."""
    # The folder can hold bad rows already. So every other field that a rule looks at gets a good value here.
    hba1c = {**example_row(folder, "observations", "CODE", "4548-4"), "UNITS": "%", "TYPE": "numeric"}
    metformin = {**example_row(folder, "medications", "DESCRIPTION", "metformin"), "CODE": "any code"}
    diabetes = {**example_row(folder, "conditions", "CODE", "44054006"), "START": "2010-01-01"}
    late = "2020-01-01T00:00:00Z"

    def for_every_patient(row, **changes):
        return [list({**row, "PATIENT": patient_id, **changes}.values()) for patient_id in patient_ids]

    unknown_people = [
        list({**diabetes, "PATIENT": f"not in patients.csv {number}"}.values()) for number in range(len(patient_ids))
    ]
    too_long = [[*row, "one column too many"] for row in for_every_patient(hba1c, DATE=late, VALUE="9")]
    return [
        ("HbA1c of 48 labelled %", "observations", for_every_patient(hba1c, DATE=late, VALUE="48"),
         "HbA1c outside 2 to 25 %, likely wrong unit"),
        ("HbA1c in an unknown unit", "observations", for_every_patient(hba1c, DATE=late, VALUE="9", UNITS="mg"),
         "unknown unit"),
        ("HbA1c with no result", "observations", for_every_patient(hba1c, DATE=late, VALUE=""), "blank result"),
        ("HbA1c dated in the future", "observations",
         for_every_patient(hba1c, DATE="2999-01-01T00:00:00Z", VALUE="9"), "in the future"),
        ("Metformin started on 30 February", "medications",
         for_every_patient(metformin, START="1999-02-30T00:00:00Z"), "impossible or unreadable date"),
        ("Date written as 03/04/2019", "medications", for_every_patient(metformin, START="03/04/2019"),
         "impossible or unreadable date"),
        ("Diabetes for a patient not in patients.csv", "conditions", unknown_people, "unknown patient"),
        ("A line with too many columns", "observations", too_long, "wrong number of columns"),
    ]


def add_bad_rows(folder, inputs):
    """Append the bad rows. Return the row numbers each kind of bad input got."""
    row_numbers = []
    for _, file, rows, _ in inputs:
        path = folder / f"{file}.csv"
        first_new_row = sum(1 for _ in read_rows(path)) + 1
        with open(path, "a", encoding="utf-8", newline="") as target:
            csv.writer(target).writerows(rows)
        row_numbers.append(range(first_new_row, first_new_row + len(rows)))
    return row_numbers


def read_removed_rows(output_folder):
    rows = read_rows(output_folder / "removed_rows.csv")
    next(rows)
    return {(file, int(file_row)): reason for file, file_row, reason in rows}


def show_bad_rows(inputs, row_numbers, removed):
    outcomes = []
    for (name, file, _, reason), numbers in zip(inputs, row_numbers):
        caught = sum(removed.get((file, number)) == reason for number in numbers)
        outcomes.append({"input": name, "response": f"Removed {caught} of {len(numbers)} rows: {reason}",
                         "caught": caught == len(numbers)})
    return outcomes


def show_bad_questions(store_path):
    outcomes = []
    try:
        Question(diagnosis="44054006", patient_id="any ID")
        outcomes.append({"input": "A question asking for one patient ID", "response": "Accepted", "caught": False})
    except ValidationError as error:
        response = f"Rejected: patient_id, {error.errors()[0]['msg'].lower()}"
        outcomes.append({"input": "A question asking for one patient ID", "response": response, "caught": True})

    with open_store(store_path) as store:
        few = answer(store, Question(drug="metformin", min_age_at_first_drug=90), start_history(store))
        outcomes.append({"input": "Metformin started at 90 or over, very few patients", "response": few["message"],
                         "caught": few["count"] is None})
        history = start_history(store)
        everyone = answer(store, Question(drug="metformin"), history)
        # Raise the age limit until a few patients drop out. That is the question an attacker would subtract.
        for age in range(91):
            result = answer(store, Question(drug="metformin", min_age_at_first_drug=age), history)
            if result["count"] != everyone["count"]:
                break
        outcomes.append({"input": f"First all on metformin ({everyone['count']}), then only those {age} or over",
                         "response": result["message"], "caught": result["count"] is None})
    return outcomes


def main():
    parser = argparse.ArgumentParser(description="Show what the pipeline does with bad inputs.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    parser.add_argument("--output", type=Path, default=PROJECT / "output", help="folder for bad_inputs.json")
    arguments = parser.parse_args()

    # Both copies hold raw rows, so they live in a temporary folder that is deleted at the end.
    with raw_rows_folder() as temporary_folder:
        good, bad = Path(temporary_folder) / "good", Path(temporary_folder) / "bad"
        on_metformin, others = choose_patients(arguments.data)
        # Each of them gets one bad row of every kind, so the numbers of rows below would show a smaller group.
        if len(on_metformin) < SMALLEST_GROUP:
            sys.exit(f"The bad input tests need at least {SMALLEST_GROUP} patients on metformin. This folder has fewer.")
        copy_patients(arguments.data, {*on_metformin, *others}, [good, bad])
        inputs = bad_inputs(good, on_metformin)
        row_numbers = add_bad_rows(bad, inputs)
        answers = []
        for folder in (good, bad):
            # The steps of these two copies would look like steps of the real run.
            with redirect_stdout(StringIO()):
                build_store(folder, folder / "output")
            result = answer_research_question(folder / "output" / STORE_NAME)
            if not same_answer(result, count_patients(folder)):
                sys.exit(f"The two methods disagree on the {folder.name} copy.")
            answers.append(result["count"] or f"fewer than {SMALLEST_GROUP}")
        removed = read_removed_rows(bad / "output")
        outcomes = show_bad_rows(inputs, row_numbers, removed) + show_bad_questions(bad / "output" / STORE_NAME)

    print(f"Copied {len(on_metformin)} metformin patients and {hide_small(len(others))} others, with all their rows.\n")
    for outcome in outcomes:
        print(f"{'caught' if outcome['caught'] else 'MISSED'}  {outcome['input']}\n        {outcome['response']}")
    print(f"\nAnswer on the clean copy: {answers[0]}. Answer on the copy with bad rows: {answers[1]}.")
    results = {"outcomes": outcomes, "answer_clean_copy": answers[0], "answer_bad_copy": answers[1]}
    arguments.output.mkdir(parents=True, exist_ok=True)
    (arguments.output / "bad_inputs.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    tell_created(arguments.output / "bad_inputs.json")
    if answers[0] != answers[1] or not all(outcome["caught"] for outcome in outcomes):
        sys.exit("At least one bad input got through.")
    print("Every bad input was caught, and both methods agree on both copies.")


if __name__ == "__main__":
    main()

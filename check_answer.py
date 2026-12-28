"""Answer the research question a second time with plain Python, to check the pipeline.

It shares no code with the pipeline, doesn't use DuckDB, and reads each file line by line.
Both read the same lists of medicine names and codes.

Usage: python check_answer.py --data "path\\to\\folder"
"""

import argparse
import csv
import re
from datetime import date
from pathlib import Path

DIABETES = "44054006"
HBA1C = "4548-4"
ADULT_AGE = 18
HBA1C_LIMIT = 5.7
RULES = Path(__file__).parent / "rules"


def read_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        header = next(reader)
        for values in reader:
            if len(values) == len(header):
                yield dict(zip(header, (value.strip() for value in values)))


def read_date(written):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ].*)?", written):
        return None
    try:
        return date.fromisoformat(written[:10])
    except ValueError:
        return None


def age_on(birth_date, day):
    birthday_still_to_come = (day.month, day.day) < (birth_date.month, birth_date.day)
    return day.year - birth_date.year - birthday_still_to_come


def metformin_finder():
    """A function that says whether a medication row is metformin."""
    names = {row["written_as"]: row["ingredients"].split("; ")
             for file in ("rxnorm_names.csv", "our_drug_names.csv") for row in read_rows(RULES / file)}
    # The word itself, and every brand with metformin in it, such as Glucophage.
    written = re.compile(r"\b(" + "|".join(re.escape(name) for name in names if "metformin" in names[name]) + r")\b")
    codes = {row["code"] for row in read_rows(RULES / "rxnorm_codes.csv") if written.search(row["name"].lower())}

    def is_metformin(row):
        name = row["DESCRIPTION"].lower()
        # The code counts only for a name we can't read, such as a spelling mistake.
        return bool(written.search(name)) or (row["CODE"] in codes and not every_part_is_known(name, names))

    return is_metformin


def every_part_is_known(drug_name, names):
    """A tablet with two medicines is written as "one 5 MG / other 10 MG"."""
    for part in drug_name.split(" / "):
        words = re.findall(r"[^\s,\[\]]+", part)
        runs = {" ".join(words[first:last]) for first in range(len(words)) for last in range(first + 1, len(words) + 1)}
        if runs.isdisjoint(names):
            return False
    return True


def read_birth_dates(data_folder):
    """Birth date per patient, None when unknown. The first row wins when an ID is used twice."""
    birth_dates = {}
    for row in read_rows(data_folder / "patients.csv"):
        if row["Id"] and row["Id"] not in birth_dates:
            birth_date = read_date(row["BIRTHDATE"])
            birth_dates[row["Id"]] = birth_date if birth_date and birth_date <= date.today() else None
    return birth_dates


def valid_date(row, column, birth_dates):
    """The event's date, or None when the pipeline's rules would remove the row."""
    if row["PATIENT"] not in birth_dates or not row["CODE"]:
        return None
    event_date = read_date(row[column])
    birth_date = birth_dates[row["PATIENT"]]
    if event_date is None or event_date > date.today() or (birth_date and event_date < birth_date):
        return None
    return event_date


def hba1c_percent(row):
    """The result in percent, or None when it can't be used."""
    try:
        value = float(row["VALUE"])
    except ValueError:
        return None
    if row["UNITS"] == "mmol/mol":
        value = 0.0915 * value + 2.15
    elif row["UNITS"] != "%":
        return None
    return value if 2 <= value <= 25 else None


def count_patients(data_folder):
    birth_dates = read_birth_dates(data_folder)

    diabetes_patients = set()
    for row in read_rows(data_folder / "conditions.csv"):
        if row["CODE"] == DIABETES and valid_date(row, "START", birth_dates):
            diabetes_patients.add(row["PATIENT"])

    is_metformin = metformin_finder()
    first_metformin = {}
    for row in read_rows(data_folder / "medications.csv"):
        if is_metformin(row):
            start = valid_date(row, "START", birth_dates)
            if start and start < first_metformin.get(row["PATIENT"], date.max):
                first_metformin[row["PATIENT"]] = start

    group = {
        patient
        for patient, start in first_metformin.items()
        if patient in diabetes_patients
        and birth_dates[patient]
        and age_on(birth_dates[patient], start) >= ADULT_AGE
    }

    counted = set()
    for row in read_rows(data_folder / "observations.csv"):
        if row["CODE"] == HBA1C and row["PATIENT"] in group and row["TYPE"].lower() != "text":
            tested = valid_date(row, "DATE", birth_dates)
            percent = hba1c_percent(row)
            if tested and percent and tested > first_metformin[row["PATIENT"]] and percent > HBA1C_LIMIT:
                counted.add(row["PATIENT"])
    return len(counted)


def main():
    parser = argparse.ArgumentParser(description="Answer the research question a second way.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    count = count_patients(parser.parse_args().data)
    print(f"Second method: {count if count >= 10 else 'fewer than 10'} patients")


if __name__ == "__main__":
    main()

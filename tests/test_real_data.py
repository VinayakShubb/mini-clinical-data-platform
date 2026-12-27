"""Checks on a full data folder. They run only with: python -m pytest --data "path\\to\\folder" """

import csv
import re
from pathlib import Path

import duckdb
import pytest

from check_answer import count_patients
from run import STORE_NAME, answer_research_question, build_store, same_answer

IDENTITY_COLUMNS = ["Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS", "BIRTHDATE"]


@pytest.fixture(scope="module")
def raw_folder(request):
    folder = request.config.getoption("--data")
    if not folder:
        pytest.skip("needs --data")
    return Path(folder)


def test_the_full_folder_leaks_nothing_and_both_methods_agree(raw_folder, tmp_path):
    output = tmp_path / "output"
    build_store(raw_folder, output)
    assert same_answer(answer_research_question(output / STORE_NAME), count_patients(raw_folder))

    text = "\n".join(path.read_text(encoding="utf-8") for path in output.iterdir() if path.suffix != ".duckdb")
    with duckdb.connect(str(output / STORE_NAME), read_only=True) as store:
        for column in ("conditions.code", "observations.code", "observations.unit", "observations.text",
                       "medications.ingredients", "names.name", "patients.patient", "patients.gender"):
            table, name = column.split(".")
            values = store.execute(f"SELECT DISTINCT CAST({name} AS VARCHAR) FROM {table}").fetchall()
            text += "\n" + "\n".join(str(value) for (value,) in values)

    words = set(re.findall(r"[\w-]+", text))
    leaks = {column: 0 for column in IDENTITY_COLUMNS}
    with open(raw_folder / "patients.csv", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            for column in IDENTITY_COLUMNS:
                value = row[column].strip()
                leaks[column] += value in words or (" " in value and value in text)
    assert leaks == {column: 0 for column in IDENTITY_COLUMNS}

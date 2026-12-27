"""Checks on a full data folder. They run only with: python -m pytest --data "path\\to\\folder" """

import csv
import re
from pathlib import Path

import duckdb
import pytest

from check_answer import count_patients
from pipeline.understand import names_in, understand
from run import STORE_NAME, answer_research_question, build_store, same_answer

IDENTITY_COLUMNS = ["Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS", "BIRTHDATE"]


@pytest.fixture(scope="module")
def raw_folder(request):
    folder = request.config.getoption("--data")
    if not folder:
        pytest.skip("needs --data")
    return Path(folder)


def test_the_full_folder_leaks_nothing_both_methods_agree_and_every_name_can_be_typed(raw_folder, tmp_path):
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
        for (kind, code), name in names_in(store).items():
            reply = understand(store, f"patients with {name}")
            # A name with several meanings, such as glucose, must offer this one among the choices.
            choices = [understand(store, option["text"])["question"] for option in reply["options"]]
            assert {kind: code} in [reply["question"], *choices], name

    identities = read_identities(raw_folder / "patients.csv")
    raw_text = (raw_folder / "patients.csv").read_text(encoding="utf-8-sig")
    # The search must find everything in the raw file, or finding nothing in the output proves nothing.
    assert values_found(identities, raw_text) == identities
    assert values_found(identities, text) == set()


def read_identities(patients_file):
    with open(patients_file, encoding="utf-8-sig", newline="") as file:
        return {row[column] for row in csv.DictReader(file) for column in IDENTITY_COLUMNS if row[column]}


def values_found(values, text):
    """Single words are matched whole, so that a short name isn't found inside a longer word."""
    words = set(re.findall(r"[\w-]+", text))
    return {value for value in values if value in words or (re.search(r"[^\w-]", value) and value in text)}

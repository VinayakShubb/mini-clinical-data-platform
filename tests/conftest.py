"""Build small data folders in the layout of the real one. Every person here is made up."""

import csv

import pytest

COLUMNS = {
    "patients": "Id BIRTHDATE DEATHDATE SSN DRIVERS PASSPORT PREFIX FIRST LAST SUFFIX MAIDEN MARITAL RACE ETHNICITY "
    "GENDER BIRTHPLACE ADDRESS CITY STATE COUNTY ZIP LAT LON HEALTHCARE_EXPENSES HEALTHCARE_COVERAGE",
    "conditions": "START STOP PATIENT ENCOUNTER CODE DESCRIPTION",
    "medications": "START STOP PATIENT PAYER ENCOUNTER CODE DESCRIPTION BASE_COST PAYER_COVERAGE DISPENSES TOTALCOST "
    "REASONCODE REASONDESCRIPTION",
    "observations": "DATE PATIENT ENCOUNTER CODE DESCRIPTION VALUE UNITS TYPE",
}

METFORMIN = "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"


def patient(patient_id, **changes):
    return {"Id": patient_id, "BIRTHDATE": "1960-05-20", "GENDER": "F", **changes}


def diabetes(patient_id, **changes):
    row = {"START": "2005-01-10", "PATIENT": patient_id, "CODE": "44054006", "DESCRIPTION": "Diabetes"}
    return {**row, **changes}


def metformin(patient_id, **changes):
    row = {"START": "2010-03-10T09:30:00Z", "PATIENT": patient_id, "CODE": "860975", "DESCRIPTION": METFORMIN}
    return {**row, **changes}


def hba1c(patient_id, **changes):
    row = {"DATE": "2010-08-02T10:00:00Z", "PATIENT": patient_id, "CODE": "4548-4", "DESCRIPTION": "Hemoglobin A1c",
           "VALUE": "6.4", "UNITS": "%", "TYPE": "numeric"}
    return {**row, **changes}


@pytest.fixture
def data_folder(tmp_path):
    """A function that writes the four files and returns their folder."""

    def write(patients=(), conditions=(), medications=(), observations=()):
        folder = tmp_path / "data"
        folder.mkdir(exist_ok=True)
        rows_by_file = {"patients": patients, "conditions": conditions, "medications": medications,
                        "observations": observations}
        for file, rows in rows_by_file.items():
            with open(folder / f"{file}.csv", "w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, COLUMNS[file].split(), restval="")
                writer.writeheader()
                writer.writerows(rows)
        return folder

    return write


@pytest.fixture(autouse=True)
def test_key(monkeypatch):
    """Tests never use or create the real secret key."""
    monkeypatch.setenv("CLINICAL_SECRET_KEY", "key used only by the tests")


def pytest_addoption(parser):
    parser.addoption("--data", help="also run the checks on this data folder")

from datetime import date, timedelta

import duckdb
import pytest
from conftest import diabetes, hba1c, metformin, patient

from pipeline.clean import clean_files
from pipeline.load import load_files


@pytest.fixture
def clean(data_folder, tmp_path):
    """A function that loads and cleans a small folder and returns the staging database."""
    with duckdb.connect() as staging:

        def run(**rows_by_file):
            load_files(staging, data_folder(**rows_by_file), tmp_path)
            clean_files(staging)
            return staging

        yield run


def reasons(staging, file):
    """The reason for each row in file order, None for a kept row."""
    return [row[0] for row in staging.execute(f"SELECT reason FROM {file}_checked ORDER BY file_row").fetchall()]


def results(staging):
    return staging.execute(
        "SELECT reason, round(clean_number, 4), clean_unit FROM observations_checked ORDER BY file_row"
    ).fetchall()


def test_only_the_first_of_identical_rows_is_kept(clean):
    staging = clean(patients=[patient("a"), patient("a")], conditions=[diabetes("a")] * 3)
    assert reasons(staging, "patients") == [None, "repeated row"]
    assert reasons(staging, "conditions") == [None, "repeated row", "repeated row"]


def test_rows_that_differ_in_one_column_are_both_kept(clean):
    staging = clean(patients=[patient("a")], medications=[metformin("a"), metformin("a", DISPENSES="2")])
    assert reasons(staging, "medications") == [None, None]


@pytest.mark.parametrize(
    "column, reason",
    [("PATIENT", "blank patient ID"), ("CODE", "blank code"), ("START", "blank start date")],
)
def test_a_row_without_patient_code_or_date_is_removed(clean, column, reason):
    staging = clean(patients=[patient("a")], conditions=[diabetes("a", **{column: ""})])
    assert reasons(staging, "conditions") == [reason]


def test_a_patient_without_an_id_is_removed(clean):
    assert reasons(clean(patients=[patient("")]), "patients") == ["blank patient ID"]


def test_a_record_of_an_unknown_patient_is_removed(clean):
    staging = clean(patients=[patient("a")], conditions=[diabetes("a"), diabetes("nobody")])
    assert reasons(staging, "conditions") == [None, "unknown patient"]


def test_a_patient_id_used_twice_keeps_the_first_person(clean):
    staging = clean(patients=[patient("a", BIRTHDATE="1960-01-01"), patient("a", BIRTHDATE="2015-01-01")])
    assert reasons(staging, "patients") == [None, "patient ID used twice"]
    assert staging.execute("SELECT birth_date FROM known_patients").fetchall() == [(date(1960, 1, 1),)]


@pytest.mark.parametrize(
    "written",
    ["2010-02-30", "2010-13-01", "03/04/2019", "2010/03/10", "2010-3-10", "2010-03-10x", "2011-02-29T08:00:00Z",
     "20100310", "soon"],
)
def test_an_impossible_or_unreadable_date_is_removed(clean, written):
    staging = clean(patients=[patient("a")], medications=[metformin("a", START=written)])
    assert reasons(staging, "medications") == ["impossible or unreadable date"]


def test_a_timestamp_keeps_the_calendar_date_as_written(clean):
    staging = clean(patients=[patient("a")], medications=[metformin("a", START="2010-03-10T23:59:59Z")])
    assert staging.execute("SELECT event_date FROM medications_checked").fetchall() == [(date(2010, 3, 10),)]


def test_an_event_before_birth_is_removed_but_one_on_the_birthday_is_kept(clean):
    staging = clean(
        patients=[patient("a", BIRTHDATE="1960-05-20")],
        conditions=[diabetes("a", START="1960-05-19"), diabetes("a", START="1960-05-20")],
    )
    assert reasons(staging, "conditions") == ["before birth", None]


def test_an_event_in_the_future_is_removed_but_one_today_is_kept(clean):
    today = date.today()
    tomorrow = today + timedelta(days=1)
    staging = clean(
        patients=[patient("a")],
        conditions=[diabetes("a", START=str(tomorrow)), diabetes("a", START=str(today))],
    )
    assert reasons(staging, "conditions") == ["in the future", None]


@pytest.mark.parametrize("birth_date", ["", "1960-02-30", "2999-01-01"])
def test_a_patient_without_a_usable_birth_date_is_kept_with_unknown_age(clean, birth_date):
    staging = clean(patients=[patient("a", BIRTHDATE=birth_date)], conditions=[diabetes("a")])
    assert staging.execute("SELECT * FROM known_patients").fetchall() == [("a", None)]
    assert reasons(staging, "conditions") == [None]


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"VALUE": ""}, "blank result"),
        ({"VALUE": "high"}, "result is not a number"),
        ({"VALUE": "nan"}, "result is not a number"),
        ({"VALUE": "6,4"}, "result is not a number"),
        ({"UNITS": ""}, "blank unit"),
        ({"UNITS": "mg"}, "unknown unit"),
        ({"VALUE": "48"}, "HbA1c outside 2 to 25 %, likely wrong unit"),
        ({"VALUE": "1.99"}, "HbA1c outside 2 to 25 %, likely wrong unit"),
    ],
)
def test_an_unusable_lab_result_is_removed(clean, changes, reason):
    assert reasons(clean(patients=[patient("a")], observations=[hba1c("a", **changes)]), "observations") == [reason]


def test_hba1c_of_exactly_2_and_25_is_kept(clean):
    staging = clean(patients=[patient("a")], observations=[hba1c("a", VALUE="2"), hba1c("a", VALUE="25")])
    assert reasons(staging, "observations") == [None, None]


def test_hba1c_in_mmol_per_mol_becomes_percent(clean):
    staging = clean(patients=[patient("a")], observations=[hba1c("a", VALUE="48", UNITS="mmol/mol")])
    assert results(staging) == [(None, 6.542, "%")]


def test_globulin_with_the_wrong_label_keeps_its_number_and_a_real_one_is_converted(clean):
    globulin = {"CODE": "10834-0", "UNITS": "g/L"}
    staging = clean(
        patients=[patient("a")], observations=[hba1c("a", VALUE="2.7", **globulin), hba1c("a", VALUE="27", **globulin)]
    )
    assert results(staging) == [(None, 2.7, "g/dL"), (None, 2.7, "g/dL")]


def test_a_lab_without_a_written_rule_keeps_its_most_common_unit(clean):
    glucose = {"CODE": "2339-0", "VALUE": "90"}
    rows = [hba1c("a", UNITS="mmol/L", **glucose)]
    rows += [hba1c("a", UNITS="mg/dL", DATE=f"2010-08-0{day}", **glucose) for day in (1, 2)]
    staging = clean(patients=[patient("a")], observations=rows)
    assert results(staging) == [("unknown unit", None, None), (None, 90, "mg/dL"), (None, 90, "mg/dL")]


def test_a_text_result_needs_no_unit_and_no_number(clean):
    smoker = {"CODE": "72166-2", "VALUE": "Never smoker", "UNITS": "", "TYPE": "text"}
    staging = clean(patients=[patient("a")], observations=[hba1c("a", **smoker), hba1c("a", **{**smoker, "VALUE": ""})])
    assert reasons(staging, "observations") == [None, "blank result"]


def test_the_first_broken_rule_is_the_reason(clean):
    """Each row breaks its own rule and the next ones, so a change in the order fails here."""
    nobody = {"PATIENT": "nobody", "DATE": "bad", "VALUE": "", "UNITS": ""}
    staging = clean(
        patients=[patient("a"), patient("late", BIRTHDATE="2015-01-01")],
        observations=[
            hba1c("a", **{**nobody, "PATIENT": "", "CODE": ""}),
            hba1c("a", **{**nobody, "PATIENT": "", "CODE": ""}),
            hba1c("a", **{**nobody, "CODE": "", "DATE": ""}),
            hba1c("a", **{**nobody, "DATE": ""}),
            hba1c("a", **nobody),
            hba1c("a", DATE="bad", VALUE="", UNITS=""),
            hba1c("late", VALUE="", UNITS=""),
            hba1c("a", VALUE="", UNITS=""),
            hba1c("a", VALUE="high", UNITS=""),
            hba1c("a", VALUE="48", UNITS=""),
            hba1c("a", VALUE="48", UNITS="mg"),
        ],
    )
    assert reasons(staging, "observations") == [
        "blank patient ID",
        "repeated row",
        "blank code",
        "blank start date",
        "unknown patient",
        "impossible or unreadable date",
        "before birth",
        "blank result",
        "result is not a number",
        "blank unit",
        "unknown unit",
    ]


def test_every_removed_row_is_logged_once_with_its_row_number(clean, data_folder):
    staging = clean(patients=[patient("a"), patient("a")], conditions=[diabetes("a"), diabetes("nobody", START="bad")])
    assert staging.execute("SELECT * FROM removed_rows ORDER BY ALL").fetchall() == [
        ("conditions", 3, "unknown patient"),
        ("patients", 3, "repeated row"),
    ]

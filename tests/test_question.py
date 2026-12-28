"""The rules of the research question. Every case is answered by the pipeline and by check_answer.py."""

from datetime import date, timedelta

import pytest
from conftest import diabetes, hba1c, metformin, patient

import check_answer
import pipeline.drug_names
import pipeline.privacy
from check_answer import count_patients
from pipeline.query import Question, groups_after_each_condition, open_store
from run import RESEARCH_QUESTION, STORE_NAME, build_store


@pytest.fixture
def count(data_folder, tmp_path):
    """A function that counts the patients who match the research question, and checks that both methods agree."""

    def run(shift_dates=True, **rows_by_file):
        folder = data_folder(**rows_by_file)
        build_store(folder, tmp_path / "output", shift_dates)
        question = Question.model_validate_json(RESEARCH_QUESTION.read_text(encoding="utf-8"))
        with open_store(tmp_path / "output" / STORE_NAME) as store:
            matching = len(groups_after_each_condition(store, question)[-1][1])
        assert matching == count_patients(folder)
        return matching

    return run


def one_patient(person=None, condition=None, drug=None, lab=None):
    return {
        "patients": [patient("a", **(person or {}))],
        "conditions": [diabetes("a", **(condition or {}))],
        "medications": [metformin("a", **(drug or {}))],
        "observations": [hba1c("a", **(lab or {}))],
    }


@pytest.mark.parametrize(
    "drug_name, code, counted",
    [
        ("Metfromin 500 MG Oral Tablet", "860975", 1),
        ("", "860975", 1),
        ("Sitagliptin 50 MG / Metfromin 500 MG Oral Tablet", "860975", 1),
        ("Metfromin 500 MG Oral Tablet", "no such code", 0),
        ("Aspirin 81 MG Oral Tablet", "860975", 0),
        ("Tab Metformin 500 mg", "no such code", 1),
    ],
)
def test_a_name_we_cannot_read_goes_by_its_code(count, drug_name, code, counted):
    assert count(**one_patient(drug={"DESCRIPTION": drug_name, "CODE": code})) == counted


def test_a_name_added_to_our_own_list_counts_in_both_methods(count, tmp_path, monkeypatch):
    person = one_patient(drug={"DESCRIPTION": "Metfromin 500 MG Oral Tablet", "CODE": "no such code"})
    assert count(**person) == 0
    (tmp_path / "our_drug_names.csv").write_text("written_as,ingredients\nmetfromin,metformin\n", encoding="utf-8")
    (tmp_path / "rxnorm_names.csv").write_text("written_as,ingredients\nmetformin,metformin\n", encoding="utf-8")
    (tmp_path / "rxnorm_codes.csv").write_text("code,name\n", encoding="utf-8")
    monkeypatch.setattr(check_answer, "RULES", tmp_path)
    monkeypatch.setitem(pipeline.drug_names.OUR_NAMES, "metfromin", ["metformin"])
    assert count(**person) == 1


def test_a_patient_who_meets_every_condition_counts(count):
    assert count(**one_patient()) == 1


@pytest.mark.parametrize(
    "tested, expected",
    [("2010-03-09T23:59:59Z", 0), ("2010-03-10T23:59:59Z", 0), ("2010-03-11T00:00:00Z", 1)],
)
def test_only_a_test_on_a_later_day_than_the_first_metformin_counts(count, tested, expected):
    assert count(**one_patient(lab={"DATE": tested})) == expected


@pytest.mark.parametrize("value, expected", [("5.6", 0), ("5.7", 0), ("5.70", 0), ("5.71", 1), ("5.8", 1)])
def test_hba1c_must_be_strictly_above_the_limit(count, value, expected):
    assert count(**one_patient(lab={"VALUE": value})) == expected


@pytest.mark.parametrize("value, expected", [("38", 0), ("39", 1)])
def test_hba1c_in_mmol_per_mol_is_compared_in_percent(count, value, expected):
    assert count(**one_patient(lab={"VALUE": value, "UNITS": "mmol/mol"})) == expected


@pytest.mark.parametrize("born, expected", [("1992-03-10", 1), ("1992-03-11", 0), ("1992-02-29", 1), ("", 0)])
def test_age_is_18_or_over_on_the_first_metformin_date(count, born, expected):
    assert count(**one_patient(person={"BIRTHDATE": born})) == expected


def test_age_at_a_later_prescription_does_not_count(count):
    rows = one_patient(person={"BIRTHDATE": "1993-01-01"})
    rows["medications"].append(metformin("a", START="2015-01-01T00:00:00Z"))
    rows["observations"].append(hba1c("a", DATE="2015-06-01T00:00:00Z"))
    assert count(**rows) == 0


def test_a_birthday_on_29_february_counts_from_1_march(count):
    born = {"BIRTHDATE": "1996-02-29"}
    assert count(**one_patient(person=born, drug={"START": "2014-02-28T00:00:00Z"}, lab={"DATE": "2015-01-01"})) == 0
    assert count(**one_patient(person=born, drug={"START": "2014-03-01T00:00:00Z"}, lab={"DATE": "2015-01-01"})) == 1


@pytest.mark.parametrize("diagnosed", ["1990-01-01", "2015-12-31"])
def test_a_diagnosis_from_any_date_counts(count, diagnosed):
    assert count(**one_patient(condition={"START": diagnosed})) == 1


def test_another_diabetes_code_does_not_count(count):
    assert count(**one_patient(condition={"CODE": "368581000119106"})) == 0


def test_the_earliest_metformin_row_is_the_first_date_whatever_the_file_order(count):
    rows = one_patient(drug={"START": "2012-01-01T00:00:00Z"}, lab={"DATE": "2010-08-02T10:00:00Z"})
    assert count(**rows) == 0
    rows["medications"].append(metformin("a", START="2010-01-01T00:00:00Z"))
    assert count(**rows) == 1


@pytest.mark.parametrize("name", ["Glucophage 500 MG Oral Tablet", "Janumet 50/1000 MG Oral Tablet"])
def test_metformin_written_only_as_a_brand_counts(count, name):
    assert count(**one_patient(drug={"DESCRIPTION": name})) == 1


def test_metformin_inside_a_combination_counts(count):
    assert count(**one_patient(drug={"DESCRIPTION": "metformin 500 MG / sitagliptin 50 MG Oral Tablet"})) == 1


def test_a_patient_with_many_matching_rows_counts_once(count):
    rows = one_patient()
    rows["conditions"].append(diabetes("a", START="2006-01-01"))
    rows["medications"].append(metformin("a", START="2011-01-01T00:00:00Z"))
    rows["observations"] += [hba1c("a", DATE=f"2012-01-0{day}T00:00:00Z") for day in range(1, 6)]
    assert count(**rows) == 1


@pytest.mark.parametrize(
    "bad_row",
    [
        {"drug": {"START": "2010-02-30T00:00:00Z"}},
        {"drug": {"START": "03/04/2010"}},
        {"lab": {"VALUE": "48"}},
        {"lab": {"UNITS": "mg"}},
        {"lab": {"UNITS": ""}},
        {"lab": {"PATIENT": "nobody"}},
        {"condition": {"PATIENT": "nobody"}},
    ],
)
def test_a_removed_row_cannot_make_a_patient_count(count, bad_row):
    assert count(**one_patient(**bad_row)) == 0


def test_age_is_worked_out_before_dates_are_shifted(count, monkeypatch):
    """Sixty days later the leap day drops out of the gap, so shifted dates would give 17."""
    born, started, shift = date(1994, 2, 1), date(2012, 2, 1), timedelta(days=60)
    assert (started + shift).replace(year=1994) < born + shift
    monkeypatch.setattr(pipeline.privacy, "days_to_shift", lambda key, patient_id: shift.days)
    assert count(**one_patient(person={"BIRTHDATE": str(born)}, drug={"START": f"{started}T00:00:00Z"},
                               lab={"DATE": "2012-02-02T00:00:00Z"})) == 1


def test_shifting_dates_does_not_change_the_answer(count):
    rows = {"patients": [], "conditions": [], "medications": [], "observations": []}
    for number in range(40):
        name = f"patient {number}"
        rows["patients"].append(patient(name, BIRTHDATE=str(date(1992, 3, 1) + timedelta(days=number))))
        rows["conditions"].append(diabetes(name))
        rows["medications"].append(metformin(name))
        rows["observations"].append(hba1c(name, DATE=str(date(2010, 3, 8) + timedelta(days=number % 5))))
    shifted = count(**rows, shift_dates=True)
    assert shifted == count(**rows, shift_dates=False)
    assert 0 < shifted < 40

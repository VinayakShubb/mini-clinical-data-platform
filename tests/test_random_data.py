"""Messy random folders. The pipeline and check_answer.py must agree on every one, and no row may go missing."""

import random

import pytest
from conftest import diabetes, hba1c, metformin, patient

from check_answer import count_patients
from pipeline.query import Question, groups_after_each_condition, open_store
from run import RESEARCH_QUESTION, STORE_NAME, build_store

# Values close to every limit, and values that must be removed.
BIRTH_DATES = ["1992-03-09", "1992-03-10", "1992-03-11", "1992-02-29", "", "1960-02-30", "2999-01-01"]
STARTS = ["2010-03-10T23:59:59Z", "2010-03-10 08:00", "2010-03-11T00:00:00Z", "2010-02-30", "10/03/2010", "",
          "2999-01-01", "1950-01-01"]
TEST_DATES = ["2010-03-10T23:59:59Z", "2010-03-11T00:00:00Z", "2009-01-01", "2010-13-01", "", "2999-01-01"]
VALUES = ["5.7", "5.70", "5.71", "5.699", "38", "39", "48", "2", "1.9", "25", "25.1", "", "high", "nan", "1e1", "-6"]
UNITS = ["mmol/mol", "", "mg"]
DRUGS = ["metFORMIN 500 MG / sitagliptin 50 MG Oral Tablet", "Glucophage 500 MG Oral Tablet",
         "Aspirin 81 MG Oral Tablet", "", "Metfromin 500 MG", "Tab Metformin 500 mg", "aspirin 5 MG / Glycomet 5 MG"]
DRUG_CODES = ["no such code", "", "198211"]


def random_rows(seed):
    """Start from 25 patients who match the question, then spoil about a quarter of all fields."""
    chance = random.Random(seed)

    def spoil(good, others):
        return chance.choice(others) if chance.random() < 0.25 else good

    ids = [f"patient {number}" for number in range(25)]
    rows = {"patients": [], "conditions": [], "medications": [], "observations": []}
    for name in ids:
        others = ["nobody", "", chance.choice(ids)]
        rows["patients"].append(patient(spoil(name, others), BIRTHDATE=spoil("1960-01-01", BIRTH_DATES)))
        rows["conditions"].append(diabetes(spoil(name, others), START=spoil("2005-01-01", STARTS),
                                           CODE=spoil("44054006", ["1", ""])))
        for _ in range(2):
            rows["medications"].append(metformin(spoil(name, others), START=spoil("2010-03-10T08:00:00Z", STARTS),
                                                 DESCRIPTION=spoil("Metformin 500 MG Oral Tablet", DRUGS),
                                                 CODE=spoil("860975", DRUG_CODES)))
        for _ in range(3):
            rows["observations"].append(hba1c(
                spoil(name, others), DATE=spoil("2010-03-12T08:00:00Z", TEST_DATES), VALUE=spoil("6.4", VALUES),
                UNITS=spoil("%", UNITS), TYPE=spoil("numeric", ["text"]), CODE=spoil("4548-4", ["2339-0"])))
    for file_rows in rows.values():
        file_rows += chance.choices(file_rows, k=5)
    return rows


@pytest.mark.parametrize("seed", range(30))
def test_both_methods_agree_and_every_row_is_accounted_for(data_folder, tmp_path, seed):
    rows = random_rows(seed)
    folder = data_folder(**rows)
    totals, _ = build_store(folder, tmp_path / "output")
    for total in totals:
        assert total["read"] == len(rows[total["file"]]) == total["kept"] + total["removed"]
    question = Question.model_validate_json(RESEARCH_QUESTION.read_text(encoding="utf-8"))
    with open_store(tmp_path / "output" / STORE_NAME) as store:
        matching = len(groups_after_each_condition(store, question)[-1][1])
    assert matching == count_patients(folder)
    # A folder where nobody or everybody matches would prove little.
    assert 0 < matching < 25

import pytest
from conftest import diabetes, hba1c, metformin, patient
from pydantic import ValidationError

from pipeline.query import HIDDEN, REFUSAL, Question, answer, open_store, start_history
from run import STORE_NAME, build_store


@pytest.fixture
def ask(data_folder, tmp_path):
    """A function that writes a small folder and returns another function to ask it questions."""
    stores = []

    def prepare(**rows_by_file):
        build_store(data_folder(**rows_by_file), tmp_path / "output")
        store = open_store(tmp_path / "output" / STORE_NAME)
        stores.append(store)
        history = start_history(store)
        return lambda **fields: answer(store, Question(**fields), history)

    yield prepare
    for store in stores:
        store.close()


def names(count):
    return [f"patient {number}" for number in range(count)]


@pytest.mark.parametrize("matching, expected", [(0, None), (1, None), (9, None), (10, 10), (11, 11)])
def test_fewer_than_10_patients_are_refused_with_one_message(ask, matching, expected):
    question = ask(patients=[patient(name) for name in names(30)], conditions=[diabetes(n) for n in names(matching)])
    result = question(diagnosis="44054006")
    assert result["count"] == expected
    if expected is None:
        assert result == {"count": None, "message": REFUSAL, "steps": []}


def test_an_unknown_drug_looks_the_same_as_a_rare_one(ask):
    question = ask(patients=[patient(name) for name in names(30)], medications=[metformin(n) for n in names(3)])
    assert question(drug="metformin") == question(drug="no such drug")


def test_a_question_too_close_to_an_earlier_one_is_refused(ask):
    """57 on metformin and 56 of them over 19 would show that exactly one is younger."""
    people = [patient(name, BIRTHDATE="1960-01-01") for name in names(57)]
    people[0]["BIRTHDATE"] = "1991-06-01"
    question = ask(patients=people + [patient(f"other {n}") for n in range(20)],
                   medications=[metformin(name) for name in names(57)])
    assert question(drug="metformin")["count"] == 57
    assert question(drug="metformin", min_age_at_first_drug=19) == {"count": None, "message": REFUSAL, "steps": []}


def test_a_group_of_almost_everyone_is_refused(ask):
    question = ask(patients=[patient(name) for name in names(30)], conditions=[diabetes(n) for n in names(27)])
    assert question(diagnosis="44054006")["count"] is None


def test_the_same_question_can_be_asked_again(ask):
    question = ask(patients=[patient(name) for name in names(30)], conditions=[diabetes(n) for n in names(12)])
    assert question(diagnosis="44054006") == question(diagnosis="44054006")


def test_a_step_close_to_the_answer_is_hidden(ask):
    question = ask(
        patients=[patient(name) for name in names(60)],
        conditions=[diabetes(name) for name in names(40)],
        medications=[metformin(name) for name in names(25)],
        observations=[hba1c(name) for name in names(20)],
    )
    result = question(diagnosis="44054006", drug="metformin", lab="4548-4")
    assert [step["patients"] for step in result["steps"]] == [40, HIDDEN, 20]


def test_one_result_must_meet_both_lab_limits(ask):
    low_and_high = [hba1c(name, VALUE=value) for name in names(12) for value in ("5", "9")]
    question = ask(patients=[patient(name) for name in names(30)], observations=low_and_high)
    assert question(lab="4548-4", lab_above=6, lab_below=8)["count"] is None
    assert question(lab="4548-4", lab_above=8)["count"] == 12


def test_gender_and_drug_filters(ask):
    people = [patient(name, GENDER="F" if number < 12 else "M") for number, name in enumerate(names(30))]
    question = ask(patients=people, medications=[metformin(name) for name in names(30)])
    assert question(drug=" Metformin ", gender="F")["count"] == 12


@pytest.mark.parametrize(
    "fields",
    [
        {"diagnosis": "44054006", "patient_id": "a"},
        {"diagnosis": "44054006", "name": "Somebody"},
        {},
        {"gender": "anyone"},
        {"min_age_at_first_drug": 18, "diagnosis": "44054006"},
        {"drug": "metformin", "min_age_at_first_drug": 91},
        {"drug": "metformin", "min_age_at_first_drug": -1},
        {"diagnosis": "44054006", "lab_above": 5.7},
        {"lab": "4548-4", "lab_after_first_drug": True},
        {"lab": "4548-4", "lab_above": float("nan")},
    ],
)
def test_a_question_that_cannot_be_answered_safely_is_rejected(fields):
    with pytest.raises(ValidationError):
        Question(**fields)


def test_sql_in_a_field_is_only_text(ask):
    question = ask(patients=[patient(name) for name in names(30)], medications=[metformin(n) for n in names(30)])
    assert question(drug="x'] ) OR 1=1 --")["count"] is None
    assert question(drug="metformin")["count"] == 30

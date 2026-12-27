"""A typed sentence must become exactly the question it says, or no question at all."""

import random

import duckdb
import pytest

from pipeline.query import Question
from pipeline.understand import understand
from run import RESEARCH_QUESTION

NAMES = [
    ("diagnosis", "44054006", "Diabetes"), ("diagnosis", "59621000", "Hypertension"), ("diagnosis", "90560007", "Gout"),
    ("diagnosis", "271737000", "Anemia (disorder)"), ("diagnosis", "124171000119105", "Chronic intractable migraine without aura"),
    ("diagnosis", "444814009", "Viral sinusitis (disorder)"), ("diagnosis", "233678006", "Childhood asthma"),
    ("drug", "metformin", "metformin"), ("drug", "insulin", "insulin"), ("drug", "vitamin b 12", "vitamin b 12"),
    ("drug", "calcium carbonate", "calcium carbonate"),
    ("lab", "4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood"), ("lab", "8480-6", "Systolic Blood Pressure"),
    ("lab", "2339-0", "Glucose"), ("lab", "2345-7", "Glucose [Mass/volume] in Serum or Plasma"),
    ("lab", "49765-1", "Calcium"), ("lab", "38265-5", "DXA [T-score] Bone density"),
]
UNITS = {"4548-4": "%", "8480-6": "mm[Hg]", "2339-0": "mg/dL", "2345-7": "mg/dL", "49765-1": "mg/dL", "38265-5": "{T-score}"}


@pytest.fixture(scope="module")
def store():
    """The two tables that reading a sentence needs. There are no patients in it at all."""
    with duckdb.connect() as store:
        store.execute("CREATE TABLE names (kind VARCHAR, code VARCHAR, name VARCHAR)")
        store.executemany("INSERT INTO names VALUES (?, ?, ?)", NAMES)
        store.execute("CREATE TABLE observations (code VARCHAR, unit VARCHAR)")
        store.executemany("INSERT INTO observations VALUES (?, ?)", list(UNITS.items()))
        yield store


def test_the_research_question_typed_as_in_the_brief(store):
    typed = ("How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one "
             "HbA1c above 5.7% after their first metformin date?")
    expected = Question.model_validate_json(RESEARCH_QUESTION.read_text(encoding="utf-8"))
    assert Question(**understand(store, typed)["question"]) == expected


@pytest.mark.parametrize(
    "typed, question",
    [
        ("women with gout", {"gender": "F", "diagnosis": "90560007"}),
        ("How many men have high blood pressure?", {"gender": "M", "diagnosis": "59621000"}),
        ("over 60s", None),
        ("patients over 60 on insulin", {"drug": "insulin", "min_age_at_first_drug": 61}),
        ("patients aged 60 or over on insulin", {"drug": "insulin", "min_age_at_first_drug": 60}),
        ("insulin, 60+ years old", {"drug": "insulin", "min_age_at_first_drug": 60}),
        ("adults over 60 on insulin", {"drug": "insulin", "min_age_at_first_drug": 61}),
        ("adults on vitamin B12", {"drug": "vitamin b 12", "min_age_at_first_drug": 18}),
        ("calcium above 9", {"lab": "49765-1", "lab_above": 9}),
        ("calcium carbonate", {"drug": "calcium carbonate"}),
        ("systolic between 120 and 140", {"lab": "8480-6", "lab_above": 120, "lab_below": 140}),
        ("systolic over 140 mmHg", {"lab": "8480-6", "lab_above": 140}),
        ("DXA below -2.5", {"lab": "38265-5", "lab_below": -2.5}),
        ("chronic intractable migraine without aura", {"diagnosis": "124171000119105"}),
        ("anaemia", None),
    ],
)
def test_ordinary_sentences(store, typed, question):
    assert understand(store, typed)["question"] == question


@pytest.mark.parametrize(
    "typed",
    [
        "patients without diabetes", "patients who don't have diabetes", "women or men with gout", "non-diabetic women",
        "no gout", "family history of gout", "US patients with gout",
        "latest HbA1c above 7", "first HbA1c above 7", "average HbA1c above 7", "HbA1c never above 7", "HbA1c not above 7",
        "HbA1c above 7 before metformin", "HbA1c above 7 when starting metformin", "HbA1c above 7 at first metformin",
        "HbA1c above 53 mmol/mol", "HbA1c of 7 or over", "HbA1c at least 7", "HbA1c >= 7", "HbA1c above 7,5", "HbA1c above 1e5",
        "patients under 40 on insulin", "patients aged 40 on insulin", "patients aged 18 to 65 on insulin",
        "insulin above 500", "insulin after 60", "diabetes after insulin and HbA1c above 7", "insulin aged 18 or over at first gout",
        "patients who stopped insulin", "two HbA1c above 7", "is Somebody Private diabetic", "", "?", "how many patients",
    ],
)
def test_a_sentence_we_can_not_answer_exactly_makes_no_question(store, typed):
    reply = understand(store, typed)
    assert reply["question"] is None and reply["problem"]


def random_question(chance):
    """A question and one of many ways to type it."""
    question, before, after = {}, [], []
    drug = chance.choice([None, "metformin", "insulin", "vitamin b 12"])
    person = chance.choice(["patients", "people", "women", "men"])
    if person in ("women", "men"):
        question["gender"] = "F" if person == "women" else "M"
    if drug:
        question["drug"] = drug
        after.append(chance.choice(["on {}", "who took {}", "taking {}", "who have been given {}"]).format(drug))
        if chance.random() < 0.6:
            age = chance.randint(1, 89)
            question["min_age_at_first_drug"] = age
            when = chance.choice(["", f" when they started {drug}", " at the first dose"])
            wordings = [f"aged {age} or over{when}", f"{age} or older{when}", f"aged {age}+", f"over {age - 1}", f"at least {age} years old"]
            before.append(chance.choice(wordings))
    if chance.random() < 0.6:
        code, wordings = chance.choice([("44054006", ["diabetes", "type 2 diabetes"]), ("59621000", ["Hypertension", "high blood pressure"]),
                                        ("271737000", ["anemia", "Anemia (disorder)"])])
        question["diagnosis"] = code
        after.append(chance.choice(["with ", "who have ", "diagnosed with "]) + chance.choice(wordings))
    if chance.random() < 0.6 or not question:
        code, wordings, unit = chance.choice([("4548-4", ["HbA1c", "a1c"], "%"), ("8480-6", ["systolic blood pressure", "systolic"], " mmHg")])
        above, below = chance.randint(1, 99) / 10, chance.randint(100, 200) / 10
        limits = chance.choice(["above", "below", "both", "none"])
        question["lab"] = code
        text = f"with {chance.choice(['a ', 'at least one ', 'any ', ''])}{chance.choice(wordings)}"
        if limits in ("above", "both"):
            question["lab_above"] = above
        if limits in ("below", "both"):
            question["lab_below"] = below
        text += {"above": f" {chance.choice(['above', 'over', 'more than', '>'])} {above}{chance.choice(['', unit])}",
                 "below": f" {chance.choice(['below', 'under', 'less than', '<'])} {below}{chance.choice(['', unit])}",
                 "both": f" between {above} and {below}", "none": ""}[limits]
        if drug and chance.random() < 0.5:
            question["lab_after_first_drug"] = True
            text += chance.choice([" after the first dose", f" after starting {drug}", f" after their first {drug} date"])
        after.append(text)
    chance.shuffle(after)
    return question, [person, *before, *after]


def test_many_wordings_of_random_questions_are_read_exactly(store):
    chance = random.Random(3)
    for _ in range(600):
        question, parts = random_question(chance)
        typed = chance.choice(["", "How many ", "Count the ", "show me "]) + chance.choice([" ", ", "]).join(parts) + chance.choice(["", "?", "."])
        assert understand(store, typed)["question"] == question, typed


@pytest.mark.parametrize("word", ["not", "without", "never", "or", "except", "before", "latest", "stopped", "family", "Somebody", "12"])
def test_an_extra_word_anywhere_is_never_skipped(store, word):
    """Adding a word may stop a question or be part of it. It must never leave the question unchanged."""
    chance = random.Random(word)
    for _ in range(60):
        question, parts = random_question(chance)
        words = " ".join(parts).split()
        words.insert(chance.randint(0, len(words)), word)
        assert understand(store, " ".join(words))["question"] != question, " ".join(words)


def test_a_test_with_two_meanings_is_asked_about_and_the_choice_works(store):
    reply = understand(store, "women with glucose above 126")
    assert reply["question"] is None
    chosen = [understand(store, option["text"])["question"]["lab"] for option in reply["options"]]
    assert sorted(chosen) == ["2339-0", "2345-7"]


@pytest.mark.parametrize("typed, name", [("on metfromin", "metformin"), ("with asthma", "Childhood asthma"), ("sinusitis", "Viral sinusitis (disorder)")])
def test_a_misspelled_or_partial_name_gets_a_suggestion(store, typed, name):
    options = understand(store, typed)["options"]
    assert [option["label"] for option in options] == [name]
    assert understand(store, options[0]["text"])["question"]


def test_a_suggestion_keeps_the_word_without(store):
    option = understand(store, "women without asthma")["options"][0]
    assert option["text"] == "women without Childhood asthma"
    assert understand(store, option["text"])["question"] is None


def test_short_sentences_build_on_the_question_before(store):
    first = Question(diagnosis="44054006", drug="metformin", gender="F")
    assert understand(store, "only 60 or older", first)["question"] == {
        "diagnosis": "44054006", "drug": "metformin", "gender": "F", "min_age_at_first_drug": 60}
    assert understand(store, "what about men?", first)["question"]["gender"] == "M"
    assert understand(store, "men with gout", first)["question"] == {"gender": "M", "diagnosis": "90560007"}
    assert understand(store, "and hypertension", first)["question"] is None
    assert understand(store, "what about hypertension", first)["question"]["diagnosis"] == "59621000"


def test_another_lab_test_does_not_keep_the_old_limit(store):
    first = Question(drug="metformin", lab="4548-4", lab_above=5.7, lab_after_first_drug=True)
    assert understand(store, "and only after the first dose", Question(drug="metformin", lab="4548-4"))["question"]["lab_after_first_drug"]
    assert understand(store, "and below 9", first)["question"] is None
    assert understand(store, "what about systolic?", first)["question"] == {"drug": "metformin", "lab": "8480-6"}


def test_an_earlier_question_about_a_rare_test_tells_nothing(store):
    """Its unit would show that at least one patient had it."""
    reply = understand(store, "only women", Question(lab="rare test"))
    assert reply["question"] is None and "rare" not in str(reply)

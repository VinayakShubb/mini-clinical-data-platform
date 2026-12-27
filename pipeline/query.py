"""Answer one question with a count of patients, or refuse it."""

from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from pipeline.privacy import OLDEST_AGE_SHOWN, SMALLEST_GROUP

# One message for every refusal, zero included, so that it never says how many there were.
REFUSAL = f"Refused: fewer than {SMALLEST_GROUP} patients, or too close to a group already counted."
HIDDEN = "hidden"


class Question(BaseModel):
    """Every field narrows the group. Fields not listed here, such as patient_id, are rejected."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    diagnosis: str | None = Field(None, description="SNOMED code, for example 44054006")
    drug: str | None = Field(None, description="Generic name, for example metformin")
    min_age_at_first_drug: int | None = Field(None, ge=0, le=OLDEST_AGE_SHOWN)
    gender: Literal["F", "M"] | None = None
    lab: str | None = Field(None, description="LOINC code, for example 4548-4")
    lab_above: float | None = None
    lab_below: float | None = None
    lab_after_first_drug: bool = False

    @model_validator(mode="after")
    def check_fields_that_need_each_other(self):
        if not (self.diagnosis or self.drug or self.gender or self.lab):
            raise ValueError("give at least one of diagnosis, drug, gender or lab")
        if not self.drug and (self.min_age_at_first_drug is not None or self.lab_after_first_drug):
            raise ValueError("min_age_at_first_drug and lab_after_first_drug need a drug")
        if not self.lab and (self.lab_above is not None or self.lab_below is not None or self.lab_after_first_drug):
            raise ValueError("lab_above, lab_below and lab_after_first_drug need a lab")
        return self


def open_store(store_path):
    return duckdb.connect(str(store_path), read_only=True)


def patients_with(store, sql, values=()):
    return frozenset(row[0] for row in store.execute(sql, list(values)).fetchall())


def everyone(store):
    return patients_with(store, "SELECT patient FROM patients")


def groups_after_each_condition(store, question):
    """The patients left after each condition, in order. Each group sits inside the one before it."""
    drug = question.drug.strip().lower() if question.drug else None
    conditions = []
    if question.diagnosis:
        conditions.append((f"diagnosis {with_name(store, question.diagnosis)}", patients_with(
            store, "SELECT patient FROM conditions WHERE code = ?", [question.diagnosis])))
    if drug:
        conditions.append((f"started {drug}", patients_with(
            store, "SELECT patient FROM medications WHERE list_contains(ingredients, ?)", [drug])))
    if question.min_age_at_first_drug is not None:
        conditions.append((f"aged {question.min_age_at_first_drug} or over at first {drug}", patients_with(
            store,
            "SELECT patient FROM medications WHERE list_contains(ingredients, ?) GROUP BY patient "
            "HAVING arg_min(age, start_date) >= ?",
            [drug, question.min_age_at_first_drug])))
    if question.gender:
        conditions.append((f"gender {question.gender}", patients_with(
            store, "SELECT patient FROM patients WHERE gender = ?", [question.gender])))
    if question.lab:
        conditions.append((describe_lab(store, question, drug), patients_with_lab(store, question, drug)))

    groups = []
    group = everyone(store)
    for description, matching_patients in conditions:
        group = group & matching_patients
        groups.append((description, group))
    return groups


def with_name(store, code):
    """The code with its name, when enough patients share it to be on the list of names."""
    names = store.execute("SELECT name FROM names WHERE code = ?", [code]).fetchall()
    return f"{names[0][0]} ({code})" if names else code


def describe_lab(store, question, drug):
    description = f"lab {with_name(store, question.lab)}"
    if question.lab_above is not None:
        description += f" above {question.lab_above}"
    if question.lab_below is not None:
        description += f" below {question.lab_below}"
    return description + (f" after first {drug}" if question.lab_after_first_drug else "")


def patients_with_lab(store, question, drug):
    """Patients with one result that meets every lab condition at once."""
    sql = """
        SELECT patient FROM observations
        LEFT JOIN (SELECT patient, min(start_date) AS first_date FROM medications
                   WHERE list_contains(ingredients, $drug) GROUP BY patient) USING (patient)
        WHERE code = $lab
            AND ($above IS NULL OR number > $above)
            AND ($below IS NULL OR number < $below)
            AND (NOT $after_first_drug OR date > first_date)
    """
    values = {"drug": drug, "lab": question.lab, "above": question.lab_above, "below": question.lab_below,
              "after_first_drug": question.lab_after_first_drug}
    return frozenset(row[0] for row in store.execute(sql, values).fetchall())


def is_safe_to_show(group, groups_shown):
    """False for a small group, and for one that differs from a shown group by a few patients.

    Subtracting two counts gives the size of the difference, so the difference must not be small either.
    """
    if len(group) < SMALLEST_GROUP:
        return False
    return all(len(group ^ shown) == 0 or len(group ^ shown) >= SMALLEST_GROUP for shown in groups_shown)


def answer(store, question, groups_shown):
    """Return the count and the working, or a refusal. Adds every group it shows to groups_shown."""
    # The report shows how many patients there are, so a group can be subtracted from everyone too.
    groups_shown.add(everyone(store))
    groups = groups_after_each_condition(store, question)
    if not is_safe_to_show(groups[-1][1], groups_shown):
        return {"count": None, "message": REFUSAL, "steps": []}
    steps = []
    # The last step is the answer, so it is shown first and the earlier steps give way to it.
    for description, group in reversed(groups):
        if is_safe_to_show(group, groups_shown):
            groups_shown.add(group)
            steps.insert(0, {"condition": description, "patients": len(group)})
        else:
            steps.insert(0, {"condition": description, "patients": HIDDEN})
    return {"count": len(groups[-1][1]), "message": "Counted.", "steps": steps}

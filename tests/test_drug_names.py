import pytest

from pipeline.drug_names import ingredients_of


@pytest.mark.parametrize(
    "drug_name, ingredients",
    [
        ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", ["metformin"]),
        ("PACLitaxel 100 MG Injection", ["paclitaxel"]),
        ("Acetaminophen/Hydrocodone", ["acetaminophen", "hydrocodone"]),
        ("sacubitril 97 MG / valsartan 103 MG Oral Tablet", ["sacubitril", "valsartan"]),
        ("1 ML Epoetin Alfa 4000 UNT/ML Injection [Epogen]", ["epoetin alfa"]),
        ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", ["albuterol"]),
        ("Levora 0.15/30 28 Day Pack", ["ethinyl estradiol", "levonorgestrel"]),
        ("Sodium Chloride 9 MG/ML Injectable Solution", ["sodium chloride"]),
        ("Vitamin B 12 5 MG/ML Injectable Solution", ["vitamin b 12"]),
    ],
)
def test_full_name_becomes_its_ingredients(drug_name, ingredients):
    assert ingredients_of(drug_name) == ingredients


def test_metformin_inside_a_combination_is_found():
    name = "Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet [Janumet]"
    assert ingredients_of(name) == ["metformin", "sitagliptin"]


def test_metformin_beside_a_known_name_is_still_found():
    assert ingredients_of("Insulin Lispro 100 UNT/ML / Metformin 500 MG Injection") == ["insulin", "metformin"]


def test_a_name_with_only_strength_and_form_has_no_ingredient():
    assert ingredients_of("500 MG Oral Tablet") == []

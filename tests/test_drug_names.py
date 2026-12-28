import pytest

from pipeline.drug_names import NAME_OF_CODE, OFFICIAL_NAMES, are_official, find_ingredients, ingredients_of
from update_drug_names import names_to_save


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
        ("Vitamin B 12 5 MG/ML Injectable Solution", ["vitamin b12"]),
        ("Glucophage 500 MG Oral Tablet", ["metformin"]),
        ("Verzenio 100 MG Oral Tablet", ["abemaciclib"]),
        ("NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring", ["ethinyl estradiol", "etonogestrel"]),
        ("Jolivette 28 Day Pack", ["norethindrone"]),
        ("potassium chloride 10 MEQ Extended Release Oral Tablet", ["potassium chloride"]),
        ("sodium hyaluronate 10 MG/ML Prefilled Syringe", ["hyaluronate"]),
        ("menthol 5 MG Medicated Lozenge", ["menthol"]),
        ("1.7 ML denosumab-bbdz 70 MG/ML Injection", ["denosumab"]),
        ("Tab Metformin 500 mg", ["metformin"]),
        ("Osmotic 24 HR metformin hydrochloride 500 MG Extended Release Oral Tablet", ["metformin"]),
        ("dexamethasone sodium phosphate 4 MG/ML Injectable Solution", ["dexamethasone"]),
        ("Paracetamol 500 MG Oral Tablet", ["acetaminophen"]),
        ("salbutamol 2 MG Oral Tablet", ["albuterol"]),
        ("Never Heard Of It 5 MG Oral Tablet", ["never heard of it"]),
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


@pytest.mark.parametrize(
    "drug_name, official",
    [
        ("Glucophage 500 MG Oral Tablet", True),
        ("insulin glargine 100 UNT/ML", True),
        ("Metfromin 500 MG Oral Tablet", False),
        ("Metformin 500 MG / Metfromin 5 MG Oral Tablet", False),
        ("500 MG Oral Tablet", False),
    ],
)
def test_a_name_that_is_in_no_list_is_noticed(drug_name, official):
    assert are_official(ingredients_of(drug_name)) == official


@pytest.mark.parametrize(
    "drug_name, code, ingredients, found_by",
    [
        ("Metfromin 500 MG Oral Tablet", "860975", ["metformin"], "code"),
        ("Yazz 28 Day Pack", "748856", ["drospirenone", "ethinyl estradiol"], "code"),
        ("", "860975", ["metformin"], "code"),
        ("Aspirin 81 MG Oral Tablet", "860975", ["aspirin"], "name"),
        ("Metfromin 500 MG Oral Tablet", "no such code", ["metfromin"], "NOT FOUND"),
        ("", "no such code", [], "NOT FOUND"),
    ],
)
def test_the_code_is_used_only_when_the_name_is_unknown(drug_name, code, ingredients, found_by):
    assert find_ingredients(drug_name, code) == (ingredients, found_by)


def test_the_list_of_codes_is_the_official_one():
    assert len(NAME_OF_CODE) > 25_000


def test_names_to_save():
    brands = [
        ("Yaz 28 Day", ["ethinyl estradiol", "drospirenone", "inert ingredients"]),
        ("Two In One 5/10 7 Day", ["Aspirin"]), ("Two In One 5/20 7 Day", ["Aspirin", "caffeine"]),
        ("Aspirin", ["caffeine"]), ("Nothing Known", []),
    ]
    assert dict(names_to_save(["Aspirin", "insulin, regular, human", "Resin (corn; dry)"], brands)) == {
        "yaz": "drospirenone; ethinyl estradiol",
        "aspirin": "aspirin",
        "insulin regular human": "insulin, regular, human",
        "resin (corn; dry)": "resin (corn, dry)",
    }


def test_every_ingredient_of_a_brand_is_an_official_ingredient():
    names_of_one = {names[0] for names in OFFICIAL_NAMES.values() if len(names) == 1}
    assert len(OFFICIAL_NAMES) > 15_000
    assert all(name in names_of_one for names in OFFICIAL_NAMES.values() for name in names)

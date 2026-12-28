"""Turn a full drug name into its generic ingredients."""

import csv
import re
from pathlib import Path

RULES = Path(__file__).parent.parent / "rules"

BRAND_IN_BRACKETS = re.compile(r"\[.*?\]")
APPROVAL_NUMBER = re.compile(r"\bnda\d+")
UNITS = "mg|mcg|g|ml|meq|mci|mmol|unt|hr|actuat|day"
STRENGTH = re.compile(rf"\d[\d.,/+]*\s*({UNITS})\b(/({UNITS})\b)?")
# Strengths written without a unit, such as 0.15/30 or 1+50.
BARE_STRENGTH = re.compile(r"\d[\d.]*[/+][\d.]+")
# Newer drugs carry four letters for the maker, as in trastuzumab-oysk.
MAKER_LETTERS = re.compile(r"(?<=[a-z])-[a-z]{4}\b")


def read_names(file_name):
    with open(RULES / file_name, encoding="utf-8", newline="") as file:
        return {row["written_as"]: row["ingredients"].split("; ") for row in csv.DictReader(file)}


OUR_NAMES = read_names("our_drug_names.csv")
# Every ingredient and brand in RxNorm, the official US list. update_drug_names.py makes this file.
OFFICIAL_NAMES = read_names("rxnorm_names.csv")
with open(RULES / "rxnorm_codes.csv", encoding="utf-8", newline="") as file:
    NAME_OF_CODE = {row["code"]: row["name"] for row in csv.DictReader(file)}
OFFICIAL_INGREDIENTS = {ingredient for names in (OUR_NAMES, OFFICIAL_NAMES) for found in names.values() for ingredient in found}
EXTRA_WORDS = set((RULES / "words_to_drop.txt").read_text(encoding="utf-8").split())


def find_ingredients(drug_name, code):
    """The ingredients, and whether the name or the code gave them.

    The name goes first, because one code in the given data belongs to another drug than its name says.
    """
    by_name = ingredients_of(drug_name)
    if are_official(by_name):
        return by_name, "name"
    by_code = ingredients_of(NAME_OF_CODE.get(code, ""))
    if are_official(by_code):
        return by_code, "code"
    return by_name, "NOT FOUND"


def ingredients_of(drug_name):
    ingredients = set()
    for part in without_strengths(drug_name).split("/"):
        ingredients.update(ingredients_in_part(part))
    return sorted(ingredients)


def are_official(ingredients):
    """False for a spelling mistake or a brand that is in no list."""
    return bool(ingredients) and OFFICIAL_INGREDIENTS.issuperset(ingredients)


def without_strengths(drug_name):
    name = drug_name.lower()
    for pattern in (BRAND_IN_BRACKETS, APPROVAL_NUMBER, STRENGTH, BARE_STRENGTH):
        name = pattern.sub(" ", name)
    return name


def ingredients_in_part(part):
    for written_as, ingredients in OUR_NAMES.items():
        if re.search(rf"\b{re.escape(written_as)}\b", part):
            return ingredients
    words = part.replace(",", " ").split()
    # The medicine mostly comes first, then the salt and the form. So drop words from the end until the name is known.
    # Only then start one word later, for names such as "Tab Metformin".
    for first in range(len(words)):
        for last in range(len(words), first, -1):
            name = " ".join(words[first:last])
            if name not in OFFICIAL_NAMES:
                name = MAKER_LETTERS.sub("", name)
            # "sodium hyaluronate" must not end as "sodium".
            if name in OFFICIAL_NAMES and name not in EXTRA_WORDS:
                return OFFICIAL_NAMES[name]
    name = " ".join(word for word in words if word not in EXTRA_WORDS)
    return [name] if name else []

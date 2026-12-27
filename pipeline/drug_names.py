"""Turn a full drug name into its generic ingredients."""

import csv
import re
from pathlib import Path

RULES = Path(__file__).parent.parent / "rules"

BRAND_IN_BRACKETS = re.compile(r"\[.*?\]")
APPROVAL_NUMBER = re.compile(r"\bnda\d+")
STRENGTH = re.compile(r"\d[\d.,/+]*\s*(mg|mcg|g|ml|unt|hr|actuat|day)\b(/(mg|ml|hr|actuat|day)\b)?")
# Strengths written without a unit, such as 0.15/30 or 1+50.
BARE_STRENGTH = re.compile(r"\d[\d.]*[/+][\d.]+")


def read_known_names():
    with open(RULES / "known_drug_names.csv", encoding="utf-8", newline="") as file:
        return {row["written_as"]: row["ingredients"].split("; ") for row in csv.DictReader(file)}


def read_extra_words():
    return set((RULES / "words_to_drop.txt").read_text(encoding="utf-8").split())


KNOWN_NAMES = read_known_names()
EXTRA_WORDS = read_extra_words()


def ingredients_of(drug_name):
    name = drug_name.lower()
    for pattern in (BRAND_IN_BRACKETS, APPROVAL_NUMBER, STRENGTH, BARE_STRENGTH):
        name = pattern.sub(" ", name)
    ingredients = set()
    for part in name.split("/"):
        ingredients.update(ingredients_in_part(part))
    return sorted(ingredients)


def ingredients_in_part(part):
    for written_as, ingredients in KNOWN_NAMES.items():
        if re.search(rf"\b{re.escape(written_as)}\b", part):
            return ingredients
    words = [word for word in part.split() if word not in EXTRA_WORDS]
    return [" ".join(words)] if words else []

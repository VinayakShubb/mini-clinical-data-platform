"""Save the names and codes of RxNorm, the official US list of medicines, in two files in rules/.

rxnorm_names.csv holds every ingredient and brand, and rxnorm_codes.csv the name behind every code of a product.

The pipeline never goes online. Run this only to get new medicines. It needs internet and about 20 minutes.
It sends RxNorm's own numbers, nothing from the patient data.

Usage: python update_drug_names.py
"""

import csv
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from pipeline.drug_names import RULES, without_strengths

RXNORM = "https://rxnav.nlm.nih.gov/REST"
# RxNorm allows 20 questions a second. Twenty workers that rest a second after each question stay below that.
AT_ONCE = 20
REST_SECONDS = 1
TRIES = 4


def ask(path):
    for wait in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(f"{RXNORM}/{path}", timeout=120) as answer:
                return json.load(answer)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            problem = error
            time.sleep(wait)
    raise SystemExit(f"RxNorm didn't answer ({problem}). Check the internet connection and run this again.")


def all_of_kind(kind):
    return ask(f"allconcepts.json?tty={kind}")["minConceptGroup"]["minConcept"]


def packs():
    """Code and brand of each pack. The brand is in brackets, as in "{...} Pack [Yaz 28 Day]"."""
    return [(pack["rxcui"], re.search(r"\[([^\[\]]+)\]$", pack["name"]).group(1)) for pack in all_of_kind("BPCK")]


def save(file_name, headings, rows):
    with open(RULES / file_name, "w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([headings, *rows])
    print(f"Saved {len(rows)} rows in {file_name}.")


def save_codes():
    """Every product with a strength, with and without a brand, and every pack."""
    products = [(product["rxcui"], product["name"]) for kind in ("SCD", "SBD") for product in all_of_kind(kind)]
    save("rxnorm_codes.csv", ("code", "name"), sorted(products + packs()))


def ingredients_of_brand(number):
    groups = ask(f"rxcui/{number}/related.json?tty=IN")["relatedGroup"].get("conceptGroup", [])
    time.sleep(REST_SECONDS)
    return [ingredient["name"] for group in groups for ingredient in group.get("conceptProperties", [])]


def as_looked_up(name):
    """The name as the pipeline looks for it: small letters, no strengths, no commas."""
    return " ".join(without_strengths(name).replace(",", " ").split())


def as_saved(ingredient):
    """Ingredients are saved with "; " between them, so a ";" inside a name becomes a comma."""
    return ingredient.lower().replace(";", ",")


def names_to_save(ingredients, brands):
    """Each name with its ingredients. `brands` holds pairs of a brand and its ingredients."""
    of_brand = {}
    for brand, inside in brands:
        # The pills without medicine in a pack are not something anyone asks about.
        known = sorted(as_saved(name) for name in inside if name != "inert ingredients")
        if known:
            of_brand.setdefault(as_looked_up(brand), set()).add("; ".join(known))
    # A brand sold with different ingredients can't be turned into one answer, so it is left out.
    names = {brand: found.pop() for brand, found in of_brand.items() if len(found) == 1}
    # An ingredient wins from a brand with the same name.
    names.update({as_looked_up(name): as_saved(name) for name in ingredients})
    names.pop("", None)
    return sorted(names.items())


def save_names():
    ingredients = [ingredient["name"] for ingredient in all_of_kind("IN")]
    brands = [(brand["rxcui"], brand["name"]) for brand in all_of_kind("BN")] + packs()
    with ThreadPoolExecutor(AT_ONCE) as pool:
        inside = list(pool.map(ingredients_of_brand, [number for number, _ in brands]))
    save("rxnorm_names.csv", ("written_as", "ingredients"), names_to_save(ingredients, zip([brand for _, brand in brands], inside)))


if __name__ == "__main__":
    save_codes()
    save_names()

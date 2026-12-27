"""Turn a typed sentence into a Question, without AI.

Known names, small words and number patterns are taken out one by one. Any word that is left over stops the
question, because skipping it could change the meaning: "without diabetes" would become "diabetes".
"""

import csv
import re
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from pipeline.privacy import OLDEST_AGE_SHOWN
from pipeline.query import Question

EVERYDAY_WORDS = Path(__file__).parent.parent / "rules" / "everyday_words.csv"
MOST_OPTIONS = 6

HELP = ('Each part narrows the group, so I can\'t use "or", "not" or "without". Ages work as "aged 40 or over", and '
        'results as "above 7" or "below 7". I count groups and can\'t look up one person.')

# Words that don't change which patients are meant.
SMALL_WORDS = set("""
    how many much number count find show give tell me i want to know please can you we there are is was were be been
    the a an of with and who whose that they their them he she his her it its have has had having do does did any also
    on in take takes taking took taken given prescribed use uses using used diagnosed suffer suffers suffering from
    history test tests result results level levels value values reading readings s , . ? ! ; : ' " ( ) - /
""".split())
# Words of time and logic. They are never a misspelled illness, so no names are suggested for them.
NOT_A_NAME = set("""or not no without never except before after since during first last latest under over above below
    between least most more less than when at up""".split())

GENDERS = {"F": r"(?:women|woman|females?)", "M": r"(?:men|man|males?)"}
# "Only women" adds to the question before it. "What about men" changes a part of it.
ADDS, CHANGES = r"^(?:and only|and|only|of those)(?!\S)", r"^(?:what|how) about(?!\S)"

NUMBER = r"(-?\d+(?:\.\d+)?)(?!\S)"
AGE = r"(\d{1,3})(?!\S)"
YEARS = r"(?: (?:years?|old|age))"
START = r"(?: (?:started|starting|start|began|dose|#drug))+"
WHEN_STARTED = rf"(?: (?:when|at)(?: first)?{START})?"
AFTER_START = rf"(?:after|since)(?: first)?{START}(?: date)?"

# Different wordings of one meaning become one sign. A typed "#" stays a separate word, so nobody can type a sign.
SIGNS = [
    (r"(?:at least one|one or more)(?!\S)", ""),
    (r"percent(?!\S)", "%"),
    (rf"between {NUMBER} and {NUMBER}", r"#above \1 #below \2"),
    (rf"at least {NUMBER}", r"\1 #up"),
    (rf"{NUMBER} \+", r"\1 #up"),
    (r"(?:or|and) older(?!\S)", "years #up"),
    (r"(?:or|and) (?:over|above|more)(?! than)(?!\S)", "#up"),
    (rf"older than (?={NUMBER})", "aged #above "),
    (rf"(?:above|over|more than|greater than|higher than|>) (?={NUMBER})", "#above "),
    (rf"(?:below|under|less than|lower than|<) (?={NUMBER})", "#below "),
    (rf"(?:patients?|people|persons?|{GENDERS['F']}|{GENDERS['M']})(?!\S)", "#who"),
    (rf"adults?(?= (?:aged?|#above|{NUMBER}))", "#who"),
    (r"adults?(?!\S)", "aged 18 #up"),
]


def words_of(text):
    """Small letters, one space between words, numbers and signs. "HbA1c" becomes "hba 1 c", in names too."""
    text = text.lower().replace("’", "'")
    return " ".join(re.findall(r"(?<![\w.)])-\d+(?:\.\d+)?|\d+(?:\.\d+)?|[a-z]+|\S", text))


def names_in(store):
    return {(kind, code): name for kind, code, name in store.execute("SELECT kind, code, name FROM names").fetchall()}


@lru_cache(maxsize=2)
def known_words(store):
    """Every wording for an illness, a drug or a lab test, with all it can mean."""
    names = names_in(store)
    known = {}
    for (kind, code), name in names.items():
        # "Anemia (disorder)" is also "anemia". "Glucose [Mass/volume] in Urine" is also "glucose".
        short = re.split(r" \[| in ", name)[0] if kind == "lab" else re.sub(r" \([a-z]+\)$", "", name)
        for wording in {name, short, code}:
            known.setdefault(words_of(wording), set()).add((kind, code))
    with open(EVERYDAY_WORDS, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            meanings = {(kind, code) for kind, code in names if code == row["code"]}
            if meanings:
                known[words_of(row["words"])] = meanings
    return known


def understand(store, text, previous=None):
    """Return the question and what it means in words, or the problem and some wordings to choose from."""
    names, known = names_in(store), known_words(store)
    sentence = words_of(text)
    adds, changes = re.search(ADDS, sentence), re.search(CHANGES, sentence)
    earlier = previous.model_dump(exclude_defaults=True) if previous and (adds or changes) else {}
    if any((kind, earlier[kind]) not in names for kind in ("diagnosis", "drug", "lab") if kind in earlier):
        return problem("I can't build on the question before this one. Please type the whole question.")
    sentence, found = replace_names(re.sub(f"{ADDS}|{CHANGES}", "", sentence), known)
    for wording, meanings in found.items():
        if len(meanings) > 1:
            return problem(f'"{wording}" can mean more than one thing. Which one?', text, wording, meanings, known, names)

    chosen = {}
    for kind in ("diagnosis", "drug", "lab", "gender"):
        values = {code for meanings in found.values() for found_kind, code in meanings if found_kind == kind}
        if kind == "gender":
            values = {gender for gender, words in GENDERS.items() if re.search(rf"(?<!\S){words}(?!\S)", sentence)}
        together = values | {earlier[kind]} if adds and kind in earlier else values
        if len(together) > 1:
            return problem(f"One question can use only one {kind}. This one has {len(together)}.")
        chosen.update({kind: value for value in values})

    numbers, left_over = read_numbers(sentence, unit_of(store, chosen.get("lab")))
    if left_over:
        wording, meanings = suggestions(left_over[0], known)
        listed = " and ".join(f'"{words}"' for words in left_over)
        counted_in = f" This lab test is counted in {unit_of(store, chosen['lab'])}." if "lab" in chosen else ""
        advice = "Did you mean one of these?" if meanings else HELP
        return problem(f"I didn't understand {listed}.{counted_in} {advice}", text, wording, meanings, known, names)
    if changes and "lab" in chosen:
        earlier = {field: value for field, value in earlier.items() if not field.startswith("lab")}
    return make_question({**earlier, **chosen, **numbers}, store, names)


def replace_names(sentence, known):
    """Swap each known name for its kind. Longest first, so "calcium carbonate" is not read as "calcium"."""
    found = {}
    for wording in sorted(known, key=len, reverse=True):
        kind = min(known[wording])[0]
        sentence, times = re.subn(rf"(?<!\S){re.escape(wording)}(?!\S)", f"#{kind}", sentence)
        if times:
            found[wording] = known[wording]
    return sentence, found


def read_numbers(sentence, unit):
    """Read the lab limits, the age and the order in time. Return them, and the words that nothing explains."""
    for wording, sign in SIGNS:
        sentence = re.sub(rf"(?<!\S){wording}", sign, sentence)
    sentence = " ".join(word for word in sentence.split() if word not in SMALL_WORDS)
    numbers = {}

    # A limit counts only right after its lab test, and "after the first dose" only right after the limit.
    unit_words = rf"(?: {spaced_out(unit)})?" if unit else ""
    lab = re.search(rf"(?<!\S)#lab(?: #above {NUMBER}{unit_words})?(?: #below {NUMBER}{unit_words})?( {AFTER_START})?(?!\S)", sentence)
    after_only = re.search(rf"^{AFTER_START}$", sentence)
    if lab and lab[1]:
        numbers["lab_above"] = float(lab[1])
    if lab and lab[2]:
        numbers["lab_below"] = float(lab[2])
    if (lab and lab[3]) or after_only:
        numbers["lab_after_first_drug"] = True

    # A number is an age only next to a word for a person or for years. "18 or over" includes 18, "over 18" doesn't.
    near_a_person = rf"(?:#who|aged?) {AGE}{YEARS}* #up{YEARS}*"
    near_years = rf"{AGE}(?:{YEARS}+ #up| #up{YEARS}+)"
    from_age = re.search(rf"(?<!\S)(?:{near_a_person}|{near_years}){WHEN_STARTED}(?!\S)", sentence)
    over_age = re.search(rf"(?<!\S)(?:#who|aged?) #above {AGE}{YEARS}*{WHEN_STARTED}(?!\S)", sentence)
    if from_age:
        numbers["min_age_at_first_drug"] = int(from_age[1] or from_age[2])
    elif over_age:
        numbers["min_age_at_first_drug"] = int(over_age[1]) + 1

    for match in (lab, after_only, from_age or over_age):
        if match:
            sentence = sentence.replace(match[0], "|", 1)
    sentence = re.sub(r"(?<!\S)(?:first )?(?:started|starting|start|began) (?=#drug)", "", sentence)
    left_over = [words.strip() for words in re.split(r"\||#(?:who|diagnosis|drug|lab)(?!\S)", sentence)]
    signs = {"#up": "or over", "#above": "above", "#below": "below"}
    return numbers, [" ".join(signs.get(word, word) for word in words.split()) for words in left_over if words]


def spaced_out(unit):
    """The unit "mm[Hg]" also matches "mmHg" and "mm Hg"."""
    return r"\s*".join(re.escape(letter) for letter in re.sub(r"[\[\]{}\s]", "", unit.lower()))


def unit_of(store, lab):
    row = store.execute("SELECT mode(unit) FROM observations WHERE code = ?", [lab]).fetchone()
    return row[0]


def make_question(fields, store, names):
    drug = fields.get("drug")
    if "min_age_at_first_drug" in fields and not drug:
        return problem("An age needs a drug, because it is the age on the day that drug was first taken.")
    if fields.get("lab_after_first_drug") and not (drug and "lab" in fields):
        return problem('"After the first dose" needs a drug and a lab test.')
    if not fields:
        return problem("Name an illness, a drug, a lab test or a gender. " + HELP)
    try:
        question = Question(**fields)
    except ValidationError:
        return problem(f"The highest age I can use is {OLDEST_AGE_SHOWN}, because older ages are stored as {OLDEST_AGE_SHOWN}.")
    return {"question": question.model_dump(exclude_defaults=True), "understood": in_words(question, store, names),
            "problem": None, "options": []}


def in_words(question, store, names):
    """Say the question back, so that a person can see at once if it was misread."""
    parts = []
    if question.gender:
        parts.append("women" if question.gender == "F" else "men")
    if question.diagnosis:
        parts.append(names["diagnosis", question.diagnosis])
    if question.drug:
        parts.append(f"has taken {question.drug}")
    if question.min_age_at_first_drug is not None:
        parts.append(f"aged {question.min_age_at_first_drug} or over at first {question.drug}")
    if question.lab:
        unit = unit_of(store, question.lab)
        limits = [f"{word} {limit:g} {unit}" for word, limit in (("above", question.lab_above), ("below", question.lab_below))
                  if limit is not None]
        when = f"on a day after first {question.drug}" if question.lab_after_first_drug else "at any time"
        parts.append(f"{names['lab', question.lab]} {' and '.join(limits) or 'tested'}, {when}")
    return parts


def suggestions(words, known):
    """The words that look like a name, and the names that hold them or are spelled almost like them."""
    words = [word for word in words.split() if len(word) > 2 and word.isalpha() and word not in NOT_A_NAME]
    for wanted in [words, *([word] for word in words)]:
        close = [wording for wording in known if wanted and set(wanted) <= set(wording.split())]
        close = close or get_close_matches(" ".join(wanted), known, n=3, cutoff=0.75)
        if close:
            return " ".join(wanted), [meaning for wording in sorted(close, key=len) for meaning in sorted(known[wording])]
    return "", []


def problem(message, text="", wording="", meanings=(), known=None, names=None):
    """The problem, and for each possible meaning the whole sentence again with that meaning filled in."""
    ends = [re.escape(word) for word in wording.split()]
    pattern = rf"\b{ends[0]}\b(?:.*?\b{ends[-1]}\b)?" if len(ends) > 1 else rf"\b{''.join(ends)}\b"
    options = []
    for kind, code in list(dict.fromkeys(meanings))[:MOST_OPTIONS]:
        name = names[kind, code]
        exact = name if len(known[words_of(name)]) == 1 else code
        sentence, times = re.subn(pattern, lambda found: exact, text, count=1, flags=re.IGNORECASE)
        if times:
            options.append({"label": name if exact == name else f"{name} ({code})", "text": sentence})
    return {"question": None, "understood": [], "problem": message, "options": options}

"""Read the ages, lab limits and order in time out of a typed sentence whose names are already swapped for signs.

Different wordings of one meaning first become one sign, and small words go:
    "women over 60 on #drug with #lab of at least 7"  becomes  "#who #above 60 #drug #lab 7 #up"
Then each pattern below takes out the part it knows. What is left over was not understood. Here that is "7 or over",
because a lab limit can only be above or below a number.
"""

import re

# Words that don't change which patients are meant.
SMALL_WORDS = set("""
    how many much number count find show give tell me i want to know please can you we there are is was were be been
    the a an of with and who whose that they their them he she his her it its have has had having do does did any also
    on in take takes taking took taken given prescribed use uses using used diagnosed suffer suffers suffering from
    history test tests result results level levels value values reading readings s , . ? ! ; : ' " ( ) - /
""".split())

GENDERS = {"F": r"(?:women|woman|females?)", "M": r"(?:men|man|males?)"}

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

"""Decide whether one more count can be shown, given every count shown before it.

Two allowed counts can be subtracted to size up a few patients, and four or eight can be added and subtracted to do
the same. So a new count has to pass two checks:

1. Sums of up to four counts, the new one included, are all tried. None may leave 1 to 9 patients.
2. For longer sums there are too many to try. So every count is kept as an equation, and all of them are solved
   together like school algebra. No solved equation may be about 1 to 9 patients.
"""

from bisect import bisect_left

from pipeline.privacy import SMALLEST_GROUP

# Equations are kept as remainders of this large prime. That allows exact division without slow fractions.
PRIME = 2**61 - 1

# A sum of counts: its size, and how often it counts each patient, written as two binary digits.
# Each digit is one long number with one bit per patient, so whole groups are compared in one step.
NOTHING = (0, 0, 0)


def new_history(everyone):
    """The report shows how many patients there are, so the history starts with the group of everyone."""
    history = {
        "groups": {everyone},
        "bit": {patient: 1 << place for place, patient in enumerate(everyone)},
        "counts": [NOTHING],
        "sums_of_two": [NOTHING],
        "equations": add_equation({}, everyone),
    }
    remember_sums(as_sum(everyone, history), history)
    return history


def try_to_show(group, history):
    """Add the group to the history and return True. If it isn't safe, change nothing and return False."""
    if len(group) < SMALLEST_GROUP:
        return False
    if group in history["groups"]:
        return True
    new = as_sum(group, history)
    if a_sum_of_four_leaves_a_few(new, history):
        return False
    solved = add_equation(history["equations"], group)
    if any(len(equation) < SMALLEST_GROUP for equation in solved.values()):
        return False
    history["groups"].add(group)
    history["equations"] = solved
    remember_sums(new, history)
    return True


def as_sum(group, history):
    return len(group), sum(history["bit"][patient] for patient in group), 0


def add(total, count):
    """Add one count to a sum of up to two. Patients counted once already move to the second digit."""
    size, ones, twos = total
    return size + count[0], ones ^ count[1], twos ^ (ones & count[1])


def remember_sums(new, history):
    """Keep every sum of up to two counts, sorted by size."""
    history["sums_of_two"] = sorted([*history["sums_of_two"], *(add(count, new) for count in history["counts"])])
    history["counts"].append(new)


def a_sum_of_four_leaves_a_few(new, history):
    for shown in history["counts"]:
        # The four counts can stand two against two, or one against three. Two of them come from the sorted list.
        for left, right in ((add(new, shown), NOTHING), (new, shown), (shown, new)):
            for two in sums_of_size(left[0] - right[0], history["sums_of_two"]):
                _, ones, twos = add(two, right)
                if 0 < ((left[1] ^ ones) | (left[2] ^ twos)).bit_count() < SMALLEST_GROUP:
                    return True
    return False


def sums_of_size(size, sums):
    """The sums close enough to this size. A few patients counted three times each are the most that can be left."""
    most = 3 * (SMALLEST_GROUP - 1)
    return sums[bisect_left(sums, (size - most,)):bisect_left(sums, (size + most + 1,))]


def add_equation(equations, group):
    """Solve one more equation together with the others.

    An equation says how many times each patient is counted: {patient: times}. Each one is stored under a patient
    who appears in no other equation.
    """
    new = dict.fromkeys(group, 1)
    for patient, equation in equations.items():
        if patient in new:
            new = subtract(new, equation, new[patient])
    if not new:
        return equations  # This count could already be worked out from the others.
    chosen = min(new)
    divide = pow(new[chosen], -1, PRIME)
    new = {patient: times * divide % PRIME for patient, times in new.items()}
    solved = {
        patient: subtract(equation, new, equation[chosen]) if chosen in equation else equation
        for patient, equation in equations.items()
    }
    return {**solved, chosen: new}


def subtract(equation, other, times):
    """equation - times x other, leaving out patients who cancel to zero."""
    result = dict(equation)
    for patient, count in other.items():
        left = (result.get(patient, 0) - times * count) % PRIME
        if left:
            result[patient] = left
        else:
            del result[patient]
    return result

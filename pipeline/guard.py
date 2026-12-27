"""Decide whether one more count can be shown, given every count shown before it.

Two allowed counts can be subtracted to size up a few patients, and four or eight can be added and subtracted to do
the same. So every count shown is kept as an equation, and all of them are solved together like school algebra. If a
new count would leave a solved equation about 1 to 9 patients, it is refused.
"""

from pipeline.privacy import SMALLEST_GROUP

# Sums are kept as remainders of this large prime. That allows exact division without slow fractions.
PRIME = 2**61 - 1

# Which patient to solve each equation for. One order can hide a small group that the other shows, so both are used.
ORDERS = (min, max)


def new_history(everyone):
    """The report shows how many patients there are, so the history starts with the group of everyone."""
    return {"groups": {everyone}, "equations": [add_equation({}, everyone, choose) for choose in ORDERS]}


def try_to_show(group, history):
    """Add the group to the history and return True. If it isn't safe, change nothing and return False."""
    if len(group) < SMALLEST_GROUP:
        return False
    if group in history["groups"]:
        return True
    if any(len(group ^ shown) < SMALLEST_GROUP for shown in history["groups"]):
        return False
    solved = [add_equation(equations, group, choose) for equations, choose in zip(history["equations"], ORDERS)]
    if any(len(equation) < SMALLEST_GROUP for equations in solved for equation in equations.values()):
        return False
    history["groups"].add(group)
    history["equations"] = solved
    return True


def add_equation(equations, group, choose):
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
    chosen = choose(new)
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

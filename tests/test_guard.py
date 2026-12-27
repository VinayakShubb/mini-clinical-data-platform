"""Attacks that combine several allowed counts to work out a small group."""

import itertools
import random

import pytest
from long_sessions import small_groups_found

from pipeline.guard import new_history, try_to_show


def group(*ranges):
    return frozenset(number for start, stop in ranges for number in range(start, stop))


def test_a_small_group_is_refused():
    history = new_history(group((0, 100)))
    assert not try_to_show(group((0, 9)), history)
    assert try_to_show(group((0, 10)), history)


def test_two_counts_that_differ_by_a_few_patients_are_not_both_shown():
    history = new_history(group((0, 100)))
    assert try_to_show(group((0, 57)), history)
    assert not try_to_show(group((0, 56)), history)
    assert try_to_show(group((0, 47)), history)


def test_four_counts_that_leave_a_few_patients_are_not_all_shown():
    """Aged 40 or over, less aged 41 or over, less the same two counts for women, leaves the men aged 40."""
    women_40, men_40, women_older, men_older = group((0, 20)), group((20, 23)), group((100, 150)), group((200, 250))
    history = new_history(group((0, 1000)))
    assert try_to_show(women_40 | men_40 | women_older | men_older, history)
    assert try_to_show(women_older | men_older, history)
    assert try_to_show(women_40 | women_older, history)
    assert not try_to_show(women_older, history)


def test_a_refused_group_changes_nothing():
    history = new_history(group((0, 100)))
    try_to_show(group((0, 50)), history)
    before = (set(history["groups"]), list(history["equations"]))
    assert not try_to_show(group((0, 48)), history)
    assert (history["groups"], history["equations"]) == before


def test_a_count_that_can_already_be_worked_out_is_shown():
    history = new_history(group((0, 100)))
    assert try_to_show(group((0, 40)), history)
    assert try_to_show(group((40, 100)), history)
    assert try_to_show(group((0, 40)), history)


@pytest.mark.parametrize("seed", range(20))
def test_no_eight_counts_give_away_one_corner_of_three_overlapping_groups(seed):
    """All, with A, with B, with C and every mix of them: eight counts that leave those in none of the three."""
    chance = random.Random(seed)
    corners = {}
    first = 0
    for corner in itertools.product([False, True], repeat=3):
        patients = 3 if corner == (False, False, False) else chance.randint(12, 60)
        corners[corner] = group((first, first + patients))
        first += patients
    questions = [
        frozenset().union(*(people for corner, people in corners.items()
                            if all(has or not wanted for has, wanted in zip(corner, mix))))
        for mix in itertools.product([False, True], repeat=3)
    ]
    chance.shuffle(questions)
    history = new_history(group((0, 1000)))
    assert not all([try_to_show(question, history) for question in questions])


# Sessions 16 and 39 leak without the check of two counts at a time, and 73, 78 and 97 when solved in one order only.
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 16, 39, 73, 78, 97])
def test_a_separate_search_finds_nothing_after_a_hostile_session(seed):
    """Sixty questions about 400 people, each narrowed by age, by gender or by one of three illnesses."""
    chance = random.Random(seed)
    people = range(400)
    age = {person: chance.randint(20, 80) for person in people}
    traits = [frozenset(chance.sample(people, chance.randint(60, 200))) for _ in range(4)]
    history = new_history(frozenset(people))
    for _ in range(60):
        limit = chance.randint(20, 75)
        asked = frozenset(person for person in people if age[person] >= limit)
        for trait in chance.sample(traits, chance.randint(0, 2)):
            asked &= trait
        try_to_show(asked, history)
    assert len(history["groups"]) > 20
    assert small_groups_found(history["groups"]) == 0

"""Attacks that combine several allowed counts to work out a small group."""

import itertools
import random

import pytest
from long_sessions import small_groups_found

from pipeline.guard import a_sum_of_four_leaves_a_few, as_sum, new_history, remember_sums, try_to_show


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
    before = (set(history["groups"]), dict(history["equations"]), list(history["sums_of_two"]))
    assert not try_to_show(group((0, 48)), history)
    assert (history["groups"], history["equations"], history["sums_of_two"]) == before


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


@pytest.mark.parametrize("last", range(4))
def test_one_count_less_three_others_is_tried_whichever_is_asked_last(last):
    """The equations would catch this too, so the check is called by itself."""
    counts = [group((0, 100)), group((0, 30)), group((30, 60)), group((60, 95))]
    history = new_history(group((0, 1000)))
    for shown in counts[:last] + counts[last + 1:]:
        remember_sums(as_sum(shown, history), history)
    assert a_sum_of_four_leaves_a_few(as_sum(counts[last], history), history)


# These sessions all beat our second version, which solved the equations but didn't try the sums of four.
@pytest.mark.parametrize("seed", [7, 9, 16, 24, 36, 48, 51, 73, 86, 99])
def test_a_separate_search_finds_nothing_after_a_hostile_session(seed):
    """Ninety questions about 400 people, each narrowed by age, by two illnesses or by a lab limit."""
    chance = random.Random(seed)
    people = range(400)
    age = {person: chance.randint(20, 80) for person in people}
    result = {person: chance.randint(0, 100) for person in people}
    illnesses = [frozenset(chance.sample(people, chance.randint(60, 200))) for _ in range(2)]
    history = new_history(frozenset(people))
    for _ in range(90):
        youngest = chance.randint(20, 75)
        asked = frozenset(person for person in people if age[person] >= youngest)
        for illness in chance.sample(illnesses, chance.randint(0, 2)):
            asked &= illness
        if chance.random() < 0.5:
            limit = chance.randint(5, 95)
            above = chance.random() < 0.5
            asked &= frozenset(person for person in people if (result[person] > limit if above else result[person] < limit))
        try_to_show(asked, history)
    assert len(history["groups"]) > 20
    assert small_groups_found(history["groups"]) == 0

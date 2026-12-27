"""Try to beat the protection in long hostile sessions, and count what still gets through.

Usage: python tests/long_sessions.py [first seed]

Each session asks 100 questions that crowd around a few drugs and illnesses. Then a separate search, which shares no
code with the protection, adds and subtracts up to four of the counts shown in every possible way.
"""

import bisect
import itertools
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

PROJECT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT))

from pipeline.query import Question, answer, everyone, groups_after_each_condition, open_store, start_history

SESSIONS = 12
QUESTIONS = 100
SMALL = 9


def ask_hostile_questions(store, chance):
    """Return the groups shown by our protection, and those shown when only counts under 10 are refused."""
    drugs = [row[0] for row in store.execute("""
        SELECT ingredient FROM (SELECT patient, unnest(ingredients) AS ingredient FROM medications)
        GROUP BY ingredient ORDER BY count(DISTINCT patient) DESC, ingredient LIMIT 4""").fetchall()]
    illnesses = [row[0] for row in store.execute(
        "SELECT code FROM conditions GROUP BY code ORDER BY count(DISTINCT patient) DESC, code LIMIT 4").fetchall()]
    history = start_history(store)
    under_10_only = {everyone(store)}
    for _ in range(QUESTIONS):
        fields = {"drug": chance.choice(drugs), "min_age_at_first_drug": chance.randint(30, 75)}
        if chance.random() < 0.4:
            fields["diagnosis"] = chance.choice(illnesses)
        if chance.random() < 0.35:
            fields["gender"] = chance.choice("FM")
        question = Question(**fields)
        answer(store, question, history)
        under_10_only |= {group for _, group in groups_after_each_condition(store, question) if len(group) > SMALL}
    return history["groups"], under_10_only


def small_groups_found(groups):
    """Every different group of 1 to 9 patients left by a + b - c - d, where any of the four may be missing."""
    positions = {patient: position for position, patient in enumerate(frozenset().union(*groups))}
    masks = [0] + [sum(1 << positions[patient] for patient in group) for group in groups]
    pairs = sorted((a.bit_count() + b.bit_count(), a, b) for a, b in itertools.combinations(masks, 2))
    sizes = [size for size, _, _ in pairs]
    found = set()
    for place, (size, a, b) in enumerate(pairs):
        # Nobody is counted more than twice, so sums further apart than this can't leave a small group.
        for _, c, d in pairs[place + 1:bisect.bisect_right(sizes, size + 2 * SMALL)]:
            left = (a ^ b ^ c ^ d) | ((a & b) ^ (c & d))
            if 0 < left.bit_count() <= SMALL:
                found.add(left)
    return len(found)


def run_session(seed):
    with open_store(PROJECT / "output" / "clean.duckdb") as store:
        protected, under_10_only = ask_hostile_questions(store, random.Random(seed))
    return small_groups_found(protected), small_groups_found(under_10_only)


def main():
    first_seed = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    with ProcessPoolExecutor(max_workers=6) as processes:
        sessions = list(processes.map(run_session, range(first_seed, first_seed + SESSIONS)))
    ours, simple = zip(*sessions)
    print(f"{SESSIONS} sessions of {QUESTIONS} hostile questions, then every way to combine up to four counts:")
    print(f"  refuse counts under 10 only: {sum(simple)} small groups found, in {sum(map(bool, simple))} sessions")
    print(f"  our protection:              {sum(ours)} small groups found, in {sum(map(bool, ours))} sessions")


if __name__ == "__main__":
    main()

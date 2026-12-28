"""Attack our own counts: add and subtract allowed ones to size up groups that are too small to show.

Usage: python attack.py
"""

import argparse
import itertools
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from pipeline.guard import new_history, try_to_show
from pipeline.privacy import SMALLEST_GROUP
from pipeline.query import Question, answer, everyone, groups_after_each_condition, open_store, start_history
from pipeline.report import tell_created
from run import RESEARCH_QUESTION, STORE_NAME

PROJECT = Path(__file__).parent
ATTACKS_PER_KIND = 400


def refuse_under_10(group, history):
    return len(group) >= SMALLEST_GROUP


def refuse_subtraction(group, history):
    """Our first version. It compared each group with every earlier one, two at a time."""
    if len(group) < SMALLEST_GROUP or any(0 < len(group ^ shown) < SMALLEST_GROUP for shown in history["groups"]):
        return False
    history["groups"].add(group)
    return True


DEFENCES = {
    "Refuse counts under 10": refuse_under_10,
    "Also refuse a count close to an earlier one": refuse_subtraction,
    "Also solve all counts together": try_to_show,
}


def plan_attack(chance, drugs, diagnoses, filters):
    """Aim at the people who meet none of the filters, by asking about every mix of them.

    With the filters "older" and "women", all - older - women + older women = the younger men.
    Returns a list of (sign, question).
    """
    age = chance.randint(0, 70)
    base = {"drug": chance.choice(drugs), "min_age_at_first_drug": age}
    chosen = chance.sample([
        {"min_age_at_first_drug": age + chance.choice([1, 2, 5, 10, 20])},
        {"gender": "F"},
        {"diagnosis": chance.choice(diagnoses)},
    ], filters)
    plan = []
    for mix in itertools.product([False, True], repeat=filters):
        question = dict(base)
        for used, extra in zip(mix, chosen):
            question.update(extra if used else {})
        plan.append(((-1) ** sum(mix), Question(**question)))
    return plan


def attack_every_defence(store_path, seed, filters, attacks_wanted=ATTACKS_PER_KIND):
    """Try the same attacks on each defence. Each attack starts fresh, which is the best case for the attacker."""
    chance = random.Random(seed + filters)
    attacks = []
    with open_store(store_path) as store:
        drugs, diagnoses = common_codes(store, "drug"), common_codes(store, "diagnosis")
        # Not every plan aims at a small group, so try more plans than needed, but not for ever.
        for _ in range(50 * attacks_wanted if drugs and diagnoses else 0):
            plan = plan_attack(chance, drugs, diagnoses, filters)
            first_group = group_of(store, plan[0][1])
            if len(first_group) < SMALLEST_GROUP:
                continue
            groups = [group_of(store, question) for _, question in plan]
            worked_out = sum(sign * len(group) for (sign, _), group in zip(plan, groups))
            if 0 < worked_out < SMALLEST_GROUP:
                exposed = {}
                for name, is_shown in DEFENCES.items():
                    history = new_history(everyone(store))
                    exposed[name] = all(is_shown(group, history) for group in groups)
                attacks.append({"questions": len(plan), "exposed": exposed, "plan": plan})
            if len(attacks) == attacks_wanted:
                break
    return attacks


def common_codes(store, kind):
    return [code for (code,) in store.execute("SELECT code FROM names WHERE kind = ? ORDER BY code", [kind]).fetchall()]


def group_of(store, question):
    return groups_after_each_condition(store, question)[-1][1]


def find_example(store, attacks):
    """Four questions that beat both simpler defences, and that the API stops at the last one."""
    research_question = Question.model_validate_json(RESEARCH_QUESTION.read_text(encoding="utf-8"))
    for attack in attacks:
        if attack["questions"] == 4 and list(attack["exposed"].values()) == [True, True, False]:
            history = start_history(store)
            answer(store, research_question, history)
            counts = [answer(store, question, history)["count"] for _, question in attack["plan"]]
            if None not in counts[:3] and counts[3] is None:
                return [question.model_dump(exclude_defaults=True) for _, question in attack["plan"]]
    return None


def share_singled_out(store):
    """If the store were stolen: how often gender and two diagnoses, each with an age, fit one patient only."""
    return store.execute("""
        WITH facts AS (SELECT DISTINCT patient, gender, code, age FROM conditions JOIN patients USING (patient)),
        pairs AS (
            SELECT patient, count(*) OVER (PARTITION BY gender, a.code, a.age, b.code, b.age) AS patients_who_fit
            FROM facts AS a JOIN facts AS b USING (patient, gender) WHERE a.code < b.code
        ),
        per_patient AS (SELECT avg(CASE WHEN patients_who_fit = 1 THEN 1 ELSE 0 END) AS share FROM pairs GROUP BY patient)
        SELECT coalesce(round(100 * avg(share)), 0) FROM per_patient
    """).fetchone()[0]


def main():
    parser = argparse.ArgumentParser(description="Attack our own counts and show what each defence lets through.")
    parser.add_argument("--output", type=Path, default=PROJECT / "output", help="folder with the clean store")
    parser.add_argument("--seed", type=int, default=1, help="another number tries other attacks")
    arguments = parser.parse_args()
    if not (arguments.output / STORE_NAME).is_file():
        sys.exit(f"There is no clean store in {arguments.output}. Run run.py first.")

    store_path = arguments.output / STORE_NAME
    with ProcessPoolExecutor(max_workers=3) as processes:
        attacks = [attack for attacks in processes.map(attack_every_defence, [store_path] * 3, [arguments.seed] * 3, [1, 2, 3])
                   for attack in attacks]
    if not attacks:
        sys.exit("This folder has no group of 1 to 9 patients that a few counts could give away, so there is nothing to attack.")
    with open_store(store_path) as store:
        example = find_example(store, attacks)
        singled_out = share_singled_out(store)

    print("Each attack aims at one group of 1 to 9 patients and wins if it learns the exact size.\n")
    for name in DEFENCES:
        print(name)
        for questions in (2, 4, 8):
            tried = [attack["exposed"][name] for attack in attacks if attack["questions"] == questions]
            print(f"  {questions} questions combined: {sum(tried)} of {len(tried)} attacks won")
    print(f"\nIf the clean store itself were stolen: gender and two diagnoses with ages fit one patient only "
          f"{singled_out:.0f}% of the time. So the store stays with the data owner, and only counts go out.")

    results = {
        "defences": list(DEFENCES),
        "attacks": [{"questions": attack["questions"], "exposed": list(attack["exposed"].values())} for attack in attacks],
        "example": example,
        "singled_out_percent": singled_out,
    }
    (arguments.output / "attack.json").write_text(json.dumps(results), encoding="utf-8")
    tell_created(arguments.output / "attack.json")
    if any(attack["exposed"]["Also solve all counts together"] for attack in attacks):
        sys.exit("An attack got through the last defence.")


if __name__ == "__main__":
    main()

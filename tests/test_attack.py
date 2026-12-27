import json
import random
import sys

import pytest
from conftest import diabetes, metformin, patient

import attack
from pipeline.query import open_store
from run import STORE_NAME, build_store


@pytest.fixture
def output(data_folder, tmp_path):
    """300 people on metformin from the age of 20 to 59, half of them women, a third with diabetes."""
    names = [f"patient {number}" for number in range(300)]
    chance = random.Random(4)
    people = [patient(name, GENDER=chance.choice("FM"), BIRTHDATE=f"{chance.randint(1951, 1990)}-01-01") for name in names]
    folder = data_folder(patients=people, medications=[metformin(name) for name in names],
                         conditions=[diabetes(name) for name in chance.sample(names, 100)])
    build_store(folder, tmp_path / "output")
    return tmp_path / "output"


def test_all_less_older_less_women_plus_older_women_leaves_the_younger_men(output):
    with open_store(output / STORE_NAME) as store:
        plan = attack.plan_attack(random.Random(1), ["metformin"], ["44054006"], 3)
        assert [sign for sign, _ in plan] == [1, -1, -1, 1, -1, 1, 1, -1]
        groups = [attack.group_of(store, question) for _, question in plan]
        aimed_at = groups[0] - groups[1] - groups[2] - groups[4]
        assert sum(sign * len(group) for (sign, _), group in zip(plan, groups)) == len(aimed_at)


@pytest.mark.parametrize("filters", [1, 2, 3])
def test_the_simple_rule_loses_and_ours_does_not(output, filters):
    attacks = attack.attack_every_defence(output / STORE_NAME, 1, filters, attacks_wanted=20)
    simple, _, ours = zip(*(attempt["exposed"].values() for attempt in attacks))
    assert attacks and any(simple)
    assert not any(ours)


def test_the_result_file_holds_no_group_size(output, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["attack.py", "--output", str(output)])
    attack.main()
    results = json.loads((output / "attack.json").read_text(encoding="utf-8"))
    assert set(results["attacks"][0]) == {"questions", "exposed"}

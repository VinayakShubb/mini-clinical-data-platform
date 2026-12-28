"""Choosing a folder on the page. Only the folder window is replaced here, everything after it runs for real."""

import random
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import diabetes, hba1c, metformin, patient
from fastapi.testclient import TestClient

import api
import new_folder
from run import build_store


@pytest.fixture
def choose(data_folder, tmp_path, monkeypatch):
    """The API with no results yet, and a function that chooses a folder of patients on metformin.

    All have diabetes. All but 20 have illness A, and all but 24 have illness B.
    """
    monkeypatch.setattr(api, "OUTPUT", tmp_path / "output")
    with TestClient(api.app) as client:

        def choose_patients(names, folder=None):
            folder = folder or data_folder(
                patients=[patient(name) for name in names],
                conditions=[*[diabetes(name) for name in names], *[diabetes(name, CODE="A") for name in names[:-20]],
                            *[diabetes(name, CODE="B") for name in names[:-24]]],
                medications=[metformin(name) for name in names],
                observations=[hba1c(name) for name in names],
            )
            monkeypatch.setattr(api, "ask_for_folder", lambda: str(folder))
            return client.post("/choose-folder").json()

        choose_patients.client = client
        yield choose_patients


def names(first, last):
    return [f"patient {number}" for number in range(first, last)]


def count_of(choose):
    return choose.client.post("/count", json={"drug": "metformin"}).json()["count"]


def test_the_page_shows_the_chosen_folder_and_then_the_next_one(choose):
    assert choose(names(0, 30))["ready"]
    assert choose.client.get("/results").json()["answer"]["count"] == count_of(choose) == 30
    assert choose(names(100, 145))["ready"]
    assert choose.client.get("/results").json()["answer"]["count"] == count_of(choose) == 45


def test_a_bad_folder_is_explained_and_the_earlier_results_stay(choose, tmp_path):
    choose(names(0, 30))
    (tmp_path / "empty").mkdir()
    reply = choose([], folder=tmp_path / "empty")
    assert not reply["ready"]
    assert "patients.csv is missing" in reply["message"]
    assert count_of(choose) == 30


@pytest.mark.parametrize("drug_name, warned", [("Metfromin 500 MG Oral Tablet", True), ("Glucophage 500 MG Oral Tablet", False)])
def test_a_drug_name_in_no_list_gives_a_warning(choose, data_folder, tmp_path, drug_name, warned):
    folder = data_folder(patients=[patient(name) for name in names(0, 30)],
                         medications=[metformin(name, DESCRIPTION=drug_name) for name in names(0, 30)])
    assert choose([], folder=folder)["ready"]
    assert choose.client.get("/results").json()["has_unknown_drugs"] == warned
    run = subprocess.run([sys.executable, "run.py", "--data", str(folder), "--output", str(tmp_path / "by hand")],
                         cwd=Path(__file__).parent.parent, capture_output=True, text=True, encoding="utf-8")
    assert ("CHECK THIS: 30 medication rows" in run.stdout) == warned
    assert ("NO" in (tmp_path / "by hand" / "drug_names.csv").read_text(encoding="utf-8")) == warned


def test_closing_the_window_changes_nothing(choose, monkeypatch):
    choose(names(0, 30))
    monkeypatch.setattr(api, "ask_for_folder", lambda: "")
    assert not choose.client.post("/choose-folder").json()["ready"]
    assert count_of(choose) == 30


def test_choosing_the_same_patients_again_does_not_clear_the_history(choose):
    """Otherwise 40 with A, a second run, and 36 with B would show that 4 have A and not B."""
    choose(names(0, 60))
    assert choose.client.post("/count", json={"diagnosis": "A"}).json()["count"] == 40
    choose(names(0, 60))
    assert choose.client.post("/count", json={"diagnosis": "B"}).json()["count"] is None
    choose(names(100, 160))
    assert choose.client.post("/count", json={"diagnosis": "B"}).json()["count"] == 36


def test_a_file_held_open_by_a_spreadsheet_is_named(choose, monkeypatch):
    choose(names(0, 30))

    def blocked(source, target):
        raise PermissionError(13, "in use", str(target))

    monkeypatch.setattr(new_folder.shutil, "copyfile", blocked)
    assert choose(names(100, 145))["message"] == "Close removed_rows.csv and choose the folder again."
    assert count_of(choose) == 30


def test_the_chosen_folder_is_also_tested_and_attacked(choose, data_folder):
    chance = random.Random(4)
    people = [patient(name, GENDER=chance.choice("FM"), BIRTHDATE=f"{chance.randint(1951, 1990)}-01-01")
              for name in names(0, 200)]
    choose([], folder=data_folder(
        patients=people, conditions=[diabetes(name) for name in names(0, 90)],
        medications=[metformin(name) for name in names(0, 200)], observations=[hba1c(name) for name in names(0, 200)]))
    assert choose.client.get("/results").json()["bad_inputs"] is None
    assert choose.client.post("/test-folder").json() == {"problems": []}
    created = [line.split()[1] for line in choose.client.get("/progress").json() if line.startswith("Created")]
    assert sorted(created) == ["attack.json", "bad_inputs.json", "clean.duckdb", "drug_names.csv", "removed_rows.csv", "report.md", "results.json"]
    results = choose.client.get("/results").json()
    assert all(outcome["caught"] for outcome in results["bad_inputs"]["outcomes"])
    assert results["attack"]["attacks"]


def test_a_folder_too_small_to_test_is_explained(choose, data_folder):
    assert choose([], folder=data_folder(patients=[patient(name) for name in names(0, 30)]))["ready"]
    bad_inputs, attacks = choose.client.post("/test-folder").json()["problems"]
    assert "need at least 10 patients on metformin" in bad_inputs and "nothing to attack" in attacks
    results = choose.client.get("/results").json()
    assert results["bad_inputs"] is results["attack"] is None


def test_the_attack_on_the_earlier_folder_is_not_shown_with_the_next_one(choose):
    choose(names(0, 30))
    (api.OUTPUT / "attack.json").write_text("{}", encoding="utf-8")
    choose(names(100, 145))
    assert choose.client.get("/results").json()["attack"] is None


def test_a_new_run_removes_the_test_results_of_the_earlier_one(choose, data_folder, tmp_path):
    choose(names(0, 30))
    (api.OUTPUT / "attack.json").write_text("{}", encoding="utf-8")
    build_store(tmp_path / "data", api.OUTPUT)
    assert not (api.OUTPUT / "attack.json").exists()


def test_a_crash_is_reported_without_its_text(tmp_path, monkeypatch):
    (tmp_path / "crash.py").write_text("raise ValueError('a private name')", encoding="utf-8")
    monkeypatch.setattr(new_folder, "PROJECT", tmp_path)
    problem = new_folder.run_script("crash.py", progress=[])
    assert "crash.py stopped" in problem and "private" not in problem


def test_the_page_can_follow_every_step_and_file_but_sees_no_count(choose):
    assert choose.client.get("/progress").json() == []
    choose(names(0, 30))
    lines = choose.client.get("/progress").json()
    assert [line[:6] for line in lines if line.startswith("Step")] == [f"Step {number}" for number in range(1, 6)]
    created = {line.split()[1] for line in lines if line.startswith("Created")}
    assert created == {"clean.duckdb", "removed_rows.csv", "drug_names.csv", "report.md", "results.json"}
    assert all(re.fullmatch(r"Step \d of 5: [a-z ]+|Created \S+ \([\d,]+ KB\)", line) for line in lines)
    choose([], folder="no such folder")
    assert choose.client.get("/progress").json() == []


def test_a_very_long_error_does_not_block_the_run(tmp_path, monkeypatch):
    (tmp_path / "long.py").write_text("import sys\nsys.stderr.write('x' * 500_000)\nprint('Created a.txt')\nsys.exit(1)", encoding="utf-8")
    monkeypatch.setattr(new_folder, "PROJECT", tmp_path)
    progress = []
    assert len(new_folder.run_script("long.py", progress=progress)) == 500_000 and progress == ["Created a.txt"]


def test_a_computer_without_a_folder_window_is_explained(choose, monkeypatch):
    monkeypatch.setattr(new_folder, "FOLDER_WINDOW", "raise SystemExit(1)")
    monkeypatch.setattr(api, "ask_for_folder", new_folder.ask_for_folder)
    reply = choose.client.post("/choose-folder")
    assert reply.status_code == 500 and "run.py --data" in reply.json()["detail"]

import json
import sys

import pytest
from conftest import diabetes, hba1c, metformin, patient

import demo_bad_inputs


def test_the_demo_catches_every_bad_input_in_another_folder(data_folder, tmp_path, monkeypatch):
    names = [f"patient {number}" for number in range(170)]
    on_metformin = names[:130]
    # Two people start metformin much younger than the rest, so that raising the age limit drops only them.
    people = [patient(name, BIRTHDATE="1991-01-01" if number < 2 else "1960-01-01") for number, name in enumerate(names)]
    folder = data_folder(
        patients=people,
        conditions=[diabetes(name) for name in on_metformin],
        medications=[metformin(name) for name in on_metformin],
        observations=[hba1c(name) for name in names[:30]],
    )
    monkeypatch.setattr(sys, "argv", ["demo_bad_inputs.py", "--data", str(folder), "--output", str(tmp_path / "output")])
    demo_bad_inputs.main()
    results = json.loads((tmp_path / "output" / "bad_inputs.json").read_text(encoding="utf-8"))
    assert results["answer_clean_copy"] == results["answer_bad_copy"] == 30
    assert all(outcome["caught"] for outcome in results["outcomes"])


@pytest.mark.parametrize("on_metformin, shown", [(9, False), (10, True)])
def test_the_demo_never_shows_a_group_of_1_to_9_patients(data_folder, tmp_path, monkeypatch, capsys, on_metformin, shown):
    names = [f"patient {number}" for number in range(on_metformin + 7)]
    folder = data_folder(
        patients=[patient(name) for name in names],
        conditions=[diabetes(name) for name in names],
        medications=[metformin(name) for name in names[:on_metformin]],
        observations=[hba1c(name) for name in names[:8]],
    )
    monkeypatch.setattr(sys, "argv", ["demo_bad_inputs.py", "--data", str(folder), "--output", str(tmp_path / "output")])
    if not shown:
        with pytest.raises(SystemExit, match="need at least 10 patients on metformin"):
            demo_bad_inputs.main()
        return
    demo_bad_inputs.main()
    printed = capsys.readouterr().out
    assert "Copied 10 metformin patients and hidden others" in printed
    assert "Answer on the clean copy: fewer than 10. Answer on the copy with bad rows: fewer than 10." in printed


def test_the_demo_works_on_a_folder_that_already_holds_bad_rows(data_folder, tmp_path, monkeypatch):
    names = [f"patient {number}" for number in range(40)]
    folder = data_folder(
        patients=[patient(name, BIRTHDATE="1991-01-01" if number < 2 else "1960-01-01") for number, name in enumerate(names)],
        conditions=[diabetes(names[0], START=""), *(diabetes(f" {name} ") for name in names)],
        medications=[metformin("nobody"), metformin(""), metformin(names[0], CODE=""), *(metformin(name) for name in names[:30])],
        observations=[hba1c(names[0], UNITS="mg"), hba1c(names[0], TYPE="text"), *(hba1c(name) for name in names[:20])],
    )
    for file in ("patients", "conditions", "medications", "observations"):
        with open(folder / f"{file}.csv", "a", encoding="utf-8") as target:
            target.write("too short\n\n")
    monkeypatch.setattr(sys, "argv", ["demo_bad_inputs.py", "--data", str(folder), "--output", str(tmp_path / "output")])
    demo_bad_inputs.main()
    results = json.loads((tmp_path / "output" / "bad_inputs.json").read_text(encoding="utf-8"))
    assert results["answer_clean_copy"] == results["answer_bad_copy"] == 20

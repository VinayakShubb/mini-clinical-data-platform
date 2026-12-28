"""The one command that does everything: the order of its steps, when it must stop, and what it shows."""

import json
import socket
import sys
from pathlib import Path

import pytest
from conftest import diabetes, hba1c, metformin, patient
from fastapi.testclient import TestClient

import api
import start
from run import build_store


@pytest.fixture
def steps(tmp_path, monkeypatch):
    """Run start.main() with fake steps, which are only written down. Names in `failing` report a failure."""
    done, failing = [], set()

    def write_down(work, *arguments):
        name = "set up" if "pip" in arguments else arguments[0].name
        done.append(name)
        return name not in failing

    monkeypatch.setattr(sys, "argv", ["start.py", "--data", str(tmp_path)])
    monkeypatch.setattr(start, "PYTHON", Path(sys.executable))
    monkeypatch.setattr(start, "run_quietly", write_down)
    monkeypatch.setattr(start, "page_is_running", lambda: False)
    for name in ("show_pipeline", "show_bad_inputs", "show_attacks"):
        monkeypatch.setattr(start, name, lambda: None)
    monkeypatch.setattr(start, "show_page", lambda: done.append("page"))
    return done, failing


def test_everything_runs_in_order_and_the_page_comes_last(steps):
    done, _ = steps
    start.main()
    assert done == ["set up", "run.py", "demo_bad_inputs.py", "attack.py", "page"]


@pytest.mark.parametrize("name, expected", [("set up", ["set up"]), ("run.py", ["set up", "run.py"])])
def test_a_failed_set_up_or_pipeline_never_opens_the_page(steps, name, expected):
    done, failing = steps
    failing.add(name)
    with pytest.raises(SystemExit, match="lines above say why"):
        start.main()
    assert done == expected


def test_the_first_run_makes_its_own_environment_before_installing(tmp_path, monkeypatch):
    done = []
    monkeypatch.setattr(start, "PYTHON", tmp_path / "not made yet")
    monkeypatch.setattr(start, "run_quietly", lambda work, *arguments, python=None: done.append((arguments[1], python)) or True)
    assert start.set_up()
    assert done == [("venv", sys.executable), ("pip", None)]


def test_a_folder_too_small_for_the_tests_still_opens_the_page(steps):
    done, failing = steps
    failing.update(["demo_bad_inputs.py", "attack.py"])
    start.main()
    assert done[-1] == "page"


def test_a_wrong_folder_or_a_page_that_already_runs_stops_before_any_work(steps, tmp_path, monkeypatch):
    done, _ = steps
    monkeypatch.setattr(start, "page_is_running", lambda: True)
    with pytest.raises(SystemExit, match="already runs"):
        start.main()
    monkeypatch.setattr(sys, "argv", ["start.py", "--data", str(tmp_path / "missing")])
    with pytest.raises(SystemExit, match="There is no folder"):
        start.main()
    assert done == []


@pytest.mark.parametrize("around", ["{}", '"{}"', "& '{}' "])
def test_without_a_folder_it_asks_for_one(steps, tmp_path, monkeypatch, around):
    done, _ = steps
    monkeypatch.setattr(sys, "argv", ["start.py"])
    monkeypatch.setattr("builtins.input", lambda _: around.format(tmp_path))
    start.main()
    assert done[-1] == "page"


def test_a_running_page_is_noticed(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setattr(start, "PORT", server.getsockname()[1])
        assert start.page_is_running()
    assert not start.page_is_running()


@pytest.mark.parametrize("ending, succeeds", [("", True), ("sys.exit('it broke')", False)])
def test_a_program_shows_only_its_steps_unless_it_fails(tmp_path, monkeypatch, capsys, ending, succeeds):
    program = tmp_path / "program.py"
    program.write_text(f"import sys\nprint('Step 1 of 1: work')\nprint('a detail')\nprint('CHECK THIS: a warning')\n{ending}",
                       encoding="utf-8")
    monkeypatch.setattr(start, "PYTHON", sys.executable)
    assert start.run_quietly("Work", program) == succeeds
    shown = capsys.readouterr().out
    assert "Step 1 of 1" in shown and "a warning" in shown
    assert ("a detail" in shown) == ("it broke" in shown) == (not succeeds)


def test_the_tables_show_the_saved_results_and_keep_hidden_counts_hidden(tmp_path, monkeypatch, capsys):
    results = {
        "files": [{"file": "patients", "read": None, "kept": 1200, "removed": None}],
        "answer": {"count": None, "message": "Refused.", "steps": [{"condition": "started metformin", "patients": None}]},
    }
    (tmp_path / "results.json").write_text(json.dumps(results), encoding="utf-8")
    outcomes = [{"input": "blank result", "caught": True}, {"input": "wrong unit", "caught": False}]
    bad_inputs = {"outcomes": outcomes, "answer_clean_copy": 39, "answer_bad_copy": 38}
    (tmp_path / "bad_inputs.json").write_text(json.dumps(bad_inputs), encoding="utf-8")
    attacks = [{"exposed": [True, False]}, {"exposed": [True, True]}]
    (tmp_path / "attack.json").write_text(json.dumps({"defences": ["first", "second"], "attacks": attacks}), encoding="utf-8")
    monkeypatch.setattr(start, "OUTPUT", tmp_path)

    start.show_pipeline()
    start.show_bad_inputs()
    start.show_attacks()
    lines = [" ".join(line.split()) for line in capsys.readouterr().out.splitlines()]
    for line in ("patients hidden 1,200 hidden", "hidden started metformin", "Refused.", "caught blank result", "MISSED wrong unit",
                 "Rule 1: first 2 of 2 attacks won", "Rule 2: second 1 of 2 attacks won"):
        assert line in lines


def test_the_loading_sign_moves_while_a_program_is_quiet_and_then_goes_away(tmp_path, monkeypatch, capsys):
    program = tmp_path / "program.py"
    program.write_text("import time\ntime.sleep(1)", encoding="utf-8")
    monkeypatch.setattr(start, "PYTHON", sys.executable)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert start.run_quietly("Work", program)
    shown = capsys.readouterr().out.split("\r")
    assert len({line for line in shown if "Work: working" in line}) > 3
    assert shown[-2].isspace() and "Work: done in" in shown[-1]


def test_questions_typed_in_the_terminal_get_the_page_s_own_reply(data_folder, tmp_path, monkeypatch, capsys):
    names = [f"patient {number}" for number in range(60)]
    folder = data_folder(
        patients=[patient(name, GENDER="F" if name in names[:20] else "M") for name in names],
        conditions=[diabetes(name) for name in names[:40]],
        medications=[metformin(name) for name in names[:25]],
        observations=[],
    )
    build_store(folder, tmp_path / "output")
    (tmp_path / "output" / "results.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(api, "OUTPUT", tmp_path / "output")
    typed = iter(["patients with diabetes", "only women", "", "x" * 301, "show me the names", "patients on metformin aged 90 or over", "STOP"])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))
    with TestClient(api.app) as client:
        monkeypatch.setattr(start, "send", lambda address, body: client.post(address, json=body).json())
        start.take_questions()
    shown = capsys.readouterr().out
    assert "= 40 patients" in shown and "= 20 patients" in shown
    assert "at most 300" in shown and "I didn't understand" in shown and "Refused" in shown


def test_the_real_pipeline_runs_and_its_tables_are_shown(data_folder, tmp_path, monkeypatch, capsys):
    names = [f"patient {number}" for number in range(20)]
    folder = data_folder(
        patients=[patient(name) for name in names],
        conditions=[diabetes(name) for name in names],
        medications=[metformin(name) for name in names],
        observations=[hba1c(name) for name in names],
    )
    monkeypatch.setattr(start, "PYTHON", sys.executable)
    monkeypatch.setattr(start, "OUTPUT", tmp_path / "output")
    assert start.run_quietly("Pipeline", start.PROJECT / "run.py", "--data", folder, "--output", start.OUTPUT)
    start.show_pipeline()
    shown = capsys.readouterr().out
    assert shown.count("Step ") == 5 and "ANSWER: 20 patients" in shown


def test_the_page_opens_when_it_is_ready_and_stops_with_the_word_stop(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    monkeypatch.setattr(start, "PORT", port)
    monkeypatch.setattr(start, "PYTHON", sys.executable)
    ready = []
    monkeypatch.setattr(start.webbrowser, "open", lambda address: ready.append(start.page_is_running()))
    monkeypatch.setattr("builtins.input", lambda _: "stop")
    start.show_page()
    assert ready == [True] and not start.page_is_running()

"""The one command that does everything: the order of its steps, and when it must stop."""

import socket
import sys

import pytest

import start


@pytest.fixture
def steps(tmp_path, monkeypatch):
    """Run start.main() with fake steps, which are only written down. Names in `failing` report a failure."""
    done, failing = [], set()

    def write_down(*arguments):
        name = "set up" if "pip" in arguments else arguments[0].name
        done.append(name)
        return name not in failing

    monkeypatch.setattr(sys, "argv", ["start.py", "--data", str(tmp_path)])
    monkeypatch.setattr(start.venv, "create", lambda *arguments, **options: None)
    monkeypatch.setattr(start, "run_python", write_down)
    monkeypatch.setattr(start, "page_is_running", lambda: False)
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


def test_a_running_page_is_noticed(monkeypatch):
    class Connection(socket.socket):
        def connect_ex(self, address):
            return super().connect_ex(("127.0.0.1", port))

    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        monkeypatch.setattr(start.socket, "socket", Connection)
        assert start.page_is_running()
    assert not start.page_is_running()

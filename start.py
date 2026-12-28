"""Do everything with one command: set up, run the pipeline, test it with bad inputs, attack it, and open the page.

Usage: python start.py --data "path\\to\\folder"
"""

# Only the standard library is used here, because the packages are not installed yet on the first run.
import argparse
import socket
import subprocess
import sys
import time
import venv
import webbrowser
from pathlib import Path

PROJECT = Path(__file__).parent
ENVIRONMENT = PROJECT / ".venv"
PYTHON = ENVIRONMENT / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
PAGE = "http://127.0.0.1:8000"


def set_up():
    if not PYTHON.is_file():
        print("Setting up for the first time. This needs internet and a few minutes.", flush=True)
        venv.create(ENVIRONMENT, with_pip=True)
    # When every package is already there, this takes seconds and needs no internet.
    return run_python("-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", PROJECT / "requirements.txt")


def run_python(*arguments):
    """Run one command in our own environment. Return True if it succeeded."""
    return subprocess.run([PYTHON, "-X", "utf8", *arguments]).returncode == 0


def run_step(title, name, *arguments):
    print(f"\n=== {title} ({name})", flush=True)
    return run_python(PROJECT / name, *arguments)


def page_is_running():
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", 8000)) == 0


def show_page():
    """Start the page, open it in the browser when it is ready, and keep it running."""
    page = subprocess.Popen([PYTHON, "-X", "utf8", PROJECT / "api.py"])
    try:
        while page.poll() is None and not page_is_running():
            time.sleep(0.5)
        if page.poll() is None:
            print(f"\n=== The page is ready at {PAGE}. Press Ctrl+C here to stop it.", flush=True)
            webbrowser.open(PAGE)
        page.wait()
    except KeyboardInterrupt:
        page.wait()


def main():
    parser = argparse.ArgumentParser(description="Set up, run and test everything, and open the page.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    data = parser.parse_args().data
    if not data.is_dir():
        sys.exit(f"There is no folder at {data}. Give the folder that holds the four CSV files.")
    if page_is_running():
        sys.exit(f"Something already runs at {PAGE}, probably this page. Stop it with Ctrl+C in its window first.")

    if not set_up():
        sys.exit("The packages could not be installed. The lines above say why.")
    if not run_step("Clean the data and answer the question", "run.py", "--data", data):
        sys.exit("The pipeline stopped, so the page was not opened. The lines above say why.")
    # A small folder can be too small for these two. The page still has the answer then, so go on.
    run_step("Test it with bad inputs", "demo_bad_inputs.py", "--data", data)
    run_step("Attack our own counts", "attack.py")
    show_page()


if __name__ == "__main__":
    main()

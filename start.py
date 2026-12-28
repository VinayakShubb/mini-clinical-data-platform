"""Do everything with one command: set up, run the pipeline, test it with bad inputs, attack it, and open the page.

Usage: python start.py --data "path\\to\\folder"
"""

# Only the standard library is used here, because the packages are not installed yet on the first run.
import argparse
import json
import socket
import subprocess
import sys
import textwrap
import time
import urllib.request
import webbrowser
from itertools import count
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

PROJECT = Path(__file__).parent
OUTPUT = PROJECT / "output"
ENVIRONMENT = PROJECT / ".venv"
PYTHON = ENVIRONMENT / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
PORT = 8000
PAGE = f"http://127.0.0.1:{PORT}"
QUESTION = "How many adults with type 2 diabetes had an HbA1c above 5.7% after they first took metformin?"
LONGEST_QUESTION = 300


def show(text="", before="   "):
    """Print one line. A long one goes on below its own first word."""
    print(textwrap.fill(text, 88, initial_indent=before, subsequent_indent=" " * len(before)), flush=True)


def show_title(text):
    print(f"\n\n{'=' * 88}\n   {text}\n{'=' * 88}\n", flush=True)


def as_number(patients_or_rows):
    return "hidden" if patients_or_rows is None else f"{patients_or_rows:,}"


def set_up():
    if not PYTHON.is_file():
        show("Setting up for the first time. This needs internet and one to three minutes.")
        if not run_quietly("Folder for the packages", "-m", "venv", ENVIRONMENT, python=sys.executable):
            return False
    # When every package is already there, this takes seconds and needs no internet.
    return run_quietly("Packages", "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                       "-r", PROJECT / "requirements.txt")


def run_quietly(work, *arguments, python=None):
    """Run one command, normally in our own environment, and return True if it succeeded.

    Only its steps and warnings are shown, because a table shows its results later. If it fails, all it said is shown.
    """
    started, said, lines = time.monotonic(), [], Queue()
    with subprocess.Popen([python or PYTHON, "-X", "utf8", *arguments], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8") as program:
        # A thread waits for the next line, so that the loading sign can keep moving.
        Thread(target=pass_on_lines, args=(program, lines), daemon=True).start()
        while (line := next_line(lines, work, started)) is not None:
            said.append(line)
            if line.startswith(("Step ", "CHECK THIS")):
                show(line.strip())
    if program.returncode:
        print("".join(said))
        return False
    show(f"{work}: done in {time.monotonic() - started:.0f} seconds")
    return True


def pass_on_lines(program, lines):
    for line in program.stdout:
        lines.put(line)
    lines.put(None)


def next_line(lines, work, started):
    """Wait for one more line, and move the loading sign until it comes."""
    for turn in count():
        try:
            line = lines.get(timeout=0.1)
        except Empty:
            if sys.stdout.isatty():
                bar = "." * (turn % 20) + "###" + "." * (19 - turn % 20)
                print(f"\r   [{bar}]  {work}: working, {time.monotonic() - started:.0f} seconds", end="", flush=True)
            continue
        if sys.stdout.isatty():
            print("\r" + " " * 88 + "\r", end="")
        return line


def read_result(name):
    return json.loads((OUTPUT / name).read_text(encoding="utf-8"))


def show_pipeline():
    results = read_result("results.json")
    print()
    show(f"{'File':<16}{'Rows read':>12}{'Rows kept':>12}{'Rows removed':>15}")
    for file in results["files"]:
        numbers = [as_number(file[name]) for name in ("read", "kept", "removed")]
        show(f"{file['file']:<16}{numbers[0]:>12}{numbers[1]:>12}{numbers[2]:>15}")

    show_title("2. ANSWER THE QUESTION")
    show(QUESTION)
    print()
    for step in results["answer"]["steps"]:
        show(step["condition"], before=f"{as_number(step['patients']):>9}   ")
    print()
    patients = results["answer"]["count"]
    show(results["answer"]["message"] if patients is None else f"ANSWER: {patients:,} patients")
    show("A second program counted again in its own way and agrees.")


def show_bad_inputs():
    results = read_result("bad_inputs.json")
    for outcome in results["outcomes"]:
        show(outcome["input"], before="   caught   " if outcome["caught"] else "   MISSED   ")
    print()
    show(f"Answer without the bad rows: {results['answer_clean_copy']}. With them: {results['answer_bad_copy']}.")


def show_attacks():
    results = read_result("attack.json")
    attacks = results["attacks"]
    for number, rule in enumerate(results["defences"]):
        won = sum(attack["exposed"][number] for attack in attacks)
        show(f"Rule {number + 1}: {rule:<46}{won:>5,} of {len(attacks):,} attacks won")


def page_is_running():
    with socket.socket() as connection:
        connection.settimeout(1)
        return connection.connect_ex(("127.0.0.1", PORT)) == 0


def show_page():
    """Start the page, open it in the browser when it is ready, and take questions here too."""
    page = subprocess.Popen([PYTHON, "-X", "utf8", "-m", "uvicorn", "api:app", "--app-dir", PROJECT, "--port", str(PORT),
                             "--log-level", "warning"])
    try:
        while page.poll() is None and not page_is_running():
            time.sleep(0.5)
        if page.poll() is not None:
            sys.exit("The page could not start. The lines above say why.")
        webbrowser.open(PAGE)
        show(f"The page is open at {PAGE}")
        show("You can also type here. Every question gets the same protection as on the page.")
        print()
        show("women with high blood pressure on lisinopril", before="   A question:  ")
        show("ask for a group, then for almost the same group, and subtract", before="   An attack:   ")
        show("type stop", before="   To finish:   ")
        take_questions()
        page.terminate()
    except EOFError:
        pass  # There is no keyboard, for example in a script. The page stays open until it is stopped.
    except KeyboardInterrupt:
        page.terminate()
    page.wait()
    # On Windows the page itself can end a moment after the program that started it.
    while page_is_running():
        time.sleep(0.1)


def take_questions():
    earlier_question = None
    while (text := input("\n   > ").strip()).lower() != "stop":
        if len(text) > LONGEST_QUESTION:
            show(f"Use at most {LONGEST_QUESTION} letters.")
        elif text:
            earlier_question = answer(text, earlier_question) or earlier_question


def answer(text, earlier_question):
    """Show the page's own reply to typed words. Return the question it read, so that "only women" can build on it."""
    reading = send("/understand", {"text": text, "previous": earlier_question})
    if reading["question"] is None:
        show(reading["problem"])
        for option in reading["options"]:
            show(option["text"], before="      - ")
        return None
    reply = send("/count", reading["question"])
    show(reply["message"] if reply["count"] is None else f"= {reply['count']:,} patients")
    return reading["question"]


def send(address, body):
    request = urllib.request.Request(PAGE + address, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request) as reply:
        return json.load(reply)


def ask_for_folder():
    # A folder dragged into the window arrives with quotes around it.
    return Path(input("Folder with the four CSV files: ").strip().strip("&'\" "))


def main():
    parser = argparse.ArgumentParser(description="Set up, run and test everything, and open the page.")
    parser.add_argument("--data", type=Path, help="folder with the four CSV files. Without it, you are asked for one")
    data = parser.parse_args().data or ask_for_folder()
    # Some Windows terminals can't print every letter that a medicine name can hold.
    sys.stdout.reconfigure(errors="replace")
    if not data.is_dir():
        sys.exit(f"There is no folder at {data}. Give the folder that holds the four CSV files.")
    if page_is_running():
        sys.exit(f"Something already runs at {PAGE}, probably this page. Stop it with Ctrl+C in its window first.")

    show_title("1. CLEAN THE DATA AND HIDE THE PATIENTS")
    if not set_up():
        sys.exit("The packages could not be installed. The lines above say why.")
    if not run_quietly("Pipeline", PROJECT / "run.py", "--data", data):
        sys.exit("The pipeline stopped, so the page was not opened. The lines above say why.")
    show_pipeline()

    # A small folder can be too small for the next two. The page still has the answer then, so go on.
    show_title("3. TEST IT WITH BAD INPUTS")
    if run_quietly("Bad input tests", PROJECT / "demo_bad_inputs.py", "--data", data):
        print()
        show_bad_inputs()
    show_title("4. ATTACK OUR OWN PROJECT")
    if run_quietly("Attacks", PROJECT / "attack.py"):
        print()
        show_attacks()

    show_title("5. ASK YOUR OWN QUESTION, OR TRY YOUR OWN ATTACK")
    show_page()


if __name__ == "__main__":
    main()

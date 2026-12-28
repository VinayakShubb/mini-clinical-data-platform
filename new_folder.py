"""Choose a data folder on this computer, run the README's commands on it, and swap in the results."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryFile

from pipeline.query import everyone, open_store
from run import STORE_NAME, TEST_RESULTS

PROJECT = Path(__file__).parent
HISTORY_NAME = "questions_answered.jsonl"

# Files that a spreadsheet may hold open come first, so an error there leaves the page's own files alone.
RESULT_FILES = ["removed_rows.csv", "drug_names.csv", "report.md", "results.json", STORE_NAME]

# "-topmost" keeps the window from opening behind the browser.
FOLDER_WINDOW = """
from tkinter import Tk, filedialog
window = Tk()
window.withdraw()
window.attributes("-topmost", True)
print(filedialog.askdirectory(parent=window, title="Choose the folder with the four CSV files"))
"""


def ask_for_folder():
    """Open the computer's own folder window, so that the API never takes a path from a web request."""
    window = subprocess.run([sys.executable, "-X", "utf8", "-c", FOLDER_WINDOW],
                            capture_output=True, text=True, encoding="utf-8")
    if window.returncode:
        raise RuntimeError("This computer can't open a folder window. Use run.py --data instead.")
    return window.stdout.strip()


def run_script(name, *arguments, progress):
    """Run one of our commands, and add its steps and new files to `progress`. Return what went wrong, or None."""
    command = [sys.executable, "-X", "utf8", str(PROJECT / name), *map(str, arguments)]
    # Errors go to a file, because a program can get stuck when two outputs wait to be read.
    with TemporaryFile("w+", encoding="utf-8") as errors:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8") as running:
            # The other lines hold exact counts for the data owner, so they stay off the page.
            progress.extend(line.strip() for line in running.stdout if line.startswith(("Step ", "Created ")))
        if running.returncode == 0:
            return None
        errors.seek(0)
        problem = errors.read().strip()
    if "Traceback" in problem:
        # A crash can quote a value from the data, so its text stays off the page.
        return f"{name} stopped on an error we didn't expect. Run it in a terminal to see why."
    return problem


def replace_results(new_output, output, old_store):
    """Swap in the results of a run that succeeded, so a bad folder never costs us the earlier results."""
    keep_history = old_store is not None and shares_a_patient(old_store, new_output / STORE_NAME)
    if old_store is not None:
        old_store.close()
    output.mkdir(exist_ok=True)
    for name in RESULT_FILES:
        shutil.copyfile(new_output / name, output / name)
    for name in [*TEST_RESULTS, *([] if keep_history else [HISTORY_NAME])]:
        (output / name).unlink(missing_ok=True)


def shares_a_patient(old_store, new_store_path):
    """Made-up IDs stay the same between runs. So choosing the same data again can't clear the question history."""
    with open_store(new_store_path) as new_store:
        return bool(everyone(old_store) & everyone(new_store))

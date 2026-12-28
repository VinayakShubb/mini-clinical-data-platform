"""Let researchers ask the clean store for counts. No address here returns a row or an ID.

Usage: python api.py, then open http://127.0.0.1:8000
"""

import json
import mimetypes
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from new_folder import HISTORY_NAME, ask_for_folder, replace_results, run_script
from pipeline.query import Question, answer, open_store, start_history
from pipeline.understand import understand
from run import RESEARCH_QUESTION, STORE_NAME

PROJECT = Path(__file__).parent
OUTPUT = PROJECT / "output"

# Some Windows computers call a .js file plain text, and then the browser refuses to run it.
mimetypes.add_type("text/javascript", ".js")

# One question at a time, so that two questions sent together are also compared with each other.
one_at_a_time = Lock()
one_folder_at_a_time = Lock()


@asynccontextmanager
async def open_store_while_running(app):
    app.state.data_folder = None
    app.state.progress = []
    open_results()
    yield
    if app.state.store:
        app.state.store.close()


def open_results():
    """Read the store and the report together, so that a new run can't mix with an old store."""
    app.state.store = None
    if not (OUTPUT / STORE_NAME).is_file():
        return
    app.state.store = store = open_store(OUTPUT / STORE_NAME)
    app.state.results = read_results()
    app.state.history = start_history(store)
    # The page shows the research answer, so it counts as already asked. So does every question before a restart.
    for question in [RESEARCH_QUESTION.read_text(encoding="utf-8"), *read_answered_questions()]:
        answer(store, Question.model_validate_json(question), app.state.history)


def check_there_is_a_store():
    if not app.state.store:
        raise HTTPException(409, "Choose a data folder first.")


def read_answered_questions():
    history = OUTPUT / HISTORY_NAME
    return history.read_text(encoding="utf-8").splitlines() if history.is_file() else []


def read_results():
    results = json.loads((OUTPUT / "results.json").read_text(encoding="utf-8"))
    for name in ("bad_inputs", "attack"):
        file = OUTPUT / f"{name}.json"
        results[name] = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None
    return results


app = FastAPI(title="Mini Clinical Data Platform", lifespan=open_store_while_running)


@app.exception_handler(RequestValidationError)
def explain_rejection(request, error):
    """Say what is wrong without repeating what was typed, which could be a name or an ID."""
    problems = [
        {"field": ".".join(str(part) for part in problem["loc"][1:]),
         "problem": problem["msg"].removeprefix("Value error, ")}
        for problem in error.errors()
    ]
    return JSONResponse(status_code=422, content={"message": "Rejected", "problems": problems})


@app.post("/count")
def count(question: Question):
    """Count the patients who match every field, or refuse."""
    with one_at_a_time:
        check_there_is_a_store()
        groups_before = len(app.state.history["groups"])
        reply = answer(app.state.store, question, app.state.history)
        if len(app.state.history["groups"]) > groups_before:
            with open(OUTPUT / HISTORY_NAME, "a", encoding="utf-8") as history:
                history.write(question.model_dump_json(exclude_none=True) + "\n")
        return reply


class Sentence(BaseModel):
    """What a person typed, and the question before it, so that "only women" can build on it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=300)
    previous: Question | None = None


@app.post("/understand")
def read_sentence(sentence: Sentence):
    """Turn typed words into a question for /count. This address never counts anyone, and the sentence is not saved."""
    with one_at_a_time:
        check_there_is_a_store()
        return understand(app.state.store, sentence.text, sentence.previous)


@app.get("/names")
def names():
    """The diagnoses, drugs and lab tests that at least 10 patients share."""
    with one_at_a_time:
        check_there_is_a_store()
        rows = app.state.store.execute("SELECT kind, code, name FROM names ORDER BY kind, lower(name)").fetchall()
    return [{"kind": kind, "code": code, "name": name} for kind, code, name in rows]


@app.get("/results")
def results():
    """The research answer, the cleaning report, the bad input tests and the attacks."""
    check_there_is_a_store()
    return app.state.results


@app.post("/choose-folder")
def choose_folder():
    """Open a folder window on this computer and run the pipeline on that folder. Nothing is uploaded."""
    with one_folder_at_a_time, TemporaryDirectory() as new_output:
        app.state.progress = []
        try:
            folder = ask_for_folder()
        except RuntimeError as error:
            raise HTTPException(500, str(error))
        if not folder:
            return {"ready": False, "message": "No folder was chosen, so nothing changed."}
        problem = run_script("run.py", "--data", folder, "--output", new_output, progress=app.state.progress)
        if problem:
            return {"ready": False, "message": problem}
        with one_at_a_time:
            try:
                replace_results(Path(new_output), OUTPUT, app.state.store)
            except PermissionError as error:
                return {"ready": False, "message": f"Close {Path(error.filename).name} and choose the folder again."}
            finally:
                open_results()
        app.state.data_folder = folder
        return {"ready": True, "message": "This page now shows the folder you chose."}


@app.post("/test-folder")
def test_folder():
    """Add bad rows to a copy of the chosen folder's patients, and attack its counts."""
    with one_folder_at_a_time:
        if not app.state.data_folder:
            raise HTTPException(409, "Choose a data folder first.")
        commands = [("demo_bad_inputs.py", "--data", app.state.data_folder, "--output", OUTPUT),
                    ("attack.py", "--output", OUTPUT)]
        with ThreadPoolExecutor() as both:
            problems = [problem for problem in both.map(lambda command: run_script(*command, progress=app.state.progress), commands) if problem]
        app.state.results = read_results()
        return {"problems": problems}


@app.get("/progress")
def progress():
    """The steps and the new files of the run that is busy, or of the last one. Never a count."""
    return app.state.progress


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PROJECT / "page" / "index.html")


app.mount("/page", StaticFiles(directory=PROJECT / "page"))


def main():
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()

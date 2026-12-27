"""Let researchers ask the clean store for counts. No address here returns a row or an ID.

Usage: python api.py, then open http://127.0.0.1:8000
"""

import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from pipeline.query import Question, answer, open_store, start_history
from run import RESEARCH_QUESTION, STORE_NAME

PROJECT = Path(__file__).parent
OUTPUT = PROJECT / "output"
HISTORY_NAME = "questions_answered.jsonl"

# One question at a time, so that two questions sent together are also compared with each other.
one_at_a_time = Lock()


@asynccontextmanager
async def open_store_while_running(app):
    """Read the store and the report together, so that a new run can't mix with an old store."""
    with open_store(OUTPUT / STORE_NAME) as store:
        app.state.store = store
        app.state.results = read_results()
        app.state.history = start_history(store)
        # The page shows the research answer, so it counts as already asked. So does every question before a restart.
        for question in [RESEARCH_QUESTION.read_text(encoding="utf-8"), *read_answered_questions()]:
            answer(store, Question.model_validate_json(question), app.state.history)
        yield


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
        groups_before = len(app.state.history["groups"])
        reply = answer(app.state.store, question, app.state.history)
        if len(app.state.history["groups"]) > groups_before:
            with open(OUTPUT / HISTORY_NAME, "a", encoding="utf-8") as history:
                history.write(question.model_dump_json(exclude_none=True) + "\n")
        return reply


@app.get("/names")
def names():
    """The diagnoses, drugs and lab tests that at least 10 patients share."""
    with one_at_a_time:
        rows = app.state.store.execute("SELECT kind, code, name FROM names ORDER BY kind, lower(name)").fetchall()
    return [{"kind": kind, "code": code, "name": name} for kind, code, name in rows]


@app.get("/results")
def results():
    """The research answer, the cleaning report, the bad input tests and the attacks."""
    return app.state.results


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PROJECT / "page.html")


def main():
    if not (OUTPUT / STORE_NAME).is_file():
        sys.exit(f"There is no clean store in {OUTPUT}. Run run.py first.")
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()

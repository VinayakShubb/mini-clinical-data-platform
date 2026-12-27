"""Ask the clean store one question from a JSON file.

Usage: python ask.py questions/metformin_hba1c.json
"""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from pipeline.query import Question, answer, open_store, start_history
from pipeline.report import answer_as_text


def main():
    parser = argparse.ArgumentParser(description="Ask the clean store one question.")
    parser.add_argument("question", type=Path, help="JSON file with the question")
    parser.add_argument("--store", type=Path, default=Path(__file__).parent / "output" / "clean.duckdb")
    arguments = parser.parse_args()
    if not arguments.store.is_file():
        sys.exit(f"There is no clean store at {arguments.store}. Run run.py first.")
    if not arguments.question.is_file():
        sys.exit(f"There is no question file at {arguments.question}.")
    try:
        question = Question.model_validate_json(arguments.question.read_text(encoding="utf-8"))
    except ValidationError as error:
        problems = [" ".join([*map(str, problem["loc"]), problem["msg"]]) for problem in error.errors()]
        sys.exit("The question can't be used: " + "; ".join(problems))
    with open_store(arguments.store) as store:
        print(answer_as_text(answer(store, question, start_history(store))))


if __name__ == "__main__":
    main()

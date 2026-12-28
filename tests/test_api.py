import json
import random
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import diabetes, hba1c, metformin, patient
from fastapi.testclient import TestClient

import api
from pipeline.query import REFUSAL
from run import build_store


@pytest.fixture
def client(data_folder, tmp_path, monkeypatch):
    """The API on 60 made-up patients: 40 with diabetes, 25 of them on metformin, 3 with a rare illness.

    Illness 30 has 30 patients. Illness 26 has 26 of the same ones.
    """
    names = [f"patient {number}" for number in range(60)]
    folder = data_folder(
        patients=[patient(name) for name in names],
        conditions=[
            *[diabetes(name) for name in names[:40]],
            *[diabetes(name, CODE="1") for name in names[:3]],
            *[diabetes(name, CODE="30") for name in names[20:50]],
            *[diabetes(name, CODE="26") for name in names[20:46]],
        ],
        medications=[metformin(name) for name in names[:25]],
        observations=[hba1c(name) for name in names[:25]],
    )
    build_store(folder, tmp_path / "output")
    (tmp_path / "output" / "results.json").write_text(json.dumps({"answer": {}}), encoding="utf-8")
    monkeypatch.setattr(api, "OUTPUT", tmp_path / "output")
    with TestClient(api.app) as client:
        yield client


def test_a_question_gets_a_count_and_the_working(client):
    reply = client.post("/count", json={"diagnosis": "44054006", "drug": "metformin"})
    assert reply.status_code == 200
    assert reply.json()["count"] == 25
    assert [step["patients"] for step in reply.json()["steps"]] == [40, 25]


def test_a_small_group_and_an_empty_one_get_the_same_reply(client):
    rare = client.post("/count", json={"diagnosis": "1"})
    unknown = client.post("/count", json={"diagnosis": "2"})
    assert rare.json() == unknown.json() == {"count": None, "message": REFUSAL, "steps": []}


@pytest.mark.parametrize(
    "body",
    [
        '{"diagnosis": "44054006", "patient_id": "patient 1"}',
        '{"diagnosis": "44054006", "name": "Somebody"}',
        "{}",
        "[]",
        "not json",
        '{"lab": "4548-4", "lab_above": NaN}',
        '{"lab": "4548-4", "lab_above": 1e999}',
        '{"lab": "4548-4", "lab_above": "high"}',
        '{"drug": ["metformin"]}',
        '{"drug": " "}',
        '{"drug": " ", "lab": "4548-4"}',
        '{"diagnosis": "", "drug": "metformin"}',
        '{"lab": "\\ud800"}',
    ],
)
def test_a_question_with_wrong_fields_is_rejected(client, body):
    assert client.post("/count", content=body, headers={"Content-Type": "application/json"}).status_code == 422


def test_junk_never_crashes_the_api_or_gets_a_small_count(client):
    chance = random.Random(8)
    fields = ["diagnosis", "drug", "min_age_at_first_drug", "gender", "lab", "lab_above", "lab_below",
              "lab_after_first_drug", "patient_id", ""]
    values = [None, True, -1, 0, 18, 10**400, 1e308, -0.0, "", " ", "F", "metformin", "44054006", "4548-4", "x" * 5000,
              "'; DROP TABLE patients; --", "\u0000", "\u202e", "\U0001f600", [], {}, ["F"], {"drug": "metformin"}]
    for _ in range(400):
        body = {field: chance.choice(values) for field in chance.sample(fields, chance.randint(0, 5))}
        reply = client.post("/count", content=json.dumps(body), headers={"Content-Type": "application/json"})
        assert reply.status_code in (200, 422), body
        assert reply.json().get("count") is None or reply.json()["count"] >= 10


def test_a_rejection_names_the_field_and_does_not_repeat_the_value(client):
    reply = client.post("/count", json={"diagnosis": "44054006", "patient_id": "somebody private"})
    assert reply.json()["problems"] == [{"field": "patient_id", "problem": "Extra inputs are not permitted"}]
    assert "somebody private" not in reply.text


def test_the_history_covers_every_question_since_the_start(client):
    assert client.post("/count", json={"drug": "metformin"}).json()["count"] == 25
    close = {"drug": "metformin", "min_age_at_first_drug": 50}
    assert client.post("/count", json=close).json()["count"] is None


def test_the_history_survives_a_restart(client):
    assert client.post("/count", json={"diagnosis": "30"}).json()["count"] == 30
    with TestClient(api.app) as restarted:
        assert restarted.post("/count", json={"diagnosis": "26"}).json()["count"] is None
    (api.OUTPUT / api.HISTORY_NAME).unlink()
    with TestClient(api.app) as without_history:
        assert without_history.post("/count", json={"diagnosis": "26"}).json()["count"] == 26


def test_only_answered_questions_are_remembered(client):
    client.post("/count", json={"diagnosis": "1"})
    client.post("/count", json={"diagnosis": "30"})
    assert (api.OUTPUT / api.HISTORY_NAME).read_text(encoding="utf-8") == '{"diagnosis":"30","lab_after_first_drug":false}\n'


def test_questions_sent_at_the_same_moment_are_still_compared(client):
    """Without the lock, both halves of a subtraction could be answered."""
    with ThreadPoolExecutor(8) as senders:
        replies = list(senders.map(lambda code: client.post("/count", json={"diagnosis": code}).json(), ["30", "26"] * 8))
    assert len({reply["count"] for reply in replies if reply["count"]}) == 1


def test_no_address_returns_rows_or_ids(client):
    assert sorted(client.app.openapi()["paths"]) == ["/choose-folder", "/count", "/names", "/progress", "/results", "/test-folder", "/understand"]
    for address in ("/names", "/results"):
        assert "patient " not in client.get(address).text


def test_only_common_names_are_listed(client):
    listed = {(row["kind"], row["code"]) for row in client.get("/names").json()}
    assert listed == {("diagnosis", "44054006"), ("diagnosis", "30"), ("diagnosis", "26"), ("drug", "metformin"), ("lab", "4548-4")}


def test_the_page_opens_and_needs_no_internet(client):
    page = client.get("/")
    assert "Mini Clinical Data Platform" in page.text
    parts = re.findall(r'(?:src|href)="(/page/[^"]+)"', page.text)
    scripts = [f"/page/{file.name}" for file in (api.PROJECT / "page").glob("*.js")]
    assert len(parts) >= 2 and len(scripts) >= 2
    for address in {*parts, *scripts}:
        reply = client.get(address)
        assert reply.status_code == 200 and "http" not in reply.text.replace("http://www.w3.org/2000/svg", "")
        assert not address.endswith(".js") or reply.headers["content-type"].startswith("text/javascript")


@pytest.mark.parametrize("address", ["/page/../api.py", "/page/..%2fapi.py", "/page/%2e%2e/secret/key.txt", "/page/..%5capi.py", "/page/", "/output/results.json"])
def test_only_the_files_of_the_page_can_be_opened(client, address):
    assert client.get(address).status_code == 404


def test_without_a_store_the_page_opens_and_asks_for_a_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUTPUT", tmp_path)
    with TestClient(api.app) as client:
        assert client.get("/").status_code == 200
        replies = [client.get("/results"), client.get("/names"), client.post("/count", json={"drug": "metformin"}),
                   client.post("/test-folder")]
        assert [reply.status_code for reply in replies] == [409] * 4


def test_typed_words_become_a_question_and_never_a_count(client):
    reply = client.post("/understand", json={"text": "patients with type 2 diabetes on metformin"}).json()
    assert "count" not in reply
    assert client.post("/count", json=reply["question"]).json()["count"] == 25


def test_a_typed_question_meets_the_same_protection(client):
    assert client.post("/count", json={"diagnosis": "30"}).json()["count"] == 30
    typed = client.post("/understand", json={"text": "only women", "previous": {"diagnosis": "26"}}).json()
    assert client.post("/count", json=typed["question"]).json()["count"] is None


def test_a_sentence_that_is_too_long_is_rejected(client):
    assert client.post("/understand", json={"text": "women " * 100}).status_code == 422

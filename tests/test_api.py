import json

import pytest
from conftest import diabetes, hba1c, metformin, patient
from fastapi.testclient import TestClient

import api
from pipeline.query import REFUSAL
from run import build_store


@pytest.fixture
def client(data_folder, tmp_path, monkeypatch):
    """The API on 60 made-up patients: 40 with diabetes, 25 of them on metformin, 3 with a rare illness."""
    names = [f"patient {number}" for number in range(60)]
    folder = data_folder(
        patients=[patient(name) for name in names],
        conditions=[diabetes(name) for name in names[:40]] + [diabetes(name, CODE="1") for name in names[:3]],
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
    ],
)
def test_a_question_with_wrong_fields_is_rejected(client, body):
    assert client.post("/count", content=body, headers={"Content-Type": "application/json"}).status_code == 422


def test_a_rejection_names_the_field_and_does_not_repeat_the_value(client):
    reply = client.post("/count", json={"diagnosis": "44054006", "patient_id": "somebody private"})
    assert reply.json()["problems"] == [{"field": "patient_id", "problem": "Extra inputs are not permitted"}]
    assert "somebody private" not in reply.text


def test_the_history_covers_every_question_since_the_start(client):
    assert client.post("/count", json={"drug": "metformin"}).json()["count"] == 25
    close = {"drug": "metformin", "min_age_at_first_drug": 50}
    assert client.post("/count", json=close).json()["count"] is None


def test_no_address_returns_rows_or_ids(client):
    assert sorted(client.app.openapi()["paths"]) == ["/count", "/names", "/results"]
    for address in ("/names", "/results"):
        assert "patient " not in client.get(address).text


def test_only_common_names_are_listed(client):
    listed = {(row["kind"], row["code"]) for row in client.get("/names").json()}
    assert listed == {("diagnosis", "44054006"), ("drug", "metformin"), ("lab", "4548-4")}


def test_the_page_opens(client):
    assert "Mini Clinical Data Platform" in client.get("/").text


def test_a_missing_store_is_explained(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUTPUT", tmp_path)
    with pytest.raises(SystemExit, match="Run run.py first"):
        api.main()

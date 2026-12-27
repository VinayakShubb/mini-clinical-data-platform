import json
import re
import tempfile

import duckdb
import pytest
from conftest import COLUMNS, diabetes, hba1c, metformin, patient

import run
from pipeline.privacy import days_to_shift, made_up_id, read_or_create_key
from pipeline.report import HIDDEN, check_totals, write_results_for_researchers
from run import STORE_NAME, build_store

CLEAN_COLUMNS = {
    "patients": ["patient", "gender"],
    "conditions": ["patient", "code", "start_date", "stop_date", "age"],
    "medications": ["patient", "ingredients", "start_date", "stop_date", "age"],
    "observations": ["patient", "code", "date", "number", "unit", "text", "age"],
    "names": ["kind", "code", "name"],
}


def everything_in(store_path):
    """Every value in every table of the store, as one text."""
    with duckdb.connect(str(store_path), read_only=True) as store:
        tables = [row[0] for row in store.execute("SHOW TABLES").fetchall()]
        return "\n".join(str(row) for table in tables for row in store.execute(f"FROM {table}").fetchall())


def test_ids_are_stable_for_one_key_and_different_for_another():
    assert made_up_id("key 1", "a") == made_up_id("key 1", "a")
    assert made_up_id("key 1", "a") != made_up_id("key 2", "a")
    assert made_up_id("key 1", "a") != made_up_id("key 1", "b")
    assert re.fullmatch(r"P[0-9a-f]{16}", made_up_id("key 1", "a"))


def test_every_shift_is_1_to_180_days_either_way():
    shifts = {days_to_shift("key 1", str(number)) for number in range(10_000)}
    assert shifts == set(range(-180, 181)) - {0}


def test_the_key_is_created_once_and_the_environment_wins(tmp_path, monkeypatch):
    assert read_or_create_key(tmp_path / "secret") == "key used only by the tests"
    monkeypatch.delenv("CLINICAL_SECRET_KEY")
    key = read_or_create_key(tmp_path / "secret")
    assert len(key) == 64
    assert read_or_create_key(tmp_path / "secret") == key


def test_no_output_holds_a_name_address_id_or_birth_date(data_folder, tmp_path):
    identity_columns = [c for c in COLUMNS["patients"].split() if c not in ("GENDER", "BIRTHDATE")]
    person = {column: f"private {column}" for column in identity_columns}
    person["BIRTHDATE"] = "1961-07-23"
    rows = [
        hba1c("private Id"),
        hba1c("private Id", VALUE="private note", TYPE="text"),
        hba1c("private Id", VALUE="private wrong value"),
        hba1c("private Id", DATE="1961-07-23x"),
    ]
    folder = data_folder(
        patients=[patient(**{"patient_id": "private Id", **person})],
        conditions=[diabetes("private Id", DESCRIPTION="private rare illness")],
        medications=[metformin("private Id")],
        observations=rows,
    )
    output = tmp_path / "output"
    build_store(folder, output)
    text_files = "\n".join(path.read_text(encoding="utf-8") for path in output.iterdir() if path.suffix != ".duckdb")
    raw_store = (output / STORE_NAME).read_bytes().decode("latin-1")
    for place in (everything_in(output / STORE_NAME), text_files, raw_store):
        assert "private" not in place
        assert "1961-07-23" not in place


def test_the_store_holds_only_the_allowed_columns(data_folder, tmp_path):
    folder = data_folder()
    (folder / "patients.csv").write_text("Id,BIRTHDATE,GENDER,EMAIL\na,1960-01-01,a name,x@y\n", encoding="utf-8")
    build_store(folder, tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        found = {
            table: [row[0] for row in store.execute(f"DESCRIBE {table}").fetchall()]
            for (table,) in store.execute("SHOW TABLES").fetchall()
        }
        assert store.execute("SELECT gender FROM patients").fetchall() == [(None,)]
    assert found == CLEAN_COLUMNS


def test_a_text_answer_is_kept_only_when_10_patients_share_it(data_folder, tmp_path):
    names = [f"patient {number}" for number in range(19)]
    answers = [hba1c(name, CODE="1", TYPE="text", UNITS="", VALUE="common" if number < 10 else "rare")
               for number, name in enumerate(names)]
    # The same patient repeating a rare answer must not make it common.
    answers.append(hba1c(names[-1], CODE="1", TYPE="text", UNITS="", VALUE="rare", DATE="2011-01-01"))
    build_store(data_folder(patients=[patient(name) for name in names], observations=answers), tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        assert store.execute("SELECT text, count(*) FROM observations GROUP BY 1 ORDER BY 1").fetchall() == [
            ("common", 10), ("hidden", 10)]


def test_ages_of_90_and_over_are_stored_as_90(data_folder, tmp_path):
    folder = data_folder(patients=[patient("a", BIRTHDATE="1910-01-01")],
                         conditions=[diabetes("a", START=f"{year}-01-01") for year in (1999, 2000, 2012)])
    build_store(folder, tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        assert store.execute("SELECT age FROM conditions ORDER BY start_date").fetchall() == [(89,), (90,), (90,)]


def test_an_unknown_birth_date_gives_an_unknown_age(data_folder, tmp_path):
    folder = data_folder(patients=[patient("a", BIRTHDATE="")], conditions=[diabetes("a")])
    _, rules = build_store(folder, tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        assert store.execute("SELECT age FROM conditions").fetchall() == [(None,)]
    assert [r["rows"] for r in rules if r["file"] == "patients" and r["action"] == "changed"] == [1]


def test_rows_are_sorted_by_made_up_id_and_not_in_file_order(data_folder, tmp_path):
    names = [f"patient {number}" for number in range(50)]
    folder = data_folder(patients=[patient(n) for n in names], conditions=[diabetes(n) for n in names])
    build_store(folder, tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        for table in ("patients", "conditions"):
            ids = [row[0] for row in store.execute(f"SELECT patient FROM {table}").fetchall()]
            assert ids == sorted(ids) and len(ids) == 50


def test_a_stop_before_its_start_is_left_blank_and_the_row_kept(data_folder, tmp_path):
    stops = ["2005-01-09", "2005-02-30", "", "2005-01-10"]
    folder = data_folder(patients=[patient("a")],
                         conditions=[diabetes("a", CODE=str(n), STOP=stop) for n, stop in enumerate(stops)])
    _, rules = build_store(folder, tmp_path / "output")
    with duckdb.connect(str(tmp_path / "output" / STORE_NAME), read_only=True) as store:
        rows = store.execute("SELECT stop_date IS NULL, stop_date = start_date FROM conditions ORDER BY code").fetchall()
    assert rows == [(True, None), (True, None), (True, None), (False, True)]
    assert [r["rows"] for r in rules if r["file"] == "conditions" and r["rule"].startswith("STOP")] == [2]


@pytest.mark.parametrize("fails", [False, True])
def test_the_raw_rows_are_deleted_even_after_an_error(data_folder, tmp_path, monkeypatch, fails):
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    folder = data_folder(patients=[patient("a")])
    if fails:
        monkeypatch.setattr(run, "write_clean_store", lambda *arguments: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            build_store(folder, tmp_path / "output")
        assert not (tmp_path / "output" / STORE_NAME).exists()
    else:
        build_store(folder, tmp_path / "output")
    assert list(temporary.iterdir()) == []


def test_a_folder_name_with_an_apostrophe_works(data_folder, tmp_path):
    build_store(data_folder(patients=[patient("a")]), tmp_path / "it's the output")
    assert (tmp_path / "it's the output" / STORE_NAME).is_file()


def test_a_small_removal_count_cannot_be_worked_out_from_the_other_counts(tmp_path):
    """Rows read less rows kept would give it away, and so would the rules that touch every kept row."""
    totals = [{"file": "conditions", "read": 50, "kept": 47, "removed": 3},
              {"file": "patients", "read": 40, "kept": 28, "removed": 12}]
    rules = [{"file": "conditions", "action": "removed", "rule": "unknown patient", "rows": 3},
             {"file": "conditions", "action": "changed", "rule": "timestamp cut to its date", "rows": 47},
             {"file": "patients", "action": "removed", "rule": "repeated row", "rows": 12}]
    write_results_for_researchers(tmp_path, totals, rules, {}, True, True)
    results = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert results["files"] == [{"file": "conditions", "read": 50, "kept": HIDDEN, "removed": HIDDEN}, totals[1]]
    assert [rule["rows"] for rule in results["rules"]] == [HIDDEN, HIDDEN, 12]


def test_the_run_stops_when_rows_go_missing():
    total = {"file": "patients", "read": 10, "kept": 8, "removed": 1}
    rule = {"file": "patients", "action": "removed", "rule": "repeated row", "rows": 1}
    with pytest.raises(SystemExit, match="rows don't add up"):
        check_totals([total], [rule])
    with pytest.raises(SystemExit, match="rows don't add up"):
        check_totals([{**total, "kept": 9}], [{**rule, "rows": 0}])
    check_totals([{**total, "kept": 9}], [rule])

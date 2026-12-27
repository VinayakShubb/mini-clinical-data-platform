import os
import tempfile
import time
from pathlib import Path

import duckdb
import pytest
from conftest import metformin, patient

from pipeline.load import AN_HOUR, load_files, raw_rows_folder


@pytest.fixture
def staging():
    with duckdb.connect() as connection:
        yield connection


def add_line(folder, file, line):
    with open(folder / f"{file}.csv", "a", encoding="utf-8", newline="") as target:
        target.write(line)


def test_every_row_is_read_as_text_with_its_spreadsheet_row_number(staging, data_folder, tmp_path):
    folder = data_folder(patients=[patient("a", ZIP="02134"), patient("b")])
    load_files(staging, folder, tmp_path)
    assert staging.execute("SELECT file_row, Id, ZIP FROM patients ORDER BY 1").fetchall() == [
        (2, "a", "02134"),
        (3, "b", None),
    ]


def test_rows_with_too_many_or_too_few_columns_are_set_aside_and_later_rows_keep_their_number(
    staging, data_folder, tmp_path
):
    folder = data_folder(patients=[patient("a")])
    add_line(folder, "conditions", "2001-01-01,,a,,1,Good\r\n")
    add_line(folder, "conditions", "2001-01-01,,a,,1,Too,many\r\n")
    add_line(folder, "conditions", "2001-01-01,,a\r\n")
    add_line(folder, "conditions", "2001-01-01,,a,,1,Good again\r\n")
    load_files(staging, folder, tmp_path)
    assert staging.execute("SELECT * FROM broken_rows ORDER BY 2").fetchall() == [("conditions", 3), ("conditions", 4)]
    assert staging.execute("SELECT file_row FROM conditions ORDER BY 1").fetchall() == [(2,), (5,)]


def test_a_quoted_comma_or_line_break_does_not_split_a_row(staging, data_folder, tmp_path):
    name = 'A "quoted", drug\nname'
    load_files(staging, data_folder(medications=[metformin("a", DESCRIPTION=name), metformin("b")]), tmp_path)
    assert staging.execute("SELECT file_row, DESCRIPTION FROM medications ORDER BY 1").fetchall()[0] == (2, name)


def test_spaces_around_a_value_are_ignored(staging, data_folder, tmp_path):
    load_files(staging, data_folder(patients=[patient(" a ", GENDER="   ")]), tmp_path)
    assert staging.execute("SELECT Id, GENDER FROM patients").fetchall() == [("a", None)]


def test_extra_columns_and_another_column_order_are_accepted(staging, data_folder, tmp_path):
    folder = data_folder()
    (folder / "patients.csv").write_text("GENDER,EXTRA,Id,BIRTHDATE\nF,x,a,1960-01-01\n", encoding="utf-8")
    load_files(staging, folder, tmp_path)
    assert staging.execute("SELECT Id, BIRTHDATE, GENDER FROM patients").fetchall() == [("a", "1960-01-01", "F")]


def test_a_missing_file_is_named(staging, data_folder, tmp_path):
    folder = data_folder()
    (folder / "observations.csv").unlink()
    with pytest.raises(SystemExit, match="observations.csv is missing"):
        load_files(staging, folder, tmp_path)


def test_a_missing_column_is_named(staging, data_folder, tmp_path):
    folder = data_folder()
    (folder / "patients.csv").write_text("Id,GENDER\na,F\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="patients.csv has no column named BIRTHDATE"):
        load_files(staging, folder, tmp_path)


def test_an_empty_file_is_reported(staging, data_folder, tmp_path):
    folder = data_folder()
    (folder / "patients.csv").write_text("", encoding="utf-8")
    with pytest.raises(SystemExit, match="patients.csv has no column named Id"):
        load_files(staging, folder, tmp_path)


def test_an_unclosed_quote_stops_the_run_and_does_not_swallow_rows(staging, data_folder, tmp_path):
    folder = data_folder()
    add_line(folder, "conditions", '2001-01-01,,a,,1,"never closed\r\n2001-01-01,,b,,1,Lost\r\n')
    with pytest.raises(SystemExit, match="conditions.csv can't be read near line"):
        load_files(staging, folder, tmp_path)


def test_a_file_that_is_not_utf8_is_reported(staging, data_folder, tmp_path):
    folder = data_folder()
    with open(folder / "patients.csv", "ab") as target:
        target.write("Peña".encode("cp1252"))
    with pytest.raises(SystemExit, match="patients.csv is not saved as UTF-8"):
        load_files(staging, folder, tmp_path)


def test_no_copy_of_the_raw_data_is_left_behind(staging, data_folder, tmp_path):
    working_folder = tmp_path / "working"
    working_folder.mkdir()
    load_files(staging, data_folder(patients=[patient("a")]), working_folder)
    assert list(working_folder.iterdir()) == []


def test_raw_rows_left_by_a_run_that_was_killed_are_deleted_by_the_next_run(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    left_behind, still_busy = Path(raw_rows_folder().name), raw_rows_folder()
    left_behind.mkdir(exist_ok=True)
    (left_behind / "staging.duckdb").write_text("raw rows", encoding="utf-8")
    long_ago = time.time() - AN_HOUR - 1
    os.utime(left_behind, (long_ago, long_ago))
    with raw_rows_folder() as folder:
        assert {path.name for path in tmp_path.iterdir()} == {Path(folder).name, Path(still_busy.name).name}

"""Read the four CSV files as text into the staging database and number every row."""

import csv
import shutil
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

RAW_FOLDER = "clinical-raw-rows-"
AN_HOUR = 3600

# Only these columns are needed. Extra columns are allowed and never reach the clean store.
NEEDED_COLUMNS = {
    "patients": ["Id", "BIRTHDATE", "GENDER"],
    "conditions": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "medications": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "observations": ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"],
}


def raw_rows_folder():
    """A temporary folder that deletes itself. A run that was killed can't do that, so the next run cleans up after it."""
    for folder in Path(tempfile.gettempdir()).glob(f"{RAW_FOLDER}*"):
        with suppress(FileNotFoundError):  # Another run can delete it first.
            # A younger folder may belong to a run that is still busy.
            if folder.stat().st_mtime < time.time() - AN_HOUR:
                shutil.rmtree(folder, ignore_errors=True)
    return tempfile.TemporaryDirectory(prefix=RAW_FOLDER)


def load_files(staging, data_folder, temporary_folder):
    staging.execute("CREATE TABLE broken_rows (file VARCHAR, file_row BIGINT)")
    for file, needed_columns in NEEDED_COLUMNS.items():
        path = data_folder / f"{file}.csv"
        if not path.is_file():
            sys.exit(f"{path.name} is missing from {data_folder}. It needs these files: "
                     f"{', '.join(f'{name}.csv' for name in NEEDED_COLUMNS)}.")
        numbered_path = temporary_folder / f"{file}_numbered.csv"
        broken_rows = number_rows(path, needed_columns, numbered_path)
        staging.execute(
            f"CREATE TABLE {file} AS SELECT * REPLACE (CAST(file_row AS BIGINT) AS file_row) "
            "FROM read_csv(?, header = true, all_varchar = true, delim = ',', quote = '\"', escape = '\"', nullstr = '')",
            [str(numbered_path)],
        )
        numbered_path.unlink()
        for file_row in broken_rows:
            staging.execute("INSERT INTO broken_rows VALUES (?, ?)", [file, file_row])


def number_rows(path, needed_columns, numbered_path):
    """Copy the file with a row number in front. Return the rows that have the wrong number of columns."""
    broken_rows = []
    with (
        open(path, encoding="utf-8-sig", newline="") as source,
        open(numbered_path, "w", encoding="utf-8", newline="") as target,
    ):
        # strict stops at an unclosed quote. Without it, the rows after the quote vanish silently.
        reader = csv.reader(source, strict=True)
        writer = csv.writer(target)
        try:
            header = next(reader, [])
            missing_columns = [column for column in needed_columns if column not in header]
            if missing_columns:
                sys.exit(f"{path.name} has no column named {', '.join(missing_columns)}. Add it to the first line.")
            writer.writerow(["file_row", *header])
            # The header is row 1, so these numbers match what a spreadsheet shows.
            for file_row, values in enumerate(reader, start=2):
                if not values:
                    continue
                if len(values) == len(header):
                    writer.writerow([file_row, *(value.strip() for value in values)])
                else:
                    broken_rows.append(file_row)
        except csv.Error as error:
            sys.exit(f"{path.name} can't be read near line {reader.line_num}: {error}. Check the quotes on that line.")
        except UnicodeDecodeError:
            sys.exit(f"{path.name} is not saved as UTF-8 text. Save it again as UTF-8.")
    return broken_rows

"""Profile the four raw CSV files. Prints counts, formats and names of codes, never a patient row.

Usage: python profile_data.py --data "path\\to\\folder"
"""

import argparse
from pathlib import Path

import duckdb

from pipeline.load import raw_rows_folder

FILES = ["patients", "conditions", "medications", "observations"]

DATE_COLUMNS = {
    "patients": ["BIRTHDATE", "DEATHDATE"],
    "conditions": ["START", "STOP"],
    "medications": ["START", "STOP"],
    "observations": ["DATE"],
}

EVENT_DATE = {"conditions": "START", "medications": "START", "observations": "DATE"}


def show(connection, title, sql):
    print(f"\n## {title}")
    result = connection.execute(sql)
    print(" | ".join(column[0] for column in result.description))
    for row in result.fetchall():
        print(" | ".join(str(value) for value in row))


def hide_small(count_sql):
    return f"CASE WHEN {count_sql} BETWEEN 1 AND 9 THEN 'fewer than 10' ELSE CAST({count_sql} AS VARCHAR) END"


def load_as_text(connection, data_folder):
    for name in FILES:
        path = str(data_folder / f"{name}.csv")
        connection.execute(
            f"CREATE TABLE {name} AS SELECT * FROM read_csv(?, all_varchar=true, header=true, "
            "delim=',', quote='\"', escape='\"', strict_mode=true, nullstr='')",
            [path],
        )


def column_names(connection, table):
    return [row[0] for row in connection.execute(f"DESCRIBE {table}").fetchall()]


def profile_files(connection):
    for name in FILES:
        columns = column_names(connection, name)
        print(f"\n# {name}: {', '.join(columns)}")
        show(connection, f"{name}: rows and distinct rows",
             f"SELECT (SELECT count(*) FROM {name}) AS row_count, "
             f"(SELECT count(*) FROM (SELECT DISTINCT * FROM {name})) AS distinct_rows")
        blanks = ", ".join(
            f"count(*) FILTER (trim(coalesce(\"{column}\", '')) = '') AS \"{column}\"" for column in columns
        )
        show(connection, f"{name}: blanks per column", f"SELECT {blanks} FROM {name}")
        for column in DATE_COLUMNS[name]:
            show(connection, f"{name}.{column}: formats (9 stands for any digit)",
                 f"SELECT regexp_replace({column}, '[0-9]', '9', 'g') AS format, count(*) AS row_count, "
                 f"count(*) FILTER (try_cast(left({column}, 10) AS DATE) IS NULL) AS impossible, "
                 f"min(left({column}, 4)) AS first_year, max(left({column}, 4)) AS last_year "
                 f"FROM {name} WHERE {column} IS NOT NULL GROUP BY 1 ORDER BY 2 DESC")


def profile_links(connection):
    show(connection, "patient IDs used more than once",
         "SELECT count(*) - count(DISTINCT Id) AS repeated_ids FROM patients")
    for name, date in EVENT_DATE.items():
        show(connection, f"{name}: unknown patients, patients with rows",
             f"SELECT count(*) FILTER (p.Id IS NULL) AS unknown_patient_rows, "
             f"count(DISTINCT e.PATIENT) AS patients FROM {name} e LEFT JOIN patients p ON p.Id = e.PATIENT")
        show(connection, f"{name}: distinct rows sharing patient, date and code but differing elsewhere",
             f"SELECT count(*) AS groups, coalesce(sum(n), 0) AS row_count FROM (SELECT count(*) AS n "
             f"FROM (SELECT DISTINCT * FROM {name}) GROUP BY PATIENT, left({date}, 10), CODE HAVING count(*) > 1)")
        show(connection, f"{name}: events before birth, after death, in the future",
             f"SELECT count(*) FILTER (left(e.{date}, 10) < p.BIRTHDATE) AS before_birth, "
             f"count(*) FILTER (left(e.{date}, 10) > p.DEATHDATE) AS after_death, "
             f"{hide_small(f'count(DISTINCT e.PATIENT) FILTER (left(e.{date}, 10) > p.DEATHDATE)')} AS after_death_patients, "
             f"count(*) FILTER (date_diff('day', p.DEATHDATE::DATE, left(e.{date}, 10)::DATE) > 1) AS over_a_day_after, "
             f"count(*) FILTER (left(e.{date}, 10) > CAST(current_date AS VARCHAR)) AS future "
             f"FROM {name} e JOIN patients p ON p.Id = e.PATIENT")
    for name in ["conditions", "medications"]:
        show(connection, f"{name}: STOP before START",
             f"SELECT count(*) FILTER (left(STOP, 10) < left(START, 10)) AS stop_on_earlier_day, "
             f"count(*) FILTER (STOP < START) AS stop_earlier_as_text FROM {name}")


def profile_repeats(connection):
    show(connection, "medications sharing patient, date and code: which columns differ",
         f"SELECT count(*) AS groups, {hide_small('count(*) FILTER (starts > 1)')} AS start_time_differs, "
         "count(*) FILTER (stops > 1) AS stop_differs, count(*) FILTER (encounters > 1) AS encounter_differs, "
         f"{hide_small('count(*) FILTER (reasons > 1)')} AS reason_differs FROM (SELECT count(DISTINCT START) AS starts, "
         "count(DISTINCT coalesce(STOP, '')) AS stops, count(DISTINCT ENCOUNTER) AS encounters, "
         "count(DISTINCT coalesce(REASONCODE, '')) AS reasons FROM medications "
         "GROUP BY PATIENT, left(START, 10), CODE HAVING count(*) > 1)")
    show(connection, "observations sharing patient, date and code: which columns differ",
         "SELECT count(*) AS groups, count(*) FILTER (times > 1) AS time_differs, "
         "count(*) FILTER (results > 1) AS value_differs, count(*) FILTER (encounters > 1) AS encounter_differs, "
         "count(*) FILTER (CODE = '4548-4') AS hba1c_groups FROM (SELECT CODE, count(DISTINCT DATE) AS times, "
         "count(DISTINCT VALUE) AS results, count(DISTINCT coalesce(ENCOUNTER, '')) AS encounters "
         "FROM (SELECT DISTINCT * FROM observations) GROUP BY PATIENT, left(DATE, 10), CODE HAVING count(*) > 1)")
    show(connection, "exact repeats in observations, by code",
         f"SELECT CODE, any_value(DESCRIPTION) AS name, {hide_small('sum(n - 1)')} AS repeats FROM (SELECT CODE, "
         "any_value(DESCRIPTION) AS DESCRIPTION, count(*) AS n FROM observations "
         "GROUP BY CODE, DATE, PATIENT, ENCOUNTER, VALUE, UNITS, TYPE, observations.DESCRIPTION HAVING count(*) > 1) "
         "GROUP BY CODE ORDER BY sum(n - 1) DESC LIMIT 12")
    show(connection, "one person under two IDs",
         f"SELECT {hide_small('count(*) - count(DISTINCT SSN)')} AS repeated_ssn, "
         "count(*) - count(DISTINCT (FIRST, LAST, BIRTHDATE)) AS repeated_name_and_birthdate FROM patients")


def profile_odd_dates(connection):
    show(connection, "medications with STOP before START",
         f"SELECT {hide_small('count(DISTINCT PATIENT)')} AS patients, count(DISTINCT CODE) AS drugs, "
         "min(date_diff('day', STOP::DATE, START::DATE)) AS fewest_days, "
         "max(date_diff('day', STOP::DATE, START::DATE)) AS most_days, "
         "count(*) FILTER (DESCRIPTION ILIKE '%metformin%') AS metformin_rows "
         "FROM medications WHERE left(STOP, 10) < left(START, 10)")
    show(connection, "observations after death, by name",
         "SELECT o.DESCRIPTION, count(*) AS row_count FROM observations o JOIN patients p ON p.Id = o.PATIENT "
         "WHERE left(o.DATE, 10) > p.DEATHDATE GROUP BY 1 HAVING count(DISTINCT o.PATIENT) >= 10 "
         "ORDER BY 2 DESC LIMIT 10")
    show(connection, "last event date in each file",
         "SELECT (SELECT max(START) FROM conditions) AS conditions, "
         "(SELECT max(left(START, 10)) FROM medications) AS medications, "
         "(SELECT max(left(DATE, 10)) FROM observations) AS observations")


def profile_question_terms(connection):
    first_metformin = ("(SELECT PATIENT, min(START) AS first_time FROM medications "
                       "WHERE DESCRIPTION ILIKE '%metformin%' GROUP BY 1)")
    show(connection, "patients with diabetes, on metformin, with HbA1c",
         "SELECT (SELECT count(DISTINCT PATIENT) FROM conditions WHERE CODE = '44054006') AS diabetes, "
         "(SELECT count(DISTINCT PATIENT) FROM medications WHERE DESCRIPTION ILIKE '%metformin%') AS metformin, "
         "(SELECT count(DISTINCT PATIENT) FROM observations WHERE CODE = '4548-4') AS hba1c")
    show(connection, "HbA1c rows compared with the first metformin date",
         "SELECT count(*) FILTER (left(DATE, 10) < left(first_time, 10)) AS before, "
         "count(*) FILTER (left(DATE, 10) = left(first_time, 10)) AS same_day, "
         "count(*) FILTER (left(DATE, 10) = left(first_time, 10) AND DATE > first_time) AS same_day_later_time, "
         "count(*) FILTER (left(DATE, 10) > left(first_time, 10)) AS after "
         f"FROM observations JOIN {first_metformin} USING (PATIENT) WHERE CODE = '4548-4'")
    show(connection, "age at first metformin",
         f"SELECT {hide_small('count(*) FILTER (age < 18)')} AS under_18, "
         f"{hide_small('count(*) FILTER (age >= 90)')} AS ninety_or_over FROM "
         "(SELECT date_sub('year', BIRTHDATE::DATE, left(first_time, 10)::DATE) AS age "
         f"FROM {first_metformin} JOIN patients ON Id = PATIENT)")


def profile_drugs(connection):
    show(connection, "drug names containing metformin",
         "SELECT CODE, DESCRIPTION, count(*) AS row_count FROM medications "
         "WHERE DESCRIPTION ILIKE '%metformin%' GROUP BY ALL ORDER BY 3 DESC")
    show(connection, "every distinct drug name",
         f"SELECT DESCRIPTION, {hide_small('count(*)')} AS row_count, count(DISTINCT CODE) AS codes "
         "FROM medications GROUP BY 1 ORDER BY 1")
    show(connection, "number of distinct drug names, and after ignoring upper and lower case",
         "SELECT count(DISTINCT DESCRIPTION) AS names, count(DISTINCT lower(DESCRIPTION)) AS ignoring_case, "
         "count(DISTINCT CODE) AS codes FROM medications")
    show(connection, "SNOMED 44054006 names",
         "SELECT DESCRIPTION, count(*) AS row_count FROM conditions WHERE CODE = '44054006' GROUP BY 1")


def profile_labs(connection):
    show(connection, "HbA1c (4548-4)",
         "SELECT DESCRIPTION, UNITS, TYPE, count(*) AS row_count, "
         "count(*) FILTER (VALUE IS NULL) AS blank, "
         "count(*) FILTER (try_cast(VALUE AS DOUBLE) IS NULL) AS not_a_number, "
         "min(try_cast(VALUE AS DOUBLE)) AS lowest, max(try_cast(VALUE AS DOUBLE)) AS highest, "
         "count(*) FILTER (try_cast(VALUE AS DOUBLE) = 5.7) AS exactly_5_7 "
         "FROM observations WHERE CODE = '4548-4' GROUP BY ALL")
    show(connection, "codes with more than one unit",
         "SELECT CODE, DESCRIPTION, UNITS, TYPE, count(*) AS row_count, "
         "min(try_cast(VALUE AS DOUBLE)) AS lowest, median(try_cast(VALUE AS DOUBLE)) AS middle, "
         "max(try_cast(VALUE AS DOUBLE)) AS highest FROM observations WHERE CODE IN "
         "(SELECT CODE FROM observations GROUP BY CODE HAVING count(DISTINCT coalesce(UNITS, '(blank)')) > 1) "
         "GROUP BY ALL ORDER BY CODE, row_count DESC")
    show(connection, "TYPE compared with what the value looks like",
         "SELECT TYPE, try_cast(VALUE AS DOUBLE) IS NOT NULL AS is_number, UNITS IS NULL AS blank_unit, "
         "count(*) AS row_count, count(DISTINCT CODE) AS codes FROM observations GROUP BY ALL ORDER BY ALL")
    show(connection, "codes with both numeric and text rows",
         "SELECT CODE, DESCRIPTION, count(*) FILTER (TYPE = 'numeric') AS numeric_rows, "
         "count(*) FILTER (TYPE <> 'numeric') AS text_rows FROM observations GROUP BY ALL "
         "HAVING count(DISTINCT TYPE) > 1")
    show(connection, "text results: codes, and how many results are shared by at least 10 patients",
         "SELECT CODE, any_value(DESCRIPTION) AS name, " + hide_small("sum(n)") + " AS row_count, count(*) AS distinct_values, "
         "count(*) FILTER (patients >= 10) AS shared_values, max(length(VALUE)) AS longest FROM "
         "(SELECT CODE, VALUE, any_value(DESCRIPTION) AS DESCRIPTION, count(*) AS n, "
         "count(DISTINCT PATIENT) AS patients FROM observations WHERE TYPE <> 'numeric' GROUP BY 1, 2) "
         "GROUP BY CODE ORDER BY sum(n) DESC")
    show(connection, "blank codes and dates by name of measurement",
         "SELECT DESCRIPTION, CODE IS NULL AS blank_code, count(*) AS row_count FROM observations "
         "WHERE CODE IS NULL OR DATE IS NULL OR VALUE IS NULL GROUP BY ALL ORDER BY 3 DESC LIMIT 40")


def profile_codes(connection):
    for name in EVENT_DATE:
        show(connection, f"{name}: codes with more than one name",
             f"SELECT count(*) AS codes FROM (SELECT CODE FROM {name} GROUP BY CODE "
             "HAVING count(DISTINCT DESCRIPTION) > 1)")
    show(connection, "condition names mentioning diabetes",
         f"SELECT CODE, DESCRIPTION, {hide_small('count(*)')} AS row_count FROM conditions "
         "WHERE DESCRIPTION ILIKE '%diabet%' GROUP BY 1, 2 ORDER BY 2")
    show(connection, "numeric results that are not ordinary numbers",
         "SELECT count(*) FILTER (NOT isfinite(try_cast(VALUE AS DOUBLE))) AS nan_or_infinite, "
         "count(*) FILTER (try_cast(VALUE AS DOUBLE) < 0) AS negative FROM observations WHERE TYPE = 'numeric'")
    show(connection, "HbA1c rows by band",
         "SELECT count(*) FILTER (VALUE::DOUBLE < 2) AS below_2, count(*) FILTER (VALUE::DOUBLE < 4) AS below_4, "
         "count(*) FILTER (VALUE::DOUBLE > 5.7) AS above_5_7, count(*) FILTER (VALUE::DOUBLE > 25) AS above_25 "
         "FROM observations WHERE CODE = '4548-4'")
    show(connection, "units of text results",
         "SELECT coalesce(UNITS, '(blank)') AS unit, count(*) AS row_count, count(DISTINCT CODE) AS codes "
         "FROM observations WHERE TYPE <> 'numeric' GROUP BY 1 ORDER BY 2 DESC")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    data_folder = parser.parse_args().data
    with raw_rows_folder() as temporary_folder:
        with duckdb.connect(str(Path(temporary_folder) / "profile.duckdb")) as connection:
            connection.execute("SET memory_limit = '2GB'")
            load_as_text(connection, data_folder)
            profile_files(connection)
            profile_links(connection)
            profile_repeats(connection)
            profile_odd_dates(connection)
            profile_question_terms(connection)
            profile_drugs(connection)
            profile_labs(connection)
            profile_codes(connection)


if __name__ == "__main__":
    main()

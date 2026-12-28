"""Give every bad row one reason for removal, and put dates, units and drug names into one form."""

from pathlib import Path

from pipeline.drug_names import are_official, ingredients_of

LAB_RULES = Path(__file__).parent.parent / "rules" / "lab_rules.csv"

EVENT_DATE_COLUMN = {"conditions": "START", "medications": "START", "observations": "DATE"}

BROKEN_ROW = "wrong number of columns"


def clean_files(staging):
    create_reading_rules(staging)
    check_patients(staging)
    for file, date_column in EVENT_DATE_COLUMN.items():
        check_events(staging, file, date_column)
    check_results(staging)
    simplify_drug_names(staging)
    list_removed_rows(staging)


def create_reading_rules(staging):
    staging.execute(r"""
        CREATE MACRO calendar_date(written) AS
            CASE WHEN regexp_full_match(written, '\d{4}-\d{2}-\d{2}([T ].*)?')
                 THEN try_cast(left(written, 10) AS DATE) END
    """)
    staging.execute(r"""
        CREATE MACRO plain_number(written) AS
            CASE WHEN regexp_full_match(written, '[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?')
                 THEN try_cast(written AS DOUBLE) END
    """)


def copy_number(staging, file):
    """SQL that numbers identical rows 1, 2, 3 in file order, so that only the first is kept."""
    columns = [row[0] for row in staging.execute(f"DESCRIBE {file}").fetchall() if row[0] != "file_row"]
    all_columns = ", ".join(f'"{column}"' for column in columns)
    return f"row_number() OVER (PARTITION BY {all_columns} ORDER BY file_row)"


def check_patients(staging):
    staging.execute(f"""
        CREATE TABLE patients_checked AS
        SELECT *,
            CASE WHEN calendar_date(BIRTHDATE) <= current_date THEN calendar_date(BIRTHDATE) END AS birth_date,
            CASE
                WHEN {copy_number(staging, "patients")} > 1 THEN 'repeated row'
                WHEN Id IS NULL THEN 'blank patient ID'
                WHEN row_number() OVER (PARTITION BY Id ORDER BY file_row) > 1 THEN 'patient ID used twice'
            END AS reason
        FROM patients
    """)
    staging.execute("CREATE TABLE known_patients AS SELECT Id, birth_date FROM patients_checked WHERE reason IS NULL")


def check_events(staging, file, date_column):
    # The first matching line wins, so the order of these lines decides which reason a row gets.
    staging.execute(f"""
        CREATE TABLE {file}_checked AS
        SELECT event.*, calendar_date({date_column}) AS event_date, birth_date,
            CASE
                WHEN copy_number > 1 THEN 'repeated row'
                WHEN PATIENT IS NULL THEN 'blank patient ID'
                WHEN CODE IS NULL THEN 'blank code'
                WHEN {date_column} IS NULL THEN 'blank start date'
                WHEN known_patients.Id IS NULL THEN 'unknown patient'
                WHEN calendar_date({date_column}) IS NULL THEN 'impossible or unreadable date'
                WHEN calendar_date({date_column}) < birth_date THEN 'before birth'
                WHEN calendar_date({date_column}) > current_date THEN 'in the future'
            END AS reason
        FROM (SELECT *, {copy_number(staging, file)} AS copy_number FROM {file}) AS event
        LEFT JOIN known_patients ON known_patients.Id = event.PATIENT
    """)


def check_results(staging):
    """Check lab results and put each lab test into one unit."""
    staging.execute(
        "CREATE TABLE unit_rules AS SELECT code, unit, at_least, below, multiply_by, add_on, clean_unit "
        "FROM read_csv(?, header = true, types = {'code': 'VARCHAR', 'at_least': 'DOUBLE', 'below': 'DOUBLE', "
        "'multiply_by': 'DOUBLE', 'add_on': 'DOUBLE'})",
        [str(LAB_RULES)],
    )
    staging.execute("""
        CREATE TABLE results AS
        SELECT *, coalesce(lower(TYPE) = 'text', false) AS is_text, plain_number(VALUE) AS raw_number
        FROM observations_checked
    """)
    # A lab test with no written rule keeps the unit it uses most often in this folder.
    staging.execute("""
        INSERT INTO unit_rules
        SELECT CODE, UNITS, NULL, NULL, 1, 0, UNITS
        FROM results
        WHERE reason IS NULL AND NOT is_text AND raw_number IS NOT NULL AND UNITS IS NOT NULL
            AND CODE NOT IN (SELECT code FROM unit_rules)
        GROUP BY CODE, UNITS
        QUALIFY row_number() OVER (PARTITION BY CODE ORDER BY count(*) DESC, UNITS) = 1
    """)
    staging.execute("""
        CREATE OR REPLACE TABLE observations_checked AS
        SELECT results.* EXCLUDE (reason),
            raw_number * multiply_by + add_on AS clean_number,
            clean_unit,
            CASE
                WHEN reason IS NOT NULL THEN reason
                WHEN VALUE IS NULL THEN 'blank result'
                WHEN is_text THEN NULL
                WHEN raw_number IS NULL THEN 'result is not a number'
                WHEN UNITS IS NULL THEN 'blank unit'
                WHEN clean_unit IS NULL THEN 'unknown unit'
                WHEN results.CODE = '4548-4' AND clean_number NOT BETWEEN 2 AND 25
                    THEN 'HbA1c outside 2 to 25 %, likely wrong unit'
            END AS reason
        FROM results
        LEFT JOIN unit_rules ON unit_rules.code = results.CODE AND unit_rules.unit = results.UNITS
            AND NOT is_text
            AND (at_least IS NULL OR raw_number >= at_least)
            AND (below IS NULL OR raw_number < below)
    """)
    staging.execute("DROP TABLE results")


def simplify_drug_names(staging):
    staging.execute("CREATE TABLE drug_names (drug_name VARCHAR, ingredients VARCHAR[], is_official BOOLEAN)")
    names = staging.execute(
        "SELECT DISTINCT DESCRIPTION FROM medications WHERE DESCRIPTION IS NOT NULL ORDER BY 1"
    ).fetchall()
    for (drug_name,) in names:
        ingredients = ingredients_of(drug_name)
        staging.execute("INSERT INTO drug_names VALUES (?, ?, ?)", [drug_name, ingredients, are_official(ingredients)])


def list_removed_rows(staging):
    files = ["patients", *EVENT_DATE_COLUMN]
    checked = " UNION ALL ".join(
        f"SELECT '{file}' AS file, file_row, reason FROM {file}_checked WHERE reason IS NOT NULL" for file in files
    )
    staging.execute(
        f"CREATE TABLE removed_rows AS {checked} UNION ALL SELECT file, file_row, '{BROKEN_ROW}' FROM broken_rows"
    )

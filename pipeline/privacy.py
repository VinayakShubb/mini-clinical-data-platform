"""Write the clean store: made-up IDs, ages, shifted dates, and nothing that identifies a person."""

import hashlib
import hmac
import os
import secrets

SMALLEST_GROUP = 10
MOST_DAYS_SHIFTED = 180
OLDEST_AGE_SHOWN = 90


def read_or_create_key(secret_folder):
    key = os.environ.get("CLINICAL_SECRET_KEY")
    if key:
        return key
    key_file = secret_folder / "key.txt"
    if not key_file.exists():
        secret_folder.mkdir(exist_ok=True)
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


def keyed_hash(key, text):
    return hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest()


def made_up_id(key, patient_id):
    return "P" + keyed_hash(key, patient_id)[:16]


def days_to_shift(key, patient_id):
    """1 to 180 days earlier or later, always the same for one patient and key."""
    choice = int(keyed_hash(key, "date shift " + patient_id), 16) % (2 * MOST_DAYS_SHIFTED)
    return choice - MOST_DAYS_SHIFTED if choice < MOST_DAYS_SHIFTED else choice - MOST_DAYS_SHIFTED + 1


def write_clean_store(staging, store_path, key, shift_dates):
    staging.execute("CREATE TABLE new_ids (Id VARCHAR, made_up_id VARCHAR, shift INTEGER)")
    for (patient_id,) in staging.execute("SELECT Id FROM known_patients").fetchall():
        shift = days_to_shift(key, patient_id) if shift_dates else 0
        staging.execute("INSERT INTO new_ids VALUES (?, ?, ?)", [patient_id, made_up_id(key, patient_id), shift])
    create_age_rule(staging)
    staging.execute("ATTACH ? AS clean", [str(store_path)])
    copy_patients(staging)
    copy_conditions(staging)
    copy_medications(staging)
    copy_observations(staging)
    list_common_names(staging)
    staging.execute("DETACH clean")


def create_age_rule(staging):
    # A birthday on 29 February counts from 1 March in other years. Ages use real dates, never shifted ones.
    # least() skips blanks, so without the CASE a patient of unknown age would become 90.
    staging.execute(f"""
        CREATE MACRO age_on(birth_date, day) AS
            CASE WHEN birth_date IS NOT NULL THEN least({OLDEST_AGE_SHOWN},
                year(day) - year(birth_date)
                - CASE WHEN strftime(day, '%m-%d') < strftime(birth_date, '%m-%d') THEN 1 ELSE 0 END) END
    """)


# Each table is sorted by made-up ID, because the original order could be lined up with patients.csv.


def copy_patients(staging):
    staging.execute("""
        CREATE TABLE clean.patients AS
        SELECT made_up_id AS patient, CASE WHEN GENDER IN ('F', 'M') THEN GENDER END AS gender
        FROM patients_checked JOIN new_ids USING (Id)
        WHERE reason IS NULL
        ORDER BY made_up_id
    """)


def copy_conditions(staging):
    staging.execute("""
        CREATE TABLE clean.conditions AS
        SELECT made_up_id AS patient, CODE AS code, event_date + shift AS start_date,
            CASE WHEN calendar_date(STOP) >= event_date THEN calendar_date(STOP) + shift END AS stop_date,
            age_on(birth_date, event_date) AS age
        FROM conditions_checked JOIN new_ids ON new_ids.Id = PATIENT
        WHERE reason IS NULL
        ORDER BY made_up_id, start_date, code
    """)


def copy_medications(staging):
    staging.execute("""
        CREATE TABLE clean.medications AS
        SELECT made_up_id AS patient, ingredients, event_date + shift AS start_date,
            CASE WHEN calendar_date(STOP) >= event_date THEN calendar_date(STOP) + shift END AS stop_date,
            age_on(birth_date, event_date) AS age
        FROM medications_checked JOIN new_ids ON new_ids.Id = PATIENT
        JOIN drug_names ON drug_name = coalesce(DESCRIPTION, '') AND drug_names.code = medications_checked.CODE
        WHERE reason IS NULL
        ORDER BY made_up_id, start_date, ingredients
    """)


def copy_observations(staging):
    # Free text can hold a name, so a text answer is kept only when enough patients gave the same one.
    staging.execute(f"""
        CREATE TABLE common_answers AS
        SELECT CODE, VALUE FROM observations_checked WHERE reason IS NULL AND is_text
        GROUP BY CODE, VALUE HAVING count(DISTINCT PATIENT) >= {SMALLEST_GROUP}
    """)
    staging.execute("""
        CREATE TABLE clean.observations AS
        SELECT made_up_id AS patient, observation.CODE AS code, event_date + shift AS date, clean_number AS number,
            clean_unit AS unit,
            CASE WHEN is_text THEN coalesce(common_answers.VALUE, 'hidden') END AS text,
            age_on(birth_date, event_date) AS age
        FROM observations_checked AS observation JOIN new_ids ON new_ids.Id = PATIENT
        LEFT JOIN common_answers
            ON is_text AND common_answers.CODE = observation.CODE AND common_answers.VALUE = observation.VALUE
        WHERE reason IS NULL
        ORDER BY made_up_id, date, code
    """)


def list_common_names(staging):
    """Names for the question form, limited to codes and drugs that enough patients share."""
    staging.execute(f"""
        CREATE TABLE clean.names AS
        SELECT 'diagnosis' AS kind, CODE AS code, mode(DESCRIPTION) AS name FROM conditions_checked
        WHERE reason IS NULL GROUP BY CODE HAVING count(DISTINCT PATIENT) >= {SMALLEST_GROUP}
        UNION ALL
        SELECT 'lab', CODE, mode(DESCRIPTION) FROM observations_checked
        WHERE reason IS NULL AND NOT is_text GROUP BY CODE HAVING count(DISTINCT PATIENT) >= {SMALLEST_GROUP}
        UNION ALL
        SELECT 'drug', ingredient, ingredient FROM (SELECT patient, unnest(ingredients) AS ingredient FROM clean.medications)
        GROUP BY ingredient HAVING count(DISTINCT patient) >= {SMALLEST_GROUP}
        ORDER BY ALL
    """)

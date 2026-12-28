"""Count what happened to every row, stop if the totals don't add up, and write the report files."""

import json
import sys

from pipeline.clean import BROKEN_ROW
from pipeline.privacy import OLDEST_AGE_SHOWN, SMALLEST_GROUP
from pipeline.query import HIDDEN

PATIENT_REASONS = ["repeated row", "blank patient ID", "patient ID used twice"]
EVENT_REASONS = ["repeated row", "blank patient ID", "blank code", "blank start date", "unknown patient",
                 "impossible or unreadable date", "before birth", "in the future"]
RESULT_REASONS = ["blank result", "result is not a number", "blank unit", "unknown unit",
                  "HbA1c outside 2 to 25 %, likely wrong unit"]

REMOVAL_REASONS = {
    "patients": [BROKEN_ROW, *PATIENT_REASONS],
    "conditions": [BROKEN_ROW, *EVENT_REASONS],
    "medications": [BROKEN_ROW, *EVENT_REASONS],
    "observations": [BROKEN_ROW, *EVENT_REASONS, *RESULT_REASONS],
}

BAD_STOP = "STOP IS NOT NULL AND (calendar_date(STOP) IS NULL OR calendar_date(STOP) < event_date)"
OLD_AGE = f"age_on(birth_date, event_date) = {OLDEST_AGE_SHOWN}"

UNKNOWN_DRUG = "drug name and code in no list, name kept as written"
FOUND_BY = "(coalesce(DESCRIPTION, ''), CODE) IN (SELECT (drug_name, code) FROM drug_names WHERE found_by = '{}')"

# Rules that keep the row but change it: file, what was done, and which kept rows it touched.
CHANGES = [
    ("patients", "birth date blank or unusable, age unknown", "birth_date IS NULL"),
    ("conditions", "STOP before START or unreadable, STOP left blank", BAD_STOP),
    ("conditions", "age 90 or over, stored as 90", OLD_AGE),
    ("medications", "timestamp cut to its date", "length(START) > 10"),
    ("medications", "STOP before START or unreadable, STOP left blank", BAD_STOP),
    ("medications", "drug name replaced by its ingredients", FOUND_BY.format("name")),
    ("medications", "drug name in no list, ingredients taken from its code", FOUND_BY.format("code")),
    ("medications", UNKNOWN_DRUG, FOUND_BY.format("NOT FOUND")),
    ("medications", "age 90 or over, stored as 90", OLD_AGE),
    ("observations", "timestamp cut to its date", "length(DATE) > 10"),
    ("observations", "unit label corrected, number unchanged",
     "clean_unit <> UNITS AND clean_number = raw_number"),
    ("observations", "converted to another unit", "clean_unit <> UNITS AND clean_number <> raw_number"),
    ("observations", f"text shared by fewer than {SMALLEST_GROUP} patients, hidden",
     "is_text AND (CODE, VALUE) NOT IN (SELECT (CODE, VALUE) FROM common_answers)"),
    ("observations", "age 90 or over, stored as 90", OLD_AGE),
]


def tell(text):
    """Print right away, so that the page can follow a run while it is busy."""
    print(text, flush=True)


def tell_created(file):
    tell(f"Created {file.name} ({file.stat().st_size / 1024:,.0f} KB)")


def count_rows(staging, store_path):
    """Rows read, kept and removed per file. Kept rows are counted in the finished clean store."""
    staging.execute("ATTACH ? AS finished (READ_ONLY)", [str(store_path)])
    totals = []
    for file in REMOVAL_REASONS:
        read, kept, removed = staging.execute(f"""
            SELECT (SELECT count(*) FROM {file}) + (SELECT count(*) FROM broken_rows WHERE file = '{file}'),
                (SELECT count(*) FROM finished.{file}),
                (SELECT count(*) FROM removed_rows WHERE file = '{file}')
        """).fetchone()
        totals.append({"file": file, "read": read, "kept": kept, "removed": removed})
    staging.execute("DETACH finished")
    return totals


def count_rules(staging):
    """Rows touched by every rule, including the rules that touched none."""
    removed = staging.execute("SELECT file, reason, count(*) FROM removed_rows GROUP BY ALL").fetchall()
    counts = {(file, reason): rows for file, reason, rows in removed}
    rules = [
        {"file": file, "action": "removed", "rule": reason, "rows": counts.get((file, reason), 0)}
        for file, reasons in REMOVAL_REASONS.items()
        for reason in reasons
    ]
    for file, rule, touched in CHANGES:
        rows = staging.execute(f"SELECT count(*) FROM {file}_checked WHERE reason IS NULL AND {touched}").fetchone()[0]
        rules.append({"file": file, "action": "changed", "rule": rule, "rows": rows})
    return rules


def check_totals(totals, rules):
    for total in totals:
        file = total["file"]
        explained = sum(rule["rows"] for rule in rules if rule["file"] == file and rule["action"] == "removed")
        if total["read"] != total["kept"] + total["removed"] or total["removed"] != explained:
            sys.exit(f"{file}: rows don't add up. Read {total['read']}, kept {total['kept']}, "
                     f"removed {total['removed']}, removed with a known reason {explained}.")


def write_row_files(staging, output_folder):
    """The log never holds the bad value, because a bad value can itself be a name or a birth date."""
    for file_name, sql in {
        "removed_rows.csv": "SELECT file, file_row, reason FROM removed_rows ORDER BY file, file_row",
        "drug_names.csv": "SELECT drug_name, code, array_to_string(ingredients, ' + ') AS ingredients, found_by "
        "FROM drug_names ORDER BY lower(drug_name), drug_name, code",
    }.items():
        staging.execute(f"COPY ({sql}) TO ? (HEADER)", [str(output_folder / file_name)])
        tell_created(output_folder / file_name)


def unknown_drug_rows(rules):
    return sum(rule["rows"] for rule in rules if rule["rule"] == UNKNOWN_DRUG)


def warn_about_unknown_drugs(rules):
    """Both methods read the same list of names, so they agree even when a misspelled drug makes both too low."""
    rows = unknown_drug_rows(rules)
    if rows:
        tell(f"CHECK THIS: {rows:,} medication rows have a drug name and a code that are in no list, so a count can be "
             "too low. drug_names.csv marks them with NOT FOUND. Add the right name to rules/our_drug_names.csv and run again.")


def answer_as_text(result):
    lines = [f"  {step['condition']}: {step['patients']}" for step in result["steps"]]
    if result["count"] is None:
        return result["message"]
    return "\n".join(["Patients left after each condition:", *lines, f"Answer: {result['count']} patients"])


def write_report(output_folder, totals, rules, result, second_method_agrees, dates_shifted):
    lines = ["# Cleaning report", "", "| File | Rows read | Rows kept | Rows removed |", "|---|---|---|---|"]
    lines += [f"| {t['file']} | {t['read']:,} | {t['kept']:,} | {t['removed']:,} |" for t in totals]
    lines += ["", "## What each rule did", "", "| File | Action | Rule | Rows |", "|---|---|---|---|"]
    lines += [f"| {r['file']} | {r['action']} | {r['rule']} | {r['rows']:,} |" for r in rules]
    lines += ["", "## Research question", "", "```", answer_as_text(result), "```", "",
              f"Second method gives the same number: {'yes' if second_method_agrees else 'NO'}", "",
              f"Dates shifted: {'yes' if dates_shifted else 'no'}", ""]
    (output_folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    tell_created(output_folder / "report.md")
    write_results_for_researchers(output_folder, totals, rules, result, second_method_agrees, dates_shifted)


def write_results_for_researchers(output_folder, totals, rules, result, second_method_agrees, dates_shifted):
    """The API shows this file, so counts from 1 to 9 are hidden here. report.md stays with the data owner."""
    # Rows read less rows kept gives the rows removed, so a file that hides one removal count hides the others too.
    hidden_files = {rule["file"] for rule in rules if rule["action"] == "removed" and hide_small(rule["rows"]) == HIDDEN}
    results = {
        "files": [{**total, "kept": HIDDEN, "removed": HIDDEN} if total["file"] in hidden_files else total
                  for total in totals],
        "rules": [{**rule, "rows": HIDDEN if rule["file"] in hidden_files else hide_small(rule["rows"])}
                  for rule in rules],
        "answer": result,
        # Only yes or no, because the number of rows can be a small one.
        "has_unknown_drugs": unknown_drug_rows(rules) > 0,
        "second_method_agrees": second_method_agrees,
        "dates_shifted": dates_shifted,
    }
    (output_folder / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    tell_created(output_folder / "results.json")


def hide_small(value):
    return HIDDEN if isinstance(value, int) and 0 < value < SMALLEST_GROUP else value

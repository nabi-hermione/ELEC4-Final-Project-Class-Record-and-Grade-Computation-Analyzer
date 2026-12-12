"""Stage 6. Store: save grades and the run log to SQLite, write the report CSV.

(Stage 5 "Model" is for machine-learning projects only, so CS-01 skips it.)
"""
import csv
import json
import os
import sqlite3

from database import execute, fetch_one, is_postgres
from pipeline.base import PipelineStage

DEFAULT_DB_PATH = os.environ.get("DATABASE_PATH", os.path.join("data", "class_record.db"))
DEFAULT_OUTPUT_DIR = os.path.join("data", "processed")

REPORT_COLUMNS = ["student_id", "last_name", "first_name", "section",
                  "midterm_percentage", "final_term_percentage",
                  "final_percentage", "grade", "remark"]


def connect(db_path):
    folder = os.path.dirname(db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS computed_grades (
            student_id TEXT PRIMARY KEY,
            last_name TEXT NOT NULL,
            first_name TEXT NOT NULL,
            section TEXT,
            midterm_percentage REAL,
            final_term_percentage REAL,
            final_percentage REAL,
            grade REAL,
            remark TEXT,
            run_id INTEGER
        )""")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            stage TEXT NOT NULL,
            status TEXT NOT NULL,
            records_in INTEGER,
            records_out INTEGER,
            errors INTEGER,
            run_time_ms REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
    return connection


def write_report(results, path):
    """Grade report export (Sheet feature 5)."""
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for row in results:
            line = {column: row[column] for column in REPORT_COLUMNS}
            line["grade"] = f"{row['grade']:.2f}"   # 2.0 -> 2.00
            writer.writerow(line)


class StoreStage(PipelineStage):
    name = "Store"

    def __init__(self, db_path=DEFAULT_DB_PATH, output_dir=DEFAULT_OUTPUT_DIR):
        super().__init__()
        self.db_path = db_path
        self.output_dir = output_dir
        self.run_id = None
        self.report_path = os.path.join(output_dir, "grade_report.csv")

    def next_run_id(self, connection):
        if is_postgres():
            row = fetch_one(
                "SELECT COALESCE(MAX(run_id), 0) + 1 AS next_run_id FROM pipeline_runs"
            )
            return row["next_run_id"]
        row = connection.execute("SELECT COALESCE(MAX(run_id), 0) + 1 FROM pipeline_runs").fetchone()
        return row[0]

    def run(self, records):
        if not isinstance(records, list):
            raise TypeError("StoreStage expects a list of results")
        os.makedirs(self.output_dir, exist_ok=True)
        connection = None
        if not is_postgres():
            connection = connect(self.db_path)
        try:
            self.run_id = self.next_run_id(connection)
            for r in records:
                # INSERT OR REPLACE: running the pipeline again updates old grades
                sql = (
                    "INSERT INTO computed_grades "
                    "(student_id, last_name, first_name, section, "
                    "midterm_percentage, final_term_percentage, final_percentage, "
                    "grade, remark, run_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(student_id) DO UPDATE SET "
                    "last_name = excluded.last_name, first_name = excluded.first_name, "
                    "section = excluded.section, "
                    "midterm_percentage = excluded.midterm_percentage, "
                    "final_term_percentage = excluded.final_term_percentage, "
                    "final_percentage = excluded.final_percentage, "
                    "grade = excluded.grade, remark = excluded.remark, "
                    "run_id = excluded.run_id"
                )
                params = (
                    (r["student_id"], r["last_name"], r["first_name"], r["section"],
                     r["midterm_percentage"], r["final_term_percentage"],
                     r["final_percentage"], r["grade"], r["remark"], self.run_id)
                )
                if is_postgres():
                    execute(sql, params)
                else:
                    connection.execute(sql, params)
            if connection:
                connection.commit()
        finally:
            if connection:
                connection.close()
        write_report(records, self.report_path)
        return records

    def save_run_log(self, stage_logs, statistics, rejected):
        """Save one row per stage in pipeline_runs, plus last_run.json for the Pipeline page."""
        connection = None
        if not is_postgres():
            connection = connect(self.db_path)
        try:
            for log in stage_logs:
                sql = (
                    "INSERT INTO pipeline_runs "
                    "(run_id, stage, status, records_in, records_out, errors, run_time_ms) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)"
                )
                params = (
                    self.run_id, log["stage"], log["status"], log["records_in"],
                    log["records_out"], log["errors"], log["run_time_ms"],
                )
                if is_postgres():
                    execute(sql, params)
                else:
                    connection.execute(sql, params)
            if connection:
                connection.commit()
        finally:
            if connection:
                connection.close()
        summary = {"run_id": self.run_id, "stages": stage_logs,
                   "statistics": statistics, "rejected_rows": rejected,
                   "report_file": self.report_path}
        with open(os.path.join(self.output_dir, "last_run.json"), "w", encoding="utf-8") as file:
            json.dump(summary, file, indent=2)
        return summary
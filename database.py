import os
import sqlite3

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

# Read settings from a .env file in the project folder (local runs).
# Variables already set, like the ones in Render's Environment tab, win.
load_dotenv()


def database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    return url


def is_postgres():
    return bool(database_url())


def connect():
    url = database_url()
    if url:
        return psycopg2.connect(url, cursor_factory=RealDictCursor)

    path = os.environ.get("DATABASE_PATH", os.path.join("data", "class_record.db"))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def _convert_placeholders(sql):
    if is_postgres():
        return sql.replace("?", "%s")
    return sql


def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return row
    return dict(row)


def execute(sql, params=(), fetchone=False, fetchall=False):
    connection = connect()
    cursor = connection.cursor()
    try:
        cursor.execute(_convert_placeholders(sql), params)
        if fetchone:
            row = cursor.fetchone()
            result = _row_to_dict(row)
        elif fetchall:
            result = [_row_to_dict(row) for row in cursor.fetchall()]
        else:
            result = None
        connection.commit()
        return result
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def fetch_one(sql, params=()):
    return execute(sql, params, fetchone=True)


def fetch_all(sql, params=()):
    return execute(sql, params, fetchall=True)


def init_database():
    statements = SCHEMA.split(";")
    for statement in statements:
        statement = statement.strip()
        if statement:
            execute(statement)
    _add_column_if_missing("users", "email", "TEXT")
    _add_column_if_missing("users", "section", "TEXT")


def _add_column_if_missing(table, column, column_type):
    """Add a column to a table made by an older version of the app (the live database)."""
    if is_postgres():
        execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {column_type}")
        return
    columns = [row["name"] for row in fetch_all(f"PRAGMA table_info({table})")]
    if column not in columns:
        execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")


if is_postgres():
    ID_TYPE = "SERIAL PRIMARY KEY"
    JSON_TYPE = "JSONB"
    BOOL_TYPE = "BOOLEAN"
    BOOL_DEFAULT = "TRUE"
else:
    ID_TYPE = "INTEGER PRIMARY KEY AUTOINCREMENT"
    JSON_TYPE = "TEXT"
    BOOL_TYPE = "INTEGER"
    BOOL_DEFAULT = "1"


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users (
    id {ID_TYPE},
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('instructor', 'student')),
    full_name TEXT NOT NULL,
    section TEXT,
    email TEXT,
    is_active {BOOL_TYPE} NOT NULL DEFAULT {BOOL_DEFAULT},
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS classes (
    id {ID_TYPE},
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    instructor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS grading_criteria (
    id {ID_TYPE},
    class_id INTEGER NOT NULL UNIQUE REFERENCES classes(id) ON DELETE CASCADE,
    weights_json {JSON_TYPE} NOT NULL,
    term_weights_json {JSON_TYPE} NOT NULL,
    passing_percentage REAL NOT NULL,
    max_score REAL NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scores (
    id {ID_TYPE},
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mid_quizzes REAL NOT NULL,
    mid_exam REAL NOT NULL,
    mid_project REAL NOT NULL,
    final_quizzes REAL NOT NULL,
    final_exam REAL NOT NULL,
    final_project REAL NOT NULL,
    UNIQUE (class_id, student_id)
);

CREATE TABLE IF NOT EXISTS grades (
    id {ID_TYPE},
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    midterm_percentage REAL NOT NULL,
    final_term_percentage REAL NOT NULL,
    final_percentage REAL NOT NULL,
    grade REAL NOT NULL,
    remark TEXT NOT NULL,
    UNIQUE (class_id, student_id)
);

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
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id {ID_TYPE},
    run_id INTEGER NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL,
    records_in INTEGER,
    records_out INTEGER,
    errors INTEGER,
    run_time_ms REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

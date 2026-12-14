"""Fill the database with sample data, on local SQLite or Render PostgreSQL.

    python -m scripts.seed            add anything that is missing (safe to run again)
    python -m scripts.seed --reset    drop every table first, then seed from zero

The app also calls seed_database() on start, so a new Render database is filled
on the first deploy. Set SEED_RESET=true on Render for one deploy to wipe old
sample data and start fresh, then remove it.

What gets created (every table has 20+ rows):
  * 25 instructors   instructor01 .. instructor25        password demo1234
  * 25 students      their student ID, e.g. 2022-0001    password demo1234
    (names and scores come from data/raw/scores.csv, cleaned by the pipeline)
  * 25 classes, 25 grading criteria, 25 score rows, 25 grade rows
  * 4 pipeline runs (5 stage rows each = 20 rows) and 25 computed grades
"""
import json
import os
import sys

from werkzeug.security import generate_password_hash

from database import execute, fetch_one, init_database, is_postgres
from pipeline.acquire import AcquireStage
from pipeline.clean import CleanStage
from pipeline.config import GradingCriteria
from pipeline.grades import final_percentage, remark, term_percentage, transmute
from pipeline.validate import ValidateStage

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORES_CSV = os.path.join(BASE_DIR, "data", "raw", "scores.csv")
CRITERIA_FILE = os.path.join(BASE_DIR, "config", "grading_criteria.json")
SAMPLE_PASSWORD = "demo1234"
PIPELINE_RUNS = 4

INSTRUCTOR_NAMES = (
    "Ramon Villanueva", "Teresa Navarro", "Alfredo Bautista", "Liza Mercado",
    "Dennis Santiago", "Cecilia Robles", "Victor Panganiban", "Marites Salazar",
    "Rogelio Dizon", "Josefina Manalo", "Eduardo Pascual", "Lourdes Aguilar",
    "Fernando Lim", "Rosario De Guzman", "Antonio Soriano", "Gloria Castro",
    "Benjamin Yap", "Corazon Valenzuela", "Ernesto Gatchalian", "Imelda Quizon",
    "Rafael Samonte", "Norma Ilagan", "Jaime Cabrera", "Amelia Tan", "Oscar Medina",
)

# (code, subject name) for the 25 classes. The first two hold the 25 students.
SUBJECTS = (
    ("CPE412-4A", "Computer Engineering Elective 4 (BSCPE-4A)"),
    ("CPE412-4B", "Computer Engineering Elective 4 (BSCPE-4B)"),
    ("CPE401-4A", "Embedded Systems (BSCPE-4A)"),
    ("CPE401-4B", "Embedded Systems (BSCPE-4B)"),
    ("CPE402-4A", "Computer Networks 2 (BSCPE-4A)"),
    ("CPE402-4B", "Computer Networks 2 (BSCPE-4B)"),
    ("CPE403-4A", "Digital Signal Processing (BSCPE-4A)"),
    ("CPE403-4B", "Digital Signal Processing (BSCPE-4B)"),
    ("CPE404-4A", "Operating Systems (BSCPE-4A)"),
    ("CPE404-4B", "Operating Systems (BSCPE-4B)"),
    ("CPE405-4A", "Software Engineering (BSCPE-4A)"),
    ("CPE405-4B", "Software Engineering (BSCPE-4B)"),
    ("CPE406-4A", "CpE Practice and Design 2 (BSCPE-4A)"),
    ("CPE406-4B", "CpE Practice and Design 2 (BSCPE-4B)"),
    ("CPE407-4A", "Emerging Technologies (BSCPE-4A)"),
    ("CPE407-4B", "Emerging Technologies (BSCPE-4B)"),
    ("CPE408-4A", "Data Communications (BSCPE-4A)"),
    ("CPE408-4B", "Data Communications (BSCPE-4B)"),
    ("CPE409-4A", "Microprocessors (BSCPE-4A)"),
    ("CPE409-4B", "Microprocessors (BSCPE-4B)"),
    ("CPE410-4A", "Engineering Management (BSCPE-4A)"),
    ("CPE410-4B", "Engineering Management (BSCPE-4B)"),
    ("CPE411-4A", "Technopreneurship (BSCPE-4A)"),
    ("CPE411-4B", "Technopreneurship (BSCPE-4B)"),
    ("CPE413-4A", "Seminars and Fieldtrips (BSCPE-4A)"),
)

TABLES = ("pipeline_runs", "computed_grades", "grades", "scores",
          "grading_criteria", "classes", "users")


def reset_database():
    """Drop every table. Only used by --reset or SEED_RESET=true."""
    for table in TABLES:
        execute(f"DROP TABLE IF EXISTS {table}" + (" CASCADE" if is_postgres() else ""))


def sample_students(csv_path=SCORES_CSV):
    """The clean rows of a scores CSV, run through Acquire, Validate and Clean."""
    criteria = GradingCriteria.load(CRITERIA_FILE)
    records = AcquireStage(csv_path).run()
    records = ValidateStage(criteria.max_score).run(records)
    return CleanStage().run(records)


def average_score(values):
    if isinstance(values, (list, tuple)):
        return round(sum(values) / len(values), 2)
    return float(values)


def _insert_user(username, role, full_name, section=None):
    existing = fetch_one("SELECT id FROM users WHERE username = ?", (username,))
    if existing:
        if section:
            execute(
                "UPDATE users SET section = ? WHERE id = ?",
                (section, existing["id"]),
            )
        return existing["id"]
    row = execute(
        """
        INSERT INTO users
            (username, password_hash, role, full_name, section)
        VALUES (?, ?, ?, ?, ?)
        RETURNING id
        """,
        (
            username,
            generate_password_hash(SAMPLE_PASSWORD),
            role,
            full_name,
            section,
        ),
        fetchone=True,
    )
    return row["id"]


def _insert_class(code, name, instructor_id):
    existing = fetch_one("SELECT id FROM classes WHERE code = ?", (code,))
    if existing:
        return existing["id"]
    row = execute(
        "INSERT INTO classes (code, name, instructor_id) VALUES (?, ?, ?) RETURNING id",
        (code, name, instructor_id),
        fetchone=True,
    )
    return row["id"]


def _insert_criteria(class_id, criteria):
    if fetch_one("SELECT id FROM grading_criteria WHERE class_id = ?", (class_id,)):
        return
    execute(
        """
        INSERT INTO grading_criteria
            (class_id, weights_json, term_weights_json, passing_percentage, max_score)
        VALUES (?, ?, ?, ?, ?)
        """,
        (class_id, json.dumps(criteria.weights), json.dumps(criteria.term_weights),
         criteria.passing_percentage, criteria.max_score),
    )


def _insert_score_and_grade(class_id, student_id, record, criteria):
    scores = (
        average_score(record["mid_quizzes"]), float(record["mid_exam"]),
        float(record["mid_project"]), average_score(record["fin_quizzes"]),
        float(record["fin_exam"]), float(record["fin_project"]),
    )
    if not fetch_one(
        "SELECT id FROM scores WHERE class_id = ? AND student_id = ?", (class_id, student_id)
    ):
        execute(
            """
            INSERT INTO scores
                (class_id, student_id, mid_quizzes, mid_exam, mid_project,
                 final_quizzes, final_exam, final_project)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (class_id, student_id) + scores,
        )
    if fetch_one(
        "SELECT id FROM grades WHERE class_id = ? AND student_id = ?", (class_id, student_id)
    ):
        return
    midterm = term_percentage(scores[0], scores[1], scores[2], criteria.weights)
    final_term = term_percentage(scores[3], scores[4], scores[5], criteria.weights)
    percentage = final_percentage(midterm, final_term, criteria.term_weights)
    grade = transmute(percentage)
    execute(
        """
        INSERT INTO grades
            (class_id, student_id, midterm_percentage, final_term_percentage,
             final_percentage, grade, remark)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (class_id, student_id, round(midterm, 2), round(final_term, 2),
         round(percentage, 2), grade, remark(grade)),
    )


def _seed_pipeline_runs():
    """Run the real pipeline so the Pipeline page has history on a new database."""
    row = fetch_one("SELECT COUNT(*) AS count FROM pipeline_runs")
    if row and row["count"]:
        return
    from pipeline.run import run_pipeline

    for _ in range(PIPELINE_RUNS):
        run_pipeline(SCORES_CSV)


def seed_database(reset=False):
    if reset:
        reset_database()
    init_database()
    criteria = GradingCriteria.load(CRITERIA_FILE)

    instructor_ids = [
        _insert_user(f"instructor{number:02d}", "instructor", name)
        for number, name in enumerate(INSTRUCTOR_NAMES, 1)
    ]
    class_ids = {}
    for number, (code, name) in enumerate(SUBJECTS):
        # instructor01 teaches both CPE412 sections, the rest get one class each
        owner = instructor_ids[0] if number < 2 else instructor_ids[number - 1]
        class_ids[code] = _insert_class(code, name, owner)
        _insert_criteria(class_ids[code], criteria)

    students = sample_students()
    for record in students:
        full_name = f"{record['first_name']} {record['last_name']}"
        section = record["section"][-2:]  # "BSCPE-4A" -> "4A"
        student_id = _insert_user(
            record["student_id"], "student", full_name, record["section"]
        )
        class_id = class_ids.get(f"CPE412-{section}", class_ids["CPE412-4A"])
        _insert_score_and_grade(class_id, student_id, record, criteria)

    _seed_pipeline_runs()
    return {
        "instructors": len(instructor_ids),
        "students": len(students),
        "classes": len(class_ids),
        "scores": len(students),
        "grades": len(students),
        "pipeline_runs": PIPELINE_RUNS,
        "password": SAMPLE_PASSWORD,
    }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    print(json.dumps(seed_database(reset="--reset" in argv), indent=2))


if __name__ == "__main__":
    main()

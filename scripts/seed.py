"""Create fake users and records for local SQLite or Render PostgreSQL."""
import json

from werkzeug.security import generate_password_hash

from database import execute, fetch_one, init_database
from pipeline.grades import final_percentage, remark, term_percentage, transmute


WEIGHTS = {"class_standing": 30, "exam": 40, "project": 30}
TERM_WEIGHTS = {"midterm": 50, "final": 50}


def _insert_user(username, role, full_name, password):
    existing = fetch_one("SELECT id FROM users WHERE username = ?", (username,))
    if existing:
        return existing["id"]
    row = execute(
        """
        INSERT INTO users (username, password_hash, role, full_name)
        VALUES (?, ?, ?, ?)
        RETURNING id
        """,
        (username, generate_password_hash(password), role, full_name),
        fetchone=True,
    )
    return row["id"]


def _insert_class(code, name, instructor_id):
    existing = fetch_one("SELECT id FROM classes WHERE code = ?", (code,))
    if existing:
        return existing["id"]
    row = execute(
        """
        INSERT INTO classes (code, name, instructor_id)
        VALUES (?, ?, ?)
        RETURNING id
        """,
        (code, name, instructor_id),
        fetchone=True,
    )
    return row["id"]


def seed_database():
    init_database()
    instructor_ids = []
    student_ids = []

    for number in range(1, 26):
        instructor_ids.append(
            _insert_user(
                f"instructor{number:02d}",
                "instructor",
                f"Instructor {number:02d}",
                "demo1234",
            )
        )
        student_ids.append(
            _insert_user(
                f"student{number:02d}",
                "student",
                f"Student {number:02d}",
                "demo1234",
            )
        )

    class_ids = []
    for number, instructor_id in enumerate(instructor_ids, 1):
        class_id = _insert_class(
            f"CS-01-{number:02d}",
            f"Class Record Section {number:02d}",
            instructor_id,
        )
        class_ids.append(class_id)

        existing = fetch_one(
            "SELECT id FROM grading_criteria WHERE class_id = ?", (class_id,)
        )
        if not existing:
            execute(
                """
                INSERT INTO grading_criteria
                    (class_id, weights_json, term_weights_json,
                     passing_percentage, max_score)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    class_id,
                    json.dumps(WEIGHTS),
                    json.dumps(TERM_WEIGHTS),
                    75,
                    100,
                ),
            )

    main_class_id = class_ids[0]
    execute(
        """
        UPDATE users
        SET section = ?
        WHERE role = 'student' AND (section IS NULL OR section = '')
        """,
        (f"CS-01-{1:02d}",),
    )
    for number, student_id in enumerate(student_ids, 1):
        mid_quizzes = 65 + (number * 3) % 35
        mid_exam = 68 + (number * 5) % 32
        mid_project = 70 + (number * 7) % 30
        final_quizzes = 67 + (number * 4) % 33
        final_exam = 69 + (number * 6) % 31
        final_project = 72 + (number * 8) % 28

        existing = fetch_one(
            "SELECT id FROM scores WHERE class_id = ? AND student_id = ?",
            (main_class_id, student_id),
        )
        if not existing:
            execute(
                """
                INSERT INTO scores
                    (class_id, student_id, mid_quizzes, mid_exam, mid_project,
                     final_quizzes, final_exam, final_project)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    main_class_id,
                    student_id,
                    mid_quizzes,
                    mid_exam,
                    mid_project,
                    final_quizzes,
                    final_exam,
                    final_project,
                ),
            )

        midterm = term_percentage(mid_quizzes, mid_exam, mid_project, WEIGHTS)
        final_term = term_percentage(
            final_quizzes, final_exam, final_project, WEIGHTS
        )
        percentage = final_percentage(midterm, final_term, TERM_WEIGHTS)
        grade = transmute(percentage)
        grade_remark = remark(grade)

        existing = fetch_one(
            "SELECT id FROM grades WHERE class_id = ? AND student_id = ?",
            (main_class_id, student_id),
        )
        if not existing:
            execute(
                """
                INSERT INTO grades
                    (class_id, student_id, midterm_percentage,
                     final_term_percentage, final_percentage, grade, remark)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    main_class_id,
                    student_id,
                    midterm,
                    final_term,
                    percentage,
                    grade,
                    grade_remark,
                ),
            )

    return {
        "instructors": 25,
        "students": 25,
        "classes": 25,
        "criteria": 25,
        "scores": 25,
        "grades": 25,
        "student_password": "demo1234",
        "instructor_password": "demo1234",
    }


def main():
    print(json.dumps(seed_database(), indent=2))


if __name__ == "__main__":
    main()

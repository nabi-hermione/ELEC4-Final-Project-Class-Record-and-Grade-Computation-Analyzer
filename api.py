import csv
import io
import json
import os
import sqlite3
from functools import wraps

import psycopg2
from flask import Blueprint, Response, jsonify, request, session
from werkzeug.security import generate_password_hash

from database import execute, fetch_all, fetch_one
from pipeline.exceptions import PipelineError
from pipeline.grades import final_percentage, remark, term_percentage, transmute
from services.charts import ChartServiceError, generate_grade_distribution_chart
from services.mailer import MailError, is_configured, is_valid_email, mail_settings, send_grade_notice
from services.report_pdf import build_grade_report


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LAST_RUN_PATH = os.path.join(BASE_DIR, "data", "processed", "last_run.json")

# Grade bands used by the statistics endpoint and the charts.
# Tuple of (label, lowest grade, highest grade). 5.00 is the failing grade.
GRADE_BANDS = (
    ("1.00-1.50 Excellent", 1.00, 1.50),
    ("1.75-2.25 Very good", 1.75, 2.25),
    ("2.50-3.00 Passing", 2.50, 3.00),
    ("5.00 Failed", 5.00, 5.00),
)


api = Blueprint("api", __name__, url_prefix="/api")


def _error(message, status):
    return jsonify({"error": message}), status


def _payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None
    return data


def _required(data, fields):
    missing = [field for field in fields if data.get(field) in (None, "")]
    if missing:
        return f"Missing required field: {missing[0]}"
    return None


def _class_filter():
    """Optional ?class_id= filter. Returns None (all classes) or an int."""
    value = request.args.get("class_id", "").strip()
    return int(value) if value.isdigit() else None


def _role_required(role):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("role"):
                return _error("Authentication required.", 401)
            if role and session.get("role") != role:
                return _error("You do not have permission for this action.", 403)
            return view(*args, **kwargs)

        return wrapped

    return decorate


def _unique_error(error):
    if isinstance(error, (sqlite3.IntegrityError, psycopg2.errors.UniqueViolation)):
        return True
    return "unique" in str(error).lower() or "duplicate" in str(error).lower()


def _criteria_row(row):
    if not row:
        return None
    result = dict(row)
    weights = result.pop("weights_json")
    term_weights = result.pop("term_weights_json")
    result["weights"] = json.loads(weights) if isinstance(weights, str) else weights
    result["term_weights"] = (
        json.loads(term_weights) if isinstance(term_weights, str) else term_weights
    )
    return result


def _recompute_grade(class_id, student_id, incomplete=None):
    """Compute the grade again from the score row, using the class's own criteria."""
    score_row = fetch_one(
        "SELECT * FROM scores WHERE class_id = ? AND student_id = ?",
        (class_id, student_id),
    )
    if not score_row:
        execute(
            "DELETE FROM grades WHERE class_id = ? AND student_id = ?",
            (class_id, student_id),
        )
        return None
    criteria = _criteria_row(
        fetch_one("SELECT * FROM grading_criteria WHERE class_id = ?", (class_id,))
    )
    weights = criteria["weights"] if criteria else {"class_standing": 30, "exam": 40, "project": 30}
    term_weights = criteria["term_weights"] if criteria else {"midterm": 50, "final": 50}
    midterm = term_percentage(
        float(score_row["mid_quizzes"]), float(score_row["mid_exam"]),
        float(score_row["mid_project"]), weights,
    )
    final_term = term_percentage(
        float(score_row["final_quizzes"]), float(score_row["final_exam"]),
        float(score_row["final_project"]), weights,
    )
    percentage = final_percentage(midterm, final_term, term_weights)
    grade = transmute(percentage)
    values = (round(midterm, 2), round(final_term, 2), round(percentage, 2), grade, remark(grade))
    previous = fetch_one(
        "SELECT remark FROM grades WHERE class_id = ? AND student_id = ?",
        (class_id, student_id),
    )
    # Reimports and weight changes must preserve an instructor's pending decision.
    if incomplete is True or (incomplete is None and previous and previous["remark"] == "INC"):
        values = (*values[:-1], "INC")
    if previous:
        execute(
            """
            UPDATE grades SET midterm_percentage = ?, final_term_percentage = ?,
                final_percentage = ?, grade = ?, remark = ?
            WHERE class_id = ? AND student_id = ?
            """,
            values + (class_id, student_id),
        )
    else:
        execute(
            """
            INSERT INTO grades
                (midterm_percentage, final_term_percentage, final_percentage,
                 grade, remark, class_id, student_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            values + (class_id, student_id),
        )
    return values


def _grade_distribution(grades):
    """Count how many grades fall in each band of GRADE_BANDS."""
    counts = []
    for label, low, high in GRADE_BANDS:
        total = sum(1 for grade in grades if low <= grade <= high)
        counts.append({"label": label, "count": total})
    return counts


def enroll_student(student_id, section):
    """Add a newly registered student to the class matching their section."""
    class_row = fetch_one("SELECT id FROM classes WHERE code = ?", (section,))
    if not class_row:
        return False
    execute(
        """
        INSERT INTO scores
            (class_id, student_id, mid_quizzes, mid_exam, mid_project,
             final_quizzes, final_exam, final_project)
        VALUES (?, ?, 0, 0, 0, 0, 0, 0)
        """,
        (class_row["id"], student_id),
    )
    return True


@api.route("/users", methods=["GET", "POST"])
@_role_required("instructor")
def users():
    if request.method == "GET":
        rows = fetch_all(
            """
            SELECT id, username, role, full_name, section, email,
                   is_active, created_at
            FROM users
            ORDER BY id
            """
        )
        return jsonify(rows)

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    message = _required(data, ("username", "password", "role", "full_name"))
    if message:
        return _error(message, 400)
    if data["role"] not in ("instructor", "student"):
        return _error("Role must be instructor or student.", 400)
    email = str(data.get("email") or "").strip()
    if email and not is_valid_email(email):
        return _error("Enter a valid e-mail address, like juan@example.com.", 400)
    section = (data.get("section") or "").strip() or None
    if data["role"] == "student" and section and not fetch_one(
        "SELECT id FROM classes WHERE code = ?", (section,)
    ):
        return _error("Section not found.", 400)

    created_user_id = None
    try:
        row = execute(
            """
            INSERT INTO users
                (username, password_hash, role, full_name, section, email)
            VALUES (?, ?, ?, ?, ?, ?)
            RETURNING id, username, role, full_name, section,
                      email, is_active, created_at
            """,
            (
                data["username"].strip(),
                generate_password_hash(data["password"]),
                data["role"],
                data["full_name"].strip(),
                section,
                email or None,
            ),
            fetchone=True,
        )
        created_user_id = row["id"]
        if data["role"] == "student" and section:
            enroll_student(created_user_id, section)
    except Exception as error:
        if created_user_id:
            execute("DELETE FROM users WHERE id = ?", (created_user_id,))
        if _unique_error(error):
            return _error("A user with this username already exists.", 409)
        return _error("Unable to create the user.", 500)
    return jsonify(dict(row)), 201


@api.route("/users/<int:user_id>", methods=["GET", "PUT", "DELETE"])
@_role_required("instructor")
def user(user_id):
    if request.method == "GET":
        row = fetch_one(
            """
            SELECT id, username, role, full_name, section, email,
                   is_active, created_at
            FROM users WHERE id = ?
            """,
            (user_id,),
        )
        return jsonify(row) if row else _error("User not found.", 404)

    if request.method == "DELETE":
        row = fetch_one("SELECT id FROM users WHERE id = ?", (user_id,))
        if not row:
            return _error("User not found.", 404)
        execute("DELETE FROM users WHERE id = ?", (user_id,))
        return "", 204

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    if not any(
        field in data
        for field in (
            "full_name", "role", "password", "section", "is_active", "email"
        )
    ):
        return _error(
            "Provide full_name, role, password, section, is_active, or email.",
            400,
        )
    email = str(data.get("email") or "").strip() if "email" in data else None
    if email and not is_valid_email(email):
        return _error("Enter a valid e-mail address, like juan@example.com.", 400)
    if "role" in data and data["role"] not in ("instructor", "student"):
        return _error("Role must be instructor or student.", 400)

    current = fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    if not current:
        return _error("User not found.", 404)
    password_hash = current["password_hash"]
    if data.get("password"):
        password_hash = generate_password_hash(data["password"])
    section = data.get("section", current["section"])
    if section is not None:
        section = section.strip() or None

    execute(
        """
        UPDATE users
        SET full_name = ?, role = ?, password_hash = ?, section = ?,
            is_active = ?, email = ?
        WHERE id = ?
        """,
        (
            data.get("full_name", current["full_name"]).strip(),
            data.get("role", current["role"]),
            password_hash,
            section,
            data.get("is_active", current["is_active"]),
            current.get("email") if email is None else (email or None),
            user_id,
        ),
    )
    row = fetch_one(
        """
        SELECT id, username, role, full_name, section, email,
               is_active, created_at
        FROM users WHERE id = ?
        """,
        (user_id,),
    )
    return jsonify(row)


@api.route("/classes", methods=["GET", "POST"])
@_role_required("instructor")
def classes():
    if request.method == "GET":
        rows = fetch_all(
            """
            SELECT c.id, c.code, c.name, c.instructor_id,
                   u.full_name AS instructor_name
            FROM classes c
            JOIN users u ON u.id = c.instructor_id
            WHERE c.instructor_id = ?
               OR NOT EXISTS (
                   SELECT 1 FROM classes
                   WHERE instructor_id = ?
               )
            ORDER BY c.id
            """,
            (session["user_id"], session["user_id"]),
        )
        return jsonify(rows)

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    message = _required(data, ("code", "name", "instructor_id"))
    if message:
        return _error(message, 400)
    if not fetch_one("SELECT id FROM users WHERE id = ?", (data["instructor_id"],)):
        return _error("Instructor not found.", 404)
    try:
        row = execute(
            """
            INSERT INTO classes (code, name, instructor_id)
            VALUES (?, ?, ?)
            RETURNING id, code, name, instructor_id
            """,
            (data["code"].strip(), data["name"].strip(), data["instructor_id"]),
            fetchone=True,
        )
    except Exception as error:
        if _unique_error(error):
            return _error("A class with this code already exists.", 409)
        return _error("Unable to create the class.", 500)
    return jsonify(row), 201


@api.route("/classes/<int:class_id>", methods=["GET", "PUT", "DELETE"])
@_role_required("instructor")
def class_record(class_id):
    if request.method == "GET":
        row = fetch_one(
            """
            SELECT c.id, c.code, c.name, c.instructor_id,
                   u.full_name AS instructor_name
            FROM classes c JOIN users u ON u.id = c.instructor_id
            WHERE c.id = ?
            """,
            (class_id,),
        )
        return jsonify(row) if row else _error("Class not found.", 404)

    if request.method == "DELETE":
        if not fetch_one("SELECT id FROM classes WHERE id = ?", (class_id,)):
            return _error("Class not found.", 404)
        execute("DELETE FROM classes WHERE id = ?", (class_id,))
        return "", 204

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    current = fetch_one("SELECT * FROM classes WHERE id = ?", (class_id,))
    if not current:
        return _error("Class not found.", 404)
    if "instructor_id" in data and not fetch_one(
        "SELECT id FROM users WHERE id = ?", (data["instructor_id"],)
    ):
        return _error("Instructor not found.", 404)
    execute(
        "UPDATE classes SET code = ?, name = ?, instructor_id = ? WHERE id = ?",
        (
            data.get("code", current["code"]).strip(),
            data.get("name", current["name"]).strip(),
            data.get("instructor_id", current["instructor_id"]),
            class_id,
        ),
    )
    return jsonify(fetch_one("SELECT * FROM classes WHERE id = ?", (class_id,)))


@api.route("/scores", methods=["GET", "POST"])
@_role_required("instructor")
def scores():
    if request.method == "GET":
        rows = fetch_all(
            """
            SELECT s.*, c.code AS class_code, u.username AS student_username,
                   u.full_name AS student_name, g.final_percentage, g.grade, g.remark
            FROM scores s
            JOIN classes c ON c.id = s.class_id
            JOIN users u ON u.id = s.student_id
            LEFT JOIN grades g ON g.class_id = s.class_id AND g.student_id = s.student_id
            WHERE (? IS NULL OR s.class_id = ?)
            ORDER BY s.class_id, u.username
            """,
            (_class_filter(), _class_filter()),
        )
        return jsonify(rows)

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    fields = (
        "class_id", "student_id", "mid_quizzes", "mid_exam", "mid_project",
        "final_quizzes", "final_exam", "final_project",
    )
    message = _required(data, fields)
    if message:
        return _error(message, 400)
    for field in fields[2:]:
        try:
            value = float(data[field])
        except (TypeError, ValueError):
            return _error(f"{field} must be a number from 0 to 100.", 400)
        if value < 0 or value > 100:
            return _error(f"{field} must be a number from 0 to 100.", 400)
    try:
        row = execute(
            """
            INSERT INTO scores
                (class_id, student_id, mid_quizzes, mid_exam, mid_project,
                 final_quizzes, final_exam, final_project)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            RETURNING *
            """,
            tuple(data[field] for field in fields),
            fetchone=True,
        )
    except Exception as error:
        if _unique_error(error):
            return _error("A score row for this student and class already exists.", 409)
        return _error("Unable to create the score row.", 500)
    _recompute_grade(row["class_id"], row["student_id"])
    return jsonify(row), 201


@api.route("/scores/<int:score_id>", methods=["GET", "PUT", "DELETE"])
@_role_required("instructor")
def score(score_id):
    if request.method == "GET":
        row = fetch_one("SELECT * FROM scores WHERE id = ?", (score_id,))
        return jsonify(row) if row else _error("Score not found.", 404)
    if request.method == "DELETE":
        current = fetch_one("SELECT * FROM scores WHERE id = ?", (score_id,))
        if not current:
            return _error("Score not found.", 404)
        execute("DELETE FROM scores WHERE id = ?", (score_id,))
        _recompute_grade(current["class_id"], current["student_id"])
        return "", 204

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    current = fetch_one("SELECT * FROM scores WHERE id = ?", (score_id,))
    if not current:
        return _error("Score not found.", 404)
    fields = (
        "mid_quizzes", "mid_exam", "mid_project", "final_quizzes",
        "final_exam", "final_project",
    )
    for field in fields:
        if field in data:
            try:
                value = float(data[field])
            except (TypeError, ValueError):
                return _error(f"{field} must be a number from 0 to 100.", 400)
            if value < 0 or value > 100:
                return _error(f"{field} must be a number from 0 to 100.", 400)
    if "incomplete" in data and not isinstance(data["incomplete"], bool):
        return _error("incomplete must be true or false.", 400)
    updates = {field: data.get(field, current[field]) for field in fields}
    execute(
        """
        UPDATE scores SET mid_quizzes = ?, mid_exam = ?, mid_project = ?,
            final_quizzes = ?, final_exam = ?, final_project = ?
        WHERE id = ?
        """,
        tuple(updates[field] for field in fields) + (score_id,),
    )
    _recompute_grade(current["class_id"], current["student_id"], data.get("incomplete"))
    return jsonify(fetch_one("SELECT * FROM scores WHERE id = ?", (score_id,)))


@api.route("/grading-criteria", methods=["GET", "POST"])
@_role_required("instructor")
def criteria():
    if request.method == "GET":
        rows = fetch_all("SELECT * FROM grading_criteria ORDER BY class_id")
        return jsonify([_criteria_row(row) for row in rows])

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    message = _required(data, ("class_id", "weights", "term_weights"))
    if message:
        return _error(message, 400)
    weights = data["weights"]
    if sum(weights.values()) != 100:
        return _error("Weights must add up to 100.", 400)
    try:
        row = execute(
            """
            INSERT INTO grading_criteria
                (class_id, weights_json, term_weights_json,
                 passing_percentage, max_score)
            VALUES (?, ?, ?, ?, ?)
            RETURNING *
            """,
            (
                data["class_id"],
                json.dumps(weights),
                json.dumps(data["term_weights"]),
                data.get("passing_percentage", 75),
                data.get("max_score", 100),
            ),
            fetchone=True,
        )
    except Exception as error:
        if _unique_error(error):
            return _error("Criteria for this class already exists.", 409)
        return _error("Unable to create grading criteria.", 500)
    return jsonify(_criteria_row(row)), 201


@api.route("/grading-criteria/<int:criteria_id>", methods=["GET", "PUT", "DELETE"])
@_role_required("instructor")
def criterion(criteria_id):
    if request.method == "GET":
        row = fetch_one("SELECT * FROM grading_criteria WHERE id = ?", (criteria_id,))
        return jsonify(_criteria_row(row)) if row else _error("Criteria not found.", 404)
    if request.method == "DELETE":
        if not fetch_one("SELECT id FROM grading_criteria WHERE id = ?", (criteria_id,)):
            return _error("Criteria not found.", 404)
        execute("DELETE FROM grading_criteria WHERE id = ?", (criteria_id,))
        return "", 204

    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    current = fetch_one("SELECT * FROM grading_criteria WHERE id = ?", (criteria_id,))
    if not current:
        return _error("Criteria not found.", 404)
    current_weights = current["weights_json"]
    if isinstance(current_weights, str):
        current_weights = json.loads(current_weights)
    weights = data.get("weights", current_weights)
    if sum(weights.values()) != 100:
        return _error("Weights must add up to 100.", 400)
    execute(
        """
        UPDATE grading_criteria
        SET weights_json = ?, term_weights_json = ?, passing_percentage = ?,
            max_score = ?
        WHERE id = ?
        """,
        (
            json.dumps(weights),
            json.dumps(
                data.get(
                    "term_weights",
                    json.loads(current["term_weights_json"])
                    if isinstance(current["term_weights_json"], str)
                    else current["term_weights_json"],
                )
            ),
            data.get("passing_percentage", current["passing_percentage"]),
            data.get("max_score", current["max_score"]),
            criteria_id,
        ),
    )
    row = fetch_one("SELECT * FROM grading_criteria WHERE id = ?", (criteria_id,))
    # New weights change every grade in the class, so compute them again now.
    for score_row in fetch_all(
        "SELECT student_id FROM scores WHERE class_id = ?", (row["class_id"],)
    ):
        _recompute_grade(row["class_id"], score_row["student_id"])
    return jsonify(_criteria_row(row))


@api.route("/grades", methods=["GET"])
@_role_required("instructor")
def grades():
    rows = fetch_all(
        """
        SELECT g.*, c.code AS class_code, u.username AS student_username,
               u.full_name AS student_name, u.email AS student_email
        FROM grades g
        JOIN classes c ON c.id = g.class_id
        JOIN users u ON u.id = g.student_id
        WHERE (? IS NULL OR g.class_id = ?)
        ORDER BY g.class_id, u.username
        """,
        (_class_filter(), _class_filter()),
    )
    return jsonify(rows)


@api.route("/grades/my", methods=["GET"])
@_role_required("student")
def my_grades():
    rows = fetch_all(
        """
        SELECT g.*, c.code AS class_code
        FROM grades g
        JOIN classes c ON c.id = g.class_id
        JOIN users u ON u.id = g.student_id
        WHERE u.username = ?
        ORDER BY g.class_id
        """,
        (session.get("student_id"),),
    )
    return jsonify([dict(row, grade=None, final_percentage=None) if row["remark"] == "INC"
                    else row for row in rows])


@api.route("/statistics/<int:class_id>", methods=["GET"])
@_role_required("instructor")
def statistics(class_id):
    rows = fetch_all(
        "SELECT final_percentage, grade, remark FROM grades WHERE class_id = ?",
        (class_id,),
    )
    if not rows:
        return _error("No grades found for this class.", 404)
    return jsonify(_class_statistics(rows))


def _class_statistics(rows):
    """Average, spread and pass rate of a list of grade rows."""
    total = len(rows)
    rows = [row for row in rows if row["remark"] != "INC"]
    percentages = [float(row["final_percentage"]) for row in rows]
    passed = sum(row["remark"] == "Passed" for row in rows)
    count = len(rows)
    mean = sum(percentages) / max(count, 1)
    std_dev = (sum((value - mean) ** 2 for value in percentages) / max(count, 1)) ** 0.5
    return {
        "count": total,
        "graded": count,
        "inc": total - count,
        "average": round(mean, 2) if count else None,
        "highest": round(max(percentages), 2) if count else None,
        "lowest": round(min(percentages), 2) if count else None,
        "std_dev": round(std_dev, 2) if count else None,
        "passed": passed,
        "failed": count - passed,
        "pass_rate": round(passed / count * 100, 2) if count else None,
        "distribution": _grade_distribution([float(row["grade"]) for row in rows]),
    }


@api.route("/charts/grade-distribution/<int:class_id>.png", methods=["GET"])
@_role_required("instructor")
def grade_chart(class_id):
    """Bar chart from QuickChart. A friendly JSON error if the service is down."""
    rows = fetch_all("SELECT grade FROM grades WHERE class_id = ? AND remark <> 'INC'", (class_id,))
    if not rows:
        return _error("No grades found for this class.", 404)
    distribution = _grade_distribution([float(row["grade"]) for row in rows])
    labels = tuple(band["label"] for band in distribution)
    values = tuple(band["count"] for band in distribution)
    try:
        image = generate_grade_distribution_chart(labels, values)
    except ChartServiceError as error:
        return _error(str(error), 503)
    return Response(image, mimetype="image/png", headers={"Cache-Control": "max-age=300"})


def _latest_run():
    """The newest pipeline run: one row per stage, plus messages from last_run.json."""
    newest = fetch_one("SELECT MAX(run_id) AS run_id FROM pipeline_runs")
    run_id = newest["run_id"] if newest else None
    details = {}
    if os.path.exists(LAST_RUN_PATH):
        try:
            with open(LAST_RUN_PATH, encoding="utf-8") as file:
                details = json.load(file)
        except (OSError, ValueError):
            details = {}
    if run_id is None:
        if details.get("stages"):
            return details
        return None
    rows = fetch_all(
        """
        SELECT stage, status, records_in, records_out, errors, run_time_ms, created_at
        FROM pipeline_runs WHERE run_id = ? ORDER BY id
        """,
        (run_id,),
    )
    messages = {}
    if details.get("run_id") == run_id:
        messages = {log["stage"]: log.get("error_messages", []) for log in details["stages"]}
    stages = []
    for row in rows:
        stage = dict(row)
        stage["created_at"] = str(stage["created_at"])
        stage["error_messages"] = messages.get(stage["stage"], [])
        stages.append(stage)
    return {
        "run_id": run_id,
        "finished_at": stages[-1]["created_at"] if stages else None,
        "stages": stages,
        "statistics": details.get("statistics", {}) if details.get("run_id") == run_id else {},
        "rejected_rows": details.get("rejected_rows", []) if details.get("run_id") == run_id else [],
    }


@api.route("/pipeline/runs/latest", methods=["GET"])
@_role_required("instructor")
def latest_pipeline_run():
    run = _latest_run()
    if run is None:
        return _error("The pipeline has not been run yet.", 404)
    return jsonify(run)


@api.route("/pipeline/runs", methods=["POST"])
@_role_required("instructor")
def start_pipeline_run():
    """Run the pipeline on data/raw/scores.csv and return the new run."""
    from pipeline.run import run_pipeline

    try:
        run_pipeline(os.path.join(BASE_DIR, "data", "raw", "scores.csv"))
    except PipelineError as error:
        return _error(f"Pipeline failed: {error}", 400)
    return jsonify(_latest_run()), 201


@api.route("/pipeline/upload", methods=["POST"])
@_role_required("instructor")
def upload_pipeline_run():
    """Run the pipeline on an uploaded scores CSV. Every row is checked on the server."""
    import tempfile

    from pipeline.run import run_pipeline

    file = request.files.get("file")
    if file is None or not file.filename:
        return _error("Choose a CSV file to upload.", 400)
    if not file.filename.lower().endswith(".csv"):
        return _error("Only .csv files are accepted.", 400)
    class_id = request.form.get("class_id", "").strip()
    if class_id and not (class_id.isdigit() and fetch_one(
        "SELECT id FROM classes WHERE id = ?", (int(class_id),)
    )):
        return _error("Class not found.", 404)
    handle, path = tempfile.mkstemp(suffix=".csv")
    os.close(handle)
    imported = None
    try:
        file.save(path)
        summary = run_pipeline(path)
        rejected = summary.get("rejected_rows", []) + _duplicate_rows(path, summary.get("rejected_rows", []))
        if class_id:
            imported = _import_scores(int(class_id), path)
    except PipelineError as error:
        return _error(f"Pipeline failed: {error}", 400)
    finally:
        os.remove(path)
    results = fetch_all(
        """
        SELECT student_id, last_name, first_name, section, midterm_percentage,
               final_term_percentage, final_percentage, grade, remark
        FROM computed_grades WHERE run_id = ? ORDER BY last_name, first_name
        """,
        (summary["run_id"],),
    )
    run = _latest_run() or {}
    run["filename"] = file.filename
    run["results"] = results
    run["statistics"] = summary.get("statistics", {})
    run["rejected_rows"] = sorted(rejected, key=lambda item: item.get("row") or 0)
    run["imported"] = imported
    return jsonify(run), 201


def _duplicate_rows(csv_path, rejected):
    """Rows the Clean stage dropped because their student ID was already used.

    They are listed with the other skipped rows so the instructor can see why
    "Rows read" and "Graded" differ.
    """
    skipped = {item.get("row") for item in rejected}
    seen, duplicates = set(), []
    with open(csv_path, newline="", encoding="utf-8-sig") as file:
        for line_number, row in enumerate(csv.DictReader(file), start=2):
            if line_number in skipped:
                continue
            student_id = str(row.get("student_id") or "").strip().upper()
            if student_id in seen:
                duplicates.append({
                    "row": line_number,
                    "student_id": student_id,
                    "reason": f"Student ID {student_id} is already used in an earlier row. Only the first row is kept.",
                })
            seen.add(student_id)
    return duplicates


def _import_scores(class_id, csv_path):
    """Save the clean rows of an uploaded CSV as this class's scores, then grade them.

    A student ID with no account yet gets a student account (password demo1234,
    the same as the sample accounts). Existing score rows are updated.
    """
    from scripts.seed import SAMPLE_PASSWORD, average_score, sample_students

    created = updated = added = emails = 0
    for record in sample_students(csv_path):
        user = fetch_one("SELECT id, role FROM users WHERE username = ?", (record["student_id"],))
        if user and user["role"] != "student":
            continue
        if not user:
            user = execute(
                """
                INSERT INTO users (username, password_hash, role, full_name)
                VALUES (?, ?, ?, ?) RETURNING id
                """,
                (record["student_id"], generate_password_hash(SAMPLE_PASSWORD), "student",
                 f"{record['first_name']} {record['last_name']}"),
                fetchone=True,
            )
            created += 1
        email = str(record.get("email") or "").strip()
        if is_valid_email(email):
            execute("UPDATE users SET email = ? WHERE id = ?", (email, user["id"]))
            emails += 1
        scores = (
            average_score(record["mid_quizzes"]), float(record["mid_exam"]),
            float(record["mid_project"]), average_score(record["fin_quizzes"]),
            float(record["fin_exam"]), float(record["fin_project"]),
        )
        if fetch_one(
            "SELECT id FROM scores WHERE class_id = ? AND student_id = ?", (class_id, user["id"])
        ):
            execute(
                """
                UPDATE scores SET mid_quizzes = ?, mid_exam = ?, mid_project = ?,
                    final_quizzes = ?, final_exam = ?, final_project = ?
                WHERE class_id = ? AND student_id = ?
                """,
                scores + (class_id, user["id"]),
            )
            updated += 1
        else:
            execute(
                """
                INSERT INTO scores
                    (class_id, student_id, mid_quizzes, mid_exam, mid_project,
                     final_quizzes, final_exam, final_project)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (class_id, user["id"]) + scores,
            )
            added += 1
        _recompute_grade(class_id, user["id"])
    return {"class_id": class_id, "added": added, "updated": updated, "accounts_created": created,
            "emails_saved": emails}


@api.route("/reports/<int:class_id>.pdf", methods=["GET"])
@_role_required("instructor")
def report_pdf(class_id):
    """Printable grade report in the app's sage-and-paper theme."""
    class_info = fetch_one(
        """
        SELECT c.id, c.code, c.name, u.full_name AS instructor_name
        FROM classes c JOIN users u ON u.id = c.instructor_id
        WHERE c.id = ?
        """,
        (class_id,),
    )
    if not class_info:
        return _error("Class not found.", 404)
    rows = fetch_all(
        """
        SELECT u.username AS student_username, u.full_name AS student_name,
               g.midterm_percentage, g.final_term_percentage, g.final_percentage,
               g.grade, g.remark
        FROM grades g JOIN users u ON u.id = g.student_id
        WHERE g.class_id = ?
        """,
        (class_id,),
    )
    if not rows:
        return _error("No grades found for this class.", 404)
    pdf = build_grade_report(class_info, rows, _class_statistics(rows))
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={class_info['code']}-grade-report.pdf"},
    )


@api.route("/reports/<int:class_id>.csv", methods=["GET"])
@_role_required("instructor")
def report(class_id):
    rows = fetch_all(
        """
        SELECT u.username AS student_id, u.full_name, g.midterm_percentage,
               g.final_term_percentage, g.final_percentage, g.grade, g.remark
        FROM grades g JOIN users u ON u.id = g.student_id
        WHERE g.class_id = ?
        ORDER BY u.username
        """,
        (class_id,),
    )
    output = io.StringIO()
    writer = csv.DictWriter(
        output,
        fieldnames=[
            "student_id", "full_name", "midterm_percentage",
            "final_term_percentage", "final_percentage", "grade", "remark",
        ],
    )
    writer.writeheader()
    for row in rows:
        if row["remark"] == "INC":
            row = dict(row, grade="", final_percentage="")
        writer.writerow(row)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=class-{class_id}-report.csv"},
    )


@api.route("/notifications/status", methods=["GET"])
@_role_required("instructor")
def notification_status():
    """Whether grade e-mails can be sent (Brevo key and sender are set)."""
    settings = mail_settings()
    return jsonify({"configured": is_configured(),
                    "sender": settings["sender_email"] if is_configured() else None})


@api.route("/notifications/grades", methods=["POST"])
@_role_required("instructor")
def send_grade_notices():
    """E-mail each student of a class their computed grade through Brevo.

    Body: {"class_id": 1} for the whole class, or add "student_ids": [5, 9]
    for only some students. Students with no e-mail are skipped, not failed.
    """
    data = _payload()
    if data is None:
        return _error("Request body must be a JSON object.", 400)
    class_id = data.get("class_id")
    class_info = fetch_one("SELECT id, code, name FROM classes WHERE id = ?", (class_id,)) \
        if isinstance(class_id, int) else None
    if not class_info:
        return _error("Class not found.", 404)
    if not is_configured():
        return _error("Sending e-mail is not set up yet. Add the Brevo key and sender in the server settings.", 503)
    only = data.get("student_ids")
    if only is not None and not (isinstance(only, list) and all(isinstance(i, int) for i in only)):
        return _error("student_ids must be a list of numbers.", 400)

    rows = fetch_all(
        """
        SELECT g.*, u.id AS user_id, u.full_name, u.email
        FROM grades g JOIN users u ON u.id = g.student_id
        WHERE g.class_id = ?
        ORDER BY u.full_name
        """,
        (class_id,),
    )
    if only is not None:
        rows = [row for row in rows if row["user_id"] in only]
    if not rows:
        return _error("No computed grades to send for this selection.", 404)

    site_url = request.url_root.rstrip("/")
    sent, skipped, failed = [], [], []
    for row in rows:
        who = {"student_id": row["user_id"], "name": row["full_name"]}
        if row["remark"] in ("INC", "Failed"):
            skipped.append({**who, "reason": "Use a personalized requirements notice"})
            continue
        if not is_valid_email(row["email"]):
            skipped.append({**who, "reason": "No e-mail address"})
            continue
        try:
            send_grade_notice(row["email"], row["full_name"], class_info, row, site_url)
            sent.append({**who, "email": row["email"]})
        except MailError as error:
            failed.append({**who, "email": row["email"], "reason": str(error)})
    status = 502 if failed and not sent else 200
    return jsonify({"class_id": class_id, "sent": sent, "skipped": skipped, "failed": failed}), status


@api.route("/notifications/requirements", methods=["POST"])
@_role_required("instructor")
def requirement_notice():
    """Preview a single student's current record, then send only the reviewed content."""
    from hashlib import sha256
    from services.mailer import requirement_message, deliver_email

    data = _payload()
    if not isinstance(data, dict) or any(type(data.get(k)) is not int for k in ("class_id", "student_id")):
        return _error("Select a class and student.", 400)
    text = data.get("requirements")
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return _error("Enter requirements or next steps (up to 2,000 characters).", 400)
    action = data.get("action")
    if action not in ("preview", "send"):
        return _error("Select preview or send.", 400)
    row = fetch_one("""
        SELECT g.student_id, g.class_id, g.remark, g.grade, u.full_name, u.email,
               c.code, c.name, teacher.full_name AS instructor
        FROM grades g JOIN users u ON u.id = g.student_id
        JOIN classes c ON c.id = g.class_id JOIN users teacher ON teacher.id = c.instructor_id
        WHERE g.class_id = ? AND g.student_id = ? AND c.instructor_id = ?
    """, (data["class_id"], data["student_id"], session.get("user_id")))
    if not row:
        return _error("Only the assigned instructor can send a notice for this class record.", 403)
    if row["remark"] not in ("INC", "Failed") or row["remark"] != data.get("remark"):
        return _error("The remark changed. Refresh Grades and check the student.", 409)
    subject, html = requirement_message(row, text.strip())
    address = (row["email"] or "").strip()
    fingerprint = sha256(json.dumps([row["class_id"], row["student_id"], address, subject, html]).encode()).hexdigest()
    reason = ""
    if not is_valid_email(address):
        reason = "Add a valid student e-mail in Grades, then preview again."
    elif not is_configured():
        reason = "Preview only. Brevo sending is not configured."
    if action == "preview":
        session["notice_preview"] = fingerprint
        return jsonify(subject=subject, html=html, recipient=address, reason=reason)
    if session.pop("notice_preview", None) != fingerprint:
        return _error("The preview expired or changed. Review the latest preview before sending.", 409)
    if reason:
        return _error(reason, 400)
    try:
        deliver_email(address, row["full_name"], subject, html)
    except MailError:
        return _error("Delivery was not confirmed. Check Brevo before retrying to avoid duplicate messages.", 502)
    return jsonify(recipient=address)

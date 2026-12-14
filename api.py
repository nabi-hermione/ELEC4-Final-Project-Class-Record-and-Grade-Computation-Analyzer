import csv
import io
import json
import sqlite3
from functools import wraps

import psycopg2
from flask import Blueprint, Response, jsonify, request, session
from werkzeug.security import generate_password_hash

from database import execute, fetch_all, fetch_one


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


@api.route("/users", methods=["GET", "POST"])
@_role_required("instructor")
def users():
    if request.method == "GET":
        rows = fetch_all(
            """
            SELECT id, username, role, full_name, section, is_active, created_at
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

    try:
        row = execute(
            """
            INSERT INTO users
                (username, password_hash, role, full_name, section)
            VALUES (?, ?, ?, ?, ?)
            RETURNING id, username, role, full_name, section,
                      is_active, created_at
            """,
            (
                data["username"].strip(),
                generate_password_hash(data["password"]),
                data["role"],
                data["full_name"].strip(),
                (data.get("section") or "").strip() or None,
            ),
            fetchone=True,
        )
    except Exception as error:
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
            SELECT id, username, role, full_name, section, is_active, created_at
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
        for field in ("full_name", "role", "password", "section", "is_active")
    ):
        return _error(
            "Provide full_name, role, password, section, or is_active.", 400
        )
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
            is_active = ?
        WHERE id = ?
        """,
        (
            data.get("full_name", current["full_name"]).strip(),
            data.get("role", current["role"]),
            password_hash,
            section,
            data.get("is_active", current["is_active"]),
            user_id,
        ),
    )
    row = fetch_one(
        """
        SELECT id, username, role, full_name, section, is_active, created_at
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
            ORDER BY c.id
            """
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
                   u.full_name AS student_name
            FROM scores s
            JOIN classes c ON c.id = s.class_id
            JOIN users u ON u.id = s.student_id
            ORDER BY s.id
            """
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
    return jsonify(row), 201


@api.route("/scores/<int:score_id>", methods=["GET", "PUT", "DELETE"])
@_role_required("instructor")
def score(score_id):
    if request.method == "GET":
        row = fetch_one("SELECT * FROM scores WHERE id = ?", (score_id,))
        return jsonify(row) if row else _error("Score not found.", 404)
    if request.method == "DELETE":
        if not fetch_one("SELECT id FROM scores WHERE id = ?", (score_id,)):
            return _error("Score not found.", 404)
        execute("DELETE FROM scores WHERE id = ?", (score_id,))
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
    updates = {field: data.get(field, current[field]) for field in fields}
    execute(
        """
        UPDATE scores SET mid_quizzes = ?, mid_exam = ?, mid_project = ?,
            final_quizzes = ?, final_exam = ?, final_project = ?
        WHERE id = ?
        """,
        tuple(updates[field] for field in fields) + (score_id,),
    )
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
    return jsonify(_criteria_row(row))


@api.route("/grades", methods=["GET"])
@_role_required("instructor")
def grades():
    rows = fetch_all(
        """
        SELECT g.*, c.code AS class_code, u.username AS student_username,
               u.full_name AS student_name
        FROM grades g
        JOIN classes c ON c.id = g.class_id
        JOIN users u ON u.id = g.student_id
        ORDER BY g.class_id, g.student_id
        """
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
    return jsonify(rows)


@api.route("/statistics/<int:class_id>", methods=["GET"])
@_role_required("instructor")
def statistics(class_id):
    rows = fetch_all(
        "SELECT final_percentage, remark FROM grades WHERE class_id = ?",
        (class_id,),
    )
    if not rows:
        return _error("No grades found for this class.", 404)
    percentages = [row["final_percentage"] for row in rows]
    passed = sum(row["remark"] == "Passed" for row in rows)
    count = len(rows)
    return jsonify({
        "count": count,
        "average": round(sum(percentages) / count, 2),
        "highest": round(max(percentages), 2),
        "lowest": round(min(percentages), 2),
        "passed": passed,
        "failed": count - passed,
        "pass_rate": round(passed / count * 100, 2),
    })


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
    writer.writerows(rows)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=class-{class_id}-report.csv"},
    )

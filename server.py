import hmac
import os
import secrets
import sqlite3
from functools import wraps

import psycopg2
from flask import (  # type: ignore[import-not-found]
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from api import api
from database import execute, fetch_all, fetch_one, init_database
from pipeline.acquire import AcquireStage
from pipeline.clean import CleanStage
from pipeline.config import GradingCriteria
from pipeline.process import ProcessStage
from pipeline.validate import ValidateStage
from scripts.seed import seed_database

app = Flask(
    __name__,
    template_folder=os.path.join("app", "templates"),
    static_folder=os.path.join("app", "static"),
)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "").lower() == "true",
)
app.register_blueprint(api)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

init_database()
seed_database()


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def validate_csrf_token():
    if request.method == "POST":
        supplied_token = (
            request.headers.get("X-CSRF-Token", "")
            if request.path.startswith("/api/")
            else request.form.get("csrf_token", "")
        )
        stored_token = session.get("_csrf_token", "")
        if not stored_token or not hmac.compare_digest(
            supplied_token.encode("utf-8"), stored_token.encode("utf-8")
        ):
            abort(400, description="Invalid or missing CSRF token.")


def login_required(role):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                if session.get("role") == "student":
                    return redirect(url_for("my_grades"))
                if session.get("role") == "instructor":
                    return redirect(url_for("dashboard"))
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped

    return decorate


def load_student_grades():
    rows = fetch_all(
        """
        SELECT u.username AS student_id, u.full_name, c.code AS section,
               g.midterm_percentage, g.final_term_percentage,
               g.final_percentage, g.grade, g.remark
        FROM grades g
        JOIN users u ON u.id = g.student_id
        JOIN classes c ON c.id = g.class_id
        ORDER BY g.class_id, u.username
        """
    )
    if rows:
        result = []
        for row in rows:
            parts = row["full_name"].split(" ", 1)
            result.append({
                **row,
                "first_name": parts[0],
                "last_name": parts[1] if len(parts) > 1 else "",
            })
    else:
        result = []

    criteria = GradingCriteria.load(
        os.path.join(BASE_DIR, "config", "grading_criteria.json")
    )
    csv_path = os.path.join(BASE_DIR, "data", "raw", "scores.csv")
    records = AcquireStage(csv_path).run()
    records = ValidateStage(criteria.max_score).run(records)
    records = CleanStage().run(records)
    csv_records = ProcessStage(criteria).run(records)
    database_ids = {record["student_id"] for record in result}
    result.extend(
        record for record in csv_records if record["student_id"] not in database_ids
    )
    return result


def load_registered_students():
    return fetch_all(
        """
        SELECT username AS student_id, full_name, section
        FROM users
        WHERE role = 'student' AND is_active = ?
        ORDER BY section, username
        """,
        (True,),
    )


def load_sections():
    return fetch_all("SELECT code FROM classes ORDER BY code")


def page(endpoint, template, role="instructor"):
    def view():
        return render_template(template)

    app.add_url_rule(
        f"/{endpoint}" if endpoint != "dashboard" else "/",
        endpoint,
        login_required(role)(view),
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("role") == "student":
        return redirect(url_for("my_grades"))
    if session.get("role") == "instructor":
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        role = request.form.get("role", "")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = fetch_one(
            "SELECT * FROM users WHERE username = ? AND is_active = ?",
            (username, True),
        )
        if role == "student" and user and user["role"] == "student":
            if check_password_hash(user["password_hash"], password):
                session.clear()
                session["role"] = "student"
                session["student_id"] = user["username"]
                session["user_id"] = user["id"]
                return redirect(url_for("my_grades"))

        elif role == "instructor" and user and user["role"] == "instructor":
            if check_password_hash(user["password_hash"], password):
                session.clear()
                session["role"] = "instructor"
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                return redirect(url_for("dashboard"))

        if role == "student":
            configured_password = os.environ.get("STUDENT_PASSWORD")
            if not configured_password:
                flash("Student sign-in is not configured. Set STUDENT_PASSWORD.", "danger")
                return render_template("login.html"), 503

            student_id = username.upper()
            student = next(
                (
                    record
                    for record in load_student_grades()
                    if record["student_id"] == student_id
                ),
                None,
            )
            if student and hmac.compare_digest(
                password.encode("utf-8"), configured_password.encode("utf-8")
            ):
                session.clear()
                session["role"] = "student"
                session["student_id"] = student_id
                return redirect(url_for("my_grades"))

        elif role == "instructor":
            configured_username = os.environ.get("INSTRUCTOR_USERNAME")
            configured_password = os.environ.get("INSTRUCTOR_PASSWORD")
            if not configured_username or not configured_password:
                flash(
                    "Instructor sign-in is not configured. Set INSTRUCTOR_USERNAME "
                    "and INSTRUCTOR_PASSWORD.",
                    "danger",
                )
                return render_template("login.html"), 503

            if hmac.compare_digest(
                username.encode("utf-8"), configured_username.encode("utf-8")
            ) and hmac.compare_digest(
                password.encode("utf-8"), configured_password.encode("utf-8")
            ):
                session.clear()
                session["role"] = "instructor"
                session["user_id"] = configured_username
                return redirect(url_for("dashboard"))

        flash("The selected account ID or password is incorrect.", "danger")
        return render_template("login.html"), 401

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    sections = load_sections()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "")
        section = request.form.get("section", "").strip()
        if not username or not password or not full_name or role not in (
            "instructor",
            "student",
        ):
            flash("Complete all fields and choose a valid role.", "danger")
            return render_template("register.html", sections=sections), 400
        if role == "student" and section not in {
            row["code"] for row in sections
        }:
            flash("Choose a valid section.", "danger")
            return render_template("register.html", sections=sections), 400
        try:
            execute(
                """
                INSERT INTO users
                    (username, password_hash, role, full_name, section)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    username,
                    generate_password_hash(password),
                    role,
                    full_name,
                    section if role == "student" else None,
                ),
            )
        except Exception as error:
            if isinstance(error, (sqlite3.IntegrityError, psycopg2.errors.UniqueViolation)):
                flash("That username already exists.", "danger")
                return render_template("register.html", sections=sections), 409
            raise
        flash("Account created. You can now sign in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html", sections=sections)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/my-grades")
@login_required("student")
def my_grades():
    student_id = session["student_id"]
    student = next(
        (
            record
            for record in load_student_grades()
            if record["student_id"] == student_id
        ),
        None,
    )
    if student is None:
        abort(404, description="No grade record exists for this student account.")

    response = app.make_response(render_template("student_grades.html", student=student))
    response.headers["Cache-Control"] = "no-store"
    return response


page("dashboard", "dashboard.html")


@app.route("/grades")
@login_required("instructor")
def grades():
    return render_template("grades.html", students=load_registered_students())


page("class_record", "class_record.html")
page("upload", "upload.html")
page("criteria", "criteria.html")
page("statistics", "statistics.html")
page("pipeline", "pipeline.html")
page("architecture", "architecture.html")
page("ai_slop", "ai_slop.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
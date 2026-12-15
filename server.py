import hmac
import json
import os
import secrets
import sqlite3
from functools import wraps

import psycopg2
from flask import (  # type: ignore[import-not-found]
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from api import api, enroll_student
from database import execute, fetch_all, fetch_one, init_database
from pipeline.config import FAILING_GRADE, TRANSMUTATION_TABLE
from pipeline.grades import round_half_up
from scripts.seed import seed_database
from services.mailer import is_valid_email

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
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # CSV uploads up to 2 MB
)
app.register_blueprint(api)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_URL = "https://elec4-classrecordandgradecomputer.onrender.com"

# Fill an empty database with the sample data (20+ rows per table).
# SEED_RESET=true wipes the tables first; set it for one deploy only.
init_database()
seed_database(reset=os.environ.get("SEED_RESET", "").lower() == "true")


def csrf_token():
    token = session.get("_csrf_token")
    if token is None:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token
app.jinja_env.globals["live_url"] = LIVE_URL
app.jinja_env.globals["transmutation_table"] = TRANSMUTATION_TABLE
app.jinja_env.globals["failing_grade"] = FAILING_GRADE


@app.context_processor
def current_user():
    """The signed-in user's name and role for the sidebar."""
    user = None
    if session.get("user_id"):
        user = fetch_one(
            "SELECT username, full_name, role FROM users WHERE id = ?",
            (session["user_id"],),
        )
    return {"current_user": user}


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
        f"/{endpoint.replace('_', '-')}" if endpoint != "dashboard" else "/",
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
        if (
            user
            and role in ("student", "instructor")
            and user["role"] == role
            and check_password_hash(user["password_hash"], password)
        ):
            session.clear()
            session["role"] = role
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            if role == "student":
                session["student_id"] = user["username"]
                return redirect(url_for("my_grades"))
            return redirect(url_for("dashboard"))

        flash("The selected account ID or password is incorrect.", "error")
        return render_template("login.html", role=role, username=username), 401

    return render_template("login.html", role="instructor", username="")


@app.route("/register", methods=["GET", "POST"])
def register():
    sections = load_sections()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "")
        section = request.form.get("section", "").strip()
        email = request.form.get("email", "").strip()
        if not username or not password or not full_name or role not in (
            "instructor",
            "student",
        ):
            flash("Complete all fields and choose a valid role.", "error")
            return render_template("register.html", sections=sections), 400
        if len(password) < 8:
            flash("Use a password with at least 8 characters.", "error")
            return render_template("register.html", sections=sections), 400
        if role == "student" and section not in {
            row["code"] for row in sections
        }:
            flash("Choose a valid section.", "error")
            return render_template("register.html", sections=sections), 400
        if role == "student" and not email:
            flash("Enter your e-mail address.", "error")
            return render_template("register.html", sections=sections), 400
        if email and not is_valid_email(email):
            flash("Enter a valid e-mail address.", "error")
            return render_template("register.html", sections=sections), 400
        created_user_id = None
        try:
            user = execute(
                """
                INSERT INTO users
                    (username, password_hash, role, full_name, section, email)
                VALUES (?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    username,
                    generate_password_hash(password),
                    role,
                    full_name,
                    section if role == "student" else None,
                    email if role == "student" else None,
                ),
                fetchone=True,
            )
            created_user_id = user["id"]
            if role == "student":
                enroll_student(created_user_id, section)
        except Exception as error:
            if created_user_id:
                execute("DELETE FROM users WHERE id = ?", (created_user_id,))
            if isinstance(error, (sqlite3.IntegrityError, psycopg2.errors.UniqueViolation)):
                flash("That username already exists.", "error")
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
    student = fetch_one(
        "SELECT username, full_name FROM users WHERE username = ? AND role = ?",
        (session["student_id"], "student"),
    )
    if student is None:
        abort(404, description="No student account exists for this session.")
    grades = fetch_all(
        """
        SELECT c.code AS class_code, c.name AS class_name, s.mid_quizzes, s.mid_exam,
               s.mid_project, s.final_quizzes, s.final_exam, s.final_project,
               g.midterm_percentage, g.final_term_percentage, g.final_percentage,
               g.grade, g.remark, gc.weights_json, gc.term_weights_json
        FROM grades g
        JOIN users u ON u.id = g.student_id
        JOIN classes c ON c.id = g.class_id
        LEFT JOIN scores s ON s.class_id = g.class_id AND s.student_id = g.student_id
        LEFT JOIN grading_criteria gc ON gc.class_id = g.class_id
        WHERE u.username = ?
        ORDER BY c.code
        """,
        (session["student_id"],),
    )
    for row in grades:
        row["steps"] = grade_steps(row)
    response = app.make_response(
        render_template("student_grades.html", student=student, grades=grades)
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def grade_steps(row):
    """The numbers behind one grade, so a student can see how it was computed."""
    def load(value, default):
        if not value:
            return default
        return json.loads(value) if isinstance(value, str) else value

    weights = load(row.get("weights_json"), {"class_standing": 30, "exam": 40, "project": 30})
    terms = load(row.get("term_weights_json"), {"midterm": 50, "final": 50})
    whole = round_half_up(float(row["final_percentage"]))
    band = band_high = None
    upper = 100
    for lowest, _ in TRANSMUTATION_TABLE:  # checked from the top row down
        if whole >= lowest:
            band, band_high = lowest, upper
            break
        upper = lowest - 1
    return {"weights": weights, "terms": terms, "whole": whole, "band": band, "band_high": band_high}


# Public project pages: open without signing in, linked from the login page.
@app.route("/architecture")
def architecture():
    from services.mailer import is_configured

    return render_template("architecture.html", mail_on=is_configured())


@app.route("/compare")
def ai_slop():
    return render_template("ai_slop.html")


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


# A ready-to-fill CSV with the right columns, offered on the CSV Upload page.
SAMPLE_CSV = (
    "student_id,last_name,first_name,section,mid_quizzes,mid_exam,mid_project,fin_quizzes,fin_exam,fin_project,email\n"
    "2022-0001,Dela Cruz,Juan,BSCPE-4A,78;75;85,80,81,76;75;75,74,80,juan.delacruz@example.com\n"
    "2022-0002,Santos,Maria,BSCPE-4A,90;80;88,88,76,79;84;84,81,80,\n"
)


@app.route("/upload/sample.csv")
@login_required("instructor")
def upload_sample():
    return Response(
        SAMPLE_CSV,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=class-record-template.csv"},
    )

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8080)), debug=False)

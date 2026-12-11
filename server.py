import hmac
import os
import secrets
from functools import wraps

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

from pipeline.acquire import AcquireStage
from pipeline.clean import CleanStage
from pipeline.config import GradingCriteria
from pipeline.process import ProcessStage
from pipeline.validate import ValidateStage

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

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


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
        supplied_token = request.form.get("csrf_token", "")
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
    criteria = GradingCriteria.load(
        os.path.join(BASE_DIR, "config", "grading_criteria.json")
    )
    csv_path = os.path.join(BASE_DIR, "data", "raw", "scores.csv")
    records = AcquireStage(csv_path).run()
    records = ValidateStage(criteria.max_score).run(records)
    records = CleanStage().run(records)
    return ProcessStage(criteria).run(records)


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
page("grades", "grades.html")
page("class_record", "class_record.html")
page("upload", "upload.html")
page("criteria", "criteria.html")
page("statistics", "statistics.html")
page("pipeline", "pipeline.html")
page("architecture", "architecture.html")
page("ai_slop", "ai_slop.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
"""Same 10 rules, checked on the AI slop version and on our engineered version.

The AI slop pages (ai-slop/*.html) are single HTML files with no backend, so they
are checked by reading their source. Our version is checked by running the real
pipeline and the Flask app.

    python -m unittest tests.test_ai_slop -v     run as tests
    python -m tests.test_ai_slop                 print the comparison table
"""
import io
import os
import re
import tempfile
import unittest
import uuid
from functools import partial
from unittest.mock import patch

from tests._test_environment import app
from database import execute, fetch_one
from pipeline.clean import CleanStage
from pipeline.run import run_pipeline
from pipeline.validate import ValidateStage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as file:
        return file.read()


SLOP_UPLOAD = _read("ai-slop", "csv-upload.html")
SLOP_SCRIPT = "".join(re.findall(r"<script>(.*?)</script>", SLOP_UPLOAD, re.S))
SLOP_DASHBOARD = _read("ai-slop", "dashboard.html")
TEMPLATES = os.path.join(ROOT, "app", "templates")
# The app's own pages. ai_slop.html and architecture.html are skipped because they
# describe the slop version and the status legend in words.
DOC_PAGES = {"ai_slop.html", "architecture.html"}
OUR_PAGES = "".join(
    _read("app", "templates", name)
    for name in sorted(os.listdir(TEMPLATES))
    if name.endswith(".html") and name not in DOC_PAGES
)
HEADER = "student_id,last_name,first_name,section,mid_quizzes,mid_exam,mid_project,fin_quizzes,fin_exam,fin_project\n"


def _row(student_id, last="Cruz", mid_exam="80"):
    return {"student_id": student_id, "last_name": last, "first_name": "Ana", "section": "BSCPE-4A",
            "mid_quizzes": "80", "mid_exam": mid_exam, "mid_project": "80",
            "fin_quizzes": "80", "fin_exam": "80", "fin_project": "80", "_row": 2}


def _forget(response, student_id):
    """Remove a test upload so the dashboard keeps showing the real last run."""
    run = response.get_json() or {}
    execute("DELETE FROM computed_grades WHERE student_id = ?", (student_id,))
    if run.get("run_id"):
        execute("DELETE FROM pipeline_runs WHERE run_id = ?", (run["run_id"],))


def _client():
    """A signed-in instructor test client and its CSRF token."""
    app.config["TESTING"] = True
    client = app.test_client()
    client.get("/login")
    with client.session_transaction() as browser_session:
        token = browser_session["_csrf_token"]
    client.post("/login", data={"csrf_token": token, "role": "instructor",
                                 "username": "instructor01", "password": "demo1234"})
    with client.session_transaction() as browser_session:
        browser_session["_csrf_token"] = "slop-test"
    return client, "slop-test"


def _upload(text, filename="scores.csv"):
    """Upload through the real API; reports go to a temp folder, not data/processed."""
    client, token = _client()
    output_dir = tempfile.mkdtemp()
    with patch("pipeline.run.run_pipeline", partial(run_pipeline, output_dir=output_dir)):
        return client.post("/api/pipeline/upload", headers={"X-CSRF-Token": token},
                           data={"file": (io.BytesIO(text.encode("utf-8")), filename)},
                           content_type="multipart/form-data")


# ---- the 10 rules: (name, slop check, engineered check). True means the rule passes.

def slop_range():
    # A range check would compare a score with 0 or 100; the slop parser never does.
    return bool(re.search(r"(>|<)=?\s*100|(>|<)=?\s*0\b", SLOP_SCRIPT))


def ours_range():
    stage = ValidateStage(100)
    kept = stage.run([_row("A-1", mid_exam="105"), _row("A-2", mid_exam="-5"), _row("A-3", mid_exam="abc")])
    return kept == [] and len(stage.rejected) == 3


def slop_duplicates():
    return bool(re.search(r"duplicate|new Set", SLOP_UPLOAD, re.IGNORECASE))


def ours_duplicates():
    return len(CleanStage().run([_row("2022-0099"), _row("2022-0099")])) == 1


def slop_saved():
    return "fetch(" in SLOP_UPLOAD or "XMLHttpRequest" in SLOP_UPLOAD


def ours_saved():
    student_id = f"T-{uuid.uuid4().hex[:6]}".upper()
    response = _upload(HEADER + f"{student_id},Reyes,Ana,BSCPE-4A,80;90,85,88,82,86,90\n")
    saved = fetch_one("SELECT student_id FROM computed_grades WHERE student_id = ?", (student_id,))
    _forget(response, student_id)
    return response.status_code == 201 and saved is not None


def slop_real_numbers():
    return "86.45" not in SLOP_DASHBOARD


def ours_real_numbers():
    dashboard = _read("app", "templates", "dashboard.html")
    return "/api/statistics/" in dashboard and "SIMULATED" not in OUR_PAGES.upper()


def slop_no_alert():
    return "alert(" not in SLOP_UPLOAD


def ours_no_alert():
    return "alert(" not in OUR_PAGES


def slop_quoted_csv():
    return ".split(',')" not in SLOP_UPLOAD


def ours_quoted_csv():
    student_id = f"Q-{uuid.uuid4().hex[:6]}".upper()
    response = _upload(HEADER + f'{student_id},"Santos, Jr.",Ana,BSCPE-4A,80,85,88,82,86,90\n')
    row = fetch_one("SELECT last_name FROM computed_grades WHERE student_id = ?", (student_id,))
    _forget(response, student_id)
    return response.status_code == 201 and row is not None and row["last_name"] == "Santos, Jr."


def slop_server_rejects_bad_file():
    return slop_saved()  # nothing reaches a server, so nothing can be rejected there


def ours_server_rejects_bad_file():
    return _upload("not a csv", filename="notes.txt").status_code == 400


def slop_login():
    return "password" in SLOP_DASHBOARD.lower()


def ours_login():
    app.config["TESTING"] = True
    return app.test_client().get("/").headers.get("Location") == "/login"


def slop_no_cdn_framework():
    return "cdn.jsdelivr.net" not in SLOP_UPLOAD + SLOP_DASHBOARD


def ours_no_cdn_framework():
    return "cdn.jsdelivr.net" not in OUR_PAGES and "bootstrap" not in OUR_PAGES.lower()


def slop_safe_output():
    return "cell.textContent" in SLOP_UPLOAD


def ours_safe_output():
    main_js = _read("app", "static", "js", "main.js")
    return "function esc(" in main_js


RULES = (
    ("Scores outside 0 to 100 are rejected", slop_range, ours_range),
    ("Duplicate student IDs are removed", slop_duplicates, ours_duplicates),
    ("Uploaded scores are saved through an API", slop_saved, ours_saved),
    ("Dashboard numbers come from real data", slop_real_numbers, ours_real_numbers),
    ("Errors are shown on the page, not alert()", slop_no_alert, ours_no_alert),
    ("CSV with a quoted comma is read correctly", slop_quoted_csv, ours_quoted_csv),
    ("Server rejects a non-CSV file", slop_server_rejects_bad_file, ours_server_rejects_bad_file),
    ("Pages need a sign-in", slop_login, ours_login),
    ("No CSS/JS framework from a CDN", slop_no_cdn_framework, ours_no_cdn_framework),
    ("User text is not put into innerHTML raw", slop_safe_output, ours_safe_output),
)

# The slop version passes only the last rule (it uses textContent for cells).
EXPECTED_SLOP_PASSES = {"User text is not put into innerHTML raw"}


class TestSameRulesBothVersions(unittest.TestCase):
    def test_engineered_version_passes_every_rule(self):
        for name, _, ours in RULES:
            with self.subTest(rule=name):
                self.assertTrue(ours(), f"Engineered version fails: {name}")

    def test_ai_slop_version_fails_nine_of_ten_rules(self):
        for name, slop, _ in RULES:
            with self.subTest(rule=name):
                self.assertEqual(slop(), name in EXPECTED_SLOP_PASSES, name)


def main():
    print(f"{'Rule':45} {'AI slop':8} Engineered")
    for name, slop, ours in RULES:
        print(f"{name:45} {'Pass' if slop() else 'Fail':8} {'Pass' if ours() else 'Fail'}")


if __name__ == "__main__":
    main()

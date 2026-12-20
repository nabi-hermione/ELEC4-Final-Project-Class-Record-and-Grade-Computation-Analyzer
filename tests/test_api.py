"""REST API and live database integration tests."""
import unittest
import uuid

from tests._test_environment import app
from database import execute, fetch_one


class TestDatabaseApi(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.get("/login")
        with self.client.session_transaction() as browser_session:
            self.csrf = browser_session["_csrf_token"]

        response = self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf,
                "role": "instructor",
                "username": "instructor01",
                "password": "demo1234",
            },
        )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as browser_session:
            browser_session["_csrf_token"] = "api-test-token"
        self.csrf = "api-test-token"

    def api_post(self, path, data):
        return self.client.post(
            path,
            json=data,
            headers={"X-CSRF-Token": self.csrf},
        )

    def test_seed_has_required_users_and_records(self):
        user_count = fetch_one("SELECT COUNT(*) AS count FROM users")["count"]
        class_count = fetch_one("SELECT COUNT(*) AS count FROM classes")["count"]
        score_count = fetch_one("SELECT COUNT(*) AS count FROM scores")["count"]
        grade_count = fetch_one("SELECT COUNT(*) AS count FROM grades")["count"]
        self.assertGreaterEqual(user_count, 50)
        self.assertGreaterEqual(class_count, 25)
        self.assertGreaterEqual(score_count, 25)
        self.assertGreaterEqual(grade_count, 25)

    def test_user_crud_and_api_status_codes(self):
        username = f"panel-{uuid.uuid4().hex[:8]}"
        created = self.api_post(
            "/api/users",
            {
                "username": username,
                "password": "demo1234",
                "role": "student",
                "full_name": "Panel Test Student",
                "email": "panel@example.com",
                "section": "CPE412-4A",
            },
        )
        self.assertEqual(created.status_code, 201)
        user_id = created.get_json()["id"]
        self.assertEqual(created.get_json()["email"], "panel@example.com")
        class_id = fetch_one(
            "SELECT id FROM classes WHERE code = ?", ("CPE412-4A",)
        )["id"]
        self.assertIsNotNone(
            fetch_one(
                "SELECT id FROM scores WHERE class_id = ? AND student_id = ?",
                (class_id, user_id),
            )
        )

        updated = self.client.put(
            f"/api/users/{user_id}",
            json={"full_name": "Updated Panel Student"},
            headers={"X-CSRF-Token": self.csrf},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["full_name"], "Updated Panel Student")

        deleted = self.client.delete(
            f"/api/users/{user_id}",
            headers={"X-CSRF-Token": self.csrf},
        )
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get(f"/api/users/{user_id}").status_code, 404)

    def test_api_rejects_bad_input_and_duplicate_user(self):
        bad = self.api_post("/api/users", {"username": "missing-fields"})
        self.assertEqual(bad.status_code, 400)

        bad_email = self.api_post(
            "/api/users",
            {
                "username": "bad-email",
                "password": "demo1234",
                "role": "student",
                "full_name": "Bad Email Student",
                "email": "not-an-email",
            },
        )
        self.assertEqual(bad_email.status_code, 400)

        duplicate = self.api_post(
            "/api/users",
            {
                "username": "instructor01",
                "password": "demo1234",
                "role": "instructor",
                "full_name": "Duplicate",
            },
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_api_requires_instructor_role(self):
        self.client.post("/logout", data={"csrf_token": self.csrf})
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 401)

    def test_classes_are_limited_to_the_signed_in_instructor(self):
        instructor = fetch_one(
            "SELECT id FROM users WHERE username = ?", ("instructor01",)
        )
        assigned = fetch_one(
            "SELECT COUNT(*) AS count FROM classes WHERE instructor_id = ?",
            (instructor["id"],),
        )["count"]

        response = self.client.get("/api/classes")

        self.assertEqual(response.status_code, 200)
        rows = response.get_json()
        self.assertEqual(len(rows), assigned)
        self.assertTrue(
            all(row["instructor_id"] == instructor["id"] for row in rows)
        )

    def test_unassigned_instructor_can_see_available_classes(self):
        created = self.api_post(
            "/api/users",
            {
                "username": f"unassigned-{uuid.uuid4().hex[:8]}",
                "password": "demo1234",
                "role": "instructor",
                "full_name": "Unassigned Instructor",
            },
        )
        self.assertEqual(created.status_code, 201)
        with self.client.session_transaction() as browser_session:
            browser_session["role"] = "instructor"
            browser_session["user_id"] = created.get_json()["id"]

        response = self.client.get("/api/classes")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(response.get_json()),
            fetch_one("SELECT COUNT(*) AS count FROM classes")["count"],
        )
        execute("DELETE FROM users WHERE id = ?", (created.get_json()["id"],))

    def test_register_and_database_login_work(self):
        username = f"register-{uuid.uuid4().hex[:8]}"
        response = self.client.post(
            "/register",
            data={
                "csrf_token": self.csrf,
                "username": username,
                "password": "demo1234",
                "role": "student",
                "full_name": "Panel Registered Student",
                "section": "CPE412-4A",
                "email": "registered@example.com",
            },
        )
        self.assertEqual(response.status_code, 302)
        registered = fetch_one(
            "SELECT id, section, email FROM users WHERE username = ?", (username,)
        )
        self.assertIsNotNone(registered)
        self.assertEqual(registered["section"], "CPE412-4A")
        self.assertEqual(registered["email"], "registered@example.com")
        class_id = fetch_one(
            "SELECT id FROM classes WHERE code = ?", ("CPE412-4A",)
        )["id"]
        score = fetch_one(
            """
            SELECT mid_quizzes, mid_exam, mid_project,
                   final_quizzes, final_exam, final_project
            FROM scores WHERE class_id = ? AND student_id = ?
            """,
            (class_id, registered["id"]),
        )
        self.assertIsNotNone(score)
        self.assertEqual(
            [score[field] for field in (
                "mid_quizzes", "mid_exam", "mid_project",
                "final_quizzes", "final_exam", "final_project",
            )],
            [0, 0, 0, 0, 0, 0],
        )
        grades_page = self.client.get("/grades")
        self.assertIn(b"Panel Registered Student", grades_page.data)
        self.assertIn(b"CPE412-4A", grades_page.data)

        self.client.post("/logout", data={"csrf_token": self.csrf})
        with self.client.session_transaction() as browser_session:
            browser_session["_csrf_token"] = "database-login-token"
        response = self.client.post(
            "/login",
            data={
                "csrf_token": "database-login-token",
                "role": "student",
                "username": "2022-0001",
                "password": "demo1234",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/my-grades")
        self.assertEqual(self.client.get("/my-grades").status_code, 200)

        execute("DELETE FROM users WHERE username = ?", (username,))

    def test_registration_rejects_invalid_email(self):
        username = f"invalid-email-{uuid.uuid4().hex[:8]}"
        response = self.client.post(
            "/register",
            data={
                "csrf_token": self.csrf,
                "username": username,
                "password": "demo1234",
                "role": "student",
                "full_name": "Invalid Email Student",
                "section": "CPE412-4A",
                "email": "not-an-email",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(
            fetch_one("SELECT id FROM users WHERE username = ?", (username,))
        )

    def test_new_criteria_recompute_every_grade_in_the_class(self):
        class_id = fetch_one("SELECT id FROM classes WHERE code = ?", ("CPE412-4A",))["id"]
        criteria = self.client.get("/api/grading-criteria").get_json()
        current = next(row for row in criteria if row["class_id"] == class_id)
        before = self.client.get(f"/api/grades?class_id={class_id}").get_json()

        changed = self.client.put(
            f"/api/grading-criteria/{current['id']}",
            json={"weights": {"class_standing": 10, "exam": 80, "project": 10}},
            headers={"X-CSRF-Token": self.csrf},
        )
        after = self.client.get(f"/api/grades?class_id={class_id}").get_json()
        self.client.put(
            f"/api/grading-criteria/{current['id']}",
            json={"weights": current["weights"]},
            headers={"X-CSRF-Token": self.csrf},
        )

        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(
            [row["final_percentage"] for row in before],
            [row["final_percentage"] for row in after],
        )

    def test_criteria_weights_must_total_100(self):
        criteria = self.client.get("/api/grading-criteria").get_json()[0]
        response = self.client.put(
            f"/api/grading-criteria/{criteria['id']}",
            json={"weights": {"class_standing": 50, "exam": 50, "project": 50}},
            headers={"X-CSRF-Token": self.csrf},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_upload_rejects_a_non_csv_file(self):
        import io

        response = self.client.post(
            "/api/pipeline/upload",
            data={"file": (io.BytesIO(b"hello"), "notes.txt")},
            content_type="multipart/form-data",
            headers={"X-CSRF-Token": self.csrf},
        )
        self.assertEqual(response.status_code, 400)

    def test_grade_report_exports_as_csv_and_pdf(self):
        class_id = fetch_one("SELECT id FROM classes WHERE code = ?", ("CPE412-4A",))["id"]

        csv_report = self.client.get(f"/api/reports/{class_id}.csv")
        pdf_report = self.client.get(f"/api/reports/{class_id}.pdf")

        self.assertEqual(csv_report.status_code, 200)
        self.assertEqual(csv_report.mimetype, "text/csv")
        self.assertIn(b"final_percentage", csv_report.data)
        self.assertEqual(pdf_report.status_code, 200)
        self.assertEqual(pdf_report.mimetype, "application/pdf")
        self.assertTrue(pdf_report.data.startswith(b"%PDF"))
        self.assertIn("attachment", pdf_report.headers["Content-Disposition"])

    def test_pdf_report_errors(self):
        self.assertEqual(self.client.get("/api/reports/999999.pdf").status_code, 404)
        empty = fetch_one("SELECT id FROM classes WHERE code = ?", ("CPE413-4A",))["id"]
        response = self.client.get(f"/api/reports/{empty}.pdf")
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.get_json())
        self.client.post("/logout", data={"csrf_token": self.csrf})
        self.assertEqual(self.client.get("/api/reports/1.pdf").status_code, 401)

    def test_csv_upload_saves_scores_to_the_chosen_class(self):
        import io

        class_id = fetch_one("SELECT id FROM classes WHERE code = ?", ("CPE413-4A",))["id"]
        student_id = f"U-{uuid.uuid4().hex[:6]}".upper()
        text = (
            "student_id,last_name,first_name,section,mid_quizzes,mid_exam,mid_project,"
            "fin_quizzes,fin_exam,fin_project,email\n"
            f"{student_id},Reyes,Ana,BSCPE-4A,80;90,85,88,82,86,90,ana.reyes@example.com\n"
            "2022-0099,Bad,Row,BSCPE-4A,80,150,88,82,86,90,\n"
        )
        response = self.client.post(
            "/api/pipeline/upload",
            data={"file": (io.BytesIO(text.encode()), "scores.csv"), "class_id": str(class_id)},
            content_type="multipart/form-data",
            headers={"X-CSRF-Token": self.csrf},
        )
        body = response.get_json()
        grades = self.client.get(f"/api/grades?class_id={class_id}").get_json()
        user = fetch_one("SELECT id, email FROM users WHERE username = ?", (student_id,))
        execute("DELETE FROM scores WHERE class_id = ?", (class_id,))
        execute("DELETE FROM grades WHERE class_id = ?", (class_id,))
        execute("DELETE FROM users WHERE username = ?", (student_id,))
        execute("DELETE FROM computed_grades WHERE student_id = ?", (student_id,))
        execute("DELETE FROM pipeline_runs WHERE run_id = ?", (body["run_id"],))

        self.assertEqual(response.status_code, 201)
        self.assertEqual(body["imported"], {"class_id": class_id, "added": 1, "updated": 0, "accounts_created": 1,
                                            "emails_saved": 1})
        self.assertEqual(user["email"], "ana.reyes@example.com")
        self.assertEqual(len(body["rejected_rows"]), 1)
        self.assertIsNotNone(user)
        self.assertEqual([row["student_username"] for row in grades], [student_id])

    def test_upload_lists_duplicate_ids_with_the_skipped_rows(self):
        import io

        header = "student_id,last_name,first_name,section,mid_quizzes,mid_exam,mid_project,fin_quizzes,fin_exam,fin_project"
        good = "2030-0001,Uno,Ana,BSCPE-4A,80;82,85,88,81;83,84,86"
        text = "\n".join([header, good, "2030-0002,Dos,Ben,BSCPE-4A,80,105,80,80,80,80", good]) + "\n"
        response = self.client.post(
            "/api/pipeline/upload",
            data={"file": (io.BytesIO(text.encode()), "dupes.csv")},
            content_type="multipart/form-data",
            headers={"X-CSRF-Token": self.csrf},
        )
        body = response.get_json()
        execute("DELETE FROM computed_grades WHERE run_id = ?", (body["run_id"],))
        execute("DELETE FROM pipeline_runs WHERE run_id = ?", (body["run_id"],))

        self.assertEqual(response.status_code, 201)
        skipped = body["rejected_rows"]
        self.assertEqual([item["row"] for item in skipped], [3, 4])
        self.assertIn("already used", skipped[1]["reason"])

    def test_upload_to_unknown_class_is_rejected(self):
        import io

        response = self.client.post(
            "/api/pipeline/upload",
            data={"file": (io.BytesIO(b"student_id\n"), "scores.csv"), "class_id": "999999"},
            content_type="multipart/form-data",
            headers={"X-CSRF-Token": self.csrf},
        )
        self.assertEqual(response.status_code, 404)

    def test_criteria_page_shows_the_transmutation_table(self):
        page = self.client.get("/criteria").get_data(as_text=True)
        self.assertIn("Transmutation table", page)
        self.assertIn("97–100", page)
        self.assertNotIn('id="passing"', page)


if __name__ == "__main__":
    unittest.main()

"""Authentication and role-specific page tests for the Flask web app."""
import os
import unittest
from unittest.mock import patch

from tests._test_environment import app


class TestWebAuthentication(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def csrf_token(self):
        with self.client.session_transaction() as browser_session:
            role = browser_session.get("role")
        if role == "student":
            self.client.get("/my-grades")
        elif role == "instructor":
            self.client.get("/")
        else:
            self.client.get("/login")
        with self.client.session_transaction() as browser_session:
            return browser_session["_csrf_token"]

    def sign_in(self, role, username, password):
        return self.client.post(
            "/login",
            data={
                "csrf_token": self.csrf_token(),
                "role": role,
                "username": username,
                "password": password,
            },
        )

    def test_instructor_sign_in_redirects_to_existing_dashboard(self):
        response = self.sign_in("instructor", "instructor01", "demo1234")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_upload_template_downloads_with_the_required_columns(self):
        self.assertEqual(self.client.get("/upload/sample.csv").status_code, 302)
        self.sign_in("instructor", "instructor01", "demo1234")
        response = self.client.get("/upload/sample.csv")

        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        header = response.data.decode().splitlines()[0]
        self.assertEqual(header.split(",")[0], "student_id")
        self.assertEqual(len(header.split(",")), 11)
        self.assertEqual(header.split(",")[-1], "email")

    def test_student_sees_only_their_own_computed_grades(self):
        response = self.sign_in("student", "2022-0001", "demo1234")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/my-grades")

        grades_page = self.client.get("/my-grades")
        self.assertEqual(grades_page.status_code, 200)
        self.assertIn(b"Juan Dela Cruz", grades_page.data)
        self.assertNotIn(b"Maria Santos", grades_page.data)
        self.assertEqual(grades_page.headers["Cache-Control"], "no-store")
        self.assertIn(b"How your grade was computed", grades_page.data)
        self.assertIn(b"78.15%", grades_page.data)
        self.assertEqual(self.client.get("/grades").headers["Location"], "/my-grades")
        self.assertEqual(self.client.get("/").headers["Location"], "/my-grades")

    def test_unauthenticated_access_redirects_to_login(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")

    def test_instructor_cannot_access_student_grade_portal(self):
        self.sign_in("instructor", "instructor01", "demo1234")

        response = self.client.get("/my-grades")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_sign_out_clears_the_authenticated_session(self):
        self.sign_in("student", "2022-0001", "demo1234")

        response = self.client.post(
            "/logout",
            data={"csrf_token": self.csrf_token()},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertEqual(self.client.get("/").headers["Location"], "/login")

    def test_invalid_student_credentials_are_rejected(self):
        response = self.sign_in("student", "2022-0001", "wrong-password")

        self.assertEqual(response.status_code, 401)
        self.assertIn(b"account ID or password is incorrect", response.data)

    def test_post_requires_csrf_token(self):
        response = self.client.post(
            "/login",
            data={"role": "student", "username": "2022-0001", "password": "nope"},
        )

        self.assertEqual(response.status_code, 400)

    def test_non_ascii_csrf_input_is_rejected(self):
        self.client.get("/login")
        response = self.client.post(
            "/login",
            data={"csrf_token": "not-a-token-🌱", "role": "student"},
        )

        self.assertEqual(response.status_code, 400)

    def test_old_shared_password_fallback_is_gone(self):
        with patch.dict(os.environ, {"STUDENT_PASSWORD": "shared"}):
            response = self.sign_in("student", "2022-0001", "shared")

        self.assertEqual(response.status_code, 401)

    def test_project_pages_open_without_sign_in(self):
        for path in ("/architecture", "/compare"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

        login_page = self.client.get("/login").data
        self.assertIn(b'href="/architecture"', login_page)
        self.assertIn(b'href="/compare"', login_page)

    def test_instructor_menu_has_no_project_pages_or_demo_notice(self):
        self.sign_in("instructor", "instructor01", "demo1234")

        page = self.client.get("/").data
        self.assertNotIn(b'href="/architecture"', page)
        self.assertNotIn(b'href="/compare"', page)
        self.assertNotIn(b'<a href="/pipeline"', page)  # not in the sidebar menu
        self.assertIn(b'href="/upload"', page)
        # The pipeline page is still reachable from the dashboard's "Last pipeline run" card.
        self.assertIn(b'Open pipeline', page)
        self.assertNotIn(b"SIMULATED", page.upper())
        self.assertNotIn(b"DEMONSTRATION", page.upper())


if __name__ == "__main__":
    unittest.main()

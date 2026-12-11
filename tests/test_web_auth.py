"""Authentication and role-specific page tests for the Flask web app."""
import os
import unittest
from unittest.mock import patch

from server import app


class TestWebAuthentication(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.environment = patch.dict(
            os.environ,
            {
                "STUDENT_PASSWORD": "student-demo-password",
                "INSTRUCTOR_USERNAME": "instructor",
                "INSTRUCTOR_PASSWORD": "instructor-demo-password",
            },
        )
        self.environment.start()

    def tearDown(self):
        self.environment.stop()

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
        response = self.sign_in("instructor", "instructor", "instructor-demo-password")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_student_sees_only_their_own_computed_grades(self):
        response = self.sign_in("student", "2022-0001", "student-demo-password")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/my-grades")

        grades_page = self.client.get("/my-grades")
        self.assertEqual(grades_page.status_code, 200)
        self.assertIn(b"Juan Dela Cruz", grades_page.data)
        self.assertNotIn(b"Maria Santos", grades_page.data)
        self.assertEqual(grades_page.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/grades").headers["Location"], "/my-grades")
        self.assertEqual(self.client.get("/").headers["Location"], "/my-grades")

    def test_unauthenticated_access_redirects_to_login(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login")

    def test_instructor_cannot_access_student_grade_portal(self):
        self.sign_in("instructor", "instructor", "instructor-demo-password")

        response = self.client.get("/my-grades")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_sign_out_clears_the_authenticated_session(self):
        self.sign_in("student", "2022-0001", "student-demo-password")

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

    def test_missing_instructor_configuration_is_reported(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.sign_in("instructor", "instructor", "password")

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"INSTRUCTOR_USERNAME", response.data)


if __name__ == "__main__":
    unittest.main()

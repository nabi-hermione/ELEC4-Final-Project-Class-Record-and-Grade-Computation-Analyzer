"""REST API and live database integration tests."""
import unittest
import uuid

from database import execute, fetch_one
from server import app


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
            },
        )
        self.assertEqual(created.status_code, 201)
        user_id = created.get_json()["id"]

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
                "section": "CS-01-01",
            },
        )
        self.assertEqual(response.status_code, 302)
        registered = fetch_one(
            "SELECT id, section FROM users WHERE username = ?", (username,)
        )
        self.assertIsNotNone(registered)
        self.assertEqual(registered["section"], "CS-01-01")
        grades_page = self.client.get("/grades")
        self.assertIn(b"Panel Registered Student", grades_page.data)
        self.assertIn(b"CS-01-01", grades_page.data)

        self.client.post("/logout", data={"csrf_token": self.csrf})
        with self.client.session_transaction() as browser_session:
            browser_session["_csrf_token"] = "database-login-token"
        response = self.client.post(
            "/login",
            data={
                "csrf_token": "database-login-token",
                "role": "student",
                "username": "student01",
                "password": "demo1234",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/my-grades")
        self.assertEqual(self.client.get("/my-grades").status_code, 200)

        execute("DELETE FROM users WHERE username = ?", (username,))


if __name__ == "__main__":
    unittest.main()

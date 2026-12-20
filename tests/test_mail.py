"""Grade notice e-mails through Brevo. Brevo itself is never called: requests.post is replaced."""
import os
import unittest
from unittest.mock import MagicMock, patch

from tests._test_environment import app
from database import execute, fetch_all, fetch_one
from services.mailer import BREVO_URL, grade_notice_html, is_valid_email

BREVO_ENV = {"BREVO_API_KEY": "test-key", "MAIL_FROM_EMAIL": "grades@example.com", "MAIL_FROM_NAME": "CPE Grades"}


def brevo_reply(status=201, body=None):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = body if body is not None else {"messageId": "<abc@relay>"}
    response.text = str(body)
    return response


class TestGradeEmails(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.get("/login")
        with self.client.session_transaction() as browser_session:
            token = browser_session["_csrf_token"]
        self.client.post("/login", data={"csrf_token": token, "role": "instructor",
                                         "username": "instructor01", "password": "demo1234"})
        with self.client.session_transaction() as browser_session:
            browser_session["_csrf_token"] = "mail-test-token"
        self.headers = {"X-CSRF-Token": "mail-test-token"}
        self.class_id = fetch_one("SELECT id FROM classes WHERE code = ?", ("CPE412-4A",))["id"]
        self.students = fetch_all(
            "SELECT u.id, u.email FROM grades g JOIN users u ON u.id = g.student_id "
            "WHERE g.class_id = ? ORDER BY u.id", (self.class_id,))
        self.with_email = self.students[0]["id"]
        execute("UPDATE users SET email = ? WHERE id = ?", ("juan@example.com", self.with_email))

    def tearDown(self):
        for student in self.students:
            execute("UPDATE users SET email = ? WHERE id = ?", (student["email"], student["id"]))

    def send(self, **body):
        return self.client.post("/api/notifications/grades", json={"class_id": self.class_id, **body},
                                headers=self.headers)

    def test_status_says_when_email_is_off(self):
        with patch.dict(os.environ, {"BREVO_API_KEY": "", "MAIL_FROM_EMAIL": ""}):
            self.assertFalse(self.client.get("/api/notifications/status").get_json()["configured"])
            self.assertEqual(self.send().status_code, 503)
        with patch.dict(os.environ, BREVO_ENV):
            status = self.client.get("/api/notifications/status").get_json()
        self.assertEqual(status, {"configured": True, "sender": "grades@example.com"})

    def test_sends_to_students_with_email_and_skips_the_rest(self):
        with patch.dict(os.environ, BREVO_ENV), patch("services.mailer.requests.post",
                                                       return_value=brevo_reply()) as post:
            response = self.send()
        body = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["student_id"] for item in body["sent"]], [self.with_email])
        self.assertEqual(len(body["skipped"]), len(self.students) - 1)
        self.assertEqual(body["failed"], [])
        self.assertEqual(post.call_count, 1)
        url, kwargs = post.call_args.args[0], post.call_args.kwargs
        self.assertEqual(url, BREVO_URL)
        self.assertEqual(kwargs["headers"]["api-key"], "test-key")
        self.assertEqual(kwargs["json"]["sender"], {"name": "CPE Grades", "email": "grades@example.com"})
        self.assertEqual(kwargs["json"]["to"][0]["email"], "juan@example.com")
        self.assertIn("CPE412-4A", kwargs["json"]["subject"])

    def test_one_student_only(self):
        other = self.students[1]["id"]
        execute("UPDATE users SET email = ? WHERE id = ?", ("maria@example.com", other))
        with patch.dict(os.environ, BREVO_ENV), patch("services.mailer.requests.post",
                                                       return_value=brevo_reply()) as post:
            body = self.send(student_ids=[other]).get_json()
        self.assertEqual([item["student_id"] for item in body["sent"]], [other])
        self.assertEqual(post.call_count, 1)

    def test_brevo_error_is_reported_per_student(self):
        refused = brevo_reply(401, {"code": "unauthorized", "message": "Key not found"})
        with patch.dict(os.environ, BREVO_ENV), patch("services.mailer.requests.post", return_value=refused):
            response = self.send(student_ids=[self.with_email])
        body = response.get_json()
        self.assertEqual(response.status_code, 502)
        self.assertIn("Key not found", body["failed"][0]["reason"])

    def test_bad_requests(self):
        with patch.dict(os.environ, BREVO_ENV):
            missing = self.client.post("/api/notifications/grades", json={"class_id": 99999}, headers=self.headers)
            bad_ids = self.send(student_ids="all")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(bad_ids.status_code, 400)

    def test_instructor_sets_and_clears_a_student_email(self):
        path = f"/api/users/{self.with_email}"
        bad = self.client.put(path, json={"email": "not-an-email"}, headers=self.headers)
        good = self.client.put(path, json={"email": " ana@example.com "}, headers=self.headers)
        cleared = self.client.put(path, json={"email": ""}, headers=self.headers)
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(good.get_json()["email"], "ana@example.com")
        self.assertIsNone(cleared.get_json()["email"])

    def test_email_body_shows_the_grade(self):
        grade = {"midterm_percentage": 80, "final_term_percentage": 76.2, "final_percentage": 78.15,
                 "grade": 2.75, "remark": "Passed"}
        html = grade_notice_html("Juan <b>", {"code": "CPE412-4A", "name": "Elective"}, grade, "https://x.test")
        self.assertIn("2.75", html)
        self.assertIn("78.15%", html)
        self.assertIn("Juan &lt;b&gt;", html)
        self.assertIn("https://x.test/login", html)
        self.assertTrue(is_valid_email("a.b@school.edu.ph"))
        self.assertFalse(is_valid_email("a@b"))


if __name__ == "__main__":
    unittest.main()

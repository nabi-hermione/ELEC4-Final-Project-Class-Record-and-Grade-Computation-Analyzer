"""Local tests only. No Brevo request or student record changes."""
import unittest
from unittest.mock import patch
from tests._test_environment import app


class TestRequirements(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session.update(role="instructor", user_id=4, _csrf_token="test")
        self.row = dict(student_id=1, class_id=2, email="test@example.com",
                        full_name="Test Student", remark="INC", grade=5.0,
                        code="ELEC4", name="Elective", instructor="Instructor")
        for path, value, attr in [
            ("api.fetch_one", self.row, "fetch"),
            ("api.is_configured", True, "configured"),
            ("services.mailer.deliver_email", "mock", "deliver")
        ]:
            mock = patch(path, return_value=value)
            setattr(self, attr, mock.start())
            self.addCleanup(mock.stop)

    def submit(self, action="preview", **kwargs):
        body = dict(class_id=2, student_id=1, remark=self.row["remark"],
                    action=action, requirements="Submit <project>\nMeet on Monday")
        body.update(kwargs)
        return self.client.post("/api/notifications/requirements", json=body,
                                headers={"X-CSRF-Token": "test"})

    def test_inc_preview_and_send(self):
        preview = self.submit().get_json()
        self.deliver.assert_not_called()
        self.assertIn("INC", preview["html"])
        self.assertNotIn("5.00", preview["html"])
        self.assertIn("&lt;project&gt;", preview["html"])
        self.assertEqual(self.submit("send").status_code, 200)
        self.deliver.assert_called_once_with(self.row["email"], self.row["full_name"],
                                             preview["subject"], preview["html"])
        self.assertEqual(self.submit("send").status_code, 409)

    def test_failed(self):
        self.row["remark"] = "Failed"
        html = self.submit().get_json()["html"]
        for phrase in ["Failed", "5.00", "Meet on Monday"]:
            self.assertIn(phrase, html)
        self.assertEqual(self.submit("send").status_code, 200)

    def test_modified_recipient(self):
        self.submit()
        self.row["email"] = "other@example.com"
        self.assertEqual(self.submit("send").status_code, 409)
        self.deliver.assert_not_called()

    def test_incomplete_input(self):
        self.assertEqual(self.submit(requirements=" ").status_code, 400)
        self.assertEqual(self.submit(requirements="x"*2001).status_code, 400)
        self.row["email"] = None
        self.assertTrue(self.submit().get_json()["reason"])
        self.assertEqual(self.submit("send").status_code, 400)
        self.deliver.assert_not_called()

    def test_role_and_class(self):
        self.fetch.return_value = None
        self.assertEqual(self.submit().status_code, 403)
        self.assertEqual(self.fetch.call_args.args[1], (2, 1, 4))
        with self.client.session_transaction() as session:
            session["role"] = "student"
        self.assertEqual(self.submit().status_code, 403)
        self.deliver.assert_not_called()

    def test_preview_only(self):
        self.configured.return_value = False
        self.assertTrue(self.submit().get_json()["reason"])
        self.assertEqual(self.submit("send").status_code, 400)
        self.deliver.assert_not_called()

    def test_changed_remark(self):
        self.submit()
        self.row["remark"] = "Passed"
        self.assertEqual(self.submit("send", remark="INC").status_code, 409)
        self.deliver.assert_not_called()

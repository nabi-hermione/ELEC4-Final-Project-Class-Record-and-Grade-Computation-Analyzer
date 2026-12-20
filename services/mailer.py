"""Grade notice e-mails, sent through Brevo's transactional e-mail API.

Settings come from environment variables:
    BREVO_API_KEY     the API key from Brevo (SMTP & API > API keys)
    MAIL_FROM_EMAIL   a sender address verified in Brevo (Senders, domains & IPs)
    MAIL_FROM_NAME    the name students see, default "Class Record"
Without the first two, sending is turned off and the app says so.
"""
import os
import re
from html import escape

import requests

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TIMEOUT_SECONDS = 10
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class MailError(Exception):
    """Brevo could not be reached or refused the e-mail."""


def is_valid_email(value):
    return bool(EMAIL_PATTERN.match(str(value or "").strip()))


def mail_settings():
    return {
        "api_key": os.environ.get("BREVO_API_KEY", "").strip(),
        "sender_email": os.environ.get("MAIL_FROM_EMAIL", "").strip(),
        "sender_name": os.environ.get("MAIL_FROM_NAME", "").strip() or "Class Record",
    }


def is_configured():
    settings = mail_settings()
    return bool(settings["api_key"] and settings["sender_email"])


def _fmt(value, places=2):
    return f"{float(value):.{places}f}"


def grade_notice_html(student_name, class_info, grade, site_url):
    """The e-mail body, in the app's sage-and-paper colours. Inline styles only,
    because most mail apps drop <style> blocks."""
    passed = grade["remark"] == "Passed"
    pill_bg, pill_ink = ("#e3efe5", "#2f6a47") if passed else ("#f7e3dc", "#9c4430")
    rows = [
        ("Midterm", f"{_fmt(grade['midterm_percentage'])}%"),
        ("Final term", f"{_fmt(grade['final_term_percentage'])}%"),
        ("Final percentage", f"{_fmt(grade['final_percentage'])}%"),
    ]
    table = "".join(
        f'<tr><td style="padding:8px 0;color:#6a7369;border-bottom:1px solid #e3ddcf">{label}</td>'
        f'<td style="padding:8px 0;text-align:right;font-weight:600;border-bottom:1px solid #e3ddcf">{value}</td></tr>'
        for label, value in rows
    )
    return f"""<!DOCTYPE html>
<html><body style="margin:0;background:#f5f2ea;font-family:Arial,Helvetica,sans-serif;color:#23302a">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f5f2ea;padding:24px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#fffdf8;border:1px solid #e3ddcf;border-radius:12px;overflow:hidden">
<tr><td style="background:#3f6e55;color:#ffffff;padding:18px 24px">
<div style="font-size:12px;letter-spacing:.08em;text-transform:uppercase;opacity:.85">Grade notice</div>
<div style="font-family:Georgia,'Times New Roman',serif;font-size:22px;margin-top:4px">{escape(class_info['code'])}</div>
<div style="font-size:13px;opacity:.9">{escape(class_info['name'])}</div>
</td></tr>
<tr><td style="padding:22px 24px">
<p style="margin:0 0 14px">Hi {escape(student_name)},</p>
<p style="margin:0 0 18px">Your grade for this class has been computed.</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">{table}</table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:18px"><tr>
<td style="font-size:14px;color:#6a7369">Final grade</td>
<td style="text-align:right"><span style="display:inline-block;background:{pill_bg};color:{pill_ink};font-weight:700;font-size:20px;padding:6px 14px;border-radius:8px">{_fmt(grade['grade'])}</span>
<div style="font-size:13px;color:{pill_ink};margin-top:4px">{escape(grade['remark'])}</div></td>
</tr></table>
<p style="margin:22px 0 0"><a href="{escape(site_url)}/login" style="display:inline-block;background:#3f6e55;color:#ffffff;text-decoration:none;padding:10px 16px;border-radius:8px;font-weight:600">See the full breakdown</a></p>
<p style="margin:18px 0 0;font-size:12px;color:#6a7369">Sign in with your student ID. If something looks wrong, message your instructor.</p>
</td></tr>
</table>
</td></tr></table>
</body></html>"""


def send_grade_notice(to_email, student_name, class_info, grade, site_url):
    """Send one student their grade. Returns Brevo's message ID."""
    subject = f"Your grade in {class_info['code']}: {_fmt(grade['grade'])} ({grade['remark']})"
    return deliver_email(to_email, student_name, subject, grade_notice_html(student_name, class_info, grade, site_url))


def deliver_email(to_email, student_name, subject, html):
    settings = mail_settings()
    if not (settings["api_key"] and settings["sender_email"]):
        raise MailError("E-mail sending is not set up.")
    payload = {
        "sender": {"name": settings["sender_name"], "email": settings["sender_email"]},
        "to": [{"email": to_email, "name": student_name}],
        "subject": subject,
        "htmlContent": html,
    }
    try:
        response = requests.post(
            BREVO_URL,
            json=payload,
            headers={"api-key": settings["api_key"], "accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException as error:
        raise MailError(f"Could not reach Brevo: {error.__class__.__name__}") from error
    if response.status_code not in (200, 201, 202):
        try:
            message = response.json().get("message") or response.text
        except ValueError:
            message = response.text
        raise MailError(f"Brevo refused the e-mail ({response.status_code}): {message[:200]}")
    try:
        return response.json().get("messageId", "")
    except ValueError:
        return ""


def requirement_message(row, requirements):
    """Build the same HTML for a preview and its transactional e-mail."""
    pending = row["remark"] == "INC"
    title = "INC · Incomplete" if pending else "Failed"
    ink = "#81520c" if pending else "#923b29"
    intro = ("Your final grade is pending. Please complete the requirements below."
             if pending else
             f"Your recorded grade is {_fmt(row['grade'])} (Failed). Please review the next steps below with your instructor.")
    items = "".join(f'<li style="margin:8px 0">{escape(line.strip())}</li>'
                    for line in requirements.splitlines() if line.strip())
    subject = f"{row['code']} | {'Requirements to complete' if pending else 'Grade notice and next steps'}"
    body = f"""<!doctype html><html><body style="margin:0;background:#f5f2ea;color:#23302a;font:15px/1.55 Arial,sans-serif">
    <div style="max-width:540px;margin:auto;background:#fffdf8">
      <div style="padding:18px 22px;background:#315943;color:white">
        <b>{escape(row['code'])}</b><br>{escape(row['name'])}
      </div>
      <div style="padding:18px 22px;overflow-wrap:anywhere">
        <strong style="color:{ink};font-size:21px">{title}</strong>
        <p>Hi {escape(row['full_name'])},</p><p>{intro}</p>
        <div style="background:#f5f2ea;padding:14px 18px;border-left:3px solid {ink}">
          <b>{'Requirements to complete' if pending else 'Next steps'}</b>
          <ul style="padding-left:18px;margin:6px 0">{items}</ul>
        </div>
        <p>If you have questions, contact your instructor, {escape(row['instructor'])}.</p>
      </div>
    </div></body></html>"""
    return subject, body

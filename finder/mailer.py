from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage


def send_email(subject: str, html: str) -> str:
    """Send via SMTP using env secrets. Returns a status line; never raises."""
    user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    if not user or not password:
        return "Email skipped: SMTP_USER / SMTP_PASS secrets not set."
    to = os.environ.get("EMAIL_TO") or user
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content("Your daily Toyota certified results. Open this email in an HTML-capable mail app.")
    msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) as s:
            s.login(user, password)
            s.send_message(msg)
        return f"Email sent to {to}."
    except (smtplib.SMTPException, OSError) as e:
        return f"Email failed: {e}"

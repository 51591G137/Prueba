"""Minimalist email sender using Python's stdlib smtplib."""
import os
import smtplib
from email.message import EmailMessage


def send_email(to_email, subject, body_text):
    """Send an email via SMTP, or log it to stdout when SMTP_HOST is unset."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        # ponytail: no SMTP configured (local dev/tests), print to console
        print(f"\n[EMAIL a {to_email}] Asunto: {subject}\n{body_text}\n")
        return False

    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASS")
    sender = os.environ.get("SMTP_FROM", user or "noreply@restaurante.local")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(host, port) as server:
            if os.environ.get("SMTP_STARTTLS", "1") != "0":
                server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] No se pudo enviar a {to_email}: {exc}")
        return False

"""Email sender supporting Brevo HTTPS API, SMTP fallback with timeout, and console logging."""
import json
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
DEFAULT_TIMEOUT = 10


def _timeout():
    """Return configured network timeout in seconds (minimum 1.0s)."""
    raw = os.environ.get("EMAIL_TIMEOUT", str(DEFAULT_TIMEOUT))
    try:
        return max(1.0, float(raw))
    except ValueError:
        return float(DEFAULT_TIMEOUT)


def _send_via_brevo(api_key, sender, to_email, subject, body_text, timeout):
    """Send a transactional email via Brevo's HTTPS REST API."""
    if not sender:
        print("[EMAIL ERROR] BREVO_API_KEY is set but EMAIL_FROM is missing.")
        return False

    payload = {
        "sender": {
            "email": sender,
            "name": os.environ.get("EMAIL_FROM_NAME", "Mi Restaurante"),
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": body_text,
    }
    req = urllib.request.Request(
        BREVO_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"[EMAIL ERROR] Brevo HTTP {exc.code} sending to {to_email}: {detail}")
        return False
    except Exception as exc:
        print(f"[EMAIL ERROR] Failed to send to {to_email} via Brevo: {exc}")
        return False


def _send_via_smtp(host, to_email, subject, body_text, timeout):
    """Send an email via SMTP with an explicit socket timeout."""
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASS")
    sender = (
        os.environ.get("EMAIL_FROM")
        or os.environ.get("SMTP_FROM")
        or user
        or "noreply@restaurante.local"
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(host, port, timeout=timeout) as server:
            if os.environ.get("SMTP_STARTTLS", "1") != "0":
                server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:
        print(f"[EMAIL ERROR] Failed to send to {to_email} via SMTP: {exc}")
        return False


def send_email(to_email, subject, body_text):
    """Send an email via Brevo HTTPS API, SMTP fallback, or log to stdout in local dev."""
    timeout = _timeout()
    api_key = os.environ.get("BREVO_API_KEY", "").strip()
    if api_key:
        sender = (
            os.environ.get("EMAIL_FROM")
            or os.environ.get("SMTP_FROM")
            or os.environ.get("SMTP_USER")
            or ""
        ).strip()
        return _send_via_brevo(api_key, sender, to_email, subject, body_text, timeout)

    host = os.environ.get("SMTP_HOST", "").strip()
    if host:
        return _send_via_smtp(host, to_email, subject, body_text, timeout)

    # ponytail: no email provider configured (local dev/tests), print to console
    print(f"\n[EMAIL a {to_email}] Asunto: {subject}\n{body_text}\n")
    return False

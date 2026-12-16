"""Email sender supporting Brevo HTTPS API, SMTP fallback with timeout, and local log."""

import json
import logging
import os
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage

from .config import Settings

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
DEFAULT_TIMEOUT = 10.0

logger = logging.getLogger(__name__)


def _resolve_timeout(settings: Settings | None) -> float:
    if settings is not None:
        return max(1.0, settings.email_timeout)
    raw = os.environ.get("EMAIL_TIMEOUT", str(DEFAULT_TIMEOUT))
    try:
        return max(1.0, float(raw))
    except ValueError:
        return DEFAULT_TIMEOUT


def _send_via_brevo(
    api_key: str,
    sender: str,
    sender_name: str,
    to_email: str,
    subject: str,
    body_text: str,
    timeout: float,
) -> bool:
    if not sender:
        logger.error("BREVO_API_KEY is set but EMAIL_FROM is missing.")
        return False

    payload = {
        "sender": {"email": sender, "name": sender_name},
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
    if not BREVO_API_URL.startswith("https://"):
        raise ValueError("BREVO_API_URL must use HTTPS")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            status = int(getattr(resp, "status", 0))
            return 200 <= status < 300
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        logger.error("Brevo HTTP %s sending to %s: %s", exc.code, to_email, detail)
        return False
    except Exception as exc:
        logger.error("Failed to send to %s via Brevo: %s", to_email, exc)
        return False


def _send_via_smtp(
    host: str,
    port: int,
    user: str,
    password: str,
    sender: str,
    starttls: bool,
    to_email: str,
    subject: str,
    body_text: str,
    timeout: float,
) -> bool:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(host, port, timeout=timeout) as server:
            if starttls:
                server.starttls()
            if user and password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send to %s via SMTP: %s", to_email, exc)
        return False


def send_email(to_email: str, subject: str, body_text: str, settings: Settings | None = None) -> bool:
    """Send an email via Brevo HTTPS API, SMTP fallback, or log in local dev.

    # shortcut: synchronous stdlib email send — move to background task queue
    # when email volume or latency requires async workers (ponytail)
    """
    timeout = _resolve_timeout(settings)
    api_key = (settings.brevo_api_key if settings else os.environ.get("BREVO_API_KEY", "")).strip()
    email_from = (settings.email_from if settings else os.environ.get("EMAIL_FROM", "")).strip()
    default_name = os.environ.get("EMAIL_FROM_NAME", "Mi Restaurante")
    email_from_name = (settings.email_from_name if settings else default_name).strip()
    smtp_from = (settings.smtp_from if settings else os.environ.get("SMTP_FROM", "")).strip()
    smtp_user = (settings.smtp_user if settings else os.environ.get("SMTP_USER", "")).strip()

    if api_key:
        sender = email_from or smtp_from or smtp_user
        return _send_via_brevo(api_key, sender, email_from_name, to_email, subject, body_text, timeout)

    smtp_host = (settings.smtp_host if settings else os.environ.get("SMTP_HOST", "")).strip()
    if smtp_host:
        smtp_port = settings.smtp_port if settings else int(os.environ.get("SMTP_PORT", "587"))
        smtp_pass = settings.smtp_pass if settings else os.environ.get("SMTP_PASS", "")
        smtp_starttls = settings.smtp_starttls if settings else (os.environ.get("SMTP_STARTTLS", "1") != "0")
        sender = email_from or smtp_from or smtp_user or "noreply@restaurante.local"
        return _send_via_smtp(
            smtp_host,
            smtp_port,
            smtp_user,
            smtp_pass,
            sender,
            smtp_starttls,
            to_email,
            subject,
            body_text,
            timeout,
        )

    # shortcut: no email provider configured in local dev/tests, log message details (ponytail)
    print(f"\n[EMAIL a {to_email}] Asunto: {subject}\n{body_text}\n")
    return False

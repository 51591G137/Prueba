"""Unit tests for backend/core/email.py (Brevo HTTPS API, SMTP fallback, and console mode).

Run from repository root:
    .venv/bin/python tests/test_email.py
"""
import contextlib
import io
import json
import os
import sys
import urllib.error
from unittest.mock import MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.core.email import BREVO_API_URL, send_email  # noqa: E402

passed = 0


def check(label, cond, extra=""):
    global passed
    if not cond:
        print(f"  FAIL: {label} {extra}")
        sys.exit(1)
    passed += 1


def clean_env(**overrides):
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {
            "BREVO_API_KEY",
            "EMAIL_FROM",
            "EMAIL_FROM_NAME",
            "EMAIL_TIMEOUT",
            "SMTP_HOST",
            "SMTP_PORT",
            "SMTP_USER",
            "SMTP_PASS",
            "SMTP_FROM",
            "SMTP_STARTTLS",
        }
    }
    env.update(overrides)
    return env


print("== Email transport tests")

# 1. Console fallback when neither BREVO_API_KEY nor SMTP_HOST is set
buf = io.StringIO()
with patch.dict(os.environ, clean_env(), clear=True), contextlib.redirect_stdout(buf):
    ok = send_email("user@example.com", "Test Subject", "Hello body")
output = buf.getvalue()
check("console fallback returns False", ok is False)
check("console fallback logs email details", "user@example.com" in output and "Test Subject" in output and "Hello body" in output)

# 2. Brevo happy path
captured = {}


def fake_urlopen(req, timeout=None):
    captured["url"] = req.full_url
    captured["method"] = req.get_method()
    captured["headers"] = {k.lower(): v for k, v in req.header_items()}
    captured["body"] = json.loads(req.data.decode("utf-8"))
    captured["timeout"] = timeout
    resp = MagicMock()
    resp.status = 201
    resp.__enter__ = lambda s: s
    resp.__exit__ = lambda s, *args: False
    return resp


with patch.dict(
    os.environ,
    clean_env(BREVO_API_KEY="xkeysib-test-key", EMAIL_FROM="sender@example.com"),
    clear=True,
), patch("urllib.request.urlopen", side_effect=fake_urlopen):
    ok = send_email("dest@example.com", "Reset", "Click link")

check("brevo happy path returns True", ok is True)
check("brevo endpoint URL", captured["url"] == BREVO_API_URL)
check("brevo HTTP method", captured["method"] == "POST")
check("brevo api-key header", captured["headers"].get("api-key") == "xkeysib-test-key")
check("brevo content-type header", captured["headers"].get("content-type") == "application/json")
check(
    "brevo JSON payload",
    captured["body"]
    == {
        "sender": {"email": "sender@example.com", "name": "Mi Restaurante"},
        "to": [{"email": "dest@example.com"}],
        "subject": "Reset",
        "textContent": "Click link",
    },
    captured["body"],
)
check("brevo default timeout is 10.0", captured["timeout"] == 10.0)

# 3. Brevo missing sender does not call urlopen and returns False
with patch.dict(os.environ, clean_env(BREVO_API_KEY="xkeysib-test-key"), clear=True), patch(
    "urllib.request.urlopen"
) as mock_open, contextlib.redirect_stdout(io.StringIO()):
    ok = send_email("dest@example.com", "Reset", "Click link")
check("brevo without sender returns False", ok is False)
check("brevo without sender skips HTTP request", mock_open.call_count == 0)

# 4. Brevo HTTPError and TimeoutError are handled cleanly
http_err = urllib.error.HTTPError(
    BREVO_API_URL, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"invalid key"}')
)
with patch.dict(
    os.environ,
    clean_env(BREVO_API_KEY="xkeysib-bad", EMAIL_FROM="sender@example.com"),
    clear=True,
), patch("urllib.request.urlopen", side_effect=http_err), contextlib.redirect_stdout(io.StringIO()):
    ok = send_email("dest@example.com", "Reset", "Click link")
check("brevo HTTPError returns False without raising", ok is False)

with patch.dict(
    os.environ,
    clean_env(BREVO_API_KEY="xkeysib-test", EMAIL_FROM="sender@example.com"),
    clear=True,
), patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")), contextlib.redirect_stdout(io.StringIO()):
    ok = send_email("dest@example.com", "Reset", "Click link")
check("brevo TimeoutError returns False without raising", ok is False)

# 5. SMTP fallback with timeout
mock_server = MagicMock()
mock_smtp_cls = MagicMock()
mock_smtp_cls.return_value.__enter__ = lambda s: mock_server
mock_smtp_cls.return_value.__exit__ = lambda s, *args: False

with patch.dict(
    os.environ,
    clean_env(SMTP_HOST="smtp.example.com", SMTP_USER="u@example.com", SMTP_PASS="secret"),
    clear=True,
), patch("smtplib.SMTP", mock_smtp_cls):
    ok = send_email("dest@example.com", "SMTP Subject", "SMTP Body")

check("smtp fallback returns True", ok is True)
mock_smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=10.0)
check("smtp starttls called", mock_server.starttls.call_count == 1)
check("smtp login called", mock_server.login.call_count == 1)
check("smtp send_message called", mock_server.send_message.call_count == 1)

# 6. Custom EMAIL_TIMEOUT env var
captured.clear()
with patch.dict(
    os.environ,
    clean_env(BREVO_API_KEY="xkeysib-test-key", EMAIL_FROM="sender@example.com", EMAIL_TIMEOUT="5"),
    clear=True,
), patch("urllib.request.urlopen", side_effect=fake_urlopen):
    ok = send_email("dest@example.com", "Reset", "Click link")
check("custom EMAIL_TIMEOUT=5 passes timeout=5.0", ok is True and captured["timeout"] == 5.0)

print(f"OK: {passed} checks passed")

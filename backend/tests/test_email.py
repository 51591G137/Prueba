"""Unit tests for app/core/email.py (Brevo HTTPS API, SMTP fallback, and console mode)."""

import contextlib
import io
import json
import urllib.error
from email.message import Message
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import Settings
from app.core.email import BREVO_API_URL, send_email


def _clean_settings(**overrides: Any) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        database_url="sqlite://",
        secret_key="test-secret",
        auto_migrate=False,
        **overrides,
    )


def test_email_console_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify console fallback when neither Brevo nor SMTP is configured."""
    for var in ("BREVO_API_KEY", "SMTP_HOST"):
        monkeypatch.delenv(var, raising=False)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ok = send_email("user@example.com", "Test Subject", "Hello body", settings=_clean_settings())
    output = buf.getvalue()
    assert ok is False
    assert "user@example.com" in output and "Test Subject" in output and "Hello body" in output


def test_email_brevo_happy_path_and_error_handling() -> None:
    """Verify Brevo HTTPS payload, missing sender guard, and HTTPError/TimeoutError resilience."""
    captured: dict[str, Any] = {}

    def fake_urlopen(req: Any, timeout: float | None = None) -> MagicMock:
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

    settings = _clean_settings(
        brevo_api_key="xkeysib-test-key",
        email_from="sender@example.com",
        email_timeout=5.0,
    )
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        ok = send_email("dest@example.com", "Reset", "Click link", settings=settings)

    assert ok is True
    assert captured["url"] == BREVO_API_URL
    assert captured["method"] == "POST"
    assert captured["headers"]["api-key"] == "xkeysib-test-key"
    assert captured["timeout"] == 5.0
    assert captured["body"]["to"] == [{"email": "dest@example.com"}]

    # Missing sender skips network call
    no_sender = _clean_settings(brevo_api_key="xkeysib-test-key")
    with patch("urllib.request.urlopen") as mock_open:
        assert send_email("dest@example.com", "Reset", "Body", settings=no_sender) is False
        assert mock_open.call_count == 0

    # HTTPError and TimeoutError return False cleanly
    http_err = urllib.error.HTTPError(
        BREVO_API_URL, 401, "Unauthorized", Message(), io.BytesIO(b'{"message":"invalid key"}')
    )
    with patch("urllib.request.urlopen", side_effect=http_err):
        assert send_email("dest@example.com", "Reset", "Body", settings=settings) is False

    with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
        assert send_email("dest@example.com", "Reset", "Body", settings=settings) is False


def test_email_smtp_fallback() -> None:
    """Verify SMTP fallback with STARTTLS and timeout."""
    mock_server = MagicMock()
    mock_smtp_cls = MagicMock()
    mock_smtp_cls.return_value.__enter__ = lambda s: mock_server
    mock_smtp_cls.return_value.__exit__ = lambda s, *args: False

    settings = _clean_settings(
        smtp_host="smtp.example.com",
        smtp_user="u@example.com",
        smtp_pass="secret",
    )
    with patch("smtplib.SMTP", mock_smtp_cls):
        ok = send_email("dest@example.com", "SMTP Subject", "SMTP Body", settings=settings)

    assert ok is True
    mock_smtp_cls.assert_called_once_with("smtp.example.com", 587, timeout=10.0)
    assert mock_server.starttls.call_count == 1
    assert mock_server.login.call_count == 1
    assert mock_server.send_message.call_count == 1

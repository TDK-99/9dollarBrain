from unittest.mock import patch

import pytest

from src import mailer


@pytest.fixture
def smtp_env(monkeypatch):
    for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_TO"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("SMTP_USER", "me@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    return monkeypatch


def test_missing_credentials_name_the_keys_only(smtp_env):
    smtp_env.delenv("SMTP_PASSWORD")
    with pytest.raises(RuntimeError) as exc_info:
        mailer.smtp_settings()
    assert "SMTP_PASSWORD" in str(exc_info.value)


def test_defaults_target_gmail_and_yourself(smtp_env):
    settings = mailer.smtp_settings()
    assert (settings["host"], settings["port"], settings["to"]) == ("smtp.gmail.com", 465, "me@example.com")


def test_port_465_uses_ssl(smtp_env):
    with patch("smtplib.SMTP_SSL") as smtp_ssl, patch("smtplib.SMTP") as smtp:
        recipient = mailer.send_email("subject", "body")
    smtp_ssl.assert_called_once_with("smtp.gmail.com", 465)
    smtp.assert_not_called()
    server = smtp_ssl.return_value.__enter__.return_value
    server.login.assert_called_once_with("me@example.com", "app-password")
    server.send_message.assert_called_once()
    assert recipient == "me@example.com"


def test_other_ports_use_starttls(smtp_env):
    smtp_env.setenv("SMTP_HOST", "smtp.office365.com")
    smtp_env.setenv("SMTP_PORT", "587")
    smtp_env.setenv("SMTP_TO", "other@example.com")
    with patch("smtplib.SMTP") as smtp:
        recipient = mailer.send_email("subject", "body")
    smtp.assert_called_once_with("smtp.office365.com", 587)
    server = smtp.return_value.__enter__.return_value
    server.starttls.assert_called_once()
    assert recipient == "other@example.com"


def test_message_carries_the_attachment(smtp_env):
    attachment = mailer.Attachment("copy.sqlite", b"data", subtype="vnd.sqlite3")
    with patch("smtplib.SMTP_SSL") as smtp_ssl:
        mailer.send_email("subject", "body", [attachment])
    msg = smtp_ssl.return_value.__enter__.return_value.send_message.call_args.args[0]
    assert msg["To"] == "me@example.com"
    files = [(part.get_filename(), part.get_payload(decode=True)) for part in msg.iter_attachments()]
    assert files == [("copy.sqlite", b"data")]


def test_smtp_errors_are_raised_not_swallowed(smtp_env):
    with patch("smtplib.SMTP_SSL") as smtp_ssl:
        smtp_ssl.return_value.__enter__.return_value.login.side_effect = OSError("refused")
        with pytest.raises(OSError):
            mailer.send_email("subject", "body")

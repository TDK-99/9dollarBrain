import sqlite3
from datetime import datetime
from unittest.mock import patch

import pymysql
import pytest

from scripts import export_sqlite

DATA = {
    "info": [(1, "tech", "Docker", "docker ps", datetime(2026, 11, 28, 14, 0), datetime(2026, 11, 28, 15, 0))],
    "contact": [
        (7, "friend", "Anna", "tel 1", "met at the park", datetime(2026, 11, 28, 14, 0), datetime(2026, 11, 28, 14, 0)),
        (8, "work", "Luca", None, None, datetime(2026, 11, 28, 14, 0), datetime(2026, 11, 28, 14, 0)),
    ],
}


def open_buffer(content: bytes) -> sqlite3.Connection:
    """Open the exported bytes as a SQLite database, like a phone app would."""
    conn = sqlite3.connect(":memory:")
    conn.deserialize(content)
    return conn


def test_build_sqlite_returns_a_queryable_database():
    content = export_sqlite.build_sqlite(DATA)
    assert content.startswith(b"SQLite format 3")

    conn = open_buffer(content)
    assert conn.execute("SELECT title, info, updated_at FROM info").fetchall() == [
        ("Docker", "docker ps", "2026-11-28 15:00:00")
    ]
    assert conn.execute("SELECT name FROM contact WHERE info LIKE '%park%'").fetchall() == [("Anna",)]
    assert conn.execute("SELECT attributes FROM contact WHERE id = 8").fetchone() == (None,)
    conn.close()


def test_build_sqlite_handles_empty_tables():
    conn = open_buffer(export_sqlite.build_sqlite({"info": [], "contact": []}))
    assert conn.execute("SELECT COUNT(*) FROM info").fetchone() == (0,)
    assert conn.execute("SELECT COUNT(*) FROM contact").fetchone() == (0,)
    conn.close()


@pytest.fixture
def run(monkeypatch):
    """Run main() switched on, with SMTP filled in, APP_ENV=DEV and no real .env."""
    monkeypatch.setenv("APP_ENV", "DEV")
    monkeypatch.setenv("ENABLE_OFFLINE_EXPORT", "true")
    monkeypatch.setenv("SMTP_USER", "me@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    def _run():
        with patch.object(export_sqlite, "load_dotenv"):
            export_sqlite.main()

    return _run


@pytest.mark.parametrize("value", [None, "", "false"])
def test_disabled_when_the_flag_is_off(run, monkeypatch, capsys, value):
    if value is None:
        monkeypatch.delenv("ENABLE_OFFLINE_EXPORT")
    else:
        monkeypatch.setenv("ENABLE_OFFLINE_EXPORT", value)
    with patch.object(export_sqlite, "read_source") as read:
        run()
    read.assert_not_called()
    assert capsys.readouterr().out.strip() == "Offline export disabled (ENABLE_OFFLINE_EXPORT is off)"


def test_incomplete_smtp_is_a_warning_before_reading_the_database(run, monkeypatch, capsys):
    monkeypatch.delenv("SMTP_PASSWORD")
    with patch.object(export_sqlite, "read_source") as read:
        run()
    read.assert_not_called()
    out = capsys.readouterr().out.strip()
    assert out == "WARNING: Offline export skipped: Missing environment variable(s): SMTP_PASSWORD"
    assert "app-password" not in out


def test_sends_the_buffer_as_attachment(run, capsys):
    with patch.object(export_sqlite, "read_source", return_value=DATA), patch.object(
        export_sqlite, "send_email", return_value="me@example.com"
    ) as send:
        run()
    attachment = send.call_args.kwargs["attachments"][0]
    assert attachment.filename.startswith("second_brain_DEV_")
    assert attachment.filename.endswith(".sqlite")
    assert attachment.content.startswith(b"SQLite format 3")
    assert "1 info, 2 contact" in send.call_args.kwargs["body"]
    assert "to me@example.com" in capsys.readouterr().out


def test_database_error_hides_the_message(run):
    error = pymysql.err.OperationalError(2003, "secret-host.example")
    with patch.object(export_sqlite, "read_source", side_effect=error):
        with pytest.raises(SystemExit) as exc_info:
            run()
    assert str(exc_info.value) == "Export failed while reading DEV: OperationalError"


def test_email_error_hides_the_message(run):
    with patch.object(export_sqlite, "read_source", return_value=DATA), patch.object(
        export_sqlite, "send_email", side_effect=OSError("auth failed for me@example.com")
    ):
        with pytest.raises(SystemExit) as exc_info:
            run()
    assert str(exc_info.value) == "E-mail failed: OSError"


def test_too_large_export_is_not_sent(run, monkeypatch):
    monkeypatch.setattr(export_sqlite, "MAX_ATTACHMENT_BYTES", 10)
    with patch.object(export_sqlite, "read_source", return_value=DATA), patch.object(
        export_sqlite, "send_email"
    ) as send:
        with pytest.raises(SystemExit):
            run()
    send.assert_not_called()

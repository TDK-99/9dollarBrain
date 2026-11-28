"""Offline copy: export info and contact to SQLite and e-mail it.

Optional: it runs only when ENABLE_OFFLINE_EXPORT=true. When it is off, or the
SMTP settings are incomplete, the script says so and exits without error.
Reads the database selected by APP_ENV (from .env), builds the SQLite database
in memory (no file on disk) and sends it as an attachment through the SMTP
settings in .env (see src/mailer.py). On the phone, open the attachment with any
SQLite app and query it with plain SQL.

Run from the repository root:
    .venv/bin/python scripts/export_sqlite.py
"""

import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from src.db import get_connection  # noqa: E402
from src.mailer import Attachment, send_email, smtp_settings  # noqa: E402
from src.repository import DB_NAME, get_app_env  # noqa: E402
from src.settings import env_flag, warn  # noqa: E402

ENABLE_FLAG = "ENABLE_OFFLINE_EXPORT"

# Gmail rejects attachments above 25 MB; stay below it.
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024

# Columns copied to SQLite, in order; audit_log is not needed offline.
TABLES = {
    "info": ("id", "category", "title", "info", "created_at", "updated_at"),
    "contact": ("id", "category", "name", "attributes", "info", "created_at", "updated_at"),
}

SQLITE_SCHEMA = """
CREATE TABLE info (
    id INTEGER PRIMARY KEY,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    info TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE contact (
    id INTEGER PRIMARY KEY,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    attributes TEXT,
    info TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX idx_info_category ON info (category);
CREATE INDEX idx_contact_category ON contact (category);
"""


def read_source(env: str) -> dict[str, list[tuple]]:
    """Read the rows to export from the online database."""
    data = {}
    conn = get_connection(env, DB_NAME)
    try:
        with conn.cursor() as cur:
            for table, columns in TABLES.items():
                names = ", ".join(f"`{column}`" for column in columns)
                cur.execute(f"SELECT {names} FROM `{table}` ORDER BY id")
                data[table] = list(cur.fetchall())
    finally:
        conn.close()
    return data


def _to_sqlite(value):
    """SQLite has no DATETIME type: store dates as ISO 8601 text (UTC)."""
    return value.isoformat(sep=" ") if isinstance(value, datetime) else value


def build_sqlite(data: dict[str, list[tuple]]) -> bytes:
    """Build the SQLite database in memory and return it as bytes (the buffer)."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(SQLITE_SCHEMA)
        for table, columns in TABLES.items():
            rows = [tuple(_to_sqlite(value) for value in row) for row in data[table]]
            if not rows:
                continue
            placeholders = ", ".join(["?"] * len(columns))
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})", rows
            )
        conn.commit()
        # serialize() returns the whole database as it would be stored in a file.
        return bytes(conn.serialize())
    finally:
        conn.close()


def main() -> None:
    load_dotenv(ROOT / ".env")
    if not env_flag(ENABLE_FLAG):
        print(f"Offline export disabled ({ENABLE_FLAG} is off)")
        return
    try:
        # Check the e-mail settings before touching the database.
        smtp_settings()
    except RuntimeError as exc:
        warn(f"Offline export skipped: {exc}")
        return

    env = get_app_env()
    today = date.today().isoformat()

    try:
        data = read_source(env)
    except Exception as exc:
        # Show only the error type: the message may contain the host.
        sys.exit(f"Export failed while reading {env}: {type(exc).__name__}")
    counts = {table: len(rows) for table, rows in data.items()}

    content = build_sqlite(data)
    if len(content) > MAX_ATTACHMENT_BYTES:
        sys.exit(f"Export is {len(content) // 1024 // 1024} MB, too large to e-mail")

    body = (
        f"Offline copy of second_brain ({env}), {today}.\n"
        f"Rows: {counts['info']} info, {counts['contact']} contact.\n\n"
        "Open the attachment with a SQLite app and query it, e.g.:\n"
        "SELECT title, info FROM info WHERE title LIKE '%docker%';\n"
    )
    try:
        recipient = send_email(
            subject=f"second_brain offline copy {today}",
            body=body,
            attachments=[
                Attachment(f"second_brain_{env}_{today}.sqlite", content, subtype="vnd.sqlite3")
            ],
        )
    except Exception as exc:
        # SMTP errors can echo the login: show only the error type.
        sys.exit(f"E-mail failed: {type(exc).__name__}")
    print(f"Sent {counts} to {recipient}")


if __name__ == "__main__":
    main()

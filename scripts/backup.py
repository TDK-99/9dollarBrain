"""Optional backup: mirror the PROD database onto the BACK database.

BACK becomes an exact copy of PROD (same rows, same ids) in one transaction.
The backup is optional: if the DB_BACK_* variables are not set, the script says
so and exits without error, so projects without a backup instance keep working.
It never fails the run: problems are reported as warnings (a yellow annotation on
GitHub Actions, which sends no failure e-mail), so check the run page now and then.

Run from the repository root:
    .venv/bin/python scripts/backup.py
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from scripts.setup_databases import SCHEMA_FILE, schema_statements, setup  # noqa: E402
from src.db import get_connection  # noqa: E402
from src.repository import DB_NAME  # noqa: E402

SOURCE_ENV, TARGET_ENV = "PROD", "BACK"
# Parents first when inserting, children first when deleting.
TABLES = ("info", "contact", "audit_log")
CREDENTIAL_KEYS = ("HOST", "USER", "PASS")


def warn(message: str) -> None:
    """Report a problem without failing: a GitHub Actions warning or a plain line."""
    prefix = "::warning title=Backup::" if os.getenv("GITHUB_ACTIONS") else "WARNING: "
    print(prefix + message)


def missing_keys(env: str) -> list[str]:
    """Names of the DB_<ENV>_* variables that are not set."""
    keys = [f"DB_{env}_{key}" for key in CREDENTIAL_KEYS]
    return [key for key in keys if not os.getenv(key)]


def read_tables(env: str) -> dict[str, tuple[list[str], list[tuple]]]:
    """Return column names and rows of every table."""
    data = {}
    conn = get_connection(env, DB_NAME)
    try:
        with conn.cursor() as cur:
            for table in TABLES:
                cur.execute(f"SELECT * FROM `{table}` ORDER BY id")
                columns = [column[0] for column in cur.description]
                data[table] = (columns, list(cur.fetchall()))
    finally:
        conn.close()
    return data


def write_tables(env: str, data: dict[str, tuple[list[str], list[tuple]]]) -> None:
    """Replace every table's content in one transaction: all or nothing."""
    conn = get_connection(env, DB_NAME)
    try:
        with conn.cursor() as cur:
            for table in reversed(TABLES):
                cur.execute(f"DELETE FROM `{table}`")
            for table in TABLES:
                columns, rows = data[table]
                if not rows:
                    continue
                names = ", ".join(f"`{column}`" for column in columns)
                placeholders = ", ".join(["%s"] * len(columns))
                cur.executemany(
                    f"INSERT INTO `{table}` ({names}) VALUES ({placeholders})", rows
                )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def count_rows(env: str) -> dict[str, int]:
    conn = get_connection(env, DB_NAME)
    try:
        with conn.cursor() as cur:
            counts = {}
            for table in TABLES:
                cur.execute(f"SELECT COUNT(*) FROM `{table}`")
                counts[table] = cur.fetchone()[0]
    finally:
        conn.close()
    return counts


def main() -> None:
    load_dotenv(ROOT / ".env")

    missing_target = missing_keys(TARGET_ENV)
    if missing_target:
        print(f"Backup disabled: {', '.join(missing_target)} not set.")
        return
    missing_source = missing_keys(SOURCE_ENV)
    if missing_source:
        warn(f"Backup skipped, source is missing: {', '.join(missing_source)}")
        return

    try:
        # Make sure BACK has the database and the tables (no-op when they exist).
        setup(TARGET_ENV, schema_statements(SCHEMA_FILE))
        data = read_tables(SOURCE_ENV)
        write_tables(TARGET_ENV, data)
        source_counts = {table: len(rows) for table, (_, rows) in data.items()}
        target_counts = count_rows(TARGET_ENV)
    except Exception as exc:
        # Show only the error type: the message may contain the host.
        warn(f"Backup failed: {type(exc).__name__}")
        return

    if target_counts != source_counts:
        warn(f"Backup mismatch: {SOURCE_ENV} {source_counts} vs {TARGET_ENV} {target_counts}")
        return
    print(f"Backup OK: {SOURCE_ENV} -> {TARGET_ENV}, rows {target_counts}")


if __name__ == "__main__":
    main()

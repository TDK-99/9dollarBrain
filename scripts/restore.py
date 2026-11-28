"""Manual restore: copy the BACK database back onto PROD.

The reverse of scripts/backup.py, built on the same functions: PROD becomes an
exact copy of BACK (same rows, same ids) in one transaction. It is switched on
by the same ENABLE_BACKUP flag and never runs on a schedule: launch it from the
"Restore" GitHub Action (Run workflow) or locally. If BACK has no info and no
contact rows it stops, so PROD is never emptied by mistake.
Like the backup it never fails the run: problems are reported as warnings.

Run from the repository root:
    .venv/bin/python scripts/restore.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from scripts.backup import (  # noqa: E402
    ENABLE_FLAG,
    count_rows,
    missing_keys,
    read_tables,
    write_tables,
)
from scripts.setup_databases import SCHEMA_FILE, schema_statements, setup  # noqa: E402
from src.settings import env_flag, warn  # noqa: E402

SOURCE_ENV, TARGET_ENV = "BACK", "PROD"
# Tables that must hold data in BACK before PROD is overwritten.
CONTENT_TABLES = ("info", "contact")


def main() -> None:
    load_dotenv(ROOT / ".env")

    if not env_flag(ENABLE_FLAG):
        print(f"Restore disabled ({ENABLE_FLAG} is off)")
        return
    missing = missing_keys(SOURCE_ENV) + missing_keys(TARGET_ENV)
    if missing:
        warn(f"Restore skipped, missing: {', '.join(missing)}")
        return

    try:
        data = read_tables(SOURCE_ENV)
        if not any(data[table][1] for table in CONTENT_TABLES):
            warn(f"Restore skipped: {SOURCE_ENV} has no info or contact rows, {TARGET_ENV} left untouched")
            return
        # Make sure PROD has the database and the tables (no-op when they exist).
        setup(TARGET_ENV, schema_statements(SCHEMA_FILE))
        write_tables(TARGET_ENV, data)
        source_counts = {table: len(rows) for table, (_, rows) in data.items()}
        target_counts = count_rows(TARGET_ENV)
    except Exception as exc:
        # Show only the error type: the message may contain the host.
        warn(f"Restore failed: {type(exc).__name__}")
        return

    if target_counts != source_counts:
        warn(f"Restore mismatch: {SOURCE_ENV} {source_counts} vs {TARGET_ENV} {target_counts}")
        return
    print(f"Restore OK: {SOURCE_ENV} -> {TARGET_ENV}, rows {target_counts}")


if __name__ == "__main__":
    main()

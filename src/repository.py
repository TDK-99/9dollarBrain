"""Database reads and writes, built on the fixed SQL templates in sql/."""

import json
import os
from contextlib import contextmanager
from pathlib import Path

import pymysql

from src.db import ENVIRONMENTS, get_connection
from src.schemas import ContactRecord, InfoRecord

APP_ENV_KEY = "APP_ENV"
DB_NAME = "second_brain"
SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
INSERT_FILE = SQL_DIR / "insert_data.sql"
SELECT_FILE = SQL_DIR / "select_data.sql"
UPDATE_FILE = SQL_DIR / "update_data.sql"
MYSQL_DUPLICATE_ENTRY = 1062


def get_app_env() -> str:
    """Return the environment the app works on, read from APP_ENV (PROD, DEV or BACK).

    There is no default on purpose: a missing value must stop the app instead of
    silently writing to the wrong database.
    """
    env = (os.getenv(APP_ENV_KEY) or "").strip().upper()
    if not env:
        raise RuntimeError(f"Missing environment variable: {APP_ENV_KEY}")
    if env not in ENVIRONMENTS:
        raise RuntimeError(f"{APP_ENV_KEY} must be one of {', '.join(ENVIRONMENTS)}")
    return env


class DuplicateRecordError(Exception):
    """A record with the same category and title/name already exists."""


@contextmanager
def _transaction():
    """Yield a cursor; commit on success, roll back on error, always close.

    pymysql's own `with connection:` closes without committing, so the
    transaction is handled explicitly here.
    """
    conn = get_connection(get_app_env(), DB_NAME)
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        if exc.args and exc.args[0] == MYSQL_DUPLICATE_ENTRY:
            raise DuplicateRecordError(str(exc.args[1]) if len(exc.args) > 1 else "") from exc
        raise
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def load_queries(path: Path) -> dict[str, str]:
    """Split a SQL file into its '-- name: <query>' blocks."""
    queries = {}
    for block in path.read_text(encoding="utf-8").split("-- name:")[1:]:
        name, _, sql = block.partition("\n")
        queries[name.strip()] = sql.strip()
    if not queries:
        raise ValueError(f"No '-- name:' blocks found in {path.name}")
    return queries


def insert_record(
    record: InfoRecord | ContactRecord, original: InfoRecord | ContactRecord
) -> int:
    """Insert the record and its audit row in one transaction; return the new id.

    Args:
        record: Values to store.
        original: Values typed by the user, kept in the audit log.
    """
    table = "contact" if isinstance(record, ContactRecord) else "info"
    queries = load_queries(INSERT_FILE)
    audit_value = json.dumps(
        {"original": original.model_dump(), "saved": record.model_dump()},
        ensure_ascii=False,
    )

    with _transaction() as cur:
        cur.execute(queries[f"insert_{table}"], record.model_dump())
        record_id = cur.lastrowid
        cur.execute(
            queries["insert_audit_log"],
            {"table_name": table, "record_id": record_id, "new_value": audit_value},
        )
    return record_id


def _select(cur, sql: str, params: dict | None = None) -> list[dict]:
    """Run a query and return the rows as dicts keyed by column name."""
    cur.execute(sql, params)
    columns = [column[0] for column in cur.description]
    return [dict(zip(columns, row)) for row in cur.fetchall()]


def fetch_catalog() -> dict[str, list[dict]]:
    """Return id, category and title/name of every info and contact record."""
    queries = load_queries(SELECT_FILE)
    with _transaction() as cur:
        return {
            "info": _select(cur, queries["info_catalog"]),
            "contact": _select(cur, queries["contact_catalog"]),
        }


def fetch_records(info_ids: list[int], contact_ids: list[int]) -> dict[str, list[dict]]:
    """Return the full info and contact records with the given ids."""
    queries = load_queries(SELECT_FILE)
    records = {"info": [], "contact": []}
    if not info_ids and not contact_ids:
        return records

    with _transaction() as cur:
        if info_ids:
            records["info"] = _select(cur, queries["info_by_ids"], {"ids": info_ids})
        if contact_ids:
            records["contact"] = _select(cur, queries["contact_by_ids"], {"ids": contact_ids})
    return records


def _table_of(record: InfoRecord | ContactRecord) -> str:
    return "contact" if isinstance(record, ContactRecord) else "info"


def _current_row(cur, table: str, record_id: int) -> dict:
    """Return the stored row, or raise LookupError if it no longer exists."""
    queries = load_queries(SELECT_FILE)
    rows = _select(cur, queries[f"{table}_by_ids"], {"ids": [record_id]})
    if not rows:
        raise LookupError(f"{table} record {record_id} not found")
    return rows[0]


def update_record(
    record_id: int, record: InfoRecord | ContactRecord, original: InfoRecord | ContactRecord
) -> None:
    """Update the record and log old and new values in one transaction.

    Args:
        record_id: Id of the row to update.
        record: Values to store.
        original: Values typed by the user, kept in the audit log.

    Raises:
        LookupError: The record no longer exists.
    """
    table = _table_of(record)
    queries = load_queries(UPDATE_FILE)
    with _transaction() as cur:
        old_row = _current_row(cur, table, record_id)
        cur.execute(queries[f"update_{table}"], {**record.model_dump(), "id": record_id})
        new_value = {"original": original.model_dump(), "saved": record.model_dump()}
        cur.execute(
            queries["insert_audit_change"],
            {
                "table_name": table,
                "record_id": record_id,
                "action": "edit",
                "old_value": json.dumps(old_row, ensure_ascii=False),
                "new_value": json.dumps(new_value, ensure_ascii=False),
            },
        )


def delete_record(table: str, record_id: int) -> None:
    """Delete the record and log its last values in one transaction.

    Raises:
        LookupError: The record no longer exists.
    """
    if table not in ("info", "contact"):
        raise ValueError(f"Unknown table {table!r}")
    queries = load_queries(UPDATE_FILE)
    with _transaction() as cur:
        old_row = _current_row(cur, table, record_id)
        cur.execute(queries[f"delete_{table}"], {"id": record_id})
        cur.execute(
            queries["insert_audit_change"],
            {
                "table_name": table,
                "record_id": record_id,
                "action": "delete",
                "old_value": json.dumps(old_row, ensure_ascii=False),
                "new_value": None,
            },
        )

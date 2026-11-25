"""Database writes, built on the fixed SQL templates in sql/."""

import json
from pathlib import Path

from src.db import get_connection
from src.schemas import ContactRecord, InfoRecord

DB_ENV = "DEV"
DB_NAME = "second_brain"
INSERT_FILE = Path(__file__).resolve().parent.parent / "sql" / "insert_data.sql"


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

    conn = get_connection(DB_ENV, DB_NAME)
    try:
        # Commits only if both inserts succeed, rolls back otherwise.
        with conn, conn.cursor() as cur:
            cur.execute(queries[f"insert_{table}"], record.model_dump())
            record_id = cur.fetchone()[0]
            cur.execute(
                queries["insert_audit_log"],
                {"table_name": table, "record_id": record_id, "new_value": audit_value},
            )
    finally:
        conn.close()
    return record_id

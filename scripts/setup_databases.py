"""One-time setup: create the second_brain database and its tables on every environment.

Safe to run again: the database and the tables are created only if they do not exist,
existing data is never touched.

Run from the repository root:
    .venv/bin/python scripts/setup_databases.py            # PROD, DEV and BACK
    .venv/bin/python scripts/setup_databases.py DEV        # only the given environments
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from src.db import ENVIRONMENTS, get_connection  # noqa: E402
from src.repository import DB_NAME  # noqa: E402

SCHEMA_FILE = ROOT / "sql" / "schema.sql"


def schema_statements(path: Path) -> list[str]:
    """Split the schema file into single statements (pymysql runs one per call)."""
    text = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
    statements = [sql.strip() for sql in text.split(";") if sql.strip()]
    if not statements:
        raise ValueError(f"No statements found in {path.name}")
    return statements


def setup(env: str, statements: list[str]) -> list[str]:
    """Create the database and tables on one environment; return the tables found."""
    conn = get_connection(env, None)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}`")
        conn.commit()
    finally:
        conn.close()

    conn = get_connection(env, DB_NAME)
    try:
        with conn.cursor() as cur:
            for sql in statements:
                cur.execute(sql)
            cur.execute("SHOW TABLES")
            tables = sorted(row[0] for row in cur.fetchall())
        conn.commit()
    finally:
        conn.close()
    return tables


def main() -> None:
    envs = [env.upper() for env in sys.argv[1:]] or list(ENVIRONMENTS)
    unknown = [env for env in envs if env not in ENVIRONMENTS]
    if unknown:
        sys.exit(f"Unknown environment(s): {', '.join(unknown)}. Use: {', '.join(ENVIRONMENTS)}")

    load_dotenv(ROOT / ".env")
    statements = schema_statements(SCHEMA_FILE)
    failed = False
    for env in envs:
        try:
            tables = setup(env, statements)
            print(f"[OK]   {env}: database {DB_NAME}, tables {tables}")
        except Exception as exc:
            # Show only the error type: the message may contain the host.
            print(f"[FAIL] {env}: {type(exc).__name__}")
            failed = True
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

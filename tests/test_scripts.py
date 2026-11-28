from unittest.mock import MagicMock, patch

import pymysql
import pytest

from scripts import backup, restore, setup_databases

DATA = {
    "info": (["id", "category", "title", "info"], [(1, "tech", "Docker", "ps")]),
    "contact": (["id", "category", "name", "attributes", "info"], []),
    "audit_log": (["id", "action"], [(1, "write"), (2, "edit")]),
}
COUNTS = {"info": 1, "contact": 0, "audit_log": 2}


# --- setup_databases ---------------------------------------------------------------

def test_schema_statements_drops_comments_and_splits(tmp_path):
    schema = tmp_path / "schema.sql"
    schema.write_text("-- comment; with semicolon\nCREATE TABLE a (id INT);\n\nCREATE TABLE b (id INT);\n")
    assert setup_databases.schema_statements(schema) == [
        "CREATE TABLE a (id INT)",
        "CREATE TABLE b (id INT)",
    ]


def test_schema_statements_rejects_an_empty_file(tmp_path):
    schema = tmp_path / "schema.sql"
    schema.write_text("-- nothing here\n")
    with pytest.raises(ValueError):
        setup_databases.schema_statements(schema)


def test_project_schema_is_idempotent():
    statements = setup_databases.schema_statements(setup_databases.SCHEMA_FILE)
    assert len(statements) == 3
    assert all(sql.startswith("CREATE TABLE IF NOT EXISTS") for sql in statements)


# --- backup: optional and never failing ---------------------------------------------------

WARNING = "::warning title=second_brain::"


@pytest.fixture
def credentials(monkeypatch):
    """Backup switched on with every field filled in, as on GitHub Actions."""
    monkeypatch.setenv("ENABLE_BACKUP", "true")
    for env in ("PROD", "BACK"):
        for key in backup.CREDENTIAL_KEYS:
            monkeypatch.setenv(f"DB_{env}_{key}", "x")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with patch.object(backup, "load_dotenv"):
        yield monkeypatch


@pytest.mark.parametrize("value", [None, "", "false", "no"])
def test_backup_is_disabled_when_the_flag_is_off(credentials, capsys, value):
    if value is None:
        credentials.delenv("ENABLE_BACKUP")
    else:
        credentials.setenv("ENABLE_BACKUP", value)
    with patch.object(backup, "setup") as setup:
        backup.main()
    setup.assert_not_called()
    assert capsys.readouterr().out.strip() == "Backup disabled (ENABLE_BACKUP is off)"


def test_missing_fields_are_a_warning(credentials, capsys):
    credentials.delenv("DB_PROD_PASS")
    credentials.delenv("DB_BACK_HOST")
    with patch.object(backup, "setup") as setup:
        backup.main()
    setup.assert_not_called()
    assert capsys.readouterr().out.strip() == f"{WARNING}Backup skipped, missing: DB_PROD_PASS, DB_BACK_HOST"


def test_database_error_is_a_warning_not_a_failure(credentials, capsys):
    with patch.object(backup, "setup", side_effect=pymysql.err.OperationalError(2003, "host.example")):
        backup.main()
    out = capsys.readouterr().out
    assert out.strip() == f"{WARNING}Backup failed: OperationalError"
    assert "host.example" not in out


def test_count_mismatch_is_a_warning(credentials, capsys):
    with patch.object(backup, "setup"), patch.object(backup, "read_tables", return_value=DATA), patch.object(
        backup, "write_tables"
    ), patch.object(backup, "count_rows", return_value={**COUNTS, "info": 0}):
        backup.main()
    assert capsys.readouterr().out.startswith(f"{WARNING}Backup mismatch")


def test_successful_backup(credentials, capsys):
    with patch.object(backup, "setup"), patch.object(backup, "read_tables", return_value=DATA) as read, patch.object(
        backup, "write_tables"
    ) as write, patch.object(backup, "count_rows", return_value=COUNTS):
        backup.main()
    read.assert_called_once_with("PROD")
    write.assert_called_once_with("BACK", DATA)
    assert capsys.readouterr().out.startswith("Backup OK: PROD -> BACK")


# --- backup: the copy itself ---------------------------------------------------------------

def test_write_tables_replaces_everything_in_one_transaction():
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    with patch.object(backup, "get_connection", return_value=conn):
        backup.write_tables("BACK", DATA)

    deletes = [c.args[0] for c in cur.execute.call_args_list]
    assert deletes == ["DELETE FROM `audit_log`", "DELETE FROM `contact`", "DELETE FROM `info`"]
    inserted = {c.args[0].split("`")[1]: c.args[1] for c in cur.executemany.call_args_list}
    assert inserted == {"info": DATA["info"][1], "audit_log": DATA["audit_log"][1]}
    conn.commit.assert_called_once()
    conn.close.assert_called_once()


def test_write_tables_rolls_back_on_error():
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.executemany.side_effect = pymysql.err.OperationalError(2013, "lost")
    with patch.object(backup, "get_connection", return_value=conn):
        with pytest.raises(pymysql.err.OperationalError):
            backup.write_tables("BACK", DATA)
    conn.commit.assert_not_called()
    conn.rollback.assert_called_once()
    conn.close.assert_called_once()


# --- restore: BACK -> PROD, manual only ---------------------------------------------------

@pytest.fixture
def restore_env(credentials):
    """Same switch and credentials as the backup."""
    with patch.object(restore, "load_dotenv"):
        yield credentials


def test_restore_is_disabled_when_the_flag_is_off(restore_env, capsys):
    restore_env.setenv("ENABLE_BACKUP", "false")
    with patch.object(restore, "read_tables") as read:
        restore.main()
    read.assert_not_called()
    assert capsys.readouterr().out.strip() == "Restore disabled (ENABLE_BACKUP is off)"


def test_restore_missing_fields_are_a_warning(restore_env, capsys):
    restore_env.delenv("DB_BACK_PASS")
    with patch.object(restore, "read_tables") as read:
        restore.main()
    read.assert_not_called()
    assert capsys.readouterr().out.strip() == f"{WARNING}Restore skipped, missing: DB_BACK_PASS"


def test_restore_never_empties_prod_from_an_empty_back(restore_env, capsys):
    empty = {"info": (["id"], []), "contact": (["id"], []), "audit_log": (["id"], [(1,)])}
    with patch.object(restore, "read_tables", return_value=empty), patch.object(
        restore, "write_tables"
    ) as write, patch.object(restore, "setup") as setup:
        restore.main()
    write.assert_not_called()
    setup.assert_not_called()
    assert "Restore skipped: BACK has no info or contact rows" in capsys.readouterr().out


def test_restore_error_is_a_warning(restore_env, capsys):
    with patch.object(restore, "read_tables", side_effect=pymysql.err.OperationalError(2003, "host.example")):
        restore.main()
    out = capsys.readouterr().out
    assert out.strip() == f"{WARNING}Restore failed: OperationalError"
    assert "host.example" not in out


def test_restore_mismatch_is_a_warning(restore_env, capsys):
    with patch.object(restore, "setup"), patch.object(restore, "read_tables", return_value=DATA), patch.object(
        restore, "write_tables"
    ), patch.object(restore, "count_rows", return_value={**COUNTS, "contact": 5}):
        restore.main()
    assert capsys.readouterr().out.startswith(f"{WARNING}Restore mismatch")


def test_successful_restore_copies_back_onto_prod(restore_env, capsys):
    with patch.object(restore, "setup") as setup, patch.object(
        restore, "read_tables", return_value=DATA
    ) as read, patch.object(restore, "write_tables") as write, patch.object(
        restore, "count_rows", return_value=COUNTS
    ):
        restore.main()
    read.assert_called_once_with("BACK")
    setup.assert_called_once()
    assert setup.call_args.args[0] == "PROD"
    write.assert_called_once_with("PROD", DATA)
    assert capsys.readouterr().out.startswith("Restore OK: BACK -> PROD")

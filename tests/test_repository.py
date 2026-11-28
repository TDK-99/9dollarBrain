import json
from unittest.mock import MagicMock, patch

import pymysql
import pytest

import src.repository as repository
from src.schemas import ContactRecord, InfoRecord

INFO = InfoRecord(category="tech", title="Docker", info="docker ps")
CONTACT = ContactRecord(category="friend", name="Anna", attributes="tel 1", info="")


class FakeCursor:
    """Records executed SQL and answers SELECTs with queued rows."""

    def __init__(self, select_rows=None, lastrowid=42, fail_on=None):
        self.executed = []
        self.select_rows = list(select_rows or [])
        self.lastrowid = lastrowid
        self.fail_on = fail_on
        self.description = None
        self._rows = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self.fail_on and self.fail_on in sql:
            raise self.fail_exc
        if sql.lstrip().upper().startswith("SELECT"):
            columns, rows = self.select_rows.pop(0) if self.select_rows else ([], [])
            self.description = [(column,) for column in columns]
            self._rows = rows

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def db(monkeypatch):
    """Patch get_connection; yield (connection mock, cursor) for the test to inspect."""
    monkeypatch.setenv("APP_ENV", "DEV")
    cursor = FakeCursor()
    conn = MagicMock()
    conn.cursor.return_value = cursor
    with patch.object(repository, "get_connection", return_value=conn) as get_connection:
        yield conn, cursor, get_connection


# --- APP_ENV ---------------------------------------------------------------

def test_app_env_is_required(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(RuntimeError, match="APP_ENV"):
        repository.get_app_env()


def test_app_env_must_be_known(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(RuntimeError, match="must be one of"):
        repository.get_app_env()


def test_app_env_is_normalised(monkeypatch):
    monkeypatch.setenv("APP_ENV", " prod ")
    assert repository.get_app_env() == "PROD"


# --- SQL files ---------------------------------------------------------------

def test_load_queries_splits_named_blocks(tmp_path):
    sql_file = tmp_path / "q.sql"
    sql_file.write_text("-- header\n-- name: one\nSELECT 1;\n\n-- name: two\nSELECT 2;\n")
    assert repository.load_queries(sql_file) == {"one": "SELECT 1;", "two": "SELECT 2;"}


def test_load_queries_rejects_a_file_without_blocks(tmp_path):
    sql_file = tmp_path / "q.sql"
    sql_file.write_text("SELECT 1;")
    with pytest.raises(ValueError):
        repository.load_queries(sql_file)


@pytest.mark.parametrize(
    ("path", "names"),
    [
        (repository.INSERT_FILE, {"insert_info", "insert_contact", "insert_audit_log"}),
        (repository.SELECT_FILE, {"info_catalog", "contact_catalog", "info_by_ids", "contact_by_ids"}),
        (repository.UPDATE_FILE, {"update_info", "update_contact", "delete_info", "delete_contact", "insert_audit_change"}),
    ],
)
def test_project_sql_files_have_every_query(path, names):
    assert set(repository.load_queries(path)) == names


# --- transactions ---------------------------------------------------------------

def test_insert_commits_record_and_audit_together(db):
    conn, cursor, get_connection = db
    record_id = repository.insert_record(INFO, INFO)

    assert record_id == 42
    get_connection.assert_called_once_with("DEV", repository.DB_NAME)
    assert [sql.split()[2] for sql, _ in cursor.executed] == ["info", "audit_log"]
    audit_params = cursor.executed[1][1]
    assert audit_params["record_id"] == 42
    assert json.loads(audit_params["new_value"])["saved"] == INFO.model_dump()
    conn.commit.assert_called_once()
    conn.rollback.assert_not_called()
    conn.close.assert_called_once()


def test_insert_contact_uses_the_contact_query(db):
    _, cursor, _ = db
    repository.insert_record(CONTACT, CONTACT)
    assert cursor.executed[0][0].startswith("INSERT INTO contact")


def test_failure_rolls_back_and_closes(db):
    conn, cursor, _ = db
    cursor.fail_on, cursor.fail_exc = "audit_log", pymysql.err.OperationalError(2013, "lost")
    with pytest.raises(pymysql.err.OperationalError):
        repository.insert_record(INFO, INFO)
    conn.commit.assert_not_called()
    conn.rollback.assert_called_once()
    conn.close.assert_called_once()


def test_duplicate_becomes_duplicate_record_error(db):
    conn, cursor, _ = db
    cursor.fail_on = "INSERT INTO info"
    cursor.fail_exc = pymysql.err.IntegrityError(1062, "Duplicate entry")
    with pytest.raises(repository.DuplicateRecordError):
        repository.insert_record(INFO, INFO)
    conn.rollback.assert_called_once()


def test_other_integrity_errors_are_not_hidden(db):
    _, cursor, _ = db
    cursor.fail_on = "INSERT INTO info"
    cursor.fail_exc = pymysql.err.IntegrityError(1048, "Column cannot be null")
    with pytest.raises(pymysql.err.IntegrityError):
        repository.insert_record(INFO, INFO)


# --- reads ---------------------------------------------------------------

def test_fetch_catalog_returns_rows_as_dicts(db):
    _, cursor, _ = db
    cursor.select_rows = [
        (["id", "category", "title", "info"], [(1, "tech", "Docker", "docker ps")]),
        (["id", "category", "name", "attributes", "info"], []),
    ]
    catalog = repository.fetch_catalog()
    assert catalog == {
        "info": [{"id": 1, "category": "tech", "title": "Docker", "info": "docker ps"}],
        "contact": [],
    }


def test_fetch_records_with_no_ids_skips_the_database(db):
    _, _, get_connection = db
    assert repository.fetch_records([], []) == {"info": [], "contact": []}
    get_connection.assert_not_called()


def test_fetch_records_only_queries_the_needed_table(db):
    _, cursor, _ = db
    cursor.select_rows = [(["id", "category", "name", "attributes", "info"], [(7, "friend", "Anna", "", "")])]
    records = repository.fetch_records([], [7])
    assert records["info"] == []
    assert records["contact"][0]["name"] == "Anna"
    assert len(cursor.executed) == 1
    assert cursor.executed[0][1] == {"ids": [7]}


# --- update and delete ---------------------------------------------------------------

def test_update_logs_old_and_new_values(db):
    conn, cursor, _ = db
    cursor.select_rows = [(["id", "category", "title", "info"], [(5, "tech", "Docker", "old")])]
    repository.update_record(5, INFO, INFO)

    update_sql, update_params = cursor.executed[1]
    assert update_sql.startswith("UPDATE info")
    assert update_params["id"] == 5
    audit = cursor.executed[2][1]
    assert audit["action"] == "edit"
    assert json.loads(audit["old_value"])["info"] == "old"
    assert json.loads(audit["new_value"])["saved"]["info"] == "docker ps"
    conn.commit.assert_called_once()


def test_update_of_a_missing_record_raises_lookup_error(db):
    conn, cursor, _ = db
    cursor.select_rows = [(["id", "category", "title", "info"], [])]
    with pytest.raises(LookupError):
        repository.update_record(5, INFO, INFO)
    assert len(cursor.executed) == 1
    conn.rollback.assert_called_once()


def test_delete_logs_the_last_values(db):
    conn, cursor, _ = db
    cursor.select_rows = [(["id", "category", "name", "attributes", "info"], [(7, "friend", "Anna", "tel 1", "")])]
    repository.delete_record("contact", 7)

    assert cursor.executed[1][0].startswith("DELETE FROM contact")
    audit = cursor.executed[2][1]
    assert audit["action"] == "delete"
    assert audit["new_value"] is None
    assert json.loads(audit["old_value"])["name"] == "Anna"
    conn.commit.assert_called_once()


def test_delete_rejects_an_unknown_table(db):
    _, _, get_connection = db
    with pytest.raises(ValueError):
        repository.delete_record("users", 1)
    get_connection.assert_not_called()

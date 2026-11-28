from unittest.mock import patch

import certifi
import pytest

import src.db as db


@pytest.fixture
def dev_credentials(monkeypatch):
    monkeypatch.setenv("DB_DEV_HOST", "dev.example.com")
    monkeypatch.setenv("DB_DEV_USER", "dev_user")
    monkeypatch.setenv("DB_DEV_PASS", "s3cret-value")


def test_unknown_environment_is_rejected_before_connecting():
    with patch("src.db.pymysql.connect") as connect:
        with pytest.raises(ValueError, match="Unknown environment"):
            db.get_connection("staging", "second_brain")
    connect.assert_not_called()


def test_missing_variable_names_the_key_only(monkeypatch, dev_credentials):
    monkeypatch.delenv("DB_DEV_PASS")
    with patch("src.db.pymysql.connect") as connect:
        with pytest.raises(RuntimeError) as exc_info:
            db.get_connection("DEV", "second_brain")
    assert "DB_DEV_PASS" in str(exc_info.value)
    connect.assert_not_called()


def test_connection_parameters(dev_credentials):
    with patch("src.db.pymysql.connect") as connect:
        db.get_connection("dev", "second_brain")

    kwargs = connect.call_args.kwargs
    assert kwargs["host"] == "dev.example.com"
    assert kwargs["user"] == "dev_user"
    assert kwargs["port"] == 4000
    assert kwargs["database"] == "second_brain"
    assert kwargs["ssl"] == {"ca": certifi.where()}
    assert kwargs["ssl_verify_cert"] is True
    assert kwargs["ssl_verify_identity"] is True
    assert kwargs["init_command"] == "SET time_zone = '+00:00'"


def test_success_message_never_prints_secrets(dev_credentials, capsys):
    with patch("src.db.pymysql.connect"):
        db.get_connection("DEV", "second_brain")

    printed = capsys.readouterr().out
    assert printed.strip() == "Connected to DEV (db=second_brain)"
    assert "s3cret-value" not in printed
    assert "dev.example.com" not in printed

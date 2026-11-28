import pytest

from src.settings import env_flag, warn


@pytest.mark.parametrize("value", ["true", "TRUE", "True", "1", "yes", "on", " true "])
def test_flag_is_on(monkeypatch, value):
    monkeypatch.setenv("SOME_FLAG", value)
    assert env_flag("SOME_FLAG") is True


@pytest.mark.parametrize("value", ["false", "0", "no", "off", "", "maybe"])
def test_flag_is_off(monkeypatch, value):
    monkeypatch.setenv("SOME_FLAG", value)
    assert env_flag("SOME_FLAG") is False


def test_missing_flag_is_off(monkeypatch):
    monkeypatch.delenv("SOME_FLAG", raising=False)
    assert env_flag("SOME_FLAG") is False


def test_warn_on_github_is_an_annotation(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    warn("something")
    assert capsys.readouterr().out == "::warning title=second_brain::something\n"


def test_warn_outside_github_is_a_plain_line(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    warn("something")
    assert capsys.readouterr().out == "WARNING: something\n"

from types import SimpleNamespace
from unittest.mock import patch

import pytest

import src.ai_agent as ai_agent
from src.schemas import UserIntent


@pytest.fixture(autouse=True)
def clear_client_cache():
    ai_agent.get_client.cache_clear()
    yield
    ai_agent.get_client.cache_clear()


def test_get_client_fails_clearly_without_api_key(monkeypatch):
    monkeypatch.delenv(ai_agent.GEMINI_KEY_ENV, raising=False)

    with pytest.raises(RuntimeError, match=ai_agent.GEMINI_KEY_ENV):
        ai_agent.get_client()


@patch("src.ai_agent.get_client")
@patch("src.ai_agent.generate_content_resilient")
def test_router_returns_parsed_intent_with_chat_retries(mock_generate, mock_client):
    expected = UserIntent(category="write", message="new record")
    mock_generate.return_value = SimpleNamespace(parsed=expected)

    result = ai_agent.router_agent("Remember my car insurance expires in March")

    assert result == expected
    kwargs = mock_generate.call_args.kwargs
    assert kwargs["max_retries"] == ai_agent.CHAT_MAX_RETRIES
    assert kwargs["config"].response_schema is UserIntent


@patch("src.ai_agent.get_client")
@patch("src.ai_agent.generate_content_resilient")
def test_router_raises_when_output_is_not_parsable(mock_generate, mock_client):
    mock_generate.return_value = SimpleNamespace(parsed=None)

    with pytest.raises(ValueError):
        ai_agent.router_agent("???")

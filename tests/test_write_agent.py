from types import SimpleNamespace
from unittest.mock import patch

import pytest
from google.genai import errors

import src.ai_agent as ai_agent
from src.schemas import ContactRecord, InfoRecord

INFO = InfoRecord(category="tech", title="Docker basics", info="docker ps lists 3 containers")
CONTACT = ContactRecord(category="friend", name="Marco Rossi", attributes="tel 333 1234567", info="")


def run_write_agent(record, *, parsed=None, side_effect=None):
    """Call write_agent with Gemini mocked; return (stored record, reason, mock)."""
    response = SimpleNamespace(parsed=parsed)
    with patch.object(ai_agent, "get_client"), patch.object(
        ai_agent, "generate_content_resilient", return_value=response, side_effect=side_effect
    ) as generate:
        stored, reason = ai_agent.write_agent(record)
    return stored, reason, generate


def test_accepts_a_typo_fix():
    improved = INFO.model_copy(update={"title": "Docker Basics"})
    stored, reason, _ = run_write_agent(INFO, parsed=improved)
    assert stored == improved
    assert reason is None


def test_asks_for_the_same_schema_as_the_record():
    _, _, generate = run_write_agent(CONTACT, parsed=CONTACT)
    config = generate.call_args.kwargs["config"]
    assert config.response_schema is ContactRecord
    assert generate.call_args.kwargs["max_retries"] == ai_agent.CHAT_MAX_RETRIES


@pytest.mark.parametrize(
    ("record", "changes", "reason"),
    [
        (INFO, {"category": "other"}, "category changed"),
        (CONTACT, {"name": "Marco Russo"}, "contact name changed"),
        (INFO, {"info": "docker ps lists 4 containers"}, "numbers changed in info"),
        (CONTACT, {"info": "a friend"}, "info was filled or emptied"),
        (CONTACT, {"attributes": ""}, "attributes was filled or emptied"),
        (INFO, {"info": "docker ps lists 3 containers " + "x" * 40}, "length of info changed too much"),
    ],
)
def test_rejects_changes_outside_the_guardrails(record, changes, reason):
    stored, got_reason, _ = run_write_agent(record, parsed=record.model_copy(update=changes))
    assert stored == record
    assert got_reason == reason


def test_keeps_the_original_when_output_is_not_parsable():
    stored, reason, _ = run_write_agent(INFO, parsed=None)
    assert stored == INFO
    assert reason == "no parsable AI output"


def test_keeps_the_original_when_gemini_fails():
    error = errors.APIError(503, {"error": {"message": "overloaded"}})
    stored, reason, _ = run_write_agent(INFO, side_effect=error)
    assert stored == INFO
    assert reason == "Gemini error 503"

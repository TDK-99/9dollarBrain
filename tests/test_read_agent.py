from types import SimpleNamespace
from unittest.mock import patch

import pytest

import src.ai_agent as ai_agent
from src.schemas import RecordSelection

CATALOG = {
    "info": [
        {"id": 1, "category": "tech", "title": "Docker", "info": "docker ps\nlists containers"},
        {"id": 2, "category": "economy", "title": "Interest", "info": "compound"},
    ],
    "contact": [
        {"id": 7, "category": "friend", "name": "Anna", "attributes": "tel 1", "info": "met at the park"},
        {"id": 8, "category": "work", "name": "Luca", "attributes": None, "info": ""},
    ],
}


def run_read_agent(catalog, info_ids=(), contact_ids=()):
    """Call read_agent with Gemini mocked; return (selection, mock)."""
    response = SimpleNamespace(
        parsed=RecordSelection(info_ids=list(info_ids), contact_ids=list(contact_ids))
    )
    with patch.object(ai_agent, "get_client"), patch.object(
        ai_agent, "generate_content_resilient", return_value=response
    ) as generate:
        selection = ai_agent.read_agent("question", catalog)
    return selection, generate


def test_empty_catalog_does_not_call_gemini():
    selection, generate = run_read_agent({"info": [], "contact": []}, info_ids=[1])
    generate.assert_not_called()
    assert selection == RecordSelection(info_ids=[], contact_ids=[])


def test_returns_the_selected_ids():
    selection, _ = run_read_agent(CATALOG, info_ids=[1], contact_ids=[7])
    assert selection == RecordSelection(info_ids=[1], contact_ids=[7])


def test_drops_invented_and_duplicate_ids():
    selection, _ = run_read_agent(CATALOG, info_ids=[1, 1, 99], contact_ids=[7, 2])
    assert selection == RecordSelection(info_ids=[1], contact_ids=[7])


def test_caps_the_total_at_max_selected():
    catalog = {
        "info": [{"id": i, "category": "tech", "title": f"t{i}", "info": ""} for i in range(1, 9)],
        "contact": [
            {"id": i, "category": "friend", "name": f"n{i}", "attributes": "", "info": ""}
            for i in range(1, 6)
        ],
    }
    selection, _ = run_read_agent(catalog, info_ids=range(1, 9), contact_ids=range(1, 6))
    assert len(selection.info_ids) + len(selection.contact_ids) == ai_agent.MAX_SELECTED
    assert selection.info_ids == list(range(1, 9))
    assert selection.contact_ids == [1, 2]


def test_catalog_lines_include_title_and_content():
    _, generate = run_read_agent(CATALOG)
    contents = generate.call_args.kwargs["contents"]
    assert "info:1 | tech | Docker | docker ps lists containers" in contents
    assert "contact:7 | friend | Anna | tel 1 | met at the park" in contents
    assert "contact:8 | work | Luca | " in contents


def test_raises_when_output_is_not_parsable():
    with patch.object(ai_agent, "get_client"), patch.object(
        ai_agent, "generate_content_resilient", return_value=SimpleNamespace(parsed=None)
    ):
        with pytest.raises(ValueError):
            ai_agent.read_agent("question", CATALOG)


def test_catalog_text_is_truncated():
    text = ai_agent._catalog_text("x" * 400)
    assert text == "x" * ai_agent.CATALOG_TEXT_LIMIT + "..."


def test_catalog_text_skips_empty_values_and_flattens_newlines():
    assert ai_agent._catalog_text(None, "a\n  b", "") == "a b"

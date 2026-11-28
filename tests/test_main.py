from contextlib import nullcontext
from unittest.mock import patch

import pymysql
import pytest
from google.genai import errors

import main
from src.repository import DuplicateRecordError
from src.schemas import ContactRecord, InfoRecord, RecordSelection, UserIntent

INFO_ROW = {"id": 1, "category": "tech", "title": "Docker", "info": "docker ps"}
CONTACT_ROW = {"id": 7, "category": "friend", "name": "Anna", "attributes": "tel 1", "info": ""}
RECORDS = {"info": [INFO_ROW], "contact": [CONTACT_ROW]}


@pytest.fixture
def no_ai():
    """write_agent returns the record unchanged, without calling Gemini."""
    with patch("main.write_agent", side_effect=lambda record: (record, None)) as agent:
        yield agent


def route(category, **patches):
    """Run handle_message with the router mocked; return its outputs."""
    intent = UserIntent(category=category, message="why")
    with patch("main.router_agent", return_value=intent):
        with patch.multiple("main", **patches) if patches else nullcontext():
            return main.handle_message("message", [])


# --- chat routing and tabs ---------------------------------------------------------------

def test_blank_message_does_nothing():
    with patch("main.router_agent") as router:
        outputs = main.handle_message("   ", [])
    router.assert_not_called()
    assert outputs[0] == [] and outputs[1] == ""
    assert len(outputs) == 7


def test_info_answers_in_the_chat():
    history, box, tab, *_ = route("info", answer_question=lambda q: "the answer")
    assert history[-1] == {"role": "assistant", "content": "the answer"}
    assert box == ""
    assert tab["selected"] == main.CHAT_TAB


def test_write_opens_the_new_tab():
    history, _, tab, *_ = route("write")
    assert tab["selected"] == main.NEW_TAB
    assert "New" in history[-1]["content"]


def test_edit_with_results_opens_the_edit_tab():
    _, _, tab, form, hint, candidates, choice = route(
        "edit", search_records=lambda q: (RECORDS, None)
    )
    assert tab["selected"] == main.EDIT_TAB
    assert form["visible"] is True and hint["visible"] is False
    assert set(candidates) == {"info:1", "contact:7"}
    assert choice["value"] == "info:1"


def test_edit_without_results_stays_on_the_chat():
    history, _, tab, form, hint, candidates, _ = route(
        "edit", search_records=lambda q: (None, "No stored record matches your question.")
    )
    assert tab["selected"] == main.CHAT_TAB
    assert form["visible"] is False and hint["visible"] is True
    assert candidates == {}
    assert history[-1]["content"] == "No stored record matches your question."


def test_quick_buttons_open_the_new_tab_with_the_table():
    tab, table = main.open_new_form(main.CONTACT_TABLE)
    assert tab["selected"] == main.NEW_TAB
    assert table["value"] == main.CONTACT_TABLE


# --- search ---------------------------------------------------------------

def test_search_with_empty_database():
    with patch("main.fetch_catalog", return_value={"info": [], "contact": []}):
        assert main.answer_question("q") == "Nothing is stored yet."


def test_search_formats_the_stored_records():
    with patch("main.fetch_catalog", return_value=RECORDS), patch(
        "main.read_agent", return_value=RecordSelection(info_ids=[1], contact_ids=[7])
    ), patch("main.fetch_records", return_value=RECORDS):
        answer = main.answer_question("q")
    assert "**Docker** · `tech`\n\ndocker ps" in answer
    assert "**Anna** · `friend`\n\ntel 1" in answer


def test_search_reports_a_database_error():
    with patch("main.fetch_catalog", side_effect=pymysql.err.OperationalError(2003, "x")):
        assert "database error (OperationalError)" in main.answer_question("q")


def test_search_reports_an_ai_error():
    error = errors.APIError(503, {"error": {"message": "x"}})
    with patch("main.fetch_catalog", return_value=RECORDS), patch("main.read_agent", side_effect=error):
        assert "AI error (APIError)" in main.answer_question("q")


def test_search_without_matches():
    with patch("main.fetch_catalog", return_value=RECORDS), patch(
        "main.read_agent", return_value=RecordSelection(info_ids=[], contact_ids=[])
    ), patch("main.fetch_records", return_value={"info": [], "contact": []}):
        assert main.answer_question("q") == "No stored record matches your question."


# --- write form ---------------------------------------------------------------

@pytest.mark.parametrize(
    ("args", "missing"),
    [
        (("info", None, "", "", ""), "Category, Title, Info"),
        (("info", "tech", "  ", "", "x"), "Title"),
        (("contact", "friend", "", "", ""), "Name"),
    ],
)
def test_required_fields(args, missing):
    record, error = main.build_record(*args)
    assert record is None
    assert error == f"Missing fields: {missing}"


def test_build_record_trims_and_picks_the_table():
    info, _ = main.build_record("info", " tech ", " Docker ", "ignored", " ps ")
    contact, _ = main.build_record("contact", "friend", "Anna", None, None)
    assert info == InfoRecord(category="tech", title="Docker", info="ps")
    assert contact == ContactRecord(category="friend", name="Anna", attributes="", info="")


def test_switch_table_changes_labels_and_categories():
    categories, title, attributes = main.switch_table(main.CONTACT_TABLE)
    assert categories["choices"] == main.CONTACT_CATEGORIES
    assert title["label"] == "Name"
    assert attributes["visible"] is True


def test_save_clears_the_form(no_ai):
    with patch("main.insert_record", return_value=3):
        status, category, title, attributes, info = main.submit_form("info", "tech", "Docker", "", "ps")
    assert status.startswith("**Saved** in `info` (id 3)")
    assert category["value"] is None
    assert title["value"] == attributes["value"] == info["value"] == ""


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (DuplicateRecordError(), "already exists"),
        (pymysql.err.OperationalError(2003, "x"), "database error (OperationalError)"),
    ],
)
def test_failed_save_keeps_the_fields(no_ai, error, message):
    with patch("main.insert_record", side_effect=error):
        status, *fields = main.submit_form("info", "tech", "Docker", "", "ps")
    assert message in status
    assert all("value" not in field for field in fields)


# --- edit form ---------------------------------------------------------------

CANDIDATES = main.edit_candidates(RECORDS)


def test_candidates_have_labels():
    assert CANDIDATES["info:1"]["label"] == "info · Docker (tech)"
    assert CANDIDATES["contact:7"]["label"] == "contact · Anna (friend)"


def test_load_edit_record_fills_the_fields():
    table, category, title, attributes, info, confirm, status = main.load_edit_record(
        "contact:7", CANDIDATES
    )
    assert table["value"] == "contact"
    assert category["value"] == "friend" and category["choices"] == main.CONTACT_CATEGORIES
    assert title["label"] == "Name" and title["value"] == "Anna"
    assert attributes["visible"] is True and attributes["value"] == "tel 1"
    assert confirm["visible"] is False


def test_update_reports_in_chat_and_goes_back(no_ai):
    with patch("main.update_record") as update:
        history, form, hint, status, confirm, tab = main.update_form(
            "info:1", CANDIDATES, "tech", "Docker", "", "docker ps -a", []
        )
    assert update.call_args.args[0] == 1
    assert history[-1]["content"].startswith("**Updated**")
    assert form["visible"] is False and tab["selected"] == main.CHAT_TAB


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (DuplicateRecordError(), "already exists"),
        (LookupError(), "no longer exists"),
        (pymysql.err.OperationalError(2003, "x"), "database error"),
    ],
)
def test_failed_update_keeps_the_form(no_ai, error, message):
    with patch("main.update_record", side_effect=error):
        history, form, hint, status, confirm, tab = main.update_form(
            "info:1", CANDIDATES, "tech", "Docker", "", "x", []
        )
    assert message in status
    assert history == []
    assert "visible" not in form and "selected" not in tab


def test_update_without_a_record():
    assert main.update_form(None, {}, "tech", "t", "", "i", [])[3] == "Pick a record first."


def test_delete_asks_for_confirmation_first():
    with patch("main.delete_record") as delete:
        status, confirm = main.ask_delete("info:1", CANDIDATES)
    delete.assert_not_called()
    assert "Confirm delete" in status
    assert confirm["visible"] is True


def test_confirm_delete_removes_and_goes_back():
    with patch("main.delete_record") as delete:
        history, form, hint, status, confirm, tab = main.confirm_delete("contact:7", CANDIDATES, [])
    delete.assert_called_once_with("contact", 7)
    assert history[-1]["content"] == "**Deleted** `contact · Anna (friend)`."
    assert tab["selected"] == main.CHAT_TAB


def test_confirm_delete_of_a_missing_record():
    with patch("main.delete_record", side_effect=LookupError()):
        status = main.confirm_delete("info:1", CANDIDATES, [])[3]
    assert "no longer exists" in status

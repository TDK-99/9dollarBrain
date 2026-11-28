import pytest
from pydantic import ValidationError

from src.schemas import (
    CONTACT_CATEGORIES,
    INFO_CATEGORIES,
    ContactRecord,
    InfoRecord,
    RecordSelection,
    UserIntent,
)


@pytest.mark.parametrize("category", ["info", "write", "edit"])
def test_router_accepts_the_three_categories(category):
    assert UserIntent(category=category, message="why").category == category


@pytest.mark.parametrize("category", ["off_topic", "not_capable", "delete", ""])
def test_router_rejects_other_categories(category):
    with pytest.raises(ValidationError):
        UserIntent(category=category, message="why")


def test_category_lists_match_the_fixed_values():
    assert INFO_CATEGORIES == [
        "tech", "science", "economy", "society", "culture",
        "language", "lifestyle", "personal", "other",
    ]
    assert CONTACT_CATEGORIES == ["family", "friend", "work", "service", "other"]


@pytest.mark.parametrize("category", INFO_CATEGORIES)
def test_info_record_accepts_every_info_category(category):
    assert InfoRecord(category=category, title="t", info="i").category == category


def test_info_record_rejects_a_contact_category():
    with pytest.raises(ValidationError):
        InfoRecord(category="family", title="t", info="i")


@pytest.mark.parametrize("category", CONTACT_CATEGORIES)
def test_contact_record_accepts_every_contact_category(category):
    record = ContactRecord(category=category, name="n", attributes="", info="")
    assert record.category == category


def test_contact_record_rejects_an_info_category():
    with pytest.raises(ValidationError):
        ContactRecord(category="tech", name="n", attributes="", info="")


def test_record_selection_holds_two_id_lists():
    selection = RecordSelection(info_ids=[1, 2], contact_ids=[])
    assert selection.info_ids == [1, 2]
    assert selection.contact_ids == []

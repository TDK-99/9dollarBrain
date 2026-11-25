"""Pydantic schemas used as structured LLM outputs (Gemini response_schema)."""

from typing import Literal, get_args

from pydantic import BaseModel, Field


# Router agent output: decides which sub-agent handles the user message.
class UserIntent(BaseModel):
    category: Literal["info", "write", "edit"] = Field(
        description=(
            "info: l'utente chiede informazioni salvate; "
            "write: l'utente vuole salvare un nuovo record; "
            "edit: l'utente vuole modificare o cancellare un record esistente"
        )
    )
    message: str = Field(description="Short explanation of the classification")


# Fixed categories: single source for the form, the validation and the LLM schema.
InfoCategory = Literal[
    "tech", "science", "economy", "society", "culture",
    "language", "lifestyle", "personal", "other",
]
ContactCategory = Literal["family", "friend", "work", "service", "other"]

INFO_CATEGORIES = list(get_args(InfoCategory))
CONTACT_CATEGORIES = list(get_args(ContactCategory))


# Record of the info table, before and after the AI clean-up.
class InfoRecord(BaseModel):
    category: InfoCategory
    title: str
    info: str


# Read agent output: ids picked from the catalog shown to the LLM.
class RecordSelection(BaseModel):
    info_ids: list[int] = Field(description="Ids of the relevant info records, empty if none")
    contact_ids: list[int] = Field(description="Ids of the relevant contacts, empty if none")


# Record of the contact table; attributes and info may be empty strings.
class ContactRecord(BaseModel):
    category: ContactCategory
    name: str
    attributes: str
    info: str

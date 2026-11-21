"""Pydantic schemas used as structured LLM outputs (Gemini response_schema)."""

from typing import Literal

from pydantic import BaseModel, Field


# Router agent output: decides which sub-agent handles the user message.
class UserIntent(BaseModel):
    category: Literal["info", "write", "edit", "off_topic", "not_capable"] = Field(
        description=(
            "info: the user wants to retrieve information; "
            "write: the user wants to store a new record; "
            "edit: the user wants to modify an existing record; "
            "off_topic: unrelated to the second brain; "
            "not_capable: a request the tool cannot perform"
        )
    )
    message: str = Field(description="Short explanation of the classification")

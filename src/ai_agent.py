"""AI agents for second_brain, built on the Gemini SDK (google-genai).

Flow: router_agent classifies the user message into a UserIntent; main.py then
dispatches it to the matching sub-agent (info / write / edit).
Reference implementations: RALyzer (agent structure), SnapplAI (Gemini calls).
"""

import os
from functools import lru_cache

from google import genai
from google.genai import types

from src.llm import generate_content_resilient
from src.schemas import UserIntent

# Keep retries low: this runs inside an interactive chat, not a batch job.
CHAT_MAX_RETRIES = 2
GEMINI_KEY_ENV = "LLM_GEMINI"

ROUTER_PROMPT = """
You are the router of a personal "second brain". It stores the user's own data
in two domains, both fully readable and editable through you:
- INFO: notes and facts, organised as category : title : info.
- CRM: records about people, companies and contacts, organised as
  category : attributes : info.
Requests to read, add or change INFO or CRM data are never not_capable.

Classify the user's message into exactly one category:

- info: the user wants to retrieve or ask about stored information.
  Example: "What do I know about my car insurance?"
- write: the user wants to save new information.
  Example: "Remember that my car insurance expires on 2027-03-01"
- edit: the user wants to change information that is already stored.
  Example: "Change the car insurance expiry to 2027-04-01"
  Example: "Update Marco's phone number in the CRM"
- off_topic: the message is unrelated to the user's stored information.
  Example: "Who won the last World Cup?"
- not_capable: a request the tool cannot perform (it can only read, write
  and edit the user's information).
  Example: "Send this to my email", "Export everything to PDF"

Return only the requested JSON: "category" and a short "message" explaining
the classification.
"""


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    """Create the Gemini client on first use (not at import time)."""
    api_key = os.getenv(GEMINI_KEY_ENV)
    if not api_key:
        raise RuntimeError(f"Missing environment variable: {GEMINI_KEY_ENV}")
    return genai.Client(api_key=api_key)


def router_agent(message: str) -> UserIntent:
    """Classify the user message into info / write / edit / off_topic / not_capable.

    Args:
        message: Raw user message from the chat.

    Returns:
        The parsed UserIntent (Gemini structured output).
    """
    response = generate_content_resilient(
        get_client(),
        contents=message,
        config=types.GenerateContentConfig(
            system_instruction=ROUTER_PROMPT,
            temperature=0,
            response_mime_type="application/json",
            response_schema=UserIntent,
        ),
        max_retries=CHAT_MAX_RETRIES,
    )
    intent = response.parsed
    if intent is None:
        raise ValueError("Router returned no parsable UserIntent")
    return intent

"""AI agents for second_brain, built on the Gemini SDK (google-genai).

Flow: router_agent classifies the user message into a UserIntent; main.py then
dispatches it to the matching sub-agent (info / write / edit).
Reference implementations: RALyzer (agent structure), SnapplAI (Gemini calls).
"""

from src.schemas import UserIntent

# Keep retries low: this runs inside an interactive chat, not a batch job.
CHAT_MAX_RETRIES = 2


def router_agent(message: str) -> UserIntent:
    """Classify the user message into info / write / edit / off_topic / not_capable.

    Args:
        message: Raw user message from the chat.

    Returns:
        The parsed UserIntent (Gemini structured output).
    """
    # TODO(human): create the Gemini client lazily (key from .env), write the
    # system prompt, call src.llm.generate_content_resilient with
    # response_schema=UserIntent and max_retries=CHAT_MAX_RETRIES,
    # and return response.parsed.
    raise NotImplementedError("router_agent is not implemented yet")

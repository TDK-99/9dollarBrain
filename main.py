"""second_brain chat entry point (Gradio).

Run: .venv/bin/python main.py  → open the local URL printed in the terminal.
"""

import gradio as gr
from dotenv import load_dotenv

from src.ai_agent import router_agent


def chat(message: str, history: list) -> str:
    """Route the message and show the detected category (debug step).

    Later the category will dispatch to the info / write / edit sub-agents.
    """
    intent = router_agent(message)
    print(f"[router] category={intent.category}")
    return f"**Category:** {intent.category}\n\n{intent.message}"


app = gr.ChatInterface(
    fn=chat,
    title="second_brain",
    examples=[
        "Find me the info about my car insurance",
        "Save that my car insurance expires on 2027-03-01",
        "Change the car insurance expiry to 2027-04-01",
    ],
)

if __name__ == "__main__":
    load_dotenv()
    app.launch()

"""second_brain chat entry point (Gradio).

Run: .venv/bin/python main.py  → open the local URL printed in the terminal.
"""

import gradio as gr
from dotenv import load_dotenv

from src.ai_agent import router_agent

INFO_TABLE = "info"
CONTACT_TABLE = "contact"


def handle_message(message: str, history: list):
    """Route the message; show the write form only for the write category.

    Returns the updated history, the cleared textbox and the form visibility.
    """
    if not message.strip():
        return history, "", gr.update()

    intent = router_agent(message)
    print(f"[router] category={intent.category}")
    is_write = intent.category == "write"
    reply = f"**Category:** {intent.category}\n\n{intent.message}"
    if is_write:
        reply += "\n\nFill in the form below."

    history = history + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": reply},
    ]
    return history, "", gr.update(visible=is_write)


def switch_table(table: str):
    """Adapt the form fields to the selected table."""
    is_contact = table == CONTACT_TABLE
    return (
        gr.update(label="Name" if is_contact else "Title"),
        gr.update(visible=is_contact),
    )


def submit_form(table: str, category: str, title: str, attributes: str, info: str) -> str:
    """Validate the form. Nothing is stored yet: the insert is not implemented."""
    category, title, attributes, info = (
        (value or "").strip() for value in (category, title, attributes, info)
    )
    required = {
        "Category": category,
        "Name" if table == CONTACT_TABLE else "Title": title,
    }
    if table == INFO_TABLE:
        required["Info"] = info

    missing = [label for label, value in required.items() if not value]
    if missing:
        return f"Missing fields: {', '.join(missing)}"

    return f"Form is valid for `{table}`. **Not saved yet**: the insert is not implemented."


with gr.Blocks(title="second_brain") as app:
    gr.Markdown("# second_brain")
    chatbot = gr.Chatbot()
    message_box = gr.Textbox(show_label=False, placeholder="Write a message...")
    gr.Examples(
        examples=[
            "Find me the info about my car insurance",
            "Save that my car insurance expires on 2027-03-01",
            "Change the car insurance expiry to 2027-04-01",
        ],
        inputs=message_box,
    )

    with gr.Group(visible=False) as write_form:
        table_choice = gr.Radio([INFO_TABLE, CONTACT_TABLE], value=INFO_TABLE, label="Table")
        category_box = gr.Textbox(label="Category")
        title_box = gr.Textbox(label="Title")
        attributes_box = gr.Textbox(label="Attributes", visible=False)
        info_box = gr.Textbox(label="Info", lines=4)
        save_button = gr.Button("Save", variant="primary")
        form_status = gr.Markdown()

    message_box.submit(
        handle_message,
        inputs=[message_box, chatbot],
        outputs=[chatbot, message_box, write_form],
    )
    table_choice.change(
        switch_table,
        inputs=table_choice,
        outputs=[title_box, attributes_box],
    )
    save_button.click(
        submit_form,
        inputs=[table_choice, category_box, title_box, attributes_box, info_box],
        outputs=form_status,
    )

if __name__ == "__main__":
    load_dotenv()
    app.launch()

"""second_brain chat entry point (Gradio).

Run: .venv/bin/python main.py  → open the local URL printed in the terminal.
"""

import gradio as gr
import psycopg2
from dotenv import load_dotenv

from src.ai_agent import router_agent, write_agent
from src.repository import insert_record
from src.schemas import CONTACT_CATEGORIES, INFO_CATEGORIES, ContactRecord, InfoRecord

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
        gr.update(choices=CONTACT_CATEGORIES if is_contact else INFO_CATEGORIES, value=None),
        gr.update(label="Name" if is_contact else "Title"),
        gr.update(visible=is_contact),
    )


def submit_form(table: str, category: str, title: str, attributes: str, info: str) -> str:
    """Validate the form, let the AI clean the record up, then insert it."""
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

    if table == CONTACT_TABLE:
        original = ContactRecord(category=category, name=title, attributes=attributes, info=info)
    else:
        original = InfoRecord(category=category, title=title, info=info)

    record, kept_reason = write_agent(original)
    try:
        record_id = insert_record(record, original)
    except psycopg2.errors.UniqueViolation:
        return "**Not saved**: a record with this category and title/name already exists."
    except psycopg2.Error as exc:
        # The message may contain the host: show only the error type.
        return f"**Not saved**: database error ({type(exc).__name__})."

    saved = "\n".join(f"- {field}: {value}" for field, value in record.model_dump().items())
    note = f"AI changes discarded: {kept_reason}." if kept_reason else "Cleaned up by AI."
    return f"**Saved** in `{table}` (id {record_id}). {note}\n\n{saved}"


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
        category_box = gr.Dropdown(INFO_CATEGORIES, value=None, label="Category")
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
        outputs=[category_box, title_box, attributes_box],
    )
    save_button.click(
        submit_form,
        inputs=[table_choice, category_box, title_box, attributes_box, info_box],
        outputs=form_status,
    )

if __name__ == "__main__":
    load_dotenv()
    app.launch()

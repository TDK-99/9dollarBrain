"""second_brain chat entry point (Gradio).

Run: .venv/bin/python main.py  → open the local URL printed in the terminal.
"""

import gradio as gr
import psycopg2
from dotenv import load_dotenv
from google.genai import errors

from src.ai_agent import read_agent, router_agent, write_agent
from src.repository import fetch_catalog, fetch_records, insert_record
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
    elif intent.category == "info":
        reply = answer_question(message)

    history = history + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": reply},
    ]
    return history, "", gr.update(visible=is_write)


def format_records(records: dict[str, list[dict]]) -> str:
    """Render the stored records as Markdown, exactly as they are in the database."""
    blocks = [
        f"**{row['title']}** · `{row['category']}`\n\n{row['info']}" for row in records["info"]
    ]
    for row in records["contact"]:
        details = "\n\n".join(value for value in (row["attributes"], row["info"]) if value)
        blocks.append(f"**{row['name']}** · `{row['category']}`\n\n{details}".rstrip())
    return "\n\n---\n\n".join(blocks)


def search_records(question: str) -> tuple[dict[str, list[dict]] | None, str | None]:
    """Find the stored records relevant to the question.

    Returns:
        The records, or None and a message explaining why nothing was returned.
    """
    try:
        catalog = fetch_catalog()
    except psycopg2.Error as exc:
        return None, f"**Search failed**: database error ({type(exc).__name__})."
    if not catalog["info"] and not catalog["contact"]:
        return None, "Nothing is stored yet."

    try:
        selection = read_agent(question, catalog)
    except (errors.APIError, ValueError) as exc:
        return None, f"**Search failed**: AI error ({type(exc).__name__})."

    try:
        records = fetch_records(selection.info_ids, selection.contact_ids)
    except psycopg2.Error as exc:
        return None, f"**Search failed**: database error ({type(exc).__name__})."
    if not records["info"] and not records["contact"]:
        return None, "No stored record matches your question."
    return records, None


def answer_question(question: str) -> str:
    """Find the stored records that answer the question and return them as Markdown."""
    records, message = search_records(question)
    if records is None:
        return message
    return format_records(records)


def switch_table(table: str):
    """Adapt the form fields to the selected table."""
    is_contact = table == CONTACT_TABLE
    return (
        gr.update(choices=CONTACT_CATEGORIES if is_contact else INFO_CATEGORIES, value=None),
        gr.update(label="Name" if is_contact else "Title"),
        gr.update(visible=is_contact),
    )


def _form_result(status: str, saved: bool) -> tuple:
    """Status message plus updates for category, title, attributes and info.

    The fields are cleared only after a successful save, so a failed save keeps
    what the user typed.
    """
    # One update object per field: Gradio consumes each object when applying it.
    if saved:
        fields = [gr.update(value=None)] + [gr.update(value="") for _ in range(3)]
    else:
        fields = [gr.update() for _ in range(4)]
    return (status, *fields)


def build_record(
    table: str, category: str, title: str, attributes: str, info: str
) -> tuple[InfoRecord | ContactRecord | None, str | None]:
    """Trim and validate the form fields.

    Returns:
        The record, or None and the message listing the missing fields.
    """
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
        return None, f"Missing fields: {', '.join(missing)}"

    if table == CONTACT_TABLE:
        return ContactRecord(category=category, name=title, attributes=attributes, info=info), None
    return InfoRecord(category=category, title=title, info=info), None


def submit_form(table: str, category: str, title: str, attributes: str, info: str) -> tuple:
    """Validate the form, let the AI clean the record up, then insert it."""
    original, error = build_record(table, category, title, attributes, info)
    if original is None:
        return _form_result(error, saved=False)

    record, kept_reason = write_agent(original)
    try:
        record_id = insert_record(record, original)
    except psycopg2.errors.UniqueViolation:
        return _form_result(
            "**Not saved**: a record with this category and title/name already exists.",
            saved=False,
        )
    except psycopg2.Error as exc:
        # The message may contain the host: show only the error type.
        return _form_result(f"**Not saved**: database error ({type(exc).__name__}).", saved=False)

    saved = "\n".join(f"- {field}: {value}" for field, value in record.model_dump().items())
    note = f"AI changes discarded: {kept_reason}." if kept_reason else "Cleaned up by AI."
    return _form_result(f"**Saved** in `{table}` (id {record_id}). {note}\n\n{saved}", saved=True)


with gr.Blocks(title="second_brain") as app:
    gr.Markdown("# second_brain")
    chatbot = gr.Chatbot()
    message_box = gr.Textbox(show_label=False, placeholder="Write a message...")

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
        outputs=[form_status, category_box, title_box, attributes_box, info_box],
    )

if __name__ == "__main__":
    load_dotenv()
    app.launch()

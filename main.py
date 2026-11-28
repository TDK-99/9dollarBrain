"""second_brain chat entry point (Gradio).

Run: .venv/bin/python main.py  → open the local URL printed in the terminal.
"""

import gradio as gr
import pymysql
from dotenv import load_dotenv
from google.genai import errors

from src.ai_agent import read_agent, router_agent, write_agent
from src.repository import (
    DuplicateRecordError,
    delete_record,
    get_app_env,
    fetch_catalog,
    fetch_records,
    insert_record,
    update_record,
)
from src.schemas import CONTACT_CATEGORIES, INFO_CATEGORIES, ContactRecord, InfoRecord

INFO_TABLE = "info"
CONTACT_TABLE = "contact"

# Tab ids: the chat switches to the right tab on its own.
CHAT_TAB, NEW_TAB, EDIT_TAB = "chat", "new", "edit"

THEME = gr.themes.Soft(primary_hue="emerald", secondary_hue="teal", neutral_hue="slate")
# Always dark, whatever the phone or browser setting.
FORCE_DARK_JS = "() => { document.body.classList.add('dark'); }"
# Bigger touch targets and a chat that fits a phone screen.
CSS = """
button { min-height: 44px; }
.gradio-container { max-width: 900px !important; margin: 0 auto; }
#chatbot { height: 60vh !important; }
"""


def handle_message(message: str, history: list):
    """Route the message: answer info questions, open the New or the Edit tab.

    Returns the updated history, the cleared textbox, the selected tab, the edit
    form and hint visibility, the edit candidates and the record selector update.
    """
    if not message.strip():
        return (history, "") + tuple(gr.update() for _ in range(5))

    intent = router_agent(message)
    print(f"[router] category={intent.category}")
    candidates = {}
    tab = CHAT_TAB
    if intent.category == "write":
        reply = f"{intent.message}\n\nOpened the **New** tab: fill in the form."
        tab = NEW_TAB
    elif intent.category == "edit":
        records, reply = search_records(message)
        if records is not None:
            candidates = edit_candidates(records)
            reply = f"Found {len(candidates)} record(s): pick one in the **Edit** tab."
            tab = EDIT_TAB
    else:
        reply = answer_question(message)

    history = history + [
        {"role": "user", "content": message},
        {"role": "assistant", "content": reply},
    ]
    choices = [(item["label"], key) for key, item in candidates.items()]
    return (
        history,
        "",
        gr.update(selected=tab),
        gr.update(visible=bool(candidates)),
        gr.update(visible=not candidates),
        candidates,
        gr.update(choices=choices, value=choices[0][1] if choices else None),
    )


def open_new_form(table: str) -> tuple:
    """Quick buttons: jump to the New tab with the table already chosen."""
    return gr.update(selected=NEW_TAB), gr.update(value=table)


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
    except pymysql.MySQLError as exc:
        return None, f"**Search failed**: database error ({type(exc).__name__})."
    if not catalog["info"] and not catalog["contact"]:
        return None, "Nothing is stored yet."

    try:
        selection = read_agent(question, catalog)
    except (errors.APIError, ValueError) as exc:
        return None, f"**Search failed**: AI error ({type(exc).__name__})."

    try:
        records = fetch_records(selection.info_ids, selection.contact_ids)
    except pymysql.MySQLError as exc:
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
    except DuplicateRecordError:
        return _form_result(
            "**Not saved**: a record with this category and title/name already exists.",
            saved=False,
        )
    except pymysql.MySQLError as exc:
        # The message may contain the host: show only the error type.
        return _form_result(f"**Not saved**: database error ({type(exc).__name__}).", saved=False)

    saved = "\n".join(f"- {field}: {value}" for field, value in record.model_dump().items())
    note = f"AI changes discarded: {kept_reason}." if kept_reason else "Cleaned up by AI."
    return _form_result(f"**Saved** in `{table}` (id {record_id}). {note}\n\n{saved}", saved=True)



def edit_candidates(records: dict[str, list[dict]]) -> dict[str, dict]:
    """Key every found record as '<table>:<id>' with its row and a menu label."""
    candidates = {}
    for table, title_field in ((INFO_TABLE, "title"), (CONTACT_TABLE, "name")):
        for row in records[table]:
            candidates[f"{table}:{row['id']}"] = {
                "table": table,
                "row": row,
                "label": f"{table} · {row[title_field]} ({row['category']})",
            }
    return candidates


def load_edit_record(key: str | None, candidates: dict) -> tuple:
    """Fill the edit form with the selected record."""
    item = candidates.get(key) if key else None
    if item is None:
        return tuple(gr.update() for _ in range(5)) + (gr.update(visible=False), "")
    row, is_contact = item["row"], item["table"] == CONTACT_TABLE
    return (
        gr.update(value=item["table"]),
        gr.update(
            choices=CONTACT_CATEGORIES if is_contact else INFO_CATEGORIES, value=row["category"]
        ),
        gr.update(
            label="Name" if is_contact else "Title",
            value=row["name"] if is_contact else row["title"],
        ),
        gr.update(visible=is_contact, value=row.get("attributes") or ""),
        gr.update(value=row["info"] or ""),
        gr.update(visible=False),
        "",
    )


def _edit_done(history: list, message: str) -> tuple:
    """Report the result in the chat, close the edit form and go back to the chat."""
    history = history + [{"role": "assistant", "content": message}]
    return (
        history,
        gr.update(visible=False),
        gr.update(visible=True),
        "",
        gr.update(visible=False),
        gr.update(selected=CHAT_TAB),
    )


def _edit_error(history: list, message: str) -> tuple:
    """Keep the form open with the fields as typed and show the error."""
    return history, gr.update(), gr.update(), message, gr.update(visible=False), gr.update()


def update_form(
    key: str | None,
    candidates: dict,
    category: str,
    title: str,
    attributes: str,
    info: str,
    history: list,
) -> tuple:
    """Validate the edit form, let the AI clean it up, then update the record."""
    item = candidates.get(key) if key else None
    if item is None:
        return _edit_error(history, "Pick a record first.")
    table = item["table"]
    original, error = build_record(table, category, title, attributes, info)
    if original is None:
        return _edit_error(history, error)

    record, kept_reason = write_agent(original)
    try:
        update_record(item["row"]["id"], record, original)
    except DuplicateRecordError:
        return _edit_error(
            history, "**Not updated**: a record with this category and title/name already exists."
        )
    except LookupError:
        return _edit_error(history, "**Not updated**: the record no longer exists.")
    except pymysql.MySQLError as exc:
        return _edit_error(history, f"**Not updated**: database error ({type(exc).__name__}).")

    saved = "\n".join(f"- {field}: {value}" for field, value in record.model_dump().items())
    note = f"AI changes discarded: {kept_reason}." if kept_reason else "Cleaned up by AI."
    return _edit_done(history, f"**Updated** `{item['label']}`. {note}\n\n{saved}")


def ask_delete(key: str | None, candidates: dict) -> tuple:
    """First click on Delete: ask for confirmation, delete nothing yet."""
    item = candidates.get(key) if key else None
    if item is None:
        return "Pick a record first.", gr.update(visible=False)
    return (
        f"Delete `{item['label']}`? Press **Confirm delete** to proceed.",
        gr.update(visible=True),
    )


def confirm_delete(key: str | None, candidates: dict, history: list) -> tuple:
    """Second click: delete the record."""
    item = candidates.get(key) if key else None
    if item is None:
        return _edit_error(history, "Pick a record first.")
    try:
        delete_record(item["table"], item["row"]["id"])
    except LookupError:
        return _edit_error(history, "**Not deleted**: the record no longer exists.")
    except pymysql.MySQLError as exc:
        return _edit_error(history, f"**Not deleted**: database error ({type(exc).__name__}).")
    return _edit_done(history, f"**Deleted** `{item['label']}`.")


with gr.Blocks(title="second_brain") as app:
    gr.Markdown("## 🧠 second_brain")
    candidates_state = gr.State({})

    with gr.Tabs(selected=CHAT_TAB) as tabs:
        with gr.Tab("Chat", id=CHAT_TAB):
            chatbot = gr.Chatbot(elem_id="chatbot", show_label=False)
            with gr.Row(equal_height=True):
                message_box = gr.Textbox(
                    show_label=False,
                    placeholder="Ask, save or edit...",
                    container=False,
                    scale=4,
                )
                send_button = gr.Button("Send", variant="primary", scale=1, min_width=80)
            with gr.Row():
                new_note_button = gr.Button("➕ New note", variant="secondary")
                new_contact_button = gr.Button("👤 New contact", variant="secondary")

        with gr.Tab("New", id=NEW_TAB):
            table_choice = gr.Radio([INFO_TABLE, CONTACT_TABLE], value=INFO_TABLE, label="Table")
            category_box = gr.Dropdown(INFO_CATEGORIES, value=None, label="Category")
            title_box = gr.Textbox(label="Title")
            attributes_box = gr.Textbox(label="Attributes", visible=False)
            info_box = gr.Textbox(label="Info", lines=4)
            save_button = gr.Button("Save", variant="primary")
            form_status = gr.Markdown()

        with gr.Tab("Edit", id=EDIT_TAB):
            edit_hint = gr.Markdown(
                "Ask in the chat what to change, e.g. *change Giulia's phone* "
                "or *delete the note about Docker*."
            )
            with gr.Group(visible=False) as edit_form:
                edit_record_choice = gr.Dropdown(choices=[], value=None, label="Record")
                edit_table = gr.Textbox(label="Table", interactive=False)
                edit_category = gr.Dropdown(INFO_CATEGORIES, value=None, label="Category")
                edit_title = gr.Textbox(label="Title")
                edit_attributes = gr.Textbox(label="Attributes", visible=False)
                edit_info = gr.Textbox(label="Info", lines=4)
                with gr.Row():
                    update_button = gr.Button("Update", variant="primary")
                    delete_button = gr.Button("Delete", variant="stop")
                confirm_delete_button = gr.Button(
                    "Confirm delete", variant="stop", visible=False
                )
                edit_status = gr.Markdown()

    edit_fields = [edit_table, edit_category, edit_title, edit_attributes, edit_info]
    edit_result = [chatbot, edit_form, edit_hint, edit_status, confirm_delete_button, tabs]

    # Enter in the textbox and the Send button do the same thing.
    for trigger in (message_box.submit, send_button.click):
        trigger(
            handle_message,
            inputs=[message_box, chatbot],
            outputs=[
                chatbot, message_box, tabs, edit_form, edit_hint,
                candidates_state, edit_record_choice,
            ],
        ).then(
            load_edit_record,
            inputs=[edit_record_choice, candidates_state],
            outputs=[*edit_fields, confirm_delete_button, edit_status],
        )
    new_note_button.click(
        lambda: open_new_form(INFO_TABLE), outputs=[tabs, table_choice]
    )
    new_contact_button.click(
        lambda: open_new_form(CONTACT_TABLE), outputs=[tabs, table_choice]
    )
    edit_record_choice.input(
        load_edit_record,
        inputs=[edit_record_choice, candidates_state],
        outputs=[*edit_fields, confirm_delete_button, edit_status],
    )
    update_button.click(
        update_form,
        inputs=[
            edit_record_choice, candidates_state, edit_category, edit_title,
            edit_attributes, edit_info, chatbot,
        ],
        outputs=edit_result,
    )
    delete_button.click(
        ask_delete,
        inputs=[edit_record_choice, candidates_state],
        outputs=[edit_status, confirm_delete_button],
    )
    confirm_delete_button.click(
        confirm_delete,
        inputs=[edit_record_choice, candidates_state, chatbot],
        outputs=edit_result,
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
    # Fail at startup, not at the first message, if APP_ENV is missing or wrong.
    print(f"Using database environment: {get_app_env()}")
    app.launch(theme=THEME, css=CSS, js=FORCE_DARK_JS)

# second_brain — Architecture

> Describes the system as it is built today. Decisions still open are listed in
> [Open questions](#9-open-questions).

## 1. Goal
A personal knowledge base ("second brain"). The user saves, searches, edits and
deletes knowledge notes and contacts through a chat. Gemini understands each
message; the data lives in TiDB Cloud. The information also stays available
offline, through a SQLite copy sent by e-mail. The project is meant to become a
public template, so every optional part can be switched off.

## 2. Diagram

```mermaid
flowchart TD
    USER["User<br/>(browser, desktop or phone)"] --> APP["Gradio app (main.py)<br/>on Hugging Face Space"]
    APP -- message --> ROUTER["router_agent<br/>info / write / edit"]
    ROUTER --> GEMINI["Gemini API<br/>(structured output)"]

    APP -- info / edit --> SEARCH["read_agent<br/>picks ids from the catalog"]
    SEARCH --> GEMINI
    APP -- save / update --> WRITE["write_agent<br/>clean-up within guardrails"]
    WRITE --> GEMINI

    APP --> REPO["repository.py<br/>fixed SQL templates (sql/)"]
    REPO --> PROD[("TiDB PROD<br/>info, contact, audit_log")]

    subgraph GHA["GitHub Actions (optional)"]
        BACKUP["backup.yml<br/>nightly + manual"]
        RESTORE["restore.yml<br/>manual only"]
        OFFLINE["offline_export.yml<br/>nightly, by frequency"]
    end
    BACKUP -- PROD to BACK --> BACK[("TiDB BACK")]
    RESTORE -- BACK to PROD --> PROD
    OFFLINE -- reads --> PROD
    OFFLINE -- SQLite attachment --> MAIL["E-mail (SMTP)"]
```

DEV is a third TiDB instance used only for local development (`APP_ENV=DEV`).

## 3. Components

| Component | Role | Where |
|---|---|---|
| Chat UI | Tabs Chat / New / Edit, dark theme, mobile-friendly | `main.py` (Gradio) |
| Router | Classifies a message as `info`, `write` or `edit` | `src/ai_agent.py` → `router_agent` |
| Read agent | Picks the relevant record ids from the catalog | `src/ai_agent.py` → `read_agent` |
| Write agent | Fixes typos in a record within guardrails | `src/ai_agent.py` → `write_agent` |
| Gemini calls | Retries and model fallback on 429/500/503 | `src/llm.py` |
| Schemas | Pydantic models, fixed categories | `src/schemas.py` |
| Repository | Reads and writes through fixed SQL, one transaction per change | `src/repository.py`, `sql/*.sql` |
| DB connection | TiDB MySQL over verified TLS, sessions in UTC | `src/db.py` |
| Feature flags | `env_flag`, warnings that never fail a run | `src/settings.py` |
| Mailer | Provider-agnostic SMTP with attachments | `src/mailer.py` |
| Setup | Creates database and tables (idempotent) | `scripts/setup_databases.py` |
| Backup / restore / offline export | Optional maintenance jobs | `scripts/*.py`, `.github/workflows/*.yml` |
| Databases | TiDB Cloud Starter, MySQL-compatible | PROD, DEV, BACK instances |
| Hosting | Gradio app on a private Hugging Face Space (CPU basic, needs PRO) | `README.md` front matter, `deploy.yml` |

## 4. Flows

### 4.1 Routing
Every chat message goes to `router_agent`, which returns `info`, `write` or
`edit` (Gemini structured output; any other value fails validation). Messages
that fit none of these go to `info` and simply find nothing.

### 4.2 Info (search)
1. `fetch_catalog` reads id, category, title or name and content of every record.
2. `read_agent` sends the question and the catalog (content cut to 300 characters
   per line) to Gemini, which returns **only ids**.
3. The code drops ids not in the catalog and duplicates, keeping at most 10.
4. `fetch_records` reads those records and the chat shows them **exactly as
   stored**: the LLM never rewrites the answer.

### 4.3 Write (save)
1. The router opens the **New** tab (or a quick button does, without Gemini).
2. The form validates required fields and the fixed category.
3. `write_agent` may fix typos, capitalisation and spacing. Guardrails discard
   its version if it changes numbers, the category, a contact name, fills or
   empties a field, or changes a field's length too much; then the typed text is
   saved.
4. `insert_record` writes the record and its `audit_log` row in one transaction.
   A duplicate category + title/name is rejected.

### 4.4 Edit and delete
1. The router opens the **Edit** tab with the records found by the same search.
2. **Update** goes through the same validation and guardrails, then
   `update_record` stores the change and logs old and new values.
3. **Delete** asks for confirmation; `delete_record` removes the row and logs
   its last values.

## 5. Data model

| Table | Columns | Notes |
|---|---|---|
| `info` | id, category, title, info, created_at, updated_at | Unique (category, title) |
| `contact` | id, category, name, attributes, info, created_at, updated_at | Unique (category, name) |
| `audit_log` | id, table_name, record_id, action, old_value, new_value, changed_at | One row per write, edit, delete; values as JSON |

- Fixed categories (`src/schemas.py`):
  `info` → tech, science, economy, society, culture, language, lifestyle, personal, other;
  `contact` → family, friend, work, service, other.
- Times are stored in UTC. CHECK constraints are documentation only: TiDB
  ignores them, so allowed values are enforced in code.
- The schema is in `sql/schema.sql` (`CREATE TABLE IF NOT EXISTS`).

## 6. Environments and configuration
- `APP_ENV` (PROD, DEV, BACK) picks the database; no default, the app stops if
  it is missing. Locally it comes from `.env` (see `example_env`); on the Space
  and in GitHub Actions from their secrets.
- Optional features are off unless switched on:
  - `ENABLE_BACKUP` → backup and restore, with `DB_BACK_*`;
  - `ENABLE_OFFLINE_EXPORT` → offline export, with `SMTP_*` and
    `OFFLINE_EXPORT_FREQUENCY` (day, 3day, weekly).
- Optional jobs never fail a run: problems are reported as warnings.

## 7. Backup, restore and offline copy
- **Backup** (`scripts/backup.py`, `backup.yml`): every night at 02:00 UTC and on
  demand, mirrors PROD onto BACK (same rows and ids, one transaction).
- **Restore** (`scripts/restore.py`, `restore.yml`): manual only, copies BACK
  onto PROD; stops if BACK has no info or contact rows. It goes back at most to
  the last backup.
- **Offline copy** (`scripts/export_sqlite.py`, `offline_export.yml`): builds a
  SQLite database of `info` and `contact` in memory and e-mails it; the job wakes
  every night at 03:00 UTC and sends according to `OFFLINE_EXPORT_FREQUENCY`, or
  right away with "Run workflow". On the phone it is opened with any SQLite app.

## 8. CI and deploy
- `ci.yml` runs `pytest` on every push and pull request; no tests collected is a
  failure. Tests mock the database and Gemini, so they need no secrets.
- `deploy.yml` runs after CI passes on `main` and pushes the tested commit to the
  Hugging Face Space (`HF_TOKEN`, `HF_SPACE` in the `production` environment).
- Workflow: development on `dev`, release by merging into `main`.

## 9. Open questions
- **Migrations:** schema changes are applied by hand; decide on a script that
  applies numbered migrations in order and records which ran on each environment.
- **Logging:** replace `print` with `logging` (levels, timestamps) once the
  Space and Action logs grow.
- **Large catalogs:** the whole catalog goes to Gemini on every search; above a
  few hundred records, filter by category first.
- **Restore safety:** restore has no confirmation and no copy of PROD before it
  overwrites it; revisit if it is ever started by mistake.

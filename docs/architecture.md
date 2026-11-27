# second_brain — Architecture

> Source: whiteboard sketch (2026-11-21). This document records decisions already made; anything undecided is listed under [Open questions](#9-open-questions).

## 1. Goal
A personal "second brain": the user stores, edits and retrieves information through a chat interface backed by an LLM (Gemini), with data persisted in TiDB. The information must stay available **even without internet**, through a read-only offline copy on the phone.

## 2. Diagram

```mermaid
flowchart TD
    EXT[EXT HOST] --> WEB["WEB<br/>(web + mobile)"]
    IAM[(DB IAM)] --> USER["USER (AUTH)"]
    WEB --> USER
    USER -- input --> CHAT[CHAT]
    GEMINI["Gemini API<br/>(generates responses)"] --> CHAT

    CHAT <--> READ[READ]
    CHAT <--> WRITE[WRITE]
    CHAT <--> EDIT[EDIT]
    AGENT[AGENT CHECK] --> EDIT

    READ <--> DB[(DB — TiDB primary)]
    WRITE <--> DB
    EDIT <--> DB

    DB --> AUDIT[AUDIT LOG]
    DB --> CRM["CRM<br/>category : attributes : info"]
    DB --> INFO["INFO<br/>category : title : info"]

    DB -- backup script --> BACKUP[(TiDB backup machine)]
    BACKUP -. periodic export .-> PHONE[("Phone — SQLite<br/>(offline, SQL only, no LLM)")]
    WEB -. no internet .-> PHONE
```

> CI is not drawn as a runtime component: it covers the whole backend/infrastructure codebase (see §8).

## 3. Components

| Component | Role | Technology |
|---|---|---|
| WEB | User interface, web and mobile | TBD |
| EXT HOST | External hosting of the web app | TBD |
| DB IAM | Identities and permissions | TBD |
| USER (AUTH) | Authenticated user session | TBD |
| CHAT | Central hub: turns user input into read/write/edit operations | TBD |
| Gemini API | Generates chat responses | Google Gemini |
| READ / WRITE / EDIT | Data operations triggered by the chat | — |
| AGENT CHECK | Validates edits before they are applied | LLM agent (TBD) |
| DB | Main data store | TiDB Cloud Starter, MySQL-compatible (PROD; DEV for development) |
| AUDIT LOG | Records every change to the DB | TBD |
| CRM / INFO | Data domains (see §5) | TiDB tables |
| Backup machine | Holds backups pushed by a script | Third TiDB instance (BACK), MySQL-compatible |
| Offline copy | Read-only copy on the phone | SQLite |
| CI | Guards changes to all backend/infrastructure code | GitHub (Actions) |

## 4. Flows

### 4.1 Authentication
WEB → USER (AUTH), with identities checked against DB IAM. Only an authenticated user can send input to the chat.

### 4.2 Chat → data
1. The user sends input to CHAT.
2. CHAT, with Gemini generating the response, decides on a READ, WRITE or EDIT operation.
3. The operation runs against the DB and the result goes back to the chat.

### 4.3 Edit validation
EDIT operations are checked by AGENT CHECK before they reach the DB.

### 4.4 Audit
Every change in the DB is recorded in the AUDIT LOG.

## 5. Data model

| Domain | Shape | Notes |
|---|---|---|
| CRM | `category : attributes : info` | Draft / example schema |
| INFO | `category : title : info` | `title` is used for indexing and to save tokens |

**Token strategy (INFO):** the LLM first gets only `category : title`. It picks the relevant entries, and only then is the full `info` loaded. This keeps prompts small.

## 6. Backup
A script pushes backups from the primary TiDB machine to a second TiDB machine. Result: one primary DB machine and one backup machine.

## 7. Offline
- **Goal:** access the information without internet.
- **How:** from time to time, the backup is exported and copied to the phone as a **SQLite** database.
- **Usage:** read-only, queried with **plain SQL**. No LLM is involved offline.

## 8. CI
GitHub-based CI covering **all backend and infrastructure code**: auth, chat, data operations, agent check, DB access, audit log, backup and offline export scripts. It is not tied to a single part of the flow.

Purpose: manage interactions (PRs) and keep a change from breaking the whole system.

## 9. Open questions
- **Offline (planned for v2):**
  - **TiDB → SQLite:** TiDB is MySQL-compatible, so the dump has to be converted to SQLite. Which tool or script does that, and how often does it run?
  - **Transfer to phone:** manual copy, cloud sync, or something else? Which app runs the SQL queries on the phone?
  - **Offline scope:** all tables, or only INFO/CRM (excluding IAM and the audit log)?
- **AGENT CHECK:** what exactly does it check (consistency, duplicates, permissions)? Does it check only EDIT, or WRITE too?
- **AUDIT LOG (decided):** `audit_log` table in the same database; one row per write, edit and delete, with old and new values.
- **CRM vs INFO:** final schema; is CRM a separate domain or an INFO category?
- **Hosting (decided):** Hugging Face Spaces running the Gradio app, access protected with Hugging Face login. Still open: Space visibility (private, or public with login) and how secrets are passed (Space secrets).
- **Environment selection:** `DB_ENV` is hardcoded to `DEV` in `src/repository.py`. Read it from configuration (e.g. `APP_ENV`) so the same code runs on DEV and PROD. Needed before going online.
- **Migrations:** `schema.sql` and `migrations/001_*.sql` are applied by hand. Decide whether to add a script that applies numbered migrations in order and records which ones already ran on each environment.
- **Backup:** frequency, retention, restore procedure.
- **CI:** which checks are required (tests, lint, migrations)? Tests are planned after the first production release.
- **Database (decided):** TiDB Cloud Starter in MySQL-compatible mode (generally available), one instance each for PROD, DEV and BACK. The PostgreSQL-compatible mode was dropped because it is a preview not recommended for production. TiDB ignores CHECK constraints, so allowed values are enforced in code.
- **Document alignment:** sections 2-4 still describe WEB/EXT HOST generically; update them for Gradio on Hugging Face Spaces.

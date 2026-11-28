# 🧠 9dollarBrain — AI-Powered Personal Knowledge Base

📖 [Contributing](CONTRIBUTING.md) · ❓ [Get Help](SUPPORT.md) · 🔒 [Privacy](#-privacy)

Stop losing what you learn. Save notes and contacts by chatting, find them again by asking in plain words, and keep a copy you can read on your phone even without internet 📱 — your knowledge, searchable in seconds 🚀

> 💡 **Why "9dollarBrain"?** The name comes from the monthly cost of a Hugging Face **PRO** plan (**$9/month** at the time of writing), which is needed to run the app on a Space. The price is set by Hugging Face and may change.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Google GenAI](https://img.shields.io/badge/Google_GenAI-Gemini-4285F4?logo=google&logoColor=white)
![Gradio](https://img.shields.io/badge/Gradio-6.x-F97316?logo=gradio&logoColor=white)
![TiDB](https://img.shields.io/badge/TiDB_Cloud-MySQL-E30C34?logo=tidb&logoColor=white)
![Hugging Face](https://img.shields.io/badge/Hugging_Face-Spaces-FFD21E?logo=huggingface&logoColor=black)
![License](https://img.shields.io/badge/License-Apache_2.0-blue)
[![CI](https://github.com/TDK-99/second_brain/actions/workflows/ci.yml/badge.svg)](https://github.com/TDK-99/second_brain/actions/workflows/ci.yml)

---

https://github.com/user-attachments/assets/a0619478-1df2-4ddd-a853-6fa08e3c66da

---

## 📑 Table of Contents

- [The Problem](#-the-problem)
- [Privacy](#-privacy)
- [How It Works](#️-how-it-works)
- [Tech Stack](#-tech-stack)
- [Architecture](#️-architecture)
- [The App](#-the-app)
- [Setup](#-setup)
- [Deploy](#-deploy)
- [Project Structure](#-project-structure)
- [Roadmap v2](#️-roadmap-v2)
- [Contributing](#-contributing)
- [License](#-license)

---

## 🎯 The Problem

What you learn ends up scattered: a command in a chat, a recipe in a screenshot, a contact in your head. When you need it again, you can't find it, or you're offline.

**9dollarBrain keeps it in one place:** you write in a chat, an AI decides whether you want to save, find or change something, and your notes and contacts land in a real database you own — with a nightly backup and an offline copy in your inbox.

---

## 🔒 Privacy

Your records are stored in your own TiDB database. Gemini receives:

- every chat message you send (to route it to search, save or edit);
- on every search, a catalog of **all** your records: category, title or name,
  and the first 300 characters of their content (for contacts this includes
  the attributes field, e.g. phone numbers and e-mails);
- the full record you are saving or editing (to fix typos).

Deletions, the audit log, backups and the offline copy never go through Gemini.

Gemini's data terms depend on your tier and region. On the free tier, Google
may use prompts and responses to improve its products, and human reviewers
may read them. If your records are sensitive, enable Cloud Billing on your
Google project so your usage is treated as a paid service, or swap in
another model in `src/llm.py` / `src/ai_agent.py`. Check the current
[Gemini API terms](https://ai.google.dev/gemini-api/terms) first.

---

## ⚙️ How It Works

Every chat message follows the same path:

**1. Route** → `router_agent()` sends the message to Gemini, which answers with one of three categories: **info** (find), **write** (save) or **edit** (change or delete). The answer is forced into a Pydantic schema, so anything else is rejected.

**2. Search** → for info and edit, `read_agent()` gets a catalog of every record (category, title or name, first 300 characters) and returns **only the ids** that answer the question. The code drops ids that don't exist, keeps at most 10, and shows the records **exactly as stored**.

**3. Write** → the **New** tab opens (or a quick button opens it without AI). `write_agent()` may fix typos and spacing; guardrails reject its version if it changes numbers, the category, a contact's name, or fills/empties a field — then your text is saved as typed.

**4. Edit / Delete** → the **Edit** tab opens with the records found. Update goes through the same guardrails; Delete asks for confirmation.

**5. Keep it safe** → every write, edit and delete is logged in `audit_log` with old and new values. Optional GitHub Actions mirror PROD onto a backup database every night, restore it on demand, and e-mail you a SQLite copy for offline use.

--

**Resilience:** each Gemini call retries with exponential backoff on transient errors (`429`/`500`/`503`) and falls back through a fixed model chain (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite`).

**Key principle:** AI understands and picks. Python stores and shows. The model never writes SQL and never rewrites your data in an answer — every query is a fixed, parameterized template in `sql/`.

---

## 🔧 Tech Stack

| Component | Technology |
|-----------|-----------|
| LLM | Google GenAI SDK — `gemini-3.5-flash-lite` (primary), `gemini-3.1-flash-lite` (fallback), structured output with Pydantic |
| Resilience | Retry with exponential backoff + model fallback (`src/llm.py`) |
| UI | Gradio 6 — tabs Chat / New / Edit, dark theme, mobile-friendly |
| Database | TiDB Cloud Starter (MySQL-compatible) via PyMySQL, verified TLS (`certifi`) |
| Offline copy | SQLite built in memory, sent as an e-mail attachment |
| Email | smtplib (SMTP) — provider-agnostic (Gmail, Outlook/Office365, ...) |
| Hosting | Hugging Face Spaces (private) |
| Automation | GitHub Actions — CI, deploy, backup, restore, offline export |
| Config | python-dotenv, feature flags (`ENABLE_*`) |

---

## 🏗️ Architecture

```mermaid
flowchart TD
    USER["You<br/>(browser or phone)"] --> APP["Gradio app<br/>(main.py)"]
    APP -- message --> ROUTER["router_agent<br/>info / write / edit"]
    APP -- info / edit --> READ["read_agent<br/>ids from the catalog"]
    APP -- save / update --> WRITE["write_agent<br/>clean-up + guardrails"]
    ROUTER --> GEMINI["Gemini API"]
    READ --> GEMINI
    WRITE --> GEMINI
    APP --> REPO["repository.py<br/>fixed SQL templates"]
    REPO --> PROD[("TiDB PROD<br/>info · contact · audit_log")]

    subgraph GHA["GitHub Actions (optional)"]
        BACKUP["Backup<br/>nightly + manual"]
        RESTORE["Restore<br/>manual"]
        OFFLINE["Offline export<br/>nightly, by frequency"]
    end
    BACKUP -- PROD → BACK --> BACK[("TiDB BACK")]
    RESTORE -- BACK → PROD --> PROD
    OFFLINE -- reads --> PROD
    OFFLINE -- SQLite attachment --> MAIL["Your inbox"]
```

Three TiDB instances: **PROD** (the app), **DEV** (local development) and **BACK** (backup). `APP_ENV` picks which one the app uses. Details in [docs/architecture.md](/docs/architecture.md).

---

## 📊 The App

![9dollarBrain app](/assets/app.png)

- **Chat** — ask, save or edit in plain words; **➕ New note** and **👤 New contact** open the form directly.
- **New** — category (fixed list), title or name, attributes (contacts), info.
- **Edit** — pick one of the records found, then **Update** or **Delete** → **Confirm delete**.

Fixed categories — notes: `tech`, `science`, `economy`, `society`, `culture`, `language`, `lifestyle`, `personal`, `other`; contacts: `family`, `friend`, `work`, `service`, `other` (edit them in `src/schemas.py`).

---

## 🚀 Setup

1. Create three **TiDB Cloud Starter** instances in **MySQL compatible** mode (PROD, DEV, BACK) on [tidbcloud.com](https://tidbcloud.com); the free tier is enough.
2. Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
3. Create your `.env` from the template: `cp example_env .env`, then fill in `APP_ENV`, `DB_*` and `LLM_GEMINI`.
4. Install and create the database and tables once per instance:
   ```bash
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   .venv/bin/python scripts/setup_databases.py
   ```
5. Optional features — switch them on in `.env` and fill in the fields under each switch:
   - `ENABLE_BACKUP=true` → `DB_BACK_*` (backup and restore)
   - `ENABLE_OFFLINE_EXPORT=true` → `SMTP_*`, `OFFLINE_EXPORT_FREQUENCY` (for Gmail, an [app password](https://myaccount.google.com/apppasswords))

---

## 🚢 Deploy

### Local
```bash
git clone https://github.com/TDK-99/second_brain.git && cd second_brain
# complete the setup steps above
.venv/bin/python main.py
```

### Hugging Face Space
1. Create a **private** Space with the Gradio SDK — the app has no login, so a public Space would let anyone read and change your data. Running a Gradio Space on CPU basic requires a Hugging Face **PRO** plan.
2. In the Space settings add the secrets `APP_ENV=PROD`, `DB_PROD_HOST`, `DB_PROD_USER`, `DB_PROD_PASS`, `LLM_GEMINI`.
3. The root `README.md` holds the Space configuration (SDK, Python version, `app_file`); this file is the one GitHub shows.

### GitHub Actions
Create a GitHub environment named **`production`** and add what each workflow needs:

| Workflow | When | Needs |
|---|---|---|
| `ci.yml` | every push and pull request | nothing |
| `deploy.yml` | after CI passes on your own push to `main`, or by hand | `HF_TOKEN` (write), `HF_SPACE` (`user/space`) |
| `backup.yml` | every night 02:00 UTC, or by hand | `ENABLE_BACKUP=true`, `DB_PROD_*`, `DB_BACK_*` |
| `restore.yml` | by hand only — **overwrites PROD** with the last backup, no confirmation | same as backup |
| `offline_export.yml` | nightly 03:00 UTC by `OFFLINE_EXPORT_FREQUENCY` (`day`, `3day`, `weekly`), or by hand | `ENABLE_OFFLINE_EXPORT=true`, `OFFLINE_EXPORT_FREQUENCY`, `APP_ENV`, `DB_PROD_*`, `SMTP_USER`, `SMTP_PASSWORD` |

Switched-off features print a message and the run stays green; problems in the optional jobs show up as warnings, never as failures.

---

## 📁 Project Structure

```
second_brain/
├── main.py                    # Gradio app: tabs Chat / New / Edit, event wiring
├── src/
│   ├── ai_agent.py            # Gemini agents: router, read (catalog → ids), write (guardrails)
│   ├── llm.py                 # Resilient Gemini wrapper: retry/backoff + model fallback
│   ├── schemas.py             # Pydantic schemas and fixed categories
│   ├── repository.py          # Reads and writes with fixed SQL, one transaction per change
│   ├── db.py                  # TiDB connection (PyMySQL, TLS, UTC)
│   ├── mailer.py              # Provider-agnostic SMTP sender
│   └── settings.py            # Feature flags and warnings
├── sql/
│   ├── schema.sql             # Tables: info, contact, audit_log
│   ├── insert_data.sql        # Insert templates
│   ├── select_data.sql        # Catalog and record reads
│   └── update_data.sql        # Update, delete and audit templates
├── scripts/
│   ├── setup_databases.py     # Create database and tables (idempotent)
│   ├── backup.py              # PROD → BACK mirror (optional)
│   ├── restore.py             # BACK → PROD restore (manual)
│   └── export_sqlite.py       # SQLite copy by e-mail (optional)
├── tests/                     # pytest suite, database and Gemini mocked
├── docs/
│   └── architecture.md        # Detailed architecture
├── .github/
│   ├── README.md              # This file (shown by GitHub)
│   ├── CONTRIBUTING.md        # Contribution guidelines
│   ├── SUPPORT.md             # How to get help
│   └── workflows/             # ci, deploy, backup, restore, offline_export
├── README.md                  # Hugging Face Space configuration
├── example_env                # Template for .env
├── requirements.txt           # Dependencies
├── pytest.ini                 # Test configuration
├── LICENSE                    # Apache 2.0
└── NOTICE
```

---

## 🛣️ Roadmap v2

- ✅ **Nightly backup + restore** — PROD mirrored onto a second database, restore on demand
- ✅ **Offline copy** — SQLite export by e-mail, readable on the phone without internet
- ✅ **Feature flags** — every optional feature switched on from `.env` / GitHub
- **Schema migrations** — apply schema changes in order on every environment
- **Logging** — levels and timestamps instead of plain prints
- **Large catalogs** — filter by category before asking Gemini
- **Configurable prompts and categories** — no code change to adapt the template
- **Restore confirmation** — an explicit confirm step before overwriting PROD

---

## 🤝 Contributing

Contributions are welcome — bug fixes, new features, or docs improvements.

- **Issues** — report bugs or suggest features
- **Pull Requests** — fork, build, open the PR against `dev`; see [CONTRIBUTING.md](CONTRIBUTING.md)

---

## 📄 License

Apache 2.0 — see [LICENSE](/LICENSE) and [NOTICE](/NOTICE).

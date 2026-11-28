---
title: second_brain
emoji: 🧠
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 6.32.0
python_version: "3.12"
app_file: main.py
pinned: false
---

# second_brain

Personal knowledge base with a chat interface: save, search, edit and delete
notes and contacts. Gemini routes each message and picks the matching records;
data lives in TiDB Cloud (MySQL-compatible).

The YAML header above configures the Hugging Face Space.

## Run locally
1. Copy `example_env` to `.env` and fill in the values.
2. Create the database and tables once: `.venv/bin/python scripts/setup_databases.py`
3. Start the app: `.venv/bin/python main.py`

## Deploy
Every push to `main` runs CI; when it passes, `.github/workflows/deploy.yml`
copies the code to the Hugging Face Space. The Space needs these secrets:
`APP_ENV=PROD`, `DB_PROD_HOST`, `DB_PROD_USER`, `DB_PROD_PASS`, `LLM_GEMINI`.

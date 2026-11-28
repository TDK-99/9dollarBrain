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

## Backup (optional)
Switch it on with `ENABLE_BACKUP=true`. `.github/workflows/backup.yml` then runs
every night at 02:00 UTC and mirrors the PROD database onto a second database
(BACK): same rows, same ids, in one transaction. On GitHub, in the `production`
environment, add `ENABLE_BACKUP=true` (variable or secret) and the secrets
`DB_PROD_HOST`, `DB_PROD_USER`, `DB_PROD_PASS`, `DB_BACK_HOST`, `DB_BACK_USER`,
`DB_BACK_PASS`. When it is off the run prints "Backup disabled" and succeeds;
problems show up as warnings and never fail the run. "Run workflow" on the
Backup action starts it at any time. Run it locally with
`.venv/bin/python scripts/backup.py`.

## Restore (manual)
`.github/workflows/restore.yml` copies BACK back onto PROD (same rows, same ids,
one transaction) and **overwrites PROD**. It has no schedule: start it with
"Run workflow" on the Restore action, or locally with
`.venv/bin/python scripts/restore.py`. It uses the same `ENABLE_BACKUP` switch
and secrets as the backup, and stops without touching PROD if BACK has no info
or contact rows. BACK holds the last backup, so a restore goes back at most to
that run (one day with the nightly schedule).

## Offline export (optional)
Switch it on with `ENABLE_OFFLINE_EXPORT=true` and fill in the `SMTP_*` fields
(see `example_env`). `.venv/bin/python scripts/export_sqlite.py` builds a SQLite
copy of `info` and `contact` in memory and e-mails it as an attachment; open it
on the phone with any SQLite app. When it is off, or SMTP is incomplete, the
script says so and exits without error.

`.github/workflows/offline_export.yml` sends it automatically: the job wakes up
every night at 03:00 UTC and sends when `OFFLINE_EXPORT_FREQUENCY` says so
(`day`, `3day` or `weekly` on Sunday); "Run workflow" sends right away. In the
`production` environment on GitHub add `ENABLE_OFFLINE_EXPORT=true`,
`OFFLINE_EXPORT_FREQUENCY`, `APP_ENV`, `DB_PROD_*` and the `SMTP_*` secrets.

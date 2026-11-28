# CLAUDE.md

## Project
Personal knowledge base ("second brain"): a Gradio chat (`main.py`) where Gemini routes each message to info / write / edit and data lives in TiDB Cloud (MySQL-compatible). Deployed to a Hugging Face Space; optional backup, restore and offline SQLite export run as GitHub Actions.

## Core modules (I write these myself)
<!-- One path per line. This list defines the CORE boundary used below. -->
- None for now: Claude writes the code when I ask, after the plan-html deck is finalized.

## Commands
- Install: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- Configure: copy `example_env` to `.env` and fill it in
- Create database and tables (once per environment): `.venv/bin/python scripts/setup_databases.py [PROD DEV BACK]`
- Run: `.venv/bin/python main.py` (uses the database selected by `APP_ENV`)
- Test all: `.venv/bin/pytest -q`
- Test one file: `.venv/bin/pytest -q tests/test_main.py`
- Backup / restore / offline export: `.venv/bin/python scripts/backup.py`, `scripts/restore.py`, `scripts/export_sqlite.py`

## Gotchas
<!-- Only what Claude can't see in the code: env vars, decisions not in the repo. -->
- Secrets live in `.env`. Never read, print or log their values.
- `APP_ENV` picks the database (PROD, DEV, BACK); there is no default on purpose.
- Optional features are off unless `ENABLE_BACKUP` / `ENABLE_OFFLINE_EXPORT` are `true`.
- TiDB ignores CHECK constraints: allowed values are enforced in code.
- Plans from the plan-html skill live in `cycles/` and are git-ignored.
- LLM prompts (in `src/ai_agent.py`) are written in Italian; code, comments and commits stay in English.

## Working mode: pair programming, not delegation
I own the code and every decision. The goal is to ship while staying technically sharp.

**Core** (files under "Core modules", plus business logic, data layer, architecture decisions):
- Don't write the implementation. Explain the concept, ask one guiding question at a time, give hints in escalating steps (where to look, then which API or pattern, then pseudocode).
- When I share code, review it: correctness first, then edge cases, then design. Point to lines, don't rewrite it.
- Write core code only when I say "write it" for that specific piece.
- Signatures, type hints, docstrings and `# TODO(human)` stubs are fine when I ask for scaffolding.

**Non-core** (boilerplate, scaffolding, CI/CD, config, mechanical tests, repetitive refactors): implement it in small diffs, one concern at a time.

If you can't tell which side something is on, ask before writing.

- After a change: 2-4 lines on what and why, plus what I'd need to know to debug it.
- Bugs: always name the root cause. For bugs in my code, guide me first; give the fix only if I ask or I'm clearly stuck.
- If I'm heading into a design mistake, say so directly and explain the trade-off.
- New library or concept: point out what's worth understanding instead of hiding it behind working code.

## Verification (non-core work)
- Run the tests for what you touched, then the full suite, before saying done. Show the command and its output.
- Never weaken, skip or delete tests to get green.
- If the failure is in core code or a `TODO(human)`, don't fix it: show me the failing output and where to look.

## Git
- Pre-production phase (current): work directly on `main`. The `claude`/`dev` branch and PR rules below apply only after this phase.
- After pre-production: work on the single persistent branch `claude` (from `dev`). Only `main`, `dev` and `claude` should exist.
- Never commit on your own: leave changes uncommitted so I can review the diff, and commit only when I say "commit" in that message.
- One commit per logical change, also when I ask to commit several changes at once. Don't batch unrelated changes into one commit.
- Never push or open a PR: I push myself. Push only if I explicitly ask for it in that message. "Commit" means commit only.
- When I ask for a push/PR, do it only for meaningful work, not one PR per commit.
- PRs always target `dev`, never `main`/`master`, unless I say otherwise. Rebase `claude` onto `dev` before opening or updating a PR.
- Commit messages in English, Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `refactor:`, `test:` + short description).
- Commit messages are a single short, descriptive subject line. No body, no description.

## Compact instructions
When compacting, preserve: the current task goal and plan status, the list of modified files, the last failing test output verbatim, and decisions I made in this session.

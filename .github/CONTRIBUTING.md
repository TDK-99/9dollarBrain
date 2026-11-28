# Contributing to 9dollarBrain

Thanks for helping! Bug fixes, new features and docs improvements are all welcome.

## Before you start
- Search the existing issues; open a new one to discuss larger changes first.
- Never commit secrets: `.env` is git-ignored, use `example_env` as the template.

## Workflow
1. Fork the repository and create a branch from `dev`.
2. Set up the project as described in the [README](README.md#-setup).
3. Keep changes small and focused: one logical change per commit, with a
   Conventional Commits subject line (`feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`).
4. Run the tests before opening the PR:
   ```bash
   .venv/bin/pytest -q
   ```
   Tests mock the database and Gemini, so no credentials are needed. Add tests
   for new behavior; never weaken or delete existing ones to get green.
5. Open the pull request against **`dev`** (not `main`) and describe what and why.

## Code conventions
- Code, comments, docs and commits in English; LLM prompts in `src/ai_agent.py` are in Italian.
- Database access only through the fixed SQL templates in `sql/`; the LLM never writes SQL.
- Never print or log secret values.

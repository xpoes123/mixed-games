# mixed-games
Private mixed-games poker table. Read docs/SPEC.md first: its Privacy rules are hard requirements and each has a test.
- Setup: `python -m venv .venv && .venv/bin/pip install -e ".[dev]"`. Tests: `.venv/bin/pytest -q`.
- One uvicorn worker only (table state is in memory, SQLite behind it).
- Never log or print cards, decks, salts, cookies or table codes outside tests.

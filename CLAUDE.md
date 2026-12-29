# mixed-games
Private mixed-games poker table. Read docs/SPEC.md first: its Privacy rules are hard requirements and each has a test.
- Setup: `python -m venv .venv && .venv/bin/pip install -e ".[dev]"`. Tests: `.venv/bin/pytest -q`.
- One uvicorn worker only (table state is in memory, SQLite behind it).
- Never log or print cards, decks, salts, cookies or table codes outside tests.
- After any change to how the table looks or responds: run `tools/check_table.py` (the real table; `--only` and `--size` for one part), get 0 problems, open its pictures (docs/UI_CHECKLIST.md). Do this before saying it is done. `tools/check_ui.py` looks only at the old prototype and says nothing about the table.

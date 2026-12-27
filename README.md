# poker.djiang.xyz

A private poker table for home games. Play chips only, no accounts, and the host approves everyone who joins.

- `design/feel.html` is the table that is live now, played against bots.
- `poker/` is the server for real tables with friends. It is still being finished and is not live yet.
- `docs/SPEC.md` has the privacy rules: what each player's browser is allowed to know. Each rule has a test in `tests/`.

## Is it fair?

Read how the deck is shuffled and dealt in `poker/`, and run the tests yourself:

    python -m venv .venv && .venv/bin/pip install -e ".[dev]"
    .venv/bin/pytest -q

## Credits

Sounds are mixed from free recordings listed in `design/sounds/CREDITS.md`; those recordings belong to their makers and are not ours to license. The font is Overpass, under the licence in `design/fonts/`.

"""What is new, as it is told on the page: short enough for a phone, and every entry its own id. The rest is in tools/check_news.py."""
import json
import re
import subprocess
from pathlib import Path

from poker.games import READY

BANKS = ("blackjack", "baccarat")
STATIC = Path(__file__).parent.parent / "poker/static"
SCRIPT = "const HOST = 'host', PLAYERS = 'players'; console.log(JSON.stringify(" + re.search(r"export const NEWS = (\[.*?\n\]);", (STATIC / "news.js").read_text(), re.S)[1] + "));"


def test_entries_are_short_and_newest_first():
    out = subprocess.run(["node", "-e", SCRIPT], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr[-600:]
    news = json.loads(out.stdout)
    ids = [e["id"] for e in news]
    assert ids == sorted(set(ids), reverse=True) and all(re.fullmatch(r"\d{4}-\d\d-\d\d[a-z]?", i) for i in ids)
    for e in news:
        assert e["date"] and ("parts" not in e or 0 < len(e["short"]) <= 70) and ("parts" in e) != ("lines" in e)
        if "lines" in e:
            assert 1 <= len(e["lines"]) <= 3 and len(e.get("host", [])) <= 3
            assert all(0 < len(x) <= 70 for x in [*e["lines"], *e.get("host", [])])
        for part in e.get("parts", []):
            assert part["title"] and 1 <= len(part["rows"]) <= 8 and part.get("for") in (None, "host", "players")
            for bold, rest, *more in part["rows"]:
                assert len(bold) + len(rest) + 2 <= 70, bold
                assert set(more[0].get("rules", []) if more else []) <= {*READY, *BANKS}, bold

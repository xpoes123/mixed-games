"""The same rules as for poker hands: nobody, the bank included, gets the bank's second card or the next ones before they lie open."""
import json
import random
import re
import sqlite3

import pytest

from poker import bots, house
from poker.table import Clock
from test_gamelog import cards_in
from test_privacy_hands import Referee, differing
from test_server_helpers import Player, site, table, wait_for


def neutral(states):
    out = []
    for s in states:
        s = json.loads(json.dumps(s))
        for k in ("version", "now", "you", "requests", "pin_locked", "merged", "credits", "sides_said", "comes_back", "docket", "likes", "phones", "next_settings", "chips_next"):  # the last seven are for the host
            s.pop(k, None)
        for k in ("most", "legal", "own", "funds"):
            s["house"].pop(k, None)
        for k in ("yours", "house", "pressed"):  # only who chooses is told how high the max bet may be, and has what they pressed
            (s["choosing"] or {}).pop(k, None)
        out.append(s)
    return out


def settled(ref, ps):
    v = [p.state for p in ps]
    marks = {(s["house"]["hand"], s["house"]["turn"], len(s["house"]["log"]), s["house"]["phase"]) if s["house"] else None for s in v}
    return v if len(marks) == 1 and None not in marks and ref.one_send(v) else None


@pytest.mark.parametrize("game, peel", [("blackjack", "big"), ("baccarat", "off"), ("baccarat", "big")])
def test_rounds_never_leak_a_card(tmp_path, monkeypatch, game, peel):
    ref, rng, looked, sided = Referee(), random.Random(4), 0, []
    ref.watch(monkeypatch)
    with site(tmp_path / "p.db", clock=Clock(between_hands=.1, choose=30, squeeze=60)) as s:
        ps = table(s, 4, games=["nlhe", "plo"], choice="hand", house=True, house_wait=0, side_bets=True, peel=peel)
        ps[0].do("start")
        for _ in range(10):
            p = wait_for(lambda: next((p for p in ps if (p.state["choosing"] or {}).get("yours")), None))
            p.do("house_open", game=game, max_bet=p.state["choosing"]["house"]["usual"], sides=True)
            wait_for(lambda: all(q.state["house"] and q.state["house"]["phase"] == "bets" for q in ps))
            while True:
                states = wait_for(lambda: settled(ref, ps))
                views = neutral(states)
                assert all(v == views[0] for v in views), f"two players were told different things: {sorted(set().union(*(differing(views[0], v) for v in views)))}"
                looked += 1
                if states[0]["house"]["phase"] == "done":
                    sided += states[0]["house"]["log"]
                    break
                n = len(states[0]["house"]["log"])
                q = next(q for q in ps if (bots.asked(q.state) or ("",))[0].startswith(("house_", "peel_turn")))
                assert q.send(**bots.reply(q.state, rng)).get("ok")
                wait_for(lambda: all(len(x.state["house"]["log"]) > n for x in ps))
            for x in ps[0].state["people"]:
                if x["stack"] < 300:
                    ps[0].do("set_stack", person=x["id"], stack=1000)
        room = s.room(ps[0].code)
        secret = {v for cards, _ in ref.rounds.values() for v in cards}
        shown = {v for _, seen in ref.rounds.values() for salts in seen.values() for v in salts}
        # When it is over the deck is gone, from memory and from disk.
        wait_for(lambda: not room.logging)
        kept = json.dumps(room.table.dump())
        assert not [v for v in secret - shown if v in kept]
        stranger = Player(s, "Zed")
        for path in (f"/api/t/{ps[0].code}", "/healthz", f"/api/t/{ps[0].code}/house"):
            stranger.http("GET", path)
        assert not [v for v in secret if any(v in text for text in stranger.got)] and "blackjack" not in str(stranger.got)
    assert looked >= 40 and any(e.get("sides") for e in sided), "nobody made a side bet, so this shows little"
    assert (len(ref.squeezes) >= 20) == (game == "baccarat" and peel != "off")
    for file in tmp_path.iterdir():
        if file.name.startswith("p.db"):
            raw = file.read_bytes().decode("latin1")
            assert not [v for v in secret - shown if v in raw]
    log = [e for (e,) in sqlite3.connect(tmp_path / "gamelog.db").execute("SELECT event FROM events")]
    assert any('"house_end"' in e for e in log) and not [e for e in log if cards_in(e) or re.search(r"[0-9a-f]{32}|bust|natural|\btotal", e)]
    frames = [(p, text) for p in ps for text in p.got]
    for p, text in frames:
        if json.loads(text).get("type") == "state":
            ref.check_frame(text, json.loads(text)["you"]["seat"])
    # The referee must be able to fail: the bank's own seat with its second card, or the next card of the deck.
    fake = next(m for m in (json.loads(t) for _, t in frames) if m.get("house") and m["house"]["phase"] == ("play" if game == "blackjack" else "bets"))
    cards, seen = ref.rounds[fake["house"]["hand"]]
    salt = next(v for v in cards if v not in seen[fake["house"]["turn"], False])
    fake["log"].append({"at": 1, "text": salt})
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps(fake), 0)


def test_what_you_may_do_says_nothing_about_the_hidden_card():
    """The same open cards with every possible second card of the bank: the same view, but for the seal."""
    seen = set()
    for card in ("2c", "6d", "9h", "Kc"):
        r = house.Round.new("x", "blackjack", [(0, 500), (1, 500), (2, 500)], 0, 100)
        r.bet(1, 20, None)
        r.bet(2, 10, None)
        rest = [c for c in house.CARDS * 2]
        r.deck = {"cards": ["8h", "Th", "9c", "8d", "5h", card, *rest][:104], "salts": ["00" * 16] * 104, "order": list(range(104))}
        r.deal_next()
        v = r.view()
        v.pop("seals")
        seen.add(json.dumps([v, r.legal(), house.show_time(v, 0)]))
    assert len(seen) == 1

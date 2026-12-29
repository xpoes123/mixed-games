"""Rabbit hunting: the one exception to "undealt cards are never sent". What is shown, to whom, when, and nothing more."""
import json
import random

import pytest

from poker import table as mod
from poker.engine import Hand, seal
from poker.games import BOARD
from poker.table import Clock, Table
from test_engine import choose_cards
from test_privacy_hands import CARD, strings
from test_privacy_traces import files
from test_server_helpers import act, actor, site, table, wait_for
from test_table import NOW, add, all_pass, code, fold_out, host, make, move, person


def ask(t, p, hand=None, now=NOW):
    return t.command(p.id, {"type": "rabbit", "hand": hand or t.hand_id}, now)


def view(t, p=None):
    return t.state_for(p.id if p else t.host, NOW)


def to_street(t, street):
    while t.hand.view(None)["street"] != street:
        all_pass(t) or move(t, "check" if t.hand.legal()["check"] else "call")


def salts(x):
    return {s["salt"] for s in (json.loads(json.dumps(x))) if "salt" in s}


@pytest.mark.parametrize("game", ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "sobacc", "nlhe double", "plo double", "sohe double"])
@pytest.mark.parametrize("street, missing", [("preflop", 5), ("flop", 2), ("turn", 1), ("river", 0)])
def test_the_cards_that_would_really_have_come(game, street, missing, most=5):
    """The same deck is dealt again with nobody folding: the board must be the real one plus the rabbit cards, in order."""
    for _ in range(5):
        t = make(4, games=[game.split()[0]], double="double" in game)
        host(t, "start")
        to_street(t, street)
        again = Hand.load(json.loads(json.dumps(t.hand.dump())))
        fold_out(t)
        last = t.history[-1]
        assert view(t)["rabbit"] is None and len(last["board"]) == most - missing
        if not missing:
            assert code(ask, t, person(t, 1)) == "illegal"
            continue
        ask(t, person(t, 1))
        while not again.done:
            choose_cards(again) or again.act(again.to_act, "check" if again.legal()["check"] else "call")
        v = view(t, person(t, 2))
        assert v["rabbit"]["by"] == person(t, 1).id and v["hand"]["board"] == last["board"]
        full, came = again.view(None), v["rabbit"]["cards"]
        rows = [came[:missing], came[missing:]] if "double" in game else [came]
        assert [b + row for b, row in zip(v["hand"].get("boards", [v["hand"]["board"]]), rows, strict=True)] == full.get("boards", [full["board"]])
        for c in v["rabbit"]["cards"]:
            assert set(c) == {"card", "deck", "i", "salt"}
            assert v["hand"]["seals"][c["deck"]][c["i"]] == seal(c["salt"], c["i"], c["card"])


@pytest.mark.parametrize("street, missing", [("preflop", 9), ("corners", 5), ("edges", 1), ("centre", 0)])
def test_the_rest_of_the_square(street, missing):
    test_the_cards_that_would_really_have_come("tictac", street, missing, 9)
    test_the_cards_that_would_really_have_come("tictac double", street, missing, 9)


@pytest.mark.parametrize("street, missing", [("preflop", 16), ("corners", 12), ("sides", 4), ("middle", 0)])
def test_the_rest_of_the_square_of_sixteen(street, missing):
    test_the_cards_that_would_really_have_come("tesseract", street, missing, 16)


def test_everyone_sees_the_first_ask_and_a_second_changes_nothing():
    t = make(3)
    host(t, "start")
    fold_out(t)
    new = add(t, 3)
    ask(t, person(t, 1))
    before = json.dumps([t.dump(), view(t)])
    assert all(view(t, p)["rabbit"] == view(t)["rabbit"] for p in t.people.values())
    ask(t, person(t, 1))
    ask(t, person(t, 2))
    assert json.dumps([t.dump(), view(t)]) == before
    assert code(ask, t, new) == "forbidden"


def test_asking_late_still_leaves_time_to_look():
    t = make(3)
    host(t, "start")
    fold_out(t)
    due = t.next_at
    ask(t, person(t, 1), now=due - .1)
    assert t.next_at == due - .1 + 3
    t.tick(due)
    assert not t.hand
    t.tick(t.next_at)
    assert t.hand and view(t)["rabbit"] is None


def test_never_while_a_hand_is_running():
    t = make(3)
    assert code(ask, t, person(t, 1), "x") == "too_late"
    host(t, "start")
    out = t._actor()
    move(t, "fold")
    before = json.dumps(t.dump())
    for p in t.people.values():
        assert code(ask, t, p) == "illegal"
        assert view(t, p)["rabbit"] is None
    assert json.dumps(t.dump()) == before and out.id in t.people


def test_too_late_after_the_next_deal():
    t = make(3)
    host(t, "start")
    old = t.hand_id
    fold_out(t)
    t.tick(NOW + 6)
    assert t.hand and code(ask, t, person(t, 1), old) == "too_late"
    ask_ = view(t)["history"][-1]
    assert ask_["hand"] == old and ask_["rabbit"] is None and view(t)["rabbit"] is None
    assert t.hunt == []


def test_only_those_dealt_in_may_ask():
    t = make(3)
    p = person(t, 2)
    t.command(p.id, {"type": "sit_out"}, NOW)
    host(t, "start")
    late = add(t, 3)
    fold_out(t)
    for q in (p, late):
        assert code(ask, t, q) == "forbidden" and "rabbit" in view(t, q)["you"]["can"]


def test_not_offered_where_a_draw_was_still_to_come():
    for game, street, there in (("drawmaha", "preflop", False), ("drawmaha", "flop", False), ("plo", "flop", True)):
        t = make(3, games=[game])
        host(t, "start")
        to_street(t, street)
        while t.hand:
            fold_out(t)
        assert ("rabbit" in view(t, person(t, 1))["you"]["can"]) == there, (game, street)


def test_all_in_showdown_has_nothing_missing():
    t = make(2)
    host(t, "start")
    move(t, "raise", amount=1000)
    move(t, "call")
    assert t.hand is None and code(ask, t, person(t, 1)) == "illegal" and t.hunt == []


def test_a_cancelled_hand_has_no_rabbit():
    t = make(3)
    host(t, "start")
    fold_out(t)
    t.tick(NOW + 6)
    cancelled = t.hand_id
    t.void_hand(NOW)
    assert code(ask, t, person(t, 1), cancelled) == "too_late"
    assert code(ask, t, person(t, 1), t.history[-1]["hand"]) == "too_late"


def test_restart_before_and_after_asking():
    t = make(3)
    host(t, "start")
    fold_out(t)
    unseen = [c["salt"] for c in t.hunt]
    assert len(unseen) == 5 and not any(s in json.dumps(t.dump()) for s in unseen), "kept in memory only"
    state = json.loads(json.dumps(t.dump()[0]))
    u = Table.load(state, None, t.clock, NOW)
    assert code(ask, u, person(u, 1)) == "too_late" and view(u)["rabbit"] is None
    ask(t, person(t, 1))
    u = Table.load(json.loads(json.dumps(t.dump()[0])), None, t.clock, NOW)
    assert view(u)["rabbit"] == view(t)["rabbit"] and view(t)["rabbit"]["cards"]
    ask(u, person(u, 2))


def test_history_keeps_them_apart_from_the_board():
    t = make(3)
    host(t, "start")
    to_street(t, "flop")
    old = t.hand_id
    fold_out(t)
    ask(t, person(t, 1))
    shown = view(t)["rabbit"]
    t.tick(NOW + 6)
    fold_out(t, NOW + 6)
    h = view(t)["history"]
    assert h[0]["hand"] == old and h[0]["rabbit"] == shown and len(h[0]["board"]) == 3 and h[1]["rabbit"] is None
    assert view(t)["rabbit"] is None and "rabbit" not in view(t)["hand"]


def test_tables_stored_before_there_was_a_rabbit():
    t = make(3)
    host(t, "start")
    fold_out(t)
    state = json.loads(json.dumps(t.dump()[0]))
    del state["history"][-1]["rabbit"], state["starting_stack"]
    u = Table.load(state, None, t.clock, NOW)
    assert view(u)["rabbit"] is None and view(u)["history"][-1]["rabbit"] is None
    assert code(ask, u, person(u, 1)) == "too_late" and u.starting_stack == 1000


# --- over the wire ---

@pytest.mark.parametrize("game", ["nlhe", "plo", "plo5", "plo6", "tictac", "tesseract"])
def test_folded_hands_and_the_rest_of_the_deck_stay_secret(tmp_path, game):
    folder = tmp_path / "data"
    with site(folder / "p.db", clock=Clock(between_hands=30)) as s:
        players = table(s, 4, games=[game])
        players[0].do("start")
        actor(players)
        room = s.room(players[0].code).table
        deck = room.hand.dump()["decks"][0]
        salt_of = dict(zip(deck["cards"], deck["salts"], strict=True))
        mine = {}
        for p in players:
            seat = p.state["you"]["seat"]
            mine[seat] = {c["salt"] for q in p.state["hand"]["players"] if q["seat"] == seat for c in q["cards"]}
        for _ in range(3):
            p = actor(players)
            assert act(p, "fold").get("ok")
            p.wait(lambda st: "legal" not in st)
        for p in players:
            p.wait(lambda st: st["hand"]["done"])
        on_disk = b"".join(files(folder).values())
        coming = [c["salt"] for c in room.hunt]
        assert len(coming) == BOARD[game] and not any(x.encode() in on_disk for x in deck["salts"])
        assert not any(x in "".join(p.got) for x in coming for p in players), "nothing before somebody asks"
        players[2].do("rabbit", hand=players[2].state["hand"]["hand"])
        for p in players:
            p.wait(lambda st: st["rabbit"])
        time_to_store = b"".join(files(folder).values())
        assert not any(x.encode() in time_to_store for x in deck["salts"] if x not in coming)
        for p in players:
            allowed = mine[p.state["you"]["seat"]] | set(coming)
            got = "".join(p.got)
            assert {x for x in deck["salts"] if x in got} == allowed
            cards = {x for text in p.got for x in strings(json.loads(text)) if CARD.fullmatch(x)}
            assert {salt_of[c] for c in cards} == allowed


def test_your_own_folded_cards_stay_with_you_and_only_you(tmp_path):
    """The table lets a player look at them again until the hand is over."""
    with site(tmp_path / "p.db", clock=Clock(between_hands=30)) as s:
        players = table(s, 3)
        players[0].do("start")
        out = actor(players)
        seat = out.state["you"]["seat"]

        def cards(p):
            return next(q["cards"] for q in p.state["hand"]["players"] if q["seat"] == seat)
        held = cards(out)
        assert len(held) == 2 and all(c["visible"] is False for c in held)
        act(out, "fold")
        others = [p for p in players if p is not out]
        while not players[0].state["hand"]["done"]:
            p = actor(players)
            assert p is not out and cards(out) == held and cards(others[0]) == cards(others[1]) == []
            act(p, "check" if p.state["legal"]["check"] else "call")
            wait_for(lambda: len({(q.state["hand"]["turn"], q.state["hand"]["done"]) for q in players}) == 1 and "legal" not in p.state
                     or p.state.get("legal") and p.state["hand"]["turn"] == players[0].state["hand"]["turn"] == players[1].state["hand"]["turn"])
        assert out.state["hand"]["street"] == "river" and cards(out) == held
        assert not any(c["salt"] in "".join(p.got) for c in held for p in others)


def test_a_request_without_a_stack_asks_for_the_starting_stack(tmp_path):
    from test_server_helpers import Player
    with site(tmp_path / "p.db") as s:
        maya = Player(s, "Maya").create(stack=2500).open()
        leo = Player(s, "Leo")
        leo.code = maya.code
        r = leo.http("POST", f"/api/t/{maya.code}/request", {"name": "Leo"})
        assert r.json() == {"status": "pending", "title": "Friday", "host": "Maya", "watch": True} and "2500" not in r.text
        request = maya.wait(lambda st: st["requests"])["requests"][0]
        assert request["stack"] == 2500
        maya.do("approve", request=request["id"])
        assert leo.open().state["people"][1]["stack"] == 2500
        for bad in (0, "5", 1.5, True):
            assert Player(s, "Zed").http("POST", f"/api/t/{maya.code}/request", {"name": "Zed", "stack": bad}).status_code == 400


def test_engine_has_nothing_to_show_before_the_end():
    t = make(3)
    host(t, "start")
    with pytest.raises(ValueError):
        t.hand.rest_of_board()

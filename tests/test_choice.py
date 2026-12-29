"""Dealer's choice."""
import json

import pytest

from poker import table as mod
from poker.games import READY, SINGLES
from poker.table import Table, _seats
from test_flip_roll import due, facing_a_bet, flip, offer, reload, send, view
from test_gamelog import check_fields, replay
from test_ledger import balanced
from test_table import NOW, add, all_pass, code, fold_out, host, make, move, person, through

GAMES = ["nlhe", "plo", "plo5"]


def table(n=3, choice="hand", **over):
    return make(n, **{"games": GAMES, "choice": choice, "pick_seconds": 20, **over})


def chooser(t):
    return t.people[t.choosing["person"]]


def choose(t, game, now=NOW, p=None):
    return send(t, p or chooser(t), "choose_game", now, game=game)


def test_the_button_chooses_before_every_hand():
    t, now, games, buttons = table(), NOW, [], []
    host(t, "start")
    for game in ("plo", "plo5", "plo5", "nlhe", "plo"):
        due(t, now)
        assert not t.hand
        p = chooser(t)
        for q in t.people.values():
            v = view(t, q, now)
            assert v["choosing"] == {"seat": p.seat, "deadline": v["choosing"]["deadline"], "games": GAMES, "bomb": None, "double": False, "house": None, "ofc": None, "yours": q is p, **({"pressed": None} if q is p else {})}
            assert v["next_hand_at"] is None and v["table"]["next_game"] is None and v["table"]["hands_left"] is None
        choose(t, game, now)
        assert t.log[-1]["text"] == f"{p.name} chose {mod.name_of(game)}"
        assert view(t, now=now)["table"]["game"] == game and view(t, now=now)["choosing"] is None
        due(t, now)
        games.append(t.hand.game)
        buttons.append(t.button == p.seat)
        fold_out(t, now)
        assert t.choosing, "the time after a hand counts"
        now += 6
    assert games == ["plo", "plo5", "plo5", "nlhe", "plo"] and all(buttons)
    assert [(e["game"], e["by"]) for e in t.events if e["event"] == "choice"] == [(g, "player") for g in games]
    check_fields(t.events)


def test_the_time_to_pick_begins_when_the_hand_has_been_shown():
    t = table()
    host(t, "start")
    choose(t, "plo")
    assert not t.hand and t.next_event(NOW) == NOW  # the first deal waits for nothing
    due(t)
    fold_out(t)
    choose(t, "nlhe", NOW + 2)
    assert not t.hand and view(t)["next_hand_at"] == mod._ms(t.own_until) and NOW + 2 < t.own_until < NOW + 4
    due(t, t.own_until - .1)
    assert not t.hand
    due(t, NOW + 6)
    fold_out(t, NOW + 6)
    due(t, NOW + 12)
    until = t.shown_at + mod.READ + 20
    assert not t.hand and t.next_event(NOW + 12) == until > NOW + 28
    due(t, until)
    assert t.hand.game == "nlhe" and [e["by"] for e in t.events if e["event"] == "choice"][-1] == "clock"
    assert "did not choose, so No Limit Hold'em goes on" in t.log[-1]["text"]


@pytest.mark.parametrize("n", [2, 3, 6])
def test_once_around(n):
    t, now, asked = table(n, "orbit"), NOW, []
    host(t, "start")
    for hand in range(3 * n + 1):
        due(t, now)
        if t.choosing:
            asked.append((hand, t.choosing["person"]))
            choose(t, GAMES[len(asked) % 3], now)
            due(t, now)
        assert t.hand.game == GAMES[len(asked) % 3]
        fold_out(t, now)
        now += 6
    assert [h for h, _ in asked] == [0, n, 2 * n, 3 * n] and len({p for _, p in asked}) == 1


def test_once_around_when_the_seat_of_the_last_choice_is_empty():
    t, now, asked = table(4, "orbit"), NOW, []
    host(t, "start")
    first = chooser(t)
    choose(t, "plo")
    due(t)
    fold_out(t)
    send(t, first, "sit_out")
    for hand in range(1, 6):
        now += 6
        due(t, now)
        if t.choosing:
            asked.append((hand, chooser(t).seat))
            choose(t, "nlhe", now)
            due(t, now)
        fold_out(t, now)
    assert asked == [(4, 1)]  # the button went over seat 0


def test_who_is_away_holds_up_nothing():
    t = table()
    host(t, "start")
    choose(t, "plo")
    due(t)
    t.set_online(person(t, 1).id, False, NOW)
    fold_out(t)
    assert chooser(t) is person(t, 1)
    due(t)
    assert not t.choosing and not t.hand and "P1 did not choose" in t.log[-1]["text"]
    due(t, NOW + 6)
    assert t.hand.game == "plo" and t.button == 1
    assert [e["by"] for e in t.events if e["event"] == "choice"] == ["player", "away"]


@pytest.mark.parametrize("how", ["leave", "sit_out", "kick", "broke"])
def test_who_leaves_passes_it_on(how):
    t = table(4)
    host(t, "start")
    choose(t, "plo")
    due(t)
    fold_out(t)
    p = chooser(t)
    assert p is person(t, 1)
    if how == "kick":
        host(t, "kick", NOW + 10, person=p.id)
    elif how == "broke":
        host(t, "set_stack", NOW + 10, person=p.id, stack=0)
    else:
        send(t, p, how, NOW + 10)
    assert chooser(t) is person(t, 2) and t.choosing["deadline"] == NOW + 30
    if how == "sit_out":
        send(t, p, "sit_in", NOW + 10)
        assert chooser(t) is person(t, 2)
    choose(t, "plo5", NOW + 11)
    due(t, max(NOW + 11, t._deal_at()))  # who is broke gets time to ask for chips
    assert t.hand.game == "plo5" and t.button == 2


def test_too_few_players_stop_the_question():
    t = table(2)
    host(t, "start")
    send(t, person(t, 1), "sit_out")
    due(t, NOW + 60)
    assert not t.choosing and not t.hand and view(t)["choosing"] is None
    send(t, person(t, 1), "sit_in", NOW + 60)
    assert t.choosing["deadline"] == NOW + 80


def test_who_may_choose_and_what():
    t = table()
    a = person(t, 0)
    assert code(choose, t, "plo", p=a) == "stale"
    host(t, "start")
    assert code(choose, t, "plo", p=person(t, 1)) == "forbidden"
    assert code(choose, t, "plo6") == "illegal" and code(choose, t, "chess") == code(choose, t, None) == "invalid"
    choose(t, "plo")
    assert code(choose, t, "nlhe", p=a) == "stale"  # final
    due(t)
    assert code(choose, t, "nlhe", p=a) == "stale" and t.hand.game == "plo"


def test_everything_else_goes_on_meanwhile():
    t = table(3)
    host(t, "start")
    host(t, "flip_start", amount=50)  # and off again
    assert not t.choosing
    host(t, "flip_cancel")
    for type, m in (("chat", {"text": "hm"}), ("rebuy", {"amount": 5})):
        send(t, person(t, 1), type, **m)
    host(t, "rebuy_answer", person=person(t, 1).id, ok=True)
    assert person(t, 1).stack == 1005
    p = chooser(t)
    add(t, 3)
    t.set_online(person(t, 3).id, True, NOW)
    assert chooser(t) is p
    host(t, "pause")
    assert not t.choosing and t.next_event(NOW + 100) is None
    host(t, "start", NOW + 100)
    assert chooser(t) is p and t.choosing["deadline"] == NOW + 120
    choose(t, "plo", NOW + 100)
    host(t, "pause", NOW + 100)
    due(t, NOW + 200)
    host(t, "start", NOW + 200)  # already chosen
    assert t.hand.game == "plo" and t.button == p.seat
    balanced(t)


def test_who_is_choosing_keeps_the_button_when_somebody_sits_down_before_them():
    t = table(4)
    host(t, "start")
    choose(t, "plo")
    due(t)
    send(t, person(t, 1), "sit_out")
    fold_out(t)
    assert chooser(t) is person(t, 2)
    send(t, person(t, 1), "sit_in")
    choose(t, "nlhe")
    due(t, NOW + 6)
    assert t.button == 2 and set(t.dealt) == {0, 1, 2, 3}


def test_a_flip_neither_uses_nor_moves_anything():
    t = table(3)
    host(t, "start")
    choose(t, "plo")
    due(t)
    fold_out(t)
    p, button = chooser(t), t.button
    flip(t, [0, 1, 2], now=NOW + 7)
    assert t.history[-1]["kind"] == "flip" and t.button == button and t.games[t.game_index] == "plo"
    assert chooser(t) is p and NOW + 7 < t.shown_at < t.own_until and t.choosing["deadline"] == t.shown_at + mod.READ + 20
    choose(t, "plo5", NOW + 8)
    flip(t, [0, 1], now=t.own_until)  # after the choice, before the deal
    assert not t.choosing
    due(t, t.next_at)
    assert t.hand.game == "plo5" and t.button == p.seat


def test_the_choice_waits_for_a_roll_to_be_shown():
    t = make(3, games=["nlhe", "plo"], pick_seconds=20)
    facing_a_bet(t)
    host(t, "settings", choice="hand")
    offer(t)
    assert t.choosing["deadline"] == t.shown_at + mod.READ + 20 and NOW + 34 < t.choosing["deadline"] < NOW + 42 and view(t)["table"]["choice"] == "hand"


def test_settings_in_the_middle():
    t = table()
    host(t, "start")
    host(t, "settings", games=["nlhe", "plo6"])
    assert view(t)["choosing"]["games"] == ["nlhe", "plo6"] and code(choose, t, "plo") == "illegal"
    host(t, "settings", games=["plo6"])
    assert not t.choosing  # nothing to choose from
    due(t, NOW + 1)
    assert t.hand.game == "plo6"
    host(t, "settings", games=["nlhe", "plo"], choice="off", rotate_every=1)
    fold_out(t, NOW + 1)
    assert not t.choosing and view(t)["table"]["hands_left"] == 1
    due(t, NOW + 7)
    first = t.hand.game
    fold_out(t, NOW + 7)
    due(t, NOW + 13)
    assert t.hand.game != first


def test_through_a_restart():
    t = table(3, "orbit")
    host(t, "start")
    t = reload(t, NOW + 19)
    assert t.choosing["deadline"] == NOW + 29
    choose(t, "plo", NOW + 19)
    t = reload(t, NOW + 19)
    due(t, NOW + 19)
    assert t.hand.game == "plo" and t.button == 0
    fold_out(t, NOW + 19)
    t = reload(t, NOW + 20)
    assert not t.choosing  # still the same round
    state, hand = json.loads(json.dumps(t.dump()))
    for k in ("choice", "choosing", "chooser", "orbit"):
        del state[k]
    assert view(Table.load(state, hand, t.clock, NOW))["table"]["choice"] == "off"


def test_every_ready_game_can_be_chosen_and_the_log_adds_up():
    t, now = make(3, games=list(SINGLES), choice="hand"), NOW
    host(t, "start")
    for game in SINGLES:
        choose(t, game, now)
        due(t, now)
        assert t.hand.game == game
        now = through(t, now)
        while t.hand:
            if all_pass(t, now):
                continue
            legal = t.hand.legal()
            if legal["check"] or legal["call"]:
                move(t, "check" if legal["check"] else "call", now)
            else:  # a draw: what the clock would do
                t._auto_act(now, leaving=False)
                t._advance(now, moved=True)
        now = t.own_until
        balanced(t)
    lines, wrong = replay(t.events)
    assert not wrong and lines == t._ledger()


@pytest.mark.parametrize("always", [False, True])
def test_a_game_picked_ahead_is_dealt_without_asking(always):
    t = table(bomb=5)
    host(t, "start")
    first = chooser(t)
    send(t, first, "choose_game", NOW, game="plo")
    due(t)
    nxt = t._next_button(t._ready())
    other = next(p for p in t.people.values() if p is not nxt)
    before = json.dumps(view(t, other))
    send(t, nxt, "pick_game", NOW, game="nlhe")
    send(t, nxt, "pick_game", NOW, game="plo5", bomb=True, always=always)  # changed
    assert json.dumps(view(t, other)) == before  # nobody else sees that something was picked
    assert view(t, nxt)["you"]["pick"] == {"game": "plo5", "bomb": True, "double": False, "always": always} and view(t, other)["you"]["pick"] is None
    fold_out(t)
    seen = view(t, other)
    assert not t.choosing and seen["docket"] == t.games and "plo5" not in str({k: v for k, v in seen.items() if k not in ("table", "docket")})  # those two have every game of the table
    due(t, t._deal_at())
    assert (t.hand.game, t.hand.bomb, t.people[t.dealt[t.button]]) == ("plo5", 50, nxt)
    assert nxt.pick == ({"game": "plo5", "bomb": True, "double": False, "always": True} if always else None) and "chose" in t.log[-1]["text"]


def test_who_picked_ahead_is_told_between_the_hands_and_only_they():
    t = table()
    host(t, "start")
    p = chooser(t)
    send(t, p, "choose_game", NOW, game="random")  # asked a moment ago: nothing to tell
    assert not view(t, p)["you"]["pick_next"]
    due(t)
    nxt = t._next_button(t._ready())
    send(t, nxt, "pick_game", NOW, game="nlhe")
    assert not view(t, nxt)["you"]["pick_next"]  # not in the middle of a hand
    fold_out(t)
    at = t._deal_at()
    assert [q.id for q in t.people.values() if view(t, q)["you"]["pick_next"]] == [nxt.id] and "pick_next" not in json.dumps(t.public_view(NOW))
    due(t, at)  # nobody pressed, nothing waited
    assert t.hand.game == "nlhe" and not view(t, nxt)["you"]["pick_next"]


def test_taking_the_pick_back_asks_again_and_a_pick_answers_the_question():
    t = table()
    host(t, "start")
    p = chooser(t)
    send(t, p, "pick_game", NOW, game="plo")
    due(t)
    assert t.hand.game == "plo" and t.people[t.dealt[t.button]] is p
    nxt = t._next_button(t._ready())
    send(t, nxt, "pick_game", NOW, game="nlhe")
    fold_out(t)
    send(t, nxt, "pick_game", NOW)
    assert chooser(t) is nxt and p.pick is None
    send(t, nxt, "choose_game", NOW, game="nlhe", always=True)
    assert reload(t).people[nxt.id].pick == {"game": "nlhe", "bomb": False, "double": False, "always": True}


def test_picks_that_cannot_be():
    t = table()
    p = t.people[t.host]
    assert code(send, t, p, "pick_game", NOW, game="plo", bomb=True) == "illegal"  # no bombs here
    assert code(send, t, p, "pick_game", NOW, game="omahajack") == "illegal"
    assert code(send, t, p, "pick_game", NOW, bomb=True) == "illegal"
    send(t, p, "pick_game", NOW, game="plo")
    host(t, "settings", games=["nlhe", "plo5"])  # taken off the list later
    host(t, "start")
    assert chooser(t)


FIRST = ["nlhe", "plo", "plo5", "plo6", "tictac", "drawmaha", "omahabac", "omahajack", "drawmabacc", "drawmajack"]  # before double boards
SECOND = ["nlhe", "pineapple", "plo", "plo5", "plo6", "sohe", "tictac", "drawmaha", "drawmaha49", "omahabac", "omahajack", "drawmabacc", "drawmajack", "tictacbacc"]  # before Tic Tac Tesseract


@pytest.mark.parametrize("version, old", [(1, FIRST), (2, SECOND)])
def test_a_table_with_every_game_gets_the_new_ones_once(version, old):
    def again(t, version=3):  # version: which one stored it
        state, hand = json.loads(json.dumps(t.dump()))
        if version < 3:
            del state["known"]
        if version < 2:
            del state["double"], state["doubling"]
        t = Table.load(state, hand, t.clock, NOW)
        t.restored(NOW, t.seq)
        return t

    t = table(3, "hand", games=old)
    host(t, "start")
    choose(t, "drawmaha", NOW)
    due(t, NOW)
    assert t.hand.game == "drawmaha"
    new = again(t, version)
    assert new.games == list(READY) and new.games[new.game_index] == "drawmaha" and new.hand.game == "drawmaha"
    assert [e["event"] for e in new.events[-2:]] == ["restored", "settings_now"] and new.events[-1]["games"] == list(READY)
    assert view(new)["table"]["games"] == list(READY) and _seats(READY) >= 6
    new.games = old  # the host takes them off again: they stay off
    new.game_index = old.index("drawmaha")
    assert again(again(new)).games == old
    for t in (table(3, "hand", games=old[:-1]), table(3, "off", games=old)):  # the host left one out, or the games take turns
        assert again(t, version).games == t.games
    if version == 2:  # the host has kept the ten from before double boards
        assert again(table(3, "hand", games=FIRST), 2).games == FIRST


def test_the_next_new_game_reaches_a_table_with_all_of_these():
    t = table(3, "hand", games=list(READY))
    state, _ = json.loads(json.dumps(t.dump()))
    assert state["known"] == list(READY)
    state["known"] = state["games"] = [g for g in READY if g != "plo5"]
    state["game_index"] = 0
    assert Table.load(state, None, t.clock, NOW).games == list(READY)


@pytest.mark.parametrize("choice", ["hand", "orbit"])
def test_who_picks_next_hears_it_during_the_hand_and_only_they(choice):
    t = table(choice=choice)
    host(t, "start")
    send(t, chooser(t), "choose_game", NOW, game="plo")
    told = 0
    for _ in range(9):
        if t.choosing:
            send(t, chooser(t), "choose_game", NOW, game="plo")
        due(t, t._deal_at())
        soon = [p.id for p in t.people.values() if view(t, p)["you"]["pick_soon"]]
        assert "pick_soon" not in json.dumps(t.public_view(NOW))
        fold_out(t)
        assert not any(view(t, p)["you"]["pick_soon"] for p in t.people.values())  # then they are asked
        assert soon == ([t.choosing["person"]] if t.choosing else [])
        told += len(soon)
    assert told == 9 if choice == "hand" else 0 < told < 9


def test_a_pick_during_the_hand_is_dealt_without_a_question():
    t = table()
    host(t, "start")
    send(t, chooser(t), "choose_game", NOW, game="plo")
    due(t)
    p = next(p for p in t.people.values() if view(t, p)["you"]["pick_soon"])
    send(t, p, "pick_game", NOW, game="random")
    fold_out(t)
    assert not t.choosing and view(t, p)["you"]["pick_next"]
    due(t, t._deal_at())
    assert t.hand and t.people[t.dealt[t.button]] is p


def test_a_table_without_every_game_does_not_get_team_plo_big_o_and_irish():
    before = [g for g in READY if g not in ("teamplo", "bigo", "irish")]
    for choice, games, then in (("hand", before, list(READY)), ("hand", before[:-1], before[:-1]), ("hand", ["nlhe"], ["nlhe"]), ("off", before, before)):
        t = table(3, choice, games=games)
        state, _ = json.loads(json.dumps(t.dump()))
        state["known"] = before
        assert Table.load(state, None, t.clock, NOW).games == then, (choice, len(games))

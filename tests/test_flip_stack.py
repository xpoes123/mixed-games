"""A flip for somebody's whole stack: the server keeps who, and the number is the one they have when everybody is asked."""
import json
import random
from collections import Counter

import pytest

from poker import bots
from poker import handfile as hf
from poker.engine import CARDS, Hand
from poker.games import SINGLES, Stakes
from conftest import enough
from test_flip_games import SCHEMA
from test_flip_roll import due, reload, send, view
from test_gamelog import check_fields, replay
from test_handfile import JS_GAMES, fits, needs_node, node, plain, record
from test_house import adds_up, bet, open_bank, rig, stand_out, table
from test_ledger import balanced
from test_bomb import settle
from test_split_games import live_boards, throw
from test_table import NOW, code, host, make, move, person


def stacks(t, *amounts):
    for i, n in enumerate(amounts):
        host(t, "set_stack", person=person(t, i).id, stack=n)


def ask(t, by, of, now=NOW, amount=None):
    who = person(t, of)
    send(t, person(t, by), "flip_start", now, of=who.id, amount=amount or max(1, next(p["stack"] for p in view(t)["people"] if p["id"] == who.id)))


def say(t, i, yes=True, now=NOW, **m):
    send(t, person(t, i), "flip_join", now, yes=yes, **m)
    due(t, now)


def fold_out(t, now=NOW):
    while t.hand:
        move(t, "fold", now)
    due(t, now)


def shares(t, n):
    return [view(t, person(t, i))["flip"]["share"] for i in range(n)]



def told(t):
    return [line["text"] for line in t.log]


# --- the engine: who has less is in for all they have ---

@pytest.mark.parametrize("game", SINGLES)
def test_side_pots_in_every_game(game):
    for seed in range(40):
        rng = random.Random(f"{game}{seed}")
        seats = rng.sample(range(6), rng.randint(2, 6))
        start, button = {s: rng.randint(1, 400) for s in seats}, rng.choice(seats)
        top = sorted(start.values())[-2]
        amount = rng.randint(1, top) if seed % 3 else top
        d = Hand.new("h", game, list(start.items()), button, Stakes(), flip=amount).dump()
        d["decks"][0] |= {"cards": rng.sample(CARDS, 52), "order": list(range(52))}
        hand = throw(Hand.load(d))
        view = hand.view(None)
        ring = sorted(seats, key=lambda s: (s <= button, s))
        paid = {s: min(amount, start[s]) for s in ring}
        assert hand.done and {e["seat"]: e["amount"] for e in view["log"] if e["type"] == "ante"} == paid
        hole = {p["seat"]: [c["card"] for c in p["cards"]] for p in view["players"]}
        boards = live_boards(view)
        got, result = settle(game, ring, paid, set(), hole, boards), Counter()
        for w in view["wins"]:
            result[w.get("run"), w["pot"], w["seat"]] += w["amount"]
        assert result == got
        assert hand.stacks() == {s: start[s] - paid[s] + sum(x for k, x in got.items() if k[2] == s) for s in ring}
        assert sum(hand.stacks().values()) == sum(start.values())
        obj = hf.dump_hand(hand, rng.choice([None, *seats]))
        assert fits(obj, SCHEMA, SCHEMA) and hf.loads(hf.dumps(obj)) == ([obj], [])
    with pytest.raises(ValueError, match="bad flip"):
        Hand.new("h", game, [(0, 100), (1, 50), (2, 40)], 0, Stakes(), flip=51)


@needs_node
def test_the_browser_writes_the_same_file_of_it():
    for game in JS_GAMES:
        if game not in SINGLES:
            continue
        start = {0: 60, 2: 400, 5: 25}
        hand = throw(Hand.new("f", game, list(start.items()), 2, Stakes(), flip=60))
        js = node("return h.fromRecord(data);", record(hand, start, 0))
        assert js == plain(hf.dump_hand(hand, 0)) and [s["stack"] for s in js["seats"]] == [60, 60, 25]


# --- the amount: what they have when everybody is asked ---

def test_between_hands_it_is_what_they_have_now():
    t = make(3)
    stacks(t, 1000, 1310, 2000)
    ask(t, 0, 1)
    due(t)
    v = view(t)
    ids = [person(t, i).id for i in range(3)]
    assert v["flip"] == {"amount": 1310, "game": "nlhe", "deadline": int((NOW + 15) * 1000), "in": [], "needs": None, "yours": None, "eligible": ids, "share": 1000}
    assert v["flip_by"] == {"person": ids[0], "vote": False, "of": ids[1]} and shares(t, 3) == [1000, 1310, 1310]
    assert told(t)[-2:] == ["P0 offers a flip for P1's stack", "The flip for P1's stack is for 1310 each"]
    for i in range(3):
        say(t, i)
    due(t)
    hand = t.history[-1]
    assert hand["kind"] == "flip" and hand["pot"] == 1000 * 3 + 310 * 2 and [p["amount"] for p in hand["pots"]] in ([3000, 620], [3620], [])
    balanced(t)
    check_fields(t.events)
    assert replay(t.events)[1] == []


def test_asked_for_in_a_hand_it_is_what_they_have_after_it():
    t = make(3)
    host(t, "start")
    ask(t, 1, 0)  # the button, who raises and is called, and loses
    v = view(t)
    assert v["flip"] is None and v["flip_next"] == 1000 and v["flip_by"] == {"person": person(t, 1).id, "vote": True, "of": person(t, 0).id}
    assert told(t)[-1] == "P1 proposes a flip for P0's stack"
    move(t, "raise", amount=300)
    move(t, "call")
    move(t, "fold")
    t = reload(t)  # the server starts again between the proposal and the question
    move(t, "bet", amount=100)
    move(t, "fold")
    due(t)
    assert person(t, 0).stack == 700
    v = view(t)
    assert v["flip"]["amount"] == 700 and v["flip"]["in"] == [] and v["flip"]["needs"] == 2
    assert view(t, person(t, 1))["flip"]["yours"] is None, "who proposed it saw another number, so they are asked as well"
    assert told(t)[-1] == "The flip for P0's stack is for 700 each"
    t = reload(t)  # and again while it is open: from here on the amount is fixed
    host(t, "set_stack", person=person(t, 0).id, stack=5000)
    assert view(t)["flip"]["amount"] == 700
    for i in (1, 2, 0):
        say(t, i, now=NOW + 5)
    due(t, NOW + 20)
    assert t.history[-1]["kind"] == "flip" and t.history[-1]["pot"] == 2100
    balanced(t)
    check_fields(t.events)


def test_the_yes_of_who_proposes_it_is_for_a_number_they_saw():
    t = make(3)
    ask(t, 1, 0)
    due(t)
    assert view(t)["flip"]["in"] == [person(t, 1).id] and view(t, person(t, 1))["flip"]["yours"] is True
    t = make(3)
    ask(t, 1, 0, amount=999)  # chips came in while the dialog was open
    due(t)
    assert view(t)["flip"]["in"] == [] and view(t)["flip"]["amount"] == 1000
    say(t, 1, False)  # a no from who proposed it takes it back
    assert not t.flip and told(t)[-1] == "P1 took the flip back"
    # In a hand the yes never counts, also if the number turns out the same.
    t = make(3)
    host(t, "start")
    ask(t, 1, 0)
    assert "flip_join" not in {e["event"] for e in t.events}
    fold_out(t)
    assert person(t, 0).stack == 1000 == view(t)["flip"]["amount"] and view(t)["flip"]["in"] == []


def test_rebuys_and_wins_before_the_question_count():
    t = make(3)
    host(t, "start")
    send(t, person(t, 1), "rebuy", amount=500)
    host(t, "rebuy_answer", person=person(t, 1).id, ok=True)
    ask(t, 0, 1)
    fold_out(t)  # the big blind wins the small one
    had = person(t, 1).stack
    assert had >= 1495 and view(t)["flip"]["amount"] == had and f"is for {had} each" in told(t)[-1]
    balanced(t)


def test_a_yes_counts_for_the_number_that_was_shown():
    t = make(3)
    stacks(t, 2000, 300, 200)
    ask(t, 0, 0)
    due(t)
    assert shares(t, 3) == [300, 300, 200] and view(t)["flip"]["amount"] == 2000
    say(t, 0)
    say(t, 1)
    assert view(t)["flip"]["in"] == [person(t, 0).id, person(t, 1).id]
    host(t, "set_stack", person=person(t, 1).id, stack=1500)  # now it would take 1500 from both
    due(t)
    v = view(t)
    assert v["flip"]["in"] == [] and v["flip"]["yours"] is None and shares(t, 3) == [1500, 1500, 200]
    assert code(send, t, person(t, 0), "flip_join", yes=True, amount=300) == "stale"  # a page that has not heard of it
    say(t, 0, amount=1500)
    say(t, 1, amount=1500)
    host(t, "set_stack", person=person(t, 1).id, stack=700)  # less than what they agreed to is fine
    assert len(view(t)["flip"]["in"]) == 2
    say(t, 2, False)
    due(t)
    assert t.history[-1]["pot"] == 1400
    balanced(t)


def test_a_late_yes_to_an_earlier_flip_is_not_one_to_a_bigger():
    t = make(3)
    host(t, "flip_start", amount=5)
    due(t)
    host(t, "flip_cancel")
    host(t, "flip_start", amount=900)
    due(t)
    assert code(send, t, person(t, 1), "flip_join", yes=True, amount=5) == "stale"
    say(t, 1, amount=900)
    say(t, 2)  # a page of before does not say
    assert len(view(t)["flip"]["in"]) == 2


def test_what_nobody_can_match_stays_with_its_owner():
    t = make(3)
    stacks(t, 5000, 800, 300)
    ask(t, 1, 0)
    due(t)
    for i in (0, 2):
        say(t, i)
    due(t)
    hand = t.history[-1]
    assert hand["pot"] == 800 + 800 + 300 and person(t, 0).stack >= 4200
    assert sum(person(t, i).stack for i in range(3)) == 6100
    assert next(e["flip"] for e in t.events if e["event"] == "deal") == 800
    balanced(t)


# --- whoever's stack it is ---

def test_they_need_not_be_in_it():
    t = make(4)
    stacks(t, 1000, 400, 900, 300)
    ask(t, 0, 1)
    due(t)
    say(t, 1, False)
    say(t, 0)
    say(t, 2)
    say(t, 3)
    due(t)
    assert t.dealt == {i: person(t, i).id for i in (0, 2, 3)} and t.history[-1]["pot"] == 1100 and person(t, 1).stack == 400


@pytest.mark.parametrize("how", ["sit_out", "gone", "leaves"])
def test_once_the_number_is_out_it_goes_on_without_them(how):
    t = make(4)
    stacks(t, 1000, 400, 900, 900)
    ask(t, 0, 1)
    due(t)
    pid = person(t, 1).id
    if how == "leaves":
        send(t, person(t, 1), "leave")
    elif how == "gone":
        t.set_online(pid, False, NOW)
    else:
        send(t, person(t, 1), "sit_out")
    v = view(t)
    assert v["flip"]["amount"] == 400 and (pid in v["flip"]["eligible"]) == (how == "sit_out")
    for i in (0, 2, 3):
        say(t, i)
    due(t, NOW + 15)
    assert t.history[-1]["pot"] == 1200


@pytest.mark.parametrize("how", ["broke", "leaves"])
@pytest.mark.parametrize("vote", [False, True])
def test_no_flip_when_there_is_no_stack_any_more(how, vote):
    t = make(4)
    host(t, "start")
    actor = t._actor()
    i = next(i for i in range(4) if person(t, i) and person(t, i).id == actor.id)
    by = next(j for j in ((1, 2, 3) if vote else (0,)) if j != i)
    if i == 0 and not vote:
        host(t, "cohost", person=person(t, 1).id)
        by = 1
    ask(t, by, i)
    if how == "broke":
        t.hand.stacks = lambda: {s: 0 if p == actor.id else 1000 + (1000 if s == next(x for x in t.dealt if x != actor.seat) else 0) for s, p in t.dealt.items()}
        fold_out(t)
        assert not actor.stack
    else:
        send(t, actor, "leave")
        fold_out(t)
    name = actor.name
    assert not t.flip and f"No flip: {name} has {'no chips' if how == 'broke' else 'left'}" in told(t)
    assert t.next_at is not None, "play goes on"
    assert view(t)["flip"] is None and view(t)["flip_by"] is None


def test_who_can_be_picked_and_by_whom():
    t = make(4)
    stacks(t, 1000, 0, 700, 50)
    t.set_online(person(t, 2).id, False, NOW)
    for i in (1, 2):
        assert code(ask, t, 0, i) == "flip_nobody"
    assert code(send, t, person(t, 0), "flip_start", of="0" * 16, amount=5) == "flip_nobody"
    assert code(send, t, person(t, 0), "flip_start", of=5, amount=5) == "invalid"
    assert code(send, t, person(t, 0), "flip_start", of=person(t, 0).id) == "invalid"
    assert code(ask, t, 1, 0) == "flip_short"  # nothing to flip with
    ask(t, 3, 0)  # but fewer chips are no reason
    due(t)
    assert view(t)["flip"]["eligible"] == [person(t, 0).id, person(t, 3).id] and code(send, t, person(t, 1), "flip_join", yes=True) == "forbidden"
    assert code(ask, t, 0, 0) == "flip_open"
    t = make(2)
    stacks(t, 1000, 0)
    assert code(ask, t, 0, 0) == "flip_too_big"


# --- other things that go on ---

@pytest.mark.parametrize("vote", [False, True])
def test_in_a_round_of_blackjack(vote):
    t = table(4)
    host(t, "start")
    open_bank(t)
    rig(t.hand, "5h 5c 4c 9c 6h 5d 4d 8c Kd 2c 2d 2h 3c 3d Th Tc")
    for i in (1, 2, 3):
        bet(t, i, 10)
    ask(t, 1 if vote else 0, 0)  # the bank's
    due(t)
    assert view(t)["flip"] is None and view(t)["flip_next"] and view(t)["flip_by"]["of"] == person(t, 0).id
    t = reload(t)
    stand_out(t)
    due(t)
    assert view(t)["flip"]["amount"] == person(t, 0).stack != 1000 and view(t)["flip"]["in"] == []
    for i in range(4):
        if t.flip:
            say(t, i)
    due(t, t.own_until)
    assert t.history[-1]["kind"] == "flip"
    adds_up(t)


def test_with_cents_the_lines_carry_the_amount():
    t = make(3, cents=True)
    host(t, "set_stack", person=person(t, 1).id, stack=1250)
    ask(t, 0, 1)
    due(t)
    assert t.log[-1] == {**t.log[-1], "text": "The flip for P1's stack is for \u00a4 each", "amounts": [1250]} and "amounts" not in t.log[-2]


def test_an_older_server_can_read_it():
    """After a roll back it is a flip for the amount of when it was started."""
    t = make(3)
    stacks(t, 1000, 2000, 2000)
    host(t, "start")
    ask(t, 1, 0)
    state = json.loads(json.dumps(t.dump()))[0]
    assert type(state["flip"]["amount"]) is int and set(state["flip"]) >= {"amount", "by", "deadline", "answers", "vote"}
    t.flip = {k: state["flip"][k] for k in ("amount", "by", "deadline", "answers", "vote")}  # and one of the older server is read here
    fold_out(t)
    assert view(t)["flip"]["amount"] == 1000 and view(t)["flip"]["share"] == 1000 and "of" not in view(t)["flip_by"]


def test_everybody_sees_the_same_but_their_own_answer():
    t = make(4)
    stacks(t, 1000, 700, 700, 40)
    ask(t, 1, 0)
    due(t)
    say(t, 2, False)
    views = [view(t, person(t, i)) for i in range(4)]
    assert [v["flip"]["yours"] for v in views] == [None, True, False, None]
    assert len({json.dumps({k: x for k, x in v["flip"].items() if k not in ("yours", "share")}) for v in views}) == 1
    assert len({json.dumps(v["flip_by"]) for v in views}) == 1
    assert "shares" not in json.dumps(views) and "answers" not in json.dumps(views)
    assert not any(person(t, 2).id in json.dumps(e) for e in views[0]["flip"]["in"])


def test_the_only_one_there_can_still_say_yes():
    t = make(3)
    stacks(t, 1000, 700, 700)
    ask(t, 0, 0)
    due(t)
    for i in (1, 2):
        t.set_online(person(t, i).id, False, NOW)
    assert view(t)["flip"]["share"] == 1000
    send(t, person(t, 0), "flip_join", yes=True, amount=1000)
    for i in (1, 2):
        t.set_online(person(t, i).id, True, NOW)
    v = view(t)["flip"]
    assert v["yours"] is True and v["share"] == 700


@pytest.mark.parametrize("seed", range(12))
def test_whole_evenings_of_them(seed):
    """Every game, flips for stacks at any time, people going away and coming back, restarts. The chips always add up."""
    rng = random.Random(seed)
    t, now, flips = make(rng.randint(3, 6), games=rng.sample(SINGLES, 3), rotate_every=2), NOW, 0
    host(t, "start")
    for n in range(2000):
        if n > 260 and flips:
            break
        people = [p for p in t.people.values() if p.token]
        if rng.random() < .15 and not t.flip:
            p, who = rng.choice(people), rng.choice(people)
            if p.stack and who.stack and who.id in t.online and p.id in t.online and (p.id == t.host or not t.flip_hands) and sum(q.stack > 0 and q.id in t.online for q in people) > 1:
                send(t, p, "flip_start", now, of=who.id, amount=who.stack)
        if rng.random() < .03:
            p = rng.choice(people)
            t.set_online(p.id, p.id not in t.online, now)
        if rng.random() < .05:
            t = reload(t, now)
        for p in list(t.people.values()):
            if not p.stack and not t._in_hand(p) and p.id != t.host and rng.random() < .5:
                host(t, "set_stack", now, person=p.id, stack=rng.randint(1, 1500))
        busy = False
        for p in list(t.people.values()):
            if not p.token:
                continue
            v = json.loads(json.dumps(view(t, p, now)))
            if v["flip"] and v["flip"]["yours"] is None and p.id in v["flip"]["eligible"]:
                assert v["flip"]["share"] <= min(p.stack, v["flip"]["amount"])
                send(t, p, "flip_join", now, yes=rng.random() < .8, amount=v["flip"]["share"])
                busy = True
            elif bots.asked(v):
                t.command(p.id, bots.reply(v, rng), now)
                busy = True
            if busy:
                break
        if t.history and t.history[-1].get("kind") == "flip" and t.history[-1]["hand"] != flips:
            flips = t.history[-1]["hand"]
        balanced(t)
        if not busy:
            now = max(now + .01, t.next_event(now) or now)
        t.tick(now)
    enough(flips, "a flip")
    check_fields(t.events)


def test_auction_drawmabacc_worked_out_by_hand():
    """Three all in for 81, 79 and 81. The parts are worked out from the rules on paper, not by any program:
    4: 3 4 J K A. Omaha: threes and sixes. Draw: ace high. Baccarat with 4 J K: 4.
    1: 4 8 J J K. Omaha: a flush with 8h Jh. Draw: a pair of jacks. Baccarat with 4 J K: 4.
    2: 2 2 4 5 Q. Omaha: twos full of sixes. Draw: a pair of twos. Baccarat with 4 5 Q: 9.
    Of the 237 seat 2 gets two thirds and seat 1 the draw. The 4 above that are between 4 and 2, and 2 is better in all three."""
    hole = {4: "3c 4d Js Kd Ah", 1: "4c 8h Jc Jh Kc", 2: "2c 2d 4s 5h Qh"}
    ring, paid = [4, 1, 2], {4: 81, 1: 79, 2: 81}
    assert settle("auctionbacc", ring, paid, set(), {s: x.split() for s, x in hole.items()}, {None: "3h 6h 7h 6d 2s".split()}) == {(None, 0, 2): 158, (None, 0, 1): 79, (None, 1, 2): 4}

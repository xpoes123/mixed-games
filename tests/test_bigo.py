"""Big O and Omaha Hi-Lo: five cards or four, half for the best Omaha hand and half for the best low of eight or better. The low is worked out again here, without PokerKit, poker/hands.py or the page."""
import itertools
import json
import random

import pytest
from pokerkit import Automation, PotLimitOmahaHoldemHighLowSplitEightOrBetter

from poker import handfile as hf, odds
from poker.engine import CARDS, Hand
from poker.games import READY, Stakes, game as game_of, since_teams
from poker.hands import hand_type
from poker.presets import PRESETS
from poker.table import Table
from test_engine_playouts import rank5
from test_handfile import FILES, needs_node, node as page
from test_review import CHECK, STATIC, node, play as evening
from test_run_twice import rig
from test_split_games import low, shown_down
from test_table import NOW, code, host, make, move, person

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def high(hole, board):
    return max(rank5(list(two + three)) for two in itertools.combinations(hole, 2) for three in itertools.combinations(board, 3))


# Of Big O's five cards the last one never matters here, so the first four are the same hands of Omaha Hi-Lo.
GAMES = {"bigo": 5, "plo8": 4}


def down(game, hands, board, stacks):
    return shown_down([h[:2 * GAMES[game]] for h in hands], board, stacks, game)


@pytest.mark.parametrize("game", GAMES)
def test_by_hand(game):
    # Aces for the high half, 6-4-3-2-A for the low one.
    assert down(game, ["AsAhKdQdJc", "Ac2h9sTsTc"], "3c4s6hKhJd", [20, 20]) == [("high", 1, 20, "Two pair" if game == "bigo" else "One pair"), ("low", 2, 20, "6-4-3-2-A")]
    # No three low cards on the board: all of it to the best hand.
    assert down(game, ["AsAhKdQdJc", "Ac2h9sTsTc"], "3c4s9hKhJd", [20, 20])[0][:3] == ("high", 1, 40)
    # One player wins both halves.
    assert down(game, ["AsAh2dQdJc", "KcQh9sTsTc"], "3c4s6hKhJd", [20, 20]) == [("high", 1, 20, "One pair"), ("low", 1, 20, "6-4-3-2-A")]
    # Both have the same low and one has the better hand: three quarters. An odd chip of a half goes to the first left of the button.
    assert down(game, ["As2sKdKhJc", "Ac2h9sTsTc"], "3c4s6hQhJd", [21, 21]) == [("high", 1, 21, "One pair"), ("low", 1, 11, "6-4-3-2-A"), ("low", 2, 10, "6-4-3-2-A")]
    # A deuce on the board takes away one of the two low cards. A third one in the hand makes up for it.
    assert down(game, ["As2sKdKhJc", "Ac2h3sTsTc"], "2c4s6hQh7d", [20, 20])[-1] == ("low", 2, 20, "6-4-3-2-A")


@pytest.mark.parametrize("game", GAMES)
def test_a_side_pot_has_its_own_low(game):
    got = down(game, ["Ac2hKsKhQd", "9s9hTdTcJc", "7c8hQsQhJs"], "3c4s6hKdJd", [20, 50, 50])
    assert [x[:3] for x in got] == [("high", 1, 30), ("low", 1, 30), ("high", 3, 30), ("low", 3, 30)]


@pytest.mark.parametrize("game", GAMES)
def test_random_hands_pay_the_high_and_the_low(game):
    rng, lows, k = random.Random(8), 0, GAMES[game]
    for n in range(250):
        cards = rng.sample(CARDS, 5 + k * 3)
        board, holes = cards[:5], [cards[5 + k * i:5 + k * (i + 1)] for i in range(3)]
        got = shown_down(["".join(h) for h in holes], "".join(board), [120] * 3, game)
        won = {half: {s for h, s, *_ in got if h == half} for half in ("high", "low")}
        tops, bottoms = [high(h, board) for h in holes], [low(h, board) for h in holes]
        assert won["high"] == {i + 1 for i, x in enumerate(tops) if x == max(tops)}
        some = [x for x in bottoms if x]
        assert won["low"] == ({i + 1 for i, x in enumerate(bottoms) if x == max(some)} if some else set())
        assert sum(x[2] for x in got) == 360 and (not some or sum(x[2] for x in got if x[0] == "low") == 180)
        assert all(x[3] == "-".join("A" if c == -1 else str(-c) for c in max(some)) for x in got if x[0] == "low")
        lows += bool(some)
    assert 80 < lows < 200


@needs_node
def test_the_page_and_the_bots_find_the_same_low():
    rng, spots = random.Random(4), []
    for n in range(400):
        cards = rng.sample([c for c in CARDS if c[0] in "A2345678" or n % 2], 9 + n % 2)
        spots.append([cards[:5], cards[5:]])
    said = node("""import { sideHand } from "%s/review-worker.js"; import { readFileSync } from "node:fs";
        console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(([h, b]) => sideHand("omaha_low8", h, b))));""" % STATIC, spots)
    numbers = []
    for (hole, board), word in zip(spots, said, strict=True):
        x = low(hole, board)
        assert word == ("-".join("A" if c == -1 else str(-c) for c in x) if x else "No low")
        y = odds._low([odds.card(c) for c in hole], odds._lows([odds.card(c) for c in board]))
        assert (x is None) == (y is None)
        numbers += [(x, y)] * (x is not None)
    assert all((a > b) == (v > w) for (a, v), (b, w) in itertools.combinations(numbers[:120], 2)) and len(numbers) > 200


@needs_node
@pytest.mark.parametrize("game, seed", [("bigo", 1), ("bigo", 2), ("plo8", 1), ("plo8", 2)])
def test_the_history_of_an_evening(game, seed, monkeypatch):
    states, truth = evening(seed, monkeypatch, games=[game, "plo"], choice=("off", "hand")[seed % 2], bomb=5, double=True)
    got = node(CHECK % {"static": STATIC}, {"states": states, "truth": truth, "seed": seed})
    assert not got["count"], got["bad"]


@pytest.mark.parametrize("game", GAMES)
def test_it_is_not_on_unless_somebody_says_so(game):
    """And a version from before it does not find it in a stored table."""
    assert [id for id, p in PRESETS.items() if game in p["settings"]["games"]] == (["mixed_normal"] if game == "plo8" else [])
    assert since_teams(game) and since_teams("o4-low-nl") and not since_teams("plo5")
    assert game_of(game).seats == {5: 9, 4: 11}[GAMES[game]] and game_of(game).double and hand_type("OmahaEightOrBetterLowHand")


@pytest.mark.parametrize("game", GAMES)
def test_two_boards_have_a_high_and_a_low_each(game):
    """The first has both, the second only a best hand. 82 chips: 41 a board, and the odd one of the first goes to the high half."""
    holes = [x[:2 * GAMES[game]] for x in ("AsAhKdQdJc", "Ac2h9sTsTc")]
    d = rig(holes, "3c4s6h" + "9c9dTd" + "Kh" + "5c" + "Jd" + "Qc", [41, 41], game).dump()
    h = Hand.load({**d, "double": True, "ask_runs": False})
    while not h.done:
        h.act(h.to_act, *(("raise", h.legal()["raise"]["max"]) if h.legal()["raise"] else ("call",)))
    assert [(w["run"], w["half"], w["seat"], w["amount"]) for w in h.view(None)["wins"]] == [(1, "high", 1, 21), (1, "low", 2, 20), (2, "high", 2, 41)]


def test_whole_hands_against_pokerkits_own_omaha_hi_lo():
    """The same cards and bets in the game that PokerKit calls PO/8: pot limit, the turn to act and every chip."""
    rng, short = random.Random(88), 0
    for n in range(150):
        k = rng.randint(2, 6)
        stacks = [rng.choice([rng.randint(11, 90), 400]) for _ in range(k)]
        h = Hand.new("h", "plo8", [(i + 1, x) for i, x in enumerate(stacks)], k, Stakes())
        cards = [h.dump()["decks"][0]["cards"][i] for i in h.dump()["decks"][0]["order"]]
        kit = PotLimitOmahaHoldemHighLowSplitEightOrBetter.create_state(
            (Automation.ANTE_POSTING, Automation.BET_COLLECTION, Automation.BLIND_OR_STRADDLE_POSTING, Automation.CARD_BURNING, Automation.HOLE_CARDS_SHOWING_OR_MUCKING, Automation.HAND_KILLING,
             Automation.CHIPS_PUSHING, Automation.CHIPS_PULLING, Automation.RUNOUT_COUNT_SELECTION), True, 0, (5, 10), 10, stacks, k)
        for i in range(4 * k):
            kit.deal_hole(cards[i])
        board = iter(cards[4 * k:4 * k + 5])
        while not h.done:
            while kit.can_deal_board() and kit.actor_index is None:
                kit.deal_board("".join(next(board) for _ in range(3 if not any(kit.board_cards) else 1)))
            legal = h.legal()
            assert kit.actor_index == h.to_act - 1 and (legal["raise"] or {}).get("max") == kit.max_completion_betting_or_raising_to_amount
            if legal["raise"] and rng.random() < .35:
                amount = rng.choice([legal["raise"]["min"], legal["raise"]["max"]])
                h.act(h.to_act, legal["raise"]["kind"], amount)
                kit.complete_bet_or_raise_to(amount)
            elif not legal["check"] and rng.random() < .2:
                h.act(h.to_act, "fold")
                kit.fold()
            else:
                h.act(h.to_act, "check" if legal["check"] else "call")
                kit.check_or_call()
        while kit.status:
            kit.deal_board("".join(next(board) for _ in range(3 if not any(kit.board_cards) else 1)))
        assert sum(kit.stacks) == sum(stacks)
        # PokerKit gives the odd chips to others than we do: at most one for each pot and half.
        assert all(abs(h.stacks()[i + 1] - x) <= 2 * k for i, x in enumerate(kit.stacks))
        short += any(w["half"] == "low" for w in h.wins)
    assert short > 25


# ---- before it had a name

OLD = "o4-low"


def before(x):
    """What a version from before the name has stored."""
    if isinstance(x, dict):
        return {before(k): before(v) for k, v in x.items()}
    return [before(v) for v in x] if isinstance(x, list) else OLD if x == "plo8" else x


def test_a_table_that_made_it_itself_goes_on_with_the_named_game():
    """The list, what is on next, stars, counts and the hand in the middle of it. A version from before the name can play that hand too, and finds a list that it knows."""
    t = make(3, games=["plo", "plo8", "o4-draw"], choice="hand")
    host(t, "start")
    t.command(t.choosing["person"], {"type": "choose_game", "game": "plo8"}, NOW)
    t.hand or t.tick(t._deal_at())
    move(t, "call")
    state, hand = json.loads(json.dumps(t.dump()))
    assert hand["game"] == OLD and hand["v"] and "plo8" not in state["games"] + state["own"][0] and state["hilo"][0] == t.games
    assert Table.load(state, hand, t.clock, NOW).games == t.games
    old = before({k: v for k, v in state.items() if k not in ("hilo", "hilo_next")})
    games = [OLD, "plo", "o4-draw"]
    old |= {"games": ["plo"], "teams": [games, 0], "own": [["plo", "o4-draw"], 0], "known": [g for g in READY if g != "plo8"], "own_names": {OLD: "Ours", "o4-draw": "Mine"},
            "likes": {t.host: [OLD]}, "like_names": {OLD: "Ours", "o4-draw": "Mine"}, "counts": {OLD: 7}, "usual": {"games": [OLD], "at": 7}, "picked": {t.host: OLD},
            "new_settings": {"games": ["plo"]}, "teams_next": [OLD, "plo"], "names_next": {OLD: "Ours"}}
    again = Table.load(old, {**hand, "name": "Ours"}, t.clock, NOW)
    assert again.games == ["plo8", "plo", "o4-draw"] and again.games[again.game_index] == "plo8" == again.hand.game
    assert again.own_names == again.like_names == {"o4-draw": "Mine"} and again.likes == {t.host: ["plo8"]} and again.picked == {t.host: "plo8"}
    assert again.counts == {"plo8": 7} and again.usual["games"] == ["plo8"] and again.new_settings == {"games": ["plo8", "plo"], "names": {}}
    assert again.hand.view(None)["players"] == t.hand.view(None)["players"]
    json.dumps(again.view_for(again.host, NOW))
    while again.hand:
        move(again, "check" if again.hand.legal()["check"] else "call")
    assert sum(p.stack for p in again.people.values()) == 3000 and again.history[-1]["game"] == "plo8"


@pytest.mark.parametrize("on", [False, True])
def test_a_pick_made_before_it_had_a_name_is_dealt(on):
    """Also where it is not on the list. That is for this one pick: whoever may build games cannot deal a named one that the host has not put on."""
    t = make(3, games=["plo", "nlhe", *["plo8"] * on], choice="hand", build="all")
    host(t, "start")
    first, p = t.choosing["person"], person(t, 1)
    if first == p.id:
        p = person(t, 2)
    p.pick = {"game": "o4-low-nl", "bomb": False, "double": False, "always": True, "name": "Ours"}
    state, _ = json.loads(json.dumps(t.dump()))
    next(x for x in state["people"] if x["id"] == p.id)["pick"]["game"] = OLD
    again = Table.load(state, None, t.clock, NOW)
    again.online = set(again.people)
    seen = again.view_for(p.id, NOW)["you"]["pick"]
    assert seen == {"game": "plo8", "bomb": False, "double": False, "always": True} and again.view_for(first, NOW)["you"]["pick"] is None
    assert Table.load(*json.loads(json.dumps(again.dump())), t.clock, NOW).people[p.id].pick == again.people[p.id].pick  # and over one more restart
    assert on or code(again.command, p.id, {"type": "pick_game", "game": "plo8"}, NOW) == "illegal"
    dealt, now = [], NOW
    for _ in range(60):
        now += 5
        if again.choosing:
            again.command(again.choosing["person"], {"type": "choose_game", "game": "nlhe"}, now)
        elif again.hand:
            move(again, "fold", now)
        else:
            again.tick(now)
        dealt += [again.hand.game] if again.hand else []
        if "plo8" in dealt:
            break
    assert "plo8" in dealt and "plo8" in again.games and "Ours" not in json.dumps(again.view_for(p.id, now)["table"])
    assert again.people[p.id].pick == seen


@needs_node
def test_what_a_browser_has_kept_under_the_old_key_is_the_named_game():
    """Stars, lists, games of one's own, and the hands in its history."""
    from test_menu_mix import STATIC as PAGE, node as mixes
    got = mixes(f"""const any=new Proxy(function(){{}},{{get:(t,k)=>(k===Symbol.toPrimitive?()=>"":k===Symbol.iterator?function*(){{}}:any),set:()=>true,apply:()=>any,construct:()=>any}});
      for(const k of ["document","window","matchMedia","addEventListener"])globalThis[k]??=any;
      kept["poker.stars"]=JSON.stringify(["{OLD}","plo","plo8"]);kept["poker.own"]=JSON.stringify([{{name:"Ours",key:"{OLD}"}},{{name:"Mine",key:"o4-draw"}}]);
      kept["poker.lists"]=JSON.stringify([{{name:"Night",games:["{OLD}","plo","plo8"],names:{{"{OLD}":"Ours"}}}}]);
      const at={json.dumps(str(PAGE))},K=await import(at+"/likes.js"),L=await import(at+"/lists.js"),P=await import(at+"/panel.js");
      out({{stars:K.stars(),own:M.ownGames().map(x=>x.name),lists:L.lists({{people:[{{}},{{}}],table:{{games:[]}}}}).at(-1),facts:[R.gameOf("{OLD}").key,R.gameOf("{OLD}_double").split,R.recipeOf("{OLD}")],
        names:["plo8","bigo"].map(g=>[P.gameName(g),P.shortName(g),P.spokenName(g)])}})""")
    assert got["stars"] == ["plo8", "plo"] and got["own"] == ["Mine"] and got["lists"] == {"name": "Night", "games": ["plo8", "plo"], "names": {}, "own": True}
    assert got["facts"] == ["plo8", ["high", "low"], None] and got["names"] == [["Omaha Hi-Lo"] * 3, ["Big O", "Big O", "Big O Hi-Lo"]]


@needs_node
def test_a_hand_file_from_before_the_name_opens():
    new = json.loads(FILES["plo8-quartered"])
    old = {**new, "v": 25, "game": {**new["game"], "key": OLD, "name": "Ours"}}
    text = hf.dumps(old)
    assert hf.loads(text) == ([old], []) and page("return h.parse(data);", text) == {"hands": [old], "errors": []}
    old["game"]["hands"] = ["omaha_high"]
    assert hf.loads(json.dumps(old))[1] and page("return h.parse(data).errors;", json.dumps(old))

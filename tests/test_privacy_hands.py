"""Rule 1 and 2: play real hands over real sockets, keep every byte, and check that no card reached anyone early or at all."""
import json
import random
import re
import time
from collections import deque

import pytest

from poker import table as table_mod
from poker.engine import seal
from poker.games import game as game_of
from poker.server import Server
from poker.table import Clock
from test_server_helpers import act, actor, site, table, wait_for

CARD = re.compile(r"(?:[2-9TJQKA][cdhs]|X[12])")  # X1 and X2: the jokers of open-face
HEX32, HEX64 = re.compile(r"[0-9a-f]{32}"), re.compile(r"[0-9a-f]{64}")
ALLOWED_KEYS = {
    "state": {"boot", "release", "updating", "last_round", "done", "payments", "news", "turn_id", "flip", "flip_next", "flip_by", "rabbit", "run_twice", "choosing", "rebuy_wait", "bid", "ledger", "rebuys", "bankrolls", "sweats", "type", "version", "now", "table", "you", "people", "watchers", "hand", "legal", "timer", "shown", "next_hand_at", "chat", "pays", "round", "squid", "winner", "sides", "streak", "house", "house_past",
              "history", "log", "peel", "requests", "pin_locked", "merged", "phones", "credits", "sides_said", "comes_back", "next_settings", "chips_next", "passing", "menu", "docket", "likes", "see", "sells", "waitlist", "full", "ofc", "ofc_past", "fantasyland", "openface", "red_black", "red_black_picks", "craps"},
    "hand": {"hand", "game", "name", "button", "turn", "to_act", "done", "street", "pot", "pots", "board", "boards", "players", "wins",
             "seals", "log", "kind", "roll", "bomb", "double", "rake", "each", "bounty_card", "auction", "dice", "by_dice", "places"},
    "by_dice": {"kind", "limit", "seals", "thrown"}, "by_die": {"seat", "n", "i", "salt"},
    "dice": {"seals", "thrown", "out"}, "die": {"n", "i", "salt"},
    "auction": {"phase", "most", "said", "bids", "tied", "lots", "deadline"},
    "player": {"seat", "person", "name", "stack", "bet", "folded", "all_in", "shown", "mucked", "drew", "cards"},
    "watcher": {"id", "name", "connected"},
    "person": {"id", "name", "seat", "stack", "sitting_out", "away", "connected", "left", "bank", "leaving", "leaving_hands", "picture"},
    "log": {"type", "seat", "amount", "count", "name", "deck", "run", "pot", "half", "open", "keep", "to", "of"},
    "win": {"pot", "half", "seat", "amount", "hand"},
    "card": {"card", "deck", "i", "salt"},
    "house": {"hand", "game", "name", "phase", "turn", "to_act", "at", "bank", "cap", "max_bet", "tie_max", "fee", "cards", "sides", "won", "room", "players", "log", "seals",
              "deadline", "most", "legal", "own", "side_max", "funds"},
    "house_player": {"seat", "person", "name", "stack", "bet", "spot", "said", "net", "hands", "side"},
    "house_side": {"bet", "amount", "made", "net"},
    "house_hand": {"cards", "bet", "end", "doubled", "net"},
    "house_log": {"type", "seat", "amount", "spot", "hand", "sides"},
    "house_past": {"hand", "game", "at", "max_bet", "bank", "won", "after", "players"},
    "ofc": {"hand", "game", "name", "phase", "round", "turn", "to_act", "button", "point", "jokers", "players", "pairs", "mine", "log", "seals"},
    "ofc_player": {"seat", "person", "name", "stack", "fantasy", "waits", "rows"},
    "ofc_result": {"foul", "next", "rows", "points", "net", "missing", "bankroll"},
    "ofc_mine": {"round", "now", "cards", "dead", "rows"},
    "ofc_past": {"hand", "at", "point", "jokers", "button", "pairs", "players", "steps"},
    "match": {"match", "point", "stop", "jokers", "number", "hand", "running", "people", "joining", "waiting", "next", "over"},
    "match_person": {"person", "name", "points", "net", "fantasy", "leaving"},
    "face_own": {"open", "match", "turn", "asks", "sent", "wait", "left", "usual", "worst"}, "face_ask": {"ask", "by", "to", "yes", "point", "stop", "jokers", "match", "until"},
    "pay": {"kind", "seat", "person", "name", "each", "missing", "left", "moves"},
    "line": {"person", "name", "bought_in", "stack", "net", "left"},
    "craps": {"game", "bank", "bank_name", "max_bet", "max_bonus", "fund", "put", "point", "made", "roll", "shooter", "from", "deadline", "closing", "last", "rolls", "over", "people"},
    "craps_person": {"person", "name", "bets", "pass", "odds", "place"}, "craps_bets": {"pass", "odds", "come", "comes", "place", "field", "hard", "seven", "small", "tall", "all"}, "craps_roll": {"roll", "dice", "was", "point", "out"}, "craps_last": {"roll", "dice", "was", "point", "out", "shooter", "bank", "back", "people"},
    "bankroll": {"person", "name", "limit", "at"},
    "rebuy": {"person", "name", "amount", "at", "approved", "limit", "match", "outside"},
}
PLAYERS_ONLY = {"bid", "rebuys", "bankrolls", "legal", "requests", "pin_locked", "merged", "phones", "credits", "sides_said", "comes_back", "docket", "likes", "next_settings", "chips_next"}  # of "state": never sent to somebody who watches


def two_boards(deals):
    """Which cards of the deck, after the hole cards, lie on the first board and on the second."""
    rows, n = ([], []), 0
    for street in filter(None, deals):
        for row in rows:
            row += range(n, n := n + street)
    return rows


def moves_of(hand, seat):
    """How often this hand has become another one, as everybody could count it."""
    return sum(e.get("seat") == seat and e["type"] in ("draw", "draw_keep", "pass", "split", "discard") and e.get("count", 1) > 0 for e in hand["log"])


def salts_in(text, salts):
    """Those of `salts` that are anywhere in the text, inside a word or a longer number too. Looks up every 32 characters of its numbers: to look for each salt of an evening in each message takes far longer."""
    return {run[i:i + 32] for run in set(re.findall(r"[0-9a-f]{32,}", text)) for i in range(len(run) - 31)} & salts


def strings(x):
    """Every text anywhere in it, names of fields too, each once."""
    found, todo = set(), [[x]]
    while todo:
        x = todo.pop()
        if type(x) is dict:
            found.update(x)
            x = x.values()
        for v in x:
            if type(v) is str:
                found.add(v)
            elif type(v) in (dict, list):
                todo.append(v)
    return found


class Referee:
    """Knows, from outside the server's projection, who may see what in each hand."""

    def __init__(self):
        self.secret = {}  # hand id -> salt -> card, all 52 of each deck
        self.held = {}  # hand id -> turn -> seat -> cards. A draw changes them
        self.board = {}  # hand id -> turn -> the cards on the table
        self.open = {}  # hand id -> card -> the turn from which everybody has seen it, dealt open in a draw
        self.lots = {}  # hand id -> turn -> the cards that lie open in the middle of an auction or before who picked them
        self.bids = {}  # hand id -> (are all in, seat -> amount)
        self.dice = {}  # hand id -> (every die as {n, salt}, turn -> how many have been thrown)
        self.shown = {}  # hand id -> seat -> salts shown by choice
        self.since = {}  # hand id -> salt -> the turn from which one of those is open. Without one: shown when the hand was over
        self.up = {}  # hand id -> turn -> the seats whose hands the engine has turned up, as nobody can bet any more
        self.bought = {}  # hand id -> seat -> (card, how often their hand had changed by then) -> (the turn on which its owner said yes to money for it, was it their own offer). Kept through a draw it can be sold again
        self.order = {}  # hand id -> cards in the order the deck is dealt
        self.hunted = {}  # hand id -> who asked for the cards that would have come
        self.squeezes = {}  # round id, turn -> the salt of the card that is being peeled then
        self.rounds = {}  # round id -> (salt -> card, {(turn, is it over): salts that lie open})
        self.deals = {}  # open-face: deal id -> (salt -> card, {turn: salts that lie open}, {turn: seat -> salts dealt to it so far})
        self.named = {}  # hand id -> the bounty card, as it was drawn before there was a deck
        self.sweats = {}  # hand id -> (owner's person id, the other's) -> the turn on which the owner showed that one their cards
        self.known = None, {}  # see salts()
        self.whole = {}  # hand id -> the TeamHand around it, where partners share one hand
        self.sends = deque(maxlen=200)  # after each time the server told everybody: person id -> the version they have since

    def watch(self, monkeypatch):
        """Look over the dealer's shoulder: the truth comes from the engine's secret dump, not from the server."""
        new, choice, drawn = table_mod.Hand.new, table_mod.secrets.choice, []
        monkeypatch.setattr(table_mod.secrets, "choice", lambda L: drawn.append(choice(L)) or drawn[-1])

        def spy(hand_id, *rest, **more):
            self.named[hand_id] = drawn[-1] if drawn else None
            hand = new(hand_id, *rest, **more)
            deck = hand.dump()["decks"][0]
            self.held[hand_id], self.board[hand_id], self.open[hand_id], self.shown[hand_id] = {}, {}, {}, {}
            self.sweats[hand_id], self.lots[hand_id], self.since[hand_id], self.up[hand_id] = {}, {}, {}, {}
            self.dice[hand_id] = hand.dump().get("dice", []), {}
            self.order[hand_id] = [deck["cards"][i] for i in deck["order"]]
            self.look(hand)
            return hand

        teams = table_mod.TeamHand.new.__func__

        def spy_teams(cls, hand_id, *rest, **more):
            hand = self.whole[hand_id] = teams(cls, hand_id, *rest, **more)
            self.held[hand_id].clear()  # what was looked at so far was by team, not by seat
            self.look(hand)
            return hand

        monkeypatch.setattr(table_mod.TeamHand, "new", classmethod(spy_teams))
        again = table_mod.TeamHand.load.__func__

        def spy_load(cls, d):  # the server starts again
            hand = again(cls, d)
            self.whole[hand.id] = hand
            return hand

        monkeypatch.setattr(table_mod.TeamHand, "load", classmethod(spy_load))
        stand_in = table_mod.TeamHand.stand_in
        monkeypatch.setattr(table_mod.TeamHand, "stand_in", lambda hand, seat: (stand_in(hand, seat), self.look(hand))[0])

        def after(step):
            def run(hand, *args, **more):
                step(hand, *args, **more)
                self.look(hand)
            return run

        monkeypatch.setattr(table_mod.Hand, "new", spy)
        real = table_mod.Round.new

        def spy_round(round_id, *rest):
            r = real(round_id, *rest)
            self.rounds[round_id] = dict(zip(r.deck["salts"], r.deck["cards"])), {}
            self.look_round(r)
            return r

        def after_round(step):
            def run(r, *args, **more):
                step(r, *args, **more)
                self.look_round(r)
            return run

        def after_deal(step):
            def run(d, *args):
                step(d, *args)
                self.look_deal(d)
            return run

        monkeypatch.setattr(table_mod.Round, "new", spy_round)
        for name in ("bet", "deal_next", "act"):
            monkeypatch.setattr(table_mod.Round, name, after_round(getattr(table_mod.Round, name)))
        real_deal = table_mod.Deal.new

        def spy_deal(deal_id, *rest):
            d = real_deal(deal_id, *rest)
            self.deals[deal_id] = dict(zip(d.deck["salts"], d.deck["cards"], strict=True)), {}, {}
            self.look_deal(d)
            return d

        monkeypatch.setattr(table_mod.Deal, "new", spy_deal)
        monkeypatch.setattr(table_mod.Deal, "set", after_deal(table_mod.Deal.set))
        for name in ("act", "choose_runs", "deal_next", "open_hands", "bid", "close_bids"):
            monkeypatch.setattr(table_mod.Hand, name, after(getattr(table_mod.Hand, name)))
        do_sweat = table_mod.Table._do_sweat

        def sweat(t, p, m, now):
            do_sweat(t, p, m, now)
            self.sweats[t.hand_id].setdefault((p.id, m.person), t.hand.turn)

        monkeypatch.setattr(table_mod.Table, "_do_sweat", sweat)
        do_see = table_mod.Table._do_see_answer

        def see(t, p, m, now):
            x = t.see
            do_see(t, p, m, now)
            if m.ok:
                own = [c["card"] for s in t.hand.view(p.seat)["players"] if s["seat"] == p.seat for c in s["cards"]]
                public = {c["card"] for s in t.hand.view(None)["players"] if s["seat"] == p.seat for c in s["cards"] if "card" in c}  # drawn face up
                one = x["card"] is not None and own[t.seen["order"][str(p.seat)][x["card"]]]
                bought, moves = self.bought.setdefault(t.hand_id, {}).setdefault(p.seat, {}), moves_of(t.hand.view(None), p.seat)
                for card in [one] if one else own:
                    if card not in public:
                        bought.setdefault((card, moves), (t.hand.turn, False))
                sold = {card for card, _ in bought}
                for salt in (salt for salt, card in self.secret[t.hand_id].items() if card in sold):
                    self.since[t.hand_id].setdefault(salt, t.hand.turn)
                self.shown[t.hand_id].setdefault(p.seat, set()).update(salt for salt, card in self.secret[t.hand_id].items() if card in sold or card in public)

        monkeypatch.setattr(table_mod.Table, "_do_see_answer", see)
        do_pay = table_mod.Table._do_sell_pay

        def opened(t, q, do):
            """What one card more, laid open by `do`, allows. Returns the place and its index in their own hand."""
            before = set(t.seen["open"].get(str(q.seat), []))
            do()
            [place] = set(t.seen["open"][str(q.seat)]) - before
            own, index = next(s for s in t.hand.view(q.seat)["players"] if s["seat"] == q.seat)["cards"], t.seen["order"][str(q.seat)][place]
            card = own[index]
            self.bought.setdefault(t.hand_id, {}).setdefault(q.seat, {})[card["card"], moves_of(t.hand.view(None), q.seat)] = t.hand.turn, True
            self.shown[t.hand_id].setdefault(q.seat, set()).update({card["salt"]} | {c["salt"] for c in own if c["visible"]})  # what they drew face up is named with it afterwards
            self.since[t.hand_id].setdefault(card["salt"], t.hand.turn)
            return place, index

        def pay(t, p, m, now):
            x = t._sells().get(m.person)
            place, _ = opened(t, t.people[m.person], lambda: do_pay(t, p, m, now))
            assert x["card"] in (None, place), "another card than the one on offer"

        do_now = table_mod.Table._do_show_now

        def free(t, p, m, now):
            _, index = opened(t, p, lambda: do_now(t, p, m, now))
            assert m.card in (None, index), "another card than the one they chose"

        monkeypatch.setattr(table_mod.Table, "_do_sell_pay", pay)
        monkeypatch.setattr(table_mod.Table, "_do_show_now", free)
        tell = Server._tell

        def told(server, room, *rest):
            tell(server, room, *rest)
            self.sends.append({pid: version for pid, (_, version) in room.sent.items()})

        monkeypatch.setattr(Server, "_tell", told)

    def one_send(self, states):
        """Are these what the players had after one and the same send? A version belongs to one person, and a send may leave the turn as it is
        (somebody's connection, an answer to "run it twice?"), so neither says that two states are of the same moment."""
        have = {st["you"]["id"]: st["version"] for st in states}
        return any(have.items() <= sent.items() for sent in reversed(list(self.sends)))

    def look_round(self, r):
        """What was dealt, by the deck's own order. The last card of the first deal is the bank's second: shut until all is over.
        Baccarat that is peeled: player, banker, player, banker, and the cards after them. One of them is being turned."""
        out = r.deck["order"][:r.used]
        if r.squeezed:
            a, b, c, d, *more = out
            turns = sum(e["type"] == "turn" for e in r.log)
            self.squeezes[r.id, r.turn] = r.deck["salts"][[c, d, *more][turns]]
            out = [[a], [a, b, c], [a, b, c, d]][turns]
        elif not r.done and r.used:
            del out[2 * (len(r.bets) + 1) - 1]
        self.rounds[r.id][1][r.turn, r.done] = {r.deck["salts"][i] for i in out}

    def check_round(self, h, past, peel=None):
        """The salts it may contain. Everything in it is named here."""
        for x in past:
            assert set(x) - {"bankroll"} == ALLOWED_KEYS["house_past"] and all(set(p) - {"bankroll", "side"} == {"person", "name", "bet", "net"} for p in x["players"])  # bankroll: what somebody lost beyond their stack. side: what the side bets won or lost
        if not h:
            return set()
        cards, open_ = self.rounds[h["hand"]][0], self.rounds[h["hand"]][1][h["turn"], h["phase"] == "done"]
        assert set(h) <= ALLOWED_KEYS["house"] and all(set(p) - {"bankroll"} == ALLOWED_KEYS["house_player"] for p in h["players"])
        assert all(set(e) <= ALLOWED_KEYS["house_log"] for e in h["log"])
        assert all(set(x) == ALLOWED_KEYS["house_side"] and (h["phase"] != "bets" or x["made"] is x["net"] is None) for p in h["players"] for x in p["side"])
        assert all(set(x) == ALLOWED_KEYS["house_hand"] for p in h["players"] for x in p["hands"])
        assert h["phase"] == "done" or all(p["net"] is None and all(x["net"] is None for x in p["hands"]) for p in h["players"]) and h["won"] is None
        sent = [*h["cards"], *(c for L in (h["sides"] or {}).values() for c in L), *(c for p in h["players"] for x in p["hands"] for c in x["cards"])]
        down = [c for c in sent if c == {"down": True}]
        if peel or h["game"] == "baccarat":
            squeezed = self.squeezes.get((h["hand"], h["turn"]))
            assert (peel is not None) == (squeezed is not None) == (h["phase"] == "play") and (len(down) == (0 if not peel else 3 if len(open_) == 1 else 1))
            if peel:
                assert set(peel) == {"by", "deadline", "from", "side", "card"} and peel["card"]["salt"] == squeezed and cards[squeezed] == peel["card"]["card"] and set(peel["card"]) == ALLOWED_KEYS["card"]
                assert not any(x["made"] or x["net"] is not None for p in h["players"] for x in p["side"]) or len(open_) == 4, "a side bet before its cards lie open"
        assert (h["game"] == "baccarat" or len(down) == (h["phase"] == "play")) and all(set(c) == ALLOWED_KEYS["card"] and cards[c["salt"]] == c["card"] for c in sent if c not in down)
        assert {c["salt"] for c in sent if c not in down} == open_
        return open_ | ({peel["card"]["salt"]} if peel else set())

    def salts(self):
        """Salt -> card, of everything that was dealt. Made anew only when there is a new hand, round or second deck."""
        size = len(self.rounds), len(self.deals), len(self.secret), sum(map(len, self.secret.values()))
        if self.known[0] != size:
            self.known = size, {salt: card for deck in [*self.secret.values(), *(r[0] for r in [*self.rounds.values(), *self.deals.values()])] for salt, card in deck.items()}
        return self.known[1]

    def look_deal(self, d):
        """Open: what was set, but in Fantasyland only when all is over. Nothing that was thrown away, ever."""
        salts = lambda places: {d.deck["salts"][i] for i in places}
        self.deals[d.id][1][d.turn] = salts(i for b in d.boards.values() if d.done or not b["fantasy"] for r in b["rows"] for i in r)
        self.deals[d.id][2][d.turn] = {s: salts([*b["hand"], *b["dead"], *(i for r in b["rows"] for i in r)]) for s, b in d.boards.items()}

    def check_matches(self, m):
        """Open-face beside the game. Who plays in one sees what a seat of that hand may, and everybody else what a watcher of it may."""
        ok, own = set(), m["you"].get("openface")
        for x in (m["openface"] or {"matches": []})["matches"]:
            assert set(x) == ALLOWED_KEYS["match"] and all(set(p) == ALLOWED_KEYS["match_person"] for p in x["people"]) and all(set(p) == {"person", "name"} for p in x["joining"])
            assert all(set(w) == {"person", "deadline"} for w in x["waiting"]) and set(x["over"] or {"why", "by"}) == {"why", "by"}
            if h := x["hand"]:
                me = next((p["seat"] for p in h["players"] if p["person"] == m["you"]["id"]), None)
                assert not any("stack" in p for p in h["players"])
                for p in h["players"]:
                    p["stack"] = None
                ok |= self.check_deal(h, [], me)
                if len(h["players"]) > 1 and any(p["fantasy"] for p in h["players"]) and h["to_act"] is not None:
                    assert len(x["waiting"]) == 1, "it shows who in Fantasyland is done"
        if own:
            assert not m["you"].get("watching") and set(own) == ALLOWED_KEYS["face_own"] and all(set(a) == ALLOWED_KEYS["face_ask"] for a in [*own["asks"], *([own["sent"]] if own["sent"] else [])])
            assert all(a["by"]["person"] != m["you"]["id"] for a in own["asks"]) and (not own["sent"] or own["sent"]["by"]["person"] == m["you"]["id"])
        return ok

    def check_deal(self, h, past, me):
        """The salts and cards that open-face may contain. Takes out what a joker stands for, which is no card of the deck."""
        ok = set()
        for x in past:
            assert set(x) == ALLOWED_KEYS["ofc_past"] and all(set(p) == {"seat", "person", "name", "fantasy", "result"} for p in x["players"])
            assert all(set(e) == {"seat", "round", "rows"} for e in x["steps"])
            open_ = self.deals[x["hand"]][1]
            ok |= open_[max(open_)]
        for x in [*past, *([h] if h else [])]:
            for p in x["players"]:
                if "result" in p:
                    assert set(p["result"]) == ALLOWED_KEYS["ofc_result"] and all(set(r) == {"name", "royalty", "stands"} for r in p["result"]["rows"])
                    jokers = [r.pop("stands") for r in p["result"]["rows"]]
                    assert x["jokers"] or not any(jokers)
        if not h:
            return ok
        cards, open_, dealt = self.deals[h["hand"]][0], self.deals[h["hand"]][1][h["turn"]], self.deals[h["hand"]][2][h["turn"]]
        over = h["phase"] == "done"
        assert set(h) == ALLOWED_KEYS["ofc"] and all(set(p) == ALLOWED_KEYS["ofc_player"] | ({"result"} if over else set()) for p in h["players"])
        sent = [c for p in h["players"] for r in p["rows"] for c in r]
        if h["mine"] and h["mine"]["rows"] is not None and h["mine"]["now"]:  # still setting in Fantasyland: nothing of the others, anywhere
            assert not any(r for e in h["log"] for r in e["rows"])
            open_ = set()
        assert {c["salt"] for c in sent} == open_ and (h["pairs"] is None) == (not over)
        assert all(not any(p["rows"]) for p in h["players"] if p["fantasy"] and not over)
        assert (h["mine"] is not None) == (not over and me in dealt)
        assert not {e["round"] for e in h["log"]} - ({0, 1, 2, 3, 4, 5} if over else {1, 2, 3, 4, 5})
        if m := h["mine"]:
            assert set(m) == ALLOWED_KEYS["ofc_mine"]
            own = [*m["cards"], *m["dead"], *(c for r in m["rows"] or [] for c in r)]
            assert {c["salt"] for c in own} <= dealt[me]
            sent += own
            ok |= dealt[me]
        assert all(set(c) == ALLOWED_KEYS["card"] and cards[c["salt"]] == c["card"] for c in sent)
        return ok | open_

    def look(self, hand):
        if whole := self.whole.get(hand.id):
            one = whole.one
            self.secret[hand.id] = {salt: card for d in one.decks for salt, card in zip(d["salts"], d["cards"], strict=True)}
            self.held[hand.id][whole.turn] = {seat: {c for c, _ in one.held[i][at:at + 2]} for i, team in enumerate(whole.teams) for at, seat in zip((0, 2), team)}
            self.board[hand.id][whole.turn] = {repr(c) for run in range(one.runs or 1) for c in one.state.whole_board(run)}
            self.dice[hand.id][1][whole.turn] = 0
            self.up[hand.id][whole.turn] = {seat for i in one.shown for seat in whole.teams[i]} if one.to_act is None else set()
            return
        sealed, since = len(self.secret.get(hand.id, ())), self.since[hand.id]
        self.secret[hand.id] = {salt: card for d in hand.decks for salt, card in zip(d["salts"], d["cards"], strict=True)}
        if sealed and len(self.secret[hand.id]) > sealed:  # shuffled again, which seals all 52 anew: a card that was shown is the same card under its new salt
            for mine in self.shown[hand.id].values():
                for old in list(mine):
                    for salt in (salt for salt, card in self.secret[hand.id].items() if card == self.secret[hand.id][old] and salt not in mine):
                        mine.add(salt)
                        if old in since:
                            since.setdefault(salt, since[old])
        self.held[hand.id][hand.turn] = {seat: {c for c, _ in hand.held[i]} for i, seat in enumerate(hand.seats)}
        self.board[hand.id][hand.turn] = {repr(c) for run in range(2 if hand.double else hand.runs or 1) for c in hand.state.whole_board(run)}  # also those that a die took out
        self.dice[hand.id][1][hand.turn] = hand.thrown
        self.up[hand.id][hand.turn] = {hand.seats[i] for i in hand.shown} if hand.to_act is None else set()
        if hand.auction:
            a = hand.auction
            self.lots[hand.id][hand.turn] = set(a["lots"]) if a["phase"] != "over" or hand.done else set()
            self.bids[hand.id] = a["phase"] != "bids", {hand.seats[i]: n for i, n in a["bids"].items()}
            for lot, i in a["taken"].items() if a["phase"] != "over" else ():  # from then on it is in the hand, or was passed on or thrown away
                self.held[hand.id][hand.turn][hand.seats[i]].add(a["lots"][lot])
        for i in hand.opened:  # by a roll, for which the host's setting is the consent; a fold does not take that back
            cards = {c for c, _ in hand.held[i]}
            self.shown[hand.id][hand.seats[i]] = {salt for salt, card in self.secret[hand.id].items() if card in cards}
            for salt in self.shown[hand.id][hand.seats[i]]:
                self.since[hand.id].setdefault(salt, hand.turn)
        if hand.offer:
            i, card = hand.offer
            self.held[hand.id][hand.turn][hand.seats[i]].add(card)
            self.open[hand.id].setdefault(card, hand.turn)

    def dealt(self, hid):
        """The cards after the hole cards, in order, without those that went into hands in a draw. Not once the discards were shuffled."""
        turns = self.held[hid]
        holes = sum(map(len, turns[0].values())) + len(self.lots[hid].get(0, ()))
        drawn = {c for hands in turns.values() for cards in hands.values() for c in cards}
        return [c for c in self.order[hid][holes:] if c not in drawn] if len(self.secret[hid]) == 52 else None

    def chosen(self, hand):
        """The salts shown by choice, by a roll or for money, as far as they are open in this hand by now."""
        since = self.since[hand["hand"]]
        return {salt for salts in self.shown[hand["hand"]].values() for salt in salts if (since[salt] <= hand["turn"] if salt in since else hand["done"])}

    def seen_open(self, hand):
        return {c for c, turn in self.open[hand["hand"]].items() if turn <= hand["turn"]} | self.middle(hand)

    def middle(self, hand):
        """What everybody sees of an auction. Nothing from the moment the picks are turned over until the hand is done."""
        return self.lots[hand["hand"]].get(hand["turn"], set())

    def check_auction(self, state):
        """A bid is its owner's until all are in, and the picks are nobody's to see again before the hand is over."""
        for hand in [state["hand"], *state["history"]]:
            if not hand or "auction" not in hand:
                continue
            a, cards = hand["auction"], self.secret[hand["hand"]]
            assert set(a) == ALLOWED_KEYS["auction"]
            assert (a["bids"] is None) == (a["phase"] == "bids") and all(set(b) == {"seat", "amount"} for b in a["bids"] or [])
            assert a["phase"] != "bids" or not any(e["type"] == "bid" for e in hand["log"]) and all(p["bet"] in (0, *(e["amount"] for e in hand["log"] if "amount" in e)) for p in hand["players"])
            assert (a["lots"] is None) == (a["phase"] == "over" and not hand["done"])
            assert all(set(x) == {"cards", "seat"} for x in a["lots"] or [])
            sent = [c for x in a["lots"] or [] for c in x["cards"]]
            assert all(set(c) == ALLOWED_KEYS["card"] and cards[c["salt"]] == c["card"] for c in sent) and {c["card"] for c in sent} == self.middle(hand)
            assert all(set(e) == {"type", "seat"} for e in hand.get("log", []) if e["type"] == "take") and "turned" not in a
        if "bid" in state:
            h, me = state["hand"], state["you"]["seat"]
            assert set(state["bid"]) == {"most", "yours"} and h["auction"]["phase"] == "bids"
            assert (state["bid"]["yours"] is not None) == (me in h["auction"]["said"])
            assert state["bid"]["yours"] in (None, self.bids[h["hand"]][1].get(me))

    def check_dice(self, state):
        """Crayfish: a die is nobody's to know before it is thrown, and no field but its own says anything about it. Returns the salts of those that were, and all seals."""
        salts, seals = set(), set()
        for hand, rabbit in [(state["hand"], state["rabbit"]), *((h, h["rabbit"]) for h in state["history"])]:
            dice, turns = self.dice[hand["hand"]] if hand else ([], {})
            assert not hand or ("dice" in hand) == bool(dice)
            if not dice:
                assert not hand or not any("n" in e for e in hand.get("log", [])) and not (rabbit and "dice" in rabbit)
                continue
            d, truth, n = hand["dice"], [{**x, "i": 52 + i} for i, x in enumerate(dice)], turns[hand["turn"]]
            assert set(d) == ALLOWED_KEYS["dice"] and all(set(x) == ALLOWED_KEYS["die"] for x in d["thrown"])
            assert d["thrown"] == truth[:n] and d["out"] == sorted({x["n"] - 1 for x in truth[:n]} - {5})
            assert [e["n"] for e in hand.get("log", []) if e["type"] == "die"] == [x["n"] for x in truth[:n]] or "log" not in hand
            assert len(d["seals"]) == len(truth) and all(seal(x["salt"], x["i"], f"d{x['n']}") == s for x, s in zip(truth, d["seals"]))
            if rabbit and "dice" in rabbit:
                assert hand["done"] and rabbit["dice"] == truth[n:]
            seals |= set(d["seals"])
            salts |= {x["salt"] for x in (truth if rabbit else truth[:n])}
        return salts, seals

    def passed(self, hid, turn, me):
        """What this seat gave and got when cards went from hand to hand, from the hands themselves: [{to, gave, from, got}]."""
        out, turns = [], sorted(t for t in self.held[hid] if t <= turn)
        for a, b in zip(turns, turns[1:]):
            was, now = self.held[hid][a], self.held[hid][b]
            if gave := was[me] - now[me]:
                got = now[me] - was[me]
                [to], [giver] = [s for s in now if s != me and gave <= now[s]], [s for s in was if s != me and got <= was[s]]
                assert len(gave) == len(got)
                out.append({"to": to, "gave": gave, "from": giver, "got": got})
        return out

    def check_pass(self, hand, me):
        """While everybody chooses, only that they have is told. Your own choice and what you passed before are for you. Returns those cards."""
        hid, ok, choosing = hand["hand"], set(), any("ready" in s for s in hand["players"])
        for s in hand["players"]:
            assert ("ready" in s) == (choosing and not s["folded"]) and s.get("ready") in (None, True, False)
            if choosing:
                assert not s["shown"] and (s["seat"] == me or all(c == {"down": True} for c in s["cards"])), "a card is open before the last pass"
            if s["seat"] != me:
                assert "passed" not in s and "passing" not in s, "what somebody else passes"
                continue
            now = self.held[hid][hand["turn"]][me]
            assert set(s.get("passing", ())) <= now and ("passing" in s) <= (s.get("ready") is True)
            sent = [{**x, "gave": set(x["gave"]), "got": set(x["got"])} for x in s.get("passed", [])]
            want = self.passed(hid, hand["turn"], me) if "pass" in game_of(hand["game"]).recipe.steps else []
            if want and hand["done"] and "passed" not in s:  # a while after the hand their own view of it is gone, and they get what everybody gets
                assert s["shown"] or all(c == {"down": True} for c in s["cards"])
                continue
            assert sent == want
            ok = {c for x in sent for c in x["gave"] | x["got"]}
        return ok

    def check_hand(self, hand, me, shown=None, asking=False):
        """`me` is the viewer's seat, or None for the public version kept in history."""
        hid = hand["hand"]
        held, seen, chosen = self.held[hid][hand["turn"]], self.seen_open(hand), self.chosen(hand)
        folded = {s["seat"] for s in hand["players"] if s["folded"]}
        standing = {s["seat"] for s in hand["players"]} - folded
        for s in hand["players"]:
            for c in s["cards"]:
                if c == {"down": True}:
                    continue
                own = s["seat"] == me
                assert set(c) == ALLOWED_KEYS["card"] or own and set(c) == ALLOWED_KEYS["card"] | {"visible"}
                assert self.secret[hid][c["salt"]] == c["card"]
                assert c["card"] in held[s["seat"]]
                rolled = "roll" in hand and c["salt"] in chosen  # the roll opened these, also the one the roll folds
                if not own and c["card"] in seen and not s["shown"] and not rolled:
                    assert (c is s["cards"][-1] or "auction" in hand) and s["seat"] in standing, "an open card is the last one, and gone after a fold"
                elif not own and not rolled:
                    assert hand["done"] or hand["to_act"] is None, "an opponent's card before the hand ended or everyone was all in"
                    assert s["seat"] in standing and len(standing) > 1, "a folded or uncontested hand was sent"
                    assert s["shown"] and not s["mucked"] and s["seat"] in self.up[hid][hand["turn"]]
        if not hand["done"]:  # shown for money: exactly what the owners said yes to, by name alone
            for seat in {*(shown or {}), *map(str, self.bought.get(hid, {}))}:
                bought = {c: x for (c, moves), x in self.bought[hid].get(int(seat), {}).items() if moves == moves_of(hand, int(seat))}  # they drew or passed since: over
                seen = {c["card"] for c in (shown or {}).get(seat, [])}
                before = {c for c, x in bought.items() if x[0] < hand["turn"]}
                assert (before <= seen or "auction" in hand) and seen <= {c for c, x in bought.items() if x[0] <= hand["turn"]}
                assert not asking or seen <= before | {c for c, x in bought.items() if x[1]}, "a card before the yes"  # one offer a turn: while it is open none of this turn's can lie open
            assert all(set(c) == {"card", "place"} for cards in (shown or {}).values() for c in cards)
            return
        for seat, cards in (shown or {}).items():
            assert {c["salt"] for c in cards} <= self.shown[hid].get(int(seat), set())
            two = game_of(hand["game"]).cut if next(s for s in hand["players"] if s["seat"] == int(seat)).get("split") else 0  # the picked ones first
            assert cards == [c for part in (cards[:two], cards[two:]) for c in sorted(part, key=lambda c: c["card"])] and all(set(c) == ALLOWED_KEYS["card"] for c in cards)

    def check_sweats(self, state, me):
        """Who shows whom is for everybody. The cards are for that one person, only while they are out of a hand that runs. Returns those cards."""
        hand, you, ok = state["hand"], state["you"]["id"], set()
        if not hand or hand["done"]:
            assert state["sweats"] == []
            return ok
        hid, out = hand["hand"], {s["person"]: s["folded"] for s in hand["players"]}
        told, turns = {(x["from"], x["to"]) for x in state["sweats"]}, self.sweats[hid]
        assert {p for p in turns if turns[p] < hand["turn"]} <= told <= {p for p in turns if turns[p] <= hand["turn"]}, "not what the owners chose"
        for x in state["sweats"]:
            assert set(x) == {"from", "to"} | ({"cards"} if x["to"] == you else set()), "the cards are for one person only"
            assert (x["from"], x["to"]) in self.sweats[hid] and out[x["to"]], "to somebody who is still in, or by nobody's choice"
            if x["to"] == you:
                seat = next(s["seat"] for s in hand["players"] if s["person"] == x["from"])
                assert seat != me and {c["card"] for c in x["cards"]} == self.held[hid][hand["turn"]][seat]
                assert all(set(c) == ALLOWED_KEYS["card"] and self.secret[hid][c["salt"]] == c["card"] for c in x["cards"])
                ok |= {c["card"] for c in x["cards"]}
        return ok

    def entitled(self, state, me):
        """Every salt this state may contain."""
        shown_to_me = self.check_sweats(state, me)
        salts = {salt for salt, card in self.secret[state["hand"]["hand"]].items() if card in shown_to_me} if shown_to_me else set()
        hands = [(state["hand"], state["shown"], me, state["rabbit"])] if state["hand"] else []
        hands += [(h, h["shown"], None, h["rabbit"]) for h in state["history"]]
        for hand, shown, seat, rabbit in hands:
            hid = hand["hand"]
            self.check_hand(hand, seat, shown, asking=state.get("see") is not None)
            held, board, after = self.held[hid][hand["turn"]], [c["card"] for c in hand["board"]], self.dealt(hid)
            ok = self.board[hid][hand["turn"]] | self.seen_open(hand)
            assert {c["card"] for b in hand.get("boards", [hand["board"]]) for c in b} == self.board[hid][hand["turn"]]
            double = bool(hand.get("double"))
            if double:  # all of a street to the first board, then as many to the second
                full = after and [[after[i] for i in row if i < len(after)] for row in (two_boards(game_of(hand["game"]).recipe.deals))]
                one, two = ([c["card"] for c in b] for b in hand["boards"])
                assert board == one and len(one) == len(two) and (after is None or [one, two] == [row[:len(one)] for row in full])
            assert double or after is None or board == after[:len(board)]
            if "boards" in hand and not double:
                one, two = ([c["card"] for c in b] for b in hand["boards"])
                shared = next((i for i, (a, b) in enumerate(zip(one, two)) if a != b), len(two))
                assert hand["boards"][0] == hand["board"] and (len(one) == game_of(hand["game"]).board or two == one[:len(two)])
                assert after is None or two[shared:] == after[len(one):len(one) + len(two) - shared]
            if rabbit:
                assert hand["done"] and set(rabbit) - {"dice"} == {"by", "cards"} and rabbit["by"] == self.hunted[hid]
                assert all(set(c) == ALLOWED_KEYS["card"] and self.secret[hid][c["salt"]] == c["card"] for c in rabbit["cards"])
                came, lack = [c["card"] for c in rabbit["cards"]], game_of(hand["game"]).board - len(board)
                assert len(came) == lack * (1 + double)
                assert after is None or came == (sum((row[len(board):] for row in full), []) if double else after[len(board):len(board) + lack])
                ok |= {c["card"] for c in rabbit["cards"]}
            live = [held[s["seat"]] for s in hand["players"] if not s["folded"]]
            assert len(self.secret[hid]) > 52 or not set(board) & self.lots[hid].get(0, set()), "a card of the auction on the board"
            assert not set(board) & set().union(*live, *(held.values() if after is not None else [])), "a hole card on the board"
            ok |= held.get(seat, set()) | self.check_pass(hand, seat)
            if hand["done"] or hand["to_act"] is None:
                ok |= set().union(*(held[s["seat"]] for s in hand["players"] if s["shown"] and not s["folded"] and s["seat"] in self.up[hid][hand["turn"]]))
            salts |= {salt for salt, card in self.secret[hid].items() if card in ok}
            salts |= self.chosen(hand)
        return salts

    def check_frame(self, text, me):
        m = json.loads(text)
        if m.get("type") != "state":
            assert set(m) <= {"re", "ok", "error", "version"}, m
            return
        assert set(m) <= ALLOWED_KEYS["state"]
        assert all(set(w) == ALLOWED_KEYS["watcher"] for w in m["watchers"])
        assert all(set(x) == {"id", "payer", "to", "amount", "by"} for x in m["payments"])
        if m["you"].get("watching"):  # as if nobody had asked: only what is public, and none of the parts for players
            assert me is None and set(m["you"]) == {"id", "name", "watching", "can", "asked", "back", "wait"}
            assert set(m) == ALLOWED_KEYS["state"] - PLAYERS_ONLY
            assert all(set(x) - {"mine"} == ALLOWED_KEYS["line"] for x in m["ledger"])  # nothing of a bankroll, not even what came from one
            assert not any("yours" in (m[k] or {}) for k in ("flip", "run_twice", "choosing")) and "pressed" not in (m["choosing"] or {}) and not (m["house"] or {}).get("most") and not (m["house"] or {}).get("legal")
            assert not any("visible" in c for h in [m["hand"], *m["history"]] if h for p in h["players"] for c in p["cards"])
        assert set(m["you"].get("craps") or {}) <= {"left", "most", "offer", "on"}
        if c := m["craps"]:
            assert set(c) == ALLOWED_KEYS["craps"] and all(set(x) == ALLOWED_KEYS["craps_person"] for x in c["people"]) and set(c["last"] or ALLOWED_KEYS["craps_last"]) == ALLOWED_KEYS["craps_last"] and set(c["over"] or {"why", "net", "back"}) == {"why", "net", "back"}
            assert not c["last"] or c["last"]["roll"] == c["roll"] - 1
            assert all(set(x["bets"]) - {"on"} <= ALLOWED_KEYS["craps_bets"] for x in c["people"]) and all(set(x) == ALLOWED_KEYS["craps_roll"] and x["roll"] < c["roll"] for x in c["rolls"])
            for x in (c["last"] or {"people": []})["people"]:
                assert set(x) == {"person", "name", "net", "won", "lost", "back"} and all(set(x[k]) <= ALLOWED_KEYS["craps_bets"] for k in ("won", "lost", "back"))
        for hand in [m["hand"], *m["history"]]:
            if hand:
                assert set(hand) <= ALLOWED_KEYS["hand"] | ({"shown", "rabbit", "pays", "squid", "winner"} if hand is not m["hand"] else set())
                assert all(set(s) - {"split", "ready", "passed", "passing"} - ({"partner", "decides"} if game_of(hand["game"]).team else set()) == ALLOWED_KEYS["player"] for s in hand["players"])  # split: that they have, not how. The others: check_pass
                assert all(set(w) - {"run"} == ALLOWED_KEYS["win"] and ("run" in w) == ("boards" in hand and (not hand.get("double") or w["hand"] is not None)) for w in hand["wins"])
                assert all(set(e) <= ALLOWED_KEYS["log"] or e["type"] == "die" and set(e) == {"type", "n"} or set(e) == {"type", "seat", "card"} and e["type"] == "draw_open"
                           and set(e["card"]) == ALLOWED_KEYS["card"] for e in hand.get("log", []))
                assert all(w["hand"] is None or not re.search(rf"\b{CARD.pattern}\b", w["hand"]) for w in hand["wins"])
        for pay in [*m["pays"], *(x for h in m["history"] for x in h["pays"])]:
            assert set(pay) - {"bankroll"} == ALLOWED_KEYS["pay"] | {"streak": {"won"}, "see": {"to", "to_name", "cards"}, "colour": {"colour", "wins"}}.get(pay["kind"], set()) and all(set(x) == {"from", "to", "amount", "squids"} for x in pay["moves"])
            assert all(set(x) == {"seat", "person", "name", "paid", "amount"} for x in pay.get("bankroll", []))
        assert m["see"] is None or set(m["see"]) == {"by", "to", "amount", "card", "until"} | ({"no", "yours"} if m["see"]["to"] == m["you"]["id"] else set()), "only its owner knows of an answer"
        for x in m["sells"]:  # what is on offer: a place at most. Which card it is only its owner knows
            assert set(x) - ({"yours"} if x["person"] == m["you"]["id"] else {"pay"}) == {"person", "n", "amount", "card"} and type(x["card"]) in (int, type(None)) and type(x.get("yours")) in (int, type(None))
        assert m["you"].get("sell") is None or set(m["you"]["sell"]) == {"no", "at", "cards", "changes"} and type(m["you"]["sell"]["changes"]) is int and all(type(k) is int for k in m["you"]["sell"]["cards"])
        # Red or black: until the flop who has which colour, then who won. Never that a pick is one for every hand, or that somebody may not make one.
        flop = m["hand"] and not m["hand"]["done"] and len(m["hand"]["board"]) >= 3
        assert m["red_black"] is None or flop and set(m["red_black"]) == {"colour", "wins"} and all(set(x) == {"person", "name", "amount"} for x in m["red_black"]["wins"])
        assert all(set(x) == {"person", "name", "colour", "amount"} for x in m["red_black_picks"]) and not (m["red_black_picks"] and (flop or not m["hand"] or m["hand"]["done"]))
        mine = m["you"].get("red_black") or {}
        assert flop or [x["colour"] for x in m["red_black_picks"] if x["person"] == m["you"]["id"]] == [mine.get("pick")] * bool(mine.get("pick"))
        assert m["you"].get("red_black") is None or set(m["you"]["red_black"]) == {"amount", "pick", "flop"} and bool(m["you"]["red_black"]["flop"]) <= bool(flop)
        assert "see" not in m.get("legal", {}) or set(m["legal"]["see"]) == {"person", "most"}
        assert m["passing"] is None or set(m["passing"]) == {"waiting"} and all(set(x) == {"seat", "deadline", "bank_deadline"} for x in m["passing"]["waiting"]) \
            and [x["seat"] for x in m["passing"]["waiting"]] == (sorted(s["seat"] for s in m["hand"]["players"] if s.get("ready") is False) if m["hand"] else [x["seat"] for x in m["passing"]["waiting"]])
        assert m["round"] is None or set(m["round"]) == {"kind", "amount", "cap", "total", "remain", "stake", "need", "people", "left"} and all(set(x) == {"person", "won", "aside"} for x in m["round"]["people"]) \
            and all(set(x) == {"person", "name", "aside"} for x in m["round"]["left"])
        assert m["streak"] is None or set(m["streak"]) == {"person", "won", "next"}
        # That somebody is not in, and who, is for the host. How far past a limit it goes is for that player.
        assert set(m["sides"]) == {"asked", "on", "wait"} and all(set(x) == {"terms", "game", "amount", "squids", "most"} for x in m["sides"]["asked"])
        assert "sides" not in m["you"] or all(set(x) == {"terms", "answer", "ask", "over"} for x in m["you"]["sides"])
        assert ("sides_said" in m) == (m["you"]["id"] == m["table"]["host"]) and all(set(x) == {"terms", "no", "open"} for x in m.get("sides_said", []))
        assert all(x is None or set(x) == {"seat", "person", "stake", "got", "held", "why"} for x in [m["squid"], *(h["squid"] for h in m["history"])])
        assert all(set(p) - {"bot", "leaving", "leaving_hands"} == ALLOWED_KEYS["person"] - {"leaving", "leaving_hands"} for p in m["people"])
        assert all(set(x) - {"side", "mine", "beside"} == ALLOWED_KEYS["line"] and ("mine" not in x or m["you"].get("watching")) for x in m.get("ledger", [])) and sum(x["net"] for x in m.get("ledger", [])) == 0
        assert all(set(r) == ALLOWED_KEYS["rebuy"] for r in m.get("rebuys", []))
        assert all(set(r) == ALLOWED_KEYS["bankroll"] for r in m.get("bankrolls", []))
        self.check_auction(m)
        ok_dice, dice_seals = self.check_dice(m)
        ok = self.entitled(m, me) | self.check_round(m["house"], m["house_past"], m["peel"] if m["house"] else None) | self.check_deal(m["ofc"], m["ofc_past"], me) | self.check_matches(m)
        assert sum(map(bool, (m["house"], m["hand"], m["ofc"]))) < 2 and all(set(x) == {"person", "cards"} for x in m["fantasyland"])
        every = self.salts()
        ok_cards = {every[s] for s in ok}
        for hand in [m["hand"], *m["history"]]:  # drawn apart from the deck and said to all, so it may be anybody's: the only card without a salt
            if hand and "bounty_card" in hand:
                assert hand.pop("bounty_card") == self.named[hand["hand"]]
        # Whatever the field, however it got there:
        seals = dice_seals | {s for deck in (m["hand"] or {}).get("seals", []) for s in deck} | set((m["house"] or {}).get("seals", [])) | set((m["ofc"] or {}).get("seals", [])) | {s for x in (m["openface"] or {"matches": []})["matches"] for s in (x["hand"] or {"seals": []})["seals"]}
        for s in strings(m):
            if CARD.fullmatch(s):
                assert s in ok_cards, "a card that is not theirs to see"
            elif HEX32.fullmatch(s):
                assert s in ok | ok_dice, "a salt that is not theirs to see"
            elif HEX64.fullmatch(s):
                assert s in seals, "a hash that is not a seal"
        assert not salts_in(text, every.keys()) - ok, "a salt inside something else"
        assert not [x["salt"] for dice, _ in self.dice.values() for x in dice if x["salt"] in text and x["salt"] not in ok_dice]


def blind_rows(h):
    """Who still sets in Fantasyland is sent no row of anybody. The rows are taken out of h: what the others see is returned, None for who is blind."""
    if not h:
        return None
    rows = [[p.pop("rows") for p in h["players"]], [x.pop("rows") for x in h["log"]]]
    if h["mine"] and h["mine"]["rows"] is not None and h["mine"]["now"]:
        assert not any(r for x in rows for three in x for r in three), "a look at the others from Fantasyland"
        return None
    return rows


def neutral(state, seat):
    """What is left after removing everything that is meant to differ between viewers."""
    s = json.loads(json.dumps(state))
    for key in ("version", "now", "you", "bid", "legal", "requests", "pin_locked", "merged", "phones", "credits", "sides_said", "comes_back", "docket", "likes", "next_settings", "chips_next"):
        s.pop(key, None)
    (s["run_twice"] or {}).pop("yours", None)
    for key in ("no", "yours"):
        (s["see"] or {}).pop(key, None)
    for x in s["sweats"]:
        x.pop("cards", None)
    for h in (s["ofc"], *(x["hand"] for x in (s["openface"] or {"matches": []})["matches"])):
        blind_rows(h)
        (h or {}).pop("mine", None)
    if s["hand"]:
        for p in s["hand"]["players"]:
            p.pop("passed", None), p.pop("passing", None)
            if p["shown"]:
                p["cards"] = sorted(({k: c[k] for k in c if k != "visible"} for c in p["cards"]), key=str)
            elif p["seat"] == seat and s["hand"]["to_act"] is None and not s["passing"] and (s["hand"].get("auction") or {}).get("phase") not in ("bids", "look"):
                p["cards"] = []
            elif p["seat"] == seat and not s["hand"]["done"]:
                p["cards"] = [] if p["folded"] else [{k: c[k] for k in c if k != "visible"} if c["visible"] else {"down": True} for c in p["cards"]]
    return s


def differing(a, b, at=""):
    """Where two states differ: the names of the fields, never what is in them."""
    if type(a) is type(b) is dict:
        return {x for k in {*a, *b} for x in (differing(a[k], b[k], f"{at}.{k}") if k in a and k in b else {f"{at}.{k}"})}
    if type(a) is type(b) is list and len(a) == len(b):
        return {x for c, d in zip(a, b) for x in differing(c, d, at + "[]")}
    return set() if a == b else {at}


def play_hand(ref, players, mood, rng, draw=None):
    """`draw`: takes the turn of a player who may draw, or has an open card to keep or refuse."""
    while True:
        def settled():
            states = [p.state for p in players]
            hands = [st["hand"] for st in states]
            if any(h is None for h in hands) or len({(h["hand"], h["turn"], h["done"]) for h in hands}) != 1:
                return False
            return hands[0]["hand"] != getattr(ref, "last", None) and ref.one_send(states) and states

        def shown():
            """Everybody has seen the last hand end. How long its end stays on the table is only the clock's."""
            if all((h := p.state["hand"]) and h["done"] and h["hand"] == getattr(ref, "last", None) for p in players):
                players[0].site.skip(players[0].state["hand"])
        states = wait_for(settled, 12, shown)
        hand = states[0]["hand"]
        if hand["done"]:
            ref.last = hand["hand"]
            return
        views = [neutral(st, st["you"]["seat"]) for st in states]
        assert all(v == views[0] for v in views), f"two players were told different things: {sorted(set().union(*(differing(views[0], v) for v in views)))}"
        for q in players:  # red or black: everybody learns the pick. Of one for every hand nobody else gets so much as a message
            if (x := q.state["you"]["red_black"]) and x["pick"] is None and rng.random() < .3:
                r = q.send("red_black", hand=hand["hand"], colour=(colour := rng.choice(["red", "black"])))
                assert r.get("ok") or r["error"] in ("stale", "illegal")
                if r.get("ok") and hand["to_act"] is not None:
                    wait_for(lambda: all([x["colour"] for x in o.state["red_black_picks"] if x["person"] == q.state["you"]["id"]] == [colour] for o in players))
            elif q.state["table"]["red_black"] and rng.random() < .05:
                was = [o.state["version"] for o in players if o is not q]
                assert q.send("red_black_keep", colour=rng.choice(["red", "black", None])).get("ok")
                assert hand["to_act"] is None or [o.state["version"] for o in players if o is not q] == was
        if states[0]["passing"]:  # everybody still in, all at once
            assert {q.state["you"]["seat"] for q in players if "legal" in q.state} == {s["seat"] for s in hand["players"] if not s["folded"]}
            draw(None)
            continue
        if hand["to_act"] is None and (hand.get("auction") or {}).get("phase") == "bids":
            for q in players:
                if (b := q.state.get("bid")) and b["yours"] is None and q.state["hand"]["hand"] == hand["hand"]:
                    r = q.send("bid", hand=hand["hand"], amount=rng.choice([0, b["most"], rng.randint(0, b["most"])]))
                    assert r.get("ok") or r["error"] == "stale"
            wait_for(lambda: all(q.state["hand"]["turn"] != hand["turn"] or q.state["hand"]["done"] for q in players))
            continue
        if hand["to_act"] is None:  # "run it twice?", or the rest of the board is coming
            assert not any("legal" in st for st in states)
            for q, st in zip(players, states):
                if st["run_twice"] and st["run_twice"].get("yours", 0) is None:
                    r = q.send("run_twice", yes=mood() < .95)  # .9: who plays carefully says yes too, or no hand is run twice
                    assert r.get("ok") or r["error"] == "stale"  # somebody wanted it once, and that was that
            wait_for(lambda: all(q.state["hand"]["turn"] != hand["turn"] or q.state["hand"]["done"] for q in players), idle=lambda: players[0].site.skip(hand))
            continue
        if rng.random() < .15 and (may := [q for q in players if (x := q.state["you"].get("sell")) and not x["no"] and not x["at"]]):  # somebody sells a look, and somebody else pays
            q = rng.choice(may)
            p, seat, had = rng.choice([x for x in players if x is not q and x.state["you"]["seat"] in {y["seat"] for y in hand["players"]}]), str(q.state["you"]["seat"]), len(q.state["shown"].get(str(q.state["you"]["seat"]), []))
            assert q.send("sell", hand=hand["hand"], card=rng.choice([None, *q.state["you"]["sell"]["cards"]]), amount=1).get("ok")
            wait_for(lambda: all(any(x["person"] == q.id for x in y.state["sells"]) for y in players))
            offer = next(x for x in p.state["sells"] if x["person"] == q.id)
            assert p.send("sell_pay", hand=hand["hand"], person=q.id, n=offer["n"]).get("ok")
            wait_for(lambda: all(len(y.state["shown"].get(seat, [])) > had and not any(x["person"] == q.id for x in y.state["sells"]) for y in players))
            continue
        if rng.random() < .1 and (may := [q for q in players if (x := q.state["you"].get("sell")) and not x["no"]]):  # somebody shows a card for nothing
            q = rng.choice(may)
            seat, mine = str(q.state["you"]["seat"]), q.state["you"]["sell"]
            had = len(q.state["shown"].get(seat, []))
            assert q.send("show_now", hand=hand["hand"], card=rng.choice([None, *mine["cards"]]), changes=mine["changes"]).get("ok")
            wait_for(lambda: all(len(y.state["shown"].get(seat, [])) > had for y in players))
            continue
        p = actor(players)
        legal = p.state["legal"]
        assert sum("legal" in q.state for q in players) == 1
        if legal.get("take"):
            assert p.send("act", hand=hand["hand"], turn=hand["turn"], action="take", cards=[rng.choice(legal["take"])]).get("ok")
            wait_for(lambda: all(q.state["hand"]["turn"] > hand["turn"] for q in players))
            continue
        if legal["draw"] or legal["draw_keep"]:
            draw(p)
            continue
        if (may := legal.get("see")) and rng.random() < .5:  # money to see a card, and a yes most of the time
            owner = next(q for q in players if q.id == may["person"])
            seat = str(owner.state["you"]["seat"])
            before = p.state["shown"].get(seat, [])
            down = [i for i, c in enumerate(next(x["cards"] for x in p.state["hand"]["players"] if str(x["seat"]) == seat)) if c.get("down") and i not in [c["place"] for c in before]]
            assert p.send("see_ask", turn_id=p.state["turn_id"], card=rng.choice([*down, None]), amount=1).get("ok")
            wait_for(lambda: all(q.state["see"] for q in players))
            if rng.random() < .7:
                assert owner.send("see_answer", turn_id=owner.state["turn_id"], ok=True).get("ok")
                wait_for(lambda: all(q.state["see"] is None and len(q.state["shown"].get(seat, [])) > len(before) for q in players))
                continue
            assert owner.send("see_answer", turn_id=owner.state["turn_id"], ok=False).get("ok")
        roll = mood()
        r = legal["raise"]
        if r and roll < 0.3:
            amount = rng.choice([r["min"], r["min"], r["pot"] or r["min"], r["max"]])
            reply = act(p, r["kind"], max(r["min"], min(r["max"], amount)))
        elif legal["call"] is not None and roll < 0.5 or not legal["check"] and legal["call"] is None:
            reply = act(p, "fold")
        else:
            reply = act(p, "check" if legal["check"] else "call")
        assert reply.get("ok"), reply


@pytest.mark.parametrize("game, seed", [*((g, s) for g in ("nlhe", "plo") for s in range(4)), ("plo5", 2), ("plo6", 3), ("omahabac", 1), ("omahajack", 2), ("tictac", 1), ("tictac", 3), ("tesseract", 0), ("tesseract", 1), ("teamplo", 0), ("teamplo", 3), ("plo8", 0), ("plo8", 3), ("bigo", 1), *((g, s) for g in ("auction", "auctionplo", "crayfish") for s in range(4))])
def test_full_hands_never_leak_a_card(tmp_path, monkeypatch, game, seed):
    ref = Referee()
    ref.watch(monkeypatch)
    rng = random.Random(seed)  # choices only; cards are really random
    n = [4 if game == "teamplo" else 2, 3, 5, 6][seed]
    with site(tmp_path / "p.db", clock=Clock(turn=30, bank=30, between_hands=1, runout=0.05, look=0.05, throw=0.05)) as s:
        players = table(s, n, games=[game], run_twice="ask", bounty_card=9, hot_streak=4, red_black=True, side="stand" if seed % 2 else "squid", side_amount=5)
        endings = set()
        players[0].do("start")
        for number in range(12):
            # Mostly random play, but every run sees a hand nobody folds and one that everybody folds.
            play_hand(ref, players, lambda: {3: 0.9, 4: 0.4}.get(number, rng.random()), rng)
            done = players[0].state["hand"]
            endings.add("showdown" if any(p["shown"] for p in done["players"]) else "uncontested")
            if number % 3 == 0:  # somebody shows one card by choice
                p = rng.choice(players)
                own = next(q for q in p.state["hand"]["players"] if q["seat"] == p.state["you"]["seat"])
                assert own["cards"], "your own cards must still be there to show"
                ref.shown[done["hand"]].setdefault(p.state["you"]["seat"], set()).add(own["cards"][1]["salt"])
                assert p.send("show", cards=[1]).get("ok")
            if (len(done["board"]) < game_of(game).board or len(done.get("dice", {}).get("thrown", "12")) < 2) and number % 2 == 0:
                ref.hunted[done["hand"]] = players[-1].id
                assert players[-1].send("rabbit", hand=done["hand"]).get("ok")
            for p in players[0].state["people"]:
                if p["stack"] < 200:
                    players[0].do("set_stack", person=p["id"], stack=1000)
        assert endings == {"showdown", "uncontested"}
    frames = 0
    for p in players:
        for text in p.got:
            m = json.loads(text)
            if m.get("type") == "state":
                ref.check_frame(text, m["you"]["seat"])
                frames += 1
    assert frames > 100
    # The referee itself must be able to fail: slip one hidden card into a good frame.
    spy = players[1]
    seat = spy.state["you"]["seat"]
    fake = next(m for m in map(json.loads, reversed(spy.got)) if m.get("hand"))
    fake["history"] = []  # ten hands together may well have shown all 52 cards
    ref.check_frame(json.dumps(fake), seat)
    hidden = next(card for salt, card in ref.secret[fake["hand"]["hand"]].items()
                  if card not in json.dumps(fake) and salt not in ref.entitled(fake, seat))
    fake["log"].append({"at": 1, "text": hidden})
    with pytest.raises(AssertionError, match="not theirs"):
        ref.check_frame(json.dumps(fake), seat)
    salt = next(salt for salt, card in ref.secret[fake["hand"]["hand"]].items() if card == hidden)
    for text in (salt, f"see {salt}.", f"x{salt}y", f"00f{salt}9a"):
        fake["log"][-1]["text"] = text
        with pytest.raises(AssertionError, match="not theirs" if text == salt else "inside something else"):
            ref.check_frame(json.dumps(fake), seat)


def test_a_salt_is_found_wherever_it_is():
    """The quick search says the same as looking for each one."""
    rng, found = random.Random(1), 0
    for _ in range(300):
        salts = [rng.randbytes(16).hex() for _ in range(40)]
        parts = [rng.randbytes(n).hex() for n in (3, 15, 16, 17, 32)]
        for s in rng.sample(salts, rng.randint(0, 3)):
            parts.append(rng.choice([s, f"x{s}y", rng.randbytes(2).hex() + s + "a", s + s, s[1:], s + rng.choice(salts)]))
        rng.shuffle(parts)
        text = rng.choice(['","', " ", "-", "", "g"]).join(parts)
        want = {s for s in salts if s in text}
        assert salts_in(text, set(salts)) == want
        found += bool(want)
    assert 100 < found < 290


def test_own_cards_go_away_after_the_showing_time(tmp_path):
    with site(tmp_path / "p.db", clock=Clock(between_hands=0.2)) as s:
        a, b = table(s, 2)
        a.do("start")
        first = actor([a, b])
        own = next(p for p in first.state["hand"]["players"] if p["seat"] == first.state["you"]["seat"])["cards"]
        a.do("pause")
        act(first, "fold")
        first.wait(lambda st: st["hand"]["done"])
        assert own[0]["salt"] in json.dumps(first.state)
        first.wait(lambda st: own[0]["salt"] not in json.dumps(st), 3)
        assert first.send("show", cards=[0])["error"] == "too_late"
        t = s.room(a.code).table
        assert t.hand is None and t.own == {}


def test_changes_others_cannot_see_send_them_nothing(tmp_path):
    """No message at all, not an identical one: its arrival would be a signal."""
    from test_server_helpers import Player
    with site(tmp_path / "p.db") as s:
        host, leo, priya = table(s, 3)
        host.do("start")
        turn = actor([host, leo, priya])
        others = [p for p in (host, leo, priya) if p is not turn]
        time.sleep(0.05)
        before = [len(p.got) for p in others]
        assert act(turn, "raise", 1)["error"] == "illegal"  # a slip by the person thinking
        assert turn.send("act", hand="nope", turn=0, action="fold")["error"] == "stale"
        assert turn.send("move").get("ok")
        time.sleep(0.1)
        assert [len(p.got) for p in others] == before
        before = [len(p.got) for p in (leo, priya)]
        assert Player(s, "Zed").ask(host.code).status_code == 200
        host.wait(lambda st: st["requests"])
        time.sleep(0.1)
        assert [len(p.got) for p in (leo, priya)] == before


def test_errors_do_not_depend_on_cards(tmp_path):
    with site(tmp_path / "p.db") as s:
        ps = table(s, 3)
        ps[0].do("start")
        turn = actor(ps)
        waiting = [p for p in ps if p is not turn]
        replies = [{k: v for k, v in act(p, a).items() if k != "re"} for p in waiting for a in ("fold", "check", "call")]
        assert replies == [{"error": "not_your_turn"}] * 6


def test_no_message_queues_an_action():
    """Queued actions live in the browser only, so the server cannot give them away."""
    assert not {k for k in table_mod.COMMANDS if "queue" in k or "pre" in k}
    assert set(table_mod.Act.model_fields) == {"turn_id", "hand", "turn", "action", "amount", "cards", "open", "keep"}

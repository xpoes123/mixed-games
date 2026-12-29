"""What games beside the table share, with a made-up one: two people bind chips, and one of them wins the other's."""
import json

import pytest

from poker.table import Table
from test_ledger import back, balanced, reload
from test_flip_roll import send, view
from test_server_helpers import site
from test_server_helpers import table as server_table
from test_table import NOW, code, host, make, person


class Toy(Table):
    BESIDE = ("toy",)
    _SAVED = (*Table._SAVED, "toy_game")
    toy_game, toy_on = None, True

    @property
    def toy_now(self): return self.toy_game
    def _toy_held(self, p): return (self.toy_game or {}).get("in", {}).get(p.id, 0)
    def _toy_due(self): return self.toy_game and self.toy_game["due"]
    def _toy_leaves(self, p, now): pass
    def _toy_end(self, now, why): self.toy_game, self.why = None, why if self.toy_game else getattr(self, "why", None)
    def _toy_wake(self, until): self.toy_game = self.toy_game and {**self.toy_game, "due": max(self.toy_game["due"], until)}

    def _toy_follow(self, old, new):
        if self.toy_game:
            self.toy_game = {**self.toy_game, "in": {new if k == old else k: n for k, n in self.toy_game["in"].items()}}

    def _toy_step(self, now):  # the first takes the chips of the second
        a, b = self.toy_game["in"]
        n, self.toy_game = self.toy_game["in"][b], None
        self._beside_pay("toy", {a: n, b: -n})


def table(n=30):
    t = make(3)
    t.__class__ = Toy
    t.toy_game = {"in": {person(t, 0).id: n, person(t, 1).id: n}, "due": NOW + 60}
    return t


def test_what_is_bound_cannot_be_a_rebuy_too():
    t = table()
    p = person(t, 1)
    p.limit = 1050
    assert view(t, p)["you"]["held"] == 30 and view(t, person(t, 2))["you"]["held"] == 0
    assert t._purse(p) == 20 and t._past_limit(p, 21) and not t._past_limit(p, 20) and t._can_pay(p) == p.stack + 20
    assert code(send, t, p, "bankroll", limit=1029) != "ok" and p.limit == 1050


def test_a_result_is_on_the_ledger_line_and_says_where_from():
    t = table()
    stacks = [p.stack for p in t.people.values()]
    assert t.next_event(NOW) <= NOW + 60
    t.tick(NOW + 60)
    rows = {x["person"]: x for x in view(t)["ledger"]}
    a, b, c = (rows[person(t, i).id] for i in range(3))
    assert (a["net"], a["beside"], b["net"], b["beside"], "beside" in c) == (30, {"toy": 30}, -30, {"toy": -30}, False)
    assert [p.stack for p in t.people.values()] == stacks and view(t, person(t, 1))["you"]["held"] == 0
    balanced(t)


def test_it_goes_on_with_the_line_of_who_leaves_and_comes_back():
    t = table()
    send(t, person(t, 1), "leave")
    p = back(t, 1, "P1", same=True)
    assert t._held(p) == 30
    t.tick(NOW + 60)
    assert t.beside_net["toy"][p.id] == -30
    send(t, p, "leave")
    old, q = t.gone[0]["person"], person(t, 2).id
    host(t, "merge", line=old, into=q)
    assert t.beside_net["toy"][q] == -30 and old not in t.beside_net["toy"]
    host(t, "unmerge", line=old)
    assert t.beside_net["toy"][q] == 0 and t.beside_net["toy"][old] == -30
    balanced(t)


def test_a_fault_ends_only_that_game():
    t = table()
    host(t, "start")
    hand = t.hand
    t._toy_step = lambda now: (t._beside_pay("toy", {person(t, 0).id: 5, person(t, 1).id: -5}), 1 / 0)
    t._beside_step(NOW + 60)
    assert t.why == "fault" and t.toy_game is None and t.beside_net == {} and t.hand is hand
    balanced(t)
    with pytest.raises(AssertionError):
        t._beside_pay("toy", {person(t, 0).id: 5})


def test_a_restart_keeps_it_and_an_older_version_gives_it_back():
    t = table()
    u = Toy.load(*json.loads(json.dumps(t.dump())), t.clock, NOW + 500)
    assert u.toy_game["in"] == t.toy_game["in"] and u.toy_game["due"] > NOW + 500
    t.tick(NOW + 60)
    old = reload(t, forget=("beside_net",))
    assert old.beside_net == {} and person(old, 1).bought_in == 1030 and old._held(person(old, 1)) == 0
    balanced(old)


def test_it_is_over_when_the_table_is():
    t = table()
    t.close(NOW, "host")
    assert t.why == "closed" and t.toy_game is None


def test_a_page_for_every_game_and_for_nothing_else(tmp_path):
    with site(tmp_path / "a.db") as s:
        [p] = server_table(s, 1)
        assert s.http.get(f"/t/{p.code}/toy").status_code == 404
        for x in Table.BESIDE:
            assert s.http.get(f"/t/{p.code}/{x}").text == s.http.get(f"/t/nothing/{x}").text != ""

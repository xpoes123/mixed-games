"""The list of games: how often each was played, stars that nobody can trace, and the host's switches."""
import itertools
import json

import pytest

from poker.games import FAMILY, READY
from poker.menu import ENOUGH, MOST_LIKERS, MOST_LIKES
from poker.recipes import every, key_of
from poker.table import Clock, Table
from test_table import NOW, code, digest, host, make, move, person

MANY = ["nlhe", "plo", "plo5", "drawmaha"]


def play(t, hands=1):
    """So many hands that end with a fold."""
    now = t.now_ = getattr(t, "now_", NOW)
    for _ in range(hands):
        if not t.hand:
            now = max(now, t.next_at)
            t.tick(now)
        while t.hand:
            move(t, "fold", now)
    t.now_ = now


def like(t, i, *games, **names):
    return t.command(person(t, i).id, {"type": "like", "games": list(games), "names": names.get("names", {})}, NOW)


def likes(t):
    return t.view_for(t.host, NOW)["likes"]


def menu(t, i=0):
    return t.view_for(person(t, i).id, NOW)["menu"]


def reload(t, state=None):
    s, h = t.dump()
    return Table.load(json.loads(json.dumps(state(s) if state else s)), json.loads(json.dumps(h)), Clock(), NOW)


def test_only_hands_that_are_over_count():
    t = make(games=["nlhe"])
    host(t, "start")
    assert t.hand and menu(t) == {"counts": {}, "usual": []}
    play(t)
    assert menu(t)["counts"] == {"nlhe": 1}


def test_most_played_comes_after_enough_hands_and_moves_once_per_orbit():
    t = make(games=MANY)
    t.dealt = dict.fromkeys(range(3), "")
    for i in range(ENOUGH - 1):
        t._count("nlhe" if i < 10 else "plo")
    assert menu(t)["usual"] == []
    t._count("plo5")  # with plo as many as nlhe: one entry
    assert menu(t)["usual"] == ["nlhe", "plo"]
    seen = []
    for _ in range(6):
        t._count("plo5")
        seen.append(tuple(menu(t)["usual"]))
    assert seen == [("nlhe", "plo")] * 2 + [("plo", "nlhe")] * 4
    assert t.usual["at"] == ENOUGH + 6


def test_a_star_is_a_number_for_the_host_and_nothing_says_whose():
    t = make(games=["nlhe"])
    host(t, "start")
    before, seq = json.dumps([t.events, t.log], default=str), t.seq
    like(t, 1, "plo5", "nlhe")
    like(t, 2, "plo6", "drawmaha", "plo")  # plo5, plo6 and plo are one entry
    assert t.seq == seq and before == json.dumps([t.events, t.log], default=str)
    assert likes(t) == {"games": {"plo": 2, "drawmaha": 1, "nlhe": 1}, "names": {}}
    for i, own in enumerate((None, ["plo", "nlhe"], ["plo", "drawmaha"])):  # the host is 0
        v = t.view_for(person(t, i).id, NOW)
        assert v["you"].pop("likes") == own and ("likes" in v) == (i == 0)
        v.pop("likes", None)
        assert "like" not in json.dumps({**v, "you": {**v["you"], "can": []}})
    assert "like" not in json.dumps(t.public_view(NOW))
    like(t, 2, "drawmaha")
    assert likes(t)["games"] == {"drawmaha": 1, "nlhe": 1, "plo": 1}


def test_only_the_host_sees_what_waits():
    t = make(games=["nlhe"])
    host(t, "start")
    host(t, "docket", games=["plo"], on=True)
    host(t, "docket", games=["sohe", "sobacc"], on=True)
    host(t, "docket", games=["sohe"], on=False)
    assert t.games == ["nlhe"] and t.view_for(t.host, NOW)["docket"] == ["nlhe", "plo", "sobacc"]
    assert "docket" not in t.view_for(person(t, 1).id, NOW)
    play(t)
    assert t.games == ["nlhe", "plo", "sobacc"]


def test_one_game_has_to_stay_on():
    t = make(games=["nlhe"])
    assert code(host, t, "docket", games=["nlhe"], on=False) == "last_game" and t.games == ["nlhe"]


@pytest.mark.parametrize("bad", [{"games": [], "on": True}, {"games": ["plo", "plo"], "on": True}, {"games": ["blackjack"], "on": True}, {"games": ["plo"]}, {"games": ["plo"], "on": 1}])
def test_a_wrong_docket_is_refused(bad):
    assert code(host, make(), "docket", **bad) == "invalid"


def test_a_leaver_does_not_give_themselves_away():
    t = make(n=4, games=["nlhe"])
    like(t, 1, "plo")
    t.command(person(t, 1).id, {"type": "leave"}, NOW)
    assert likes(t)["games"] == {"plo": 1}
    t.likes |= {f"x{i}": ["plo"] for i in range(MOST_LIKERS + 5)}
    like(t, 2, "sohe")
    assert len(t.likes) == MOST_LIKERS and person(t, 2).id in t.likes


def test_counts_and_stars_live_through_a_restart():
    t = make(games=["nlhe"])
    host(t, "start")
    play(t, 2)
    like(t, 1, "plo", MIX, names={MIX: "Friday Special"})
    again = reload(t)
    assert menu(again) == menu(t) and menu(t)["counts"] == {"nlhe": 2} and likes(again) == likes(t) and again.view_for(person(again, 1).id, NOW)["you"]["likes"] == ["plo", MIX]


def test_a_table_of_the_live_version_loads():
    t = make(games=["nlhe"])
    host(t, "start")
    old = reload(t, lambda s: {k: v for k, v in s.items() if k not in ("counts", "usual", "likes", "like_names")})
    assert old.hand and menu(old) == {"counts": {}, "usual": []}
    play(old)
    assert menu(old)["counts"] == {"nlhe": 1}


def test_every_game_can_have_a_star():
    t = make(games=["nlhe"])
    like(t, 1, *READY)
    assert set(likes(t)["games"]) == {FAMILY.get(g, g) for g in READY} and t.person(digest("1")).id not in json.dumps(likes(t))


MIX = "o5-draw-bacc-few"  # no name of its own


def every_key(n):
    return [key_of(r) for r in itertools.islice(every(), n)]


def test_a_game_that_somebody_put_together_is_starred_put_on_and_played():
    t = make(games=["nlhe"])
    like(t, 1, MIX, names={MIX: "Friday Special", "plo": "No name for this"})
    like(t, 2, MIX, names={MIX: "Another name"})  # the first one stays
    assert likes(t) == {"games": {MIX: 2}, "names": {MIX: "Friday Special"}}
    host(t, "docket", games=[MIX], on=True)
    assert t.games == ["nlhe", MIX] and t.own_names == {MIX: "Friday Special"} and likes(t)["games"] == {MIX: 2}
    host(t, "docket", games=["nlhe"], on=False)
    host(t, "start")
    assert t.hand.game == MIX and t.public_view(NOW)["table"]["names"] == {MIX: "Friday Special"}
    play(t)
    assert menu(t)["counts"] == {MIX: 1}
    like(t, 1), like(t, 2)
    assert likes(t) == {"games": {}, "names": {}}


def test_the_host_puts_on_a_mix_of_their_own():
    t = make(games=["nlhe"])
    host(t, "docket", games=[MIX], on=True, names={MIX: "Mine"})
    assert t.games == ["nlhe", MIX] and t.own_names == {MIX: "Mine"}
    host(t, "docket", games=[MIX], on=False)
    assert t.games == ["nlhe"] and t.own_names == {}


@pytest.mark.parametrize("bad", [{"games": ["o4-bacc"]}, {"games": ["draw-o5"]}, {"games": ["o5-few-bacc"]}, {"games": [MIX], "names": {MIX: "x" * 25}}, {"games": [MIX], "names": {MIX: " "}}, {"games": ["x" * 500]},
                                 {"games": ["blackjack"]}, {"games": ["plo", "plo"]}, {"games": [k for k in every_key(MOST_LIKES + 1)]}, {}])
def test_what_is_no_game_or_no_name_gets_no_star(bad):
    t = make(games=["nlhe"])
    with pytest.raises(Exception) as e:
        t.command(person(t, 1).id, {"type": "like", **bad}, NOW)
    assert e.value.code == "invalid" and t.likes == {} == t.like_names


def choosing(t, i, build="host", **kw):
    """The person i has the button and is asked."""
    t.build = build
    host(t, "start")
    t.choosing = {"person": person(t, i).id, "deadline": NOW + 60}
    return lambda **m: t.command(person(t, i).id, {"type": "choose_game", **m}, NOW)


@pytest.mark.parametrize("build, i, may", [("off", 0, False), ("host", 0, True), ("host", 1, False), ("all", 0, True), ("all", 1, True)])
def test_who_may_build_deals_a_mix_that_is_not_on_the_list(build, i, may):
    t = make(games=["nlhe", "plo"], choice="hand", build=build)
    pick = choosing(t, i, build)
    if not may:
        assert code(pick, game=MIX, name="Mine") == "illegal" and t.games == ["nlhe", "plo"]
        assert code(t.command, person(t, i).id, {"type": "pick_game", "game": MIX}, NOW) == "illegal"
        return
    assert code(pick, game="crayfish") == "illegal"  # one with a name is the host's to put on
    pick(game=MIX, name="Mine")
    assert t.games == ["nlhe", "plo", MIX] and t.own_names == {MIX: "Mine"} and t.games[t.game_index] == MIX


def test_a_mix_that_is_picked_ahead_shows_nowhere_before_its_deal():
    t = make(games=["nlhe", "plo"], choice="hand")
    t.build = "all"
    p = person(t, 1)
    host(t, "start")
    t.command(p.id, {"type": "pick_game", "game": MIX, "name": "Mine"}, NOW)
    assert p.pick["name"] == "Mine" and t.games == ["nlhe", "plo"]
    for i in (0, 2):
        assert MIX not in json.dumps(t.view_for(person(t, i).id, NOW)) and "Mine" not in json.dumps(t.view_for(person(t, i).id, NOW))
    assert MIX not in json.dumps(t.public_view(NOW))
    t = reload(t)
    p = person(t, 1)
    t.kept, t.choosing = p.id, None
    t._ask_choice(NOW, dealing=True)
    assert t.games == ["nlhe", "plo", MIX] and t.games[t.game_index] == MIX and t.own_names == {MIX: "Mine"}


def test_only_the_host_says_who_may_build():
    t = make(games=["nlhe"])
    assert t.view_for(person(t, 1).id, NOW)["table"]["build"] == "host"
    assert code(t.command, person(t, 1).id, {"type": "settings", "build": "all"}, NOW) == "forbidden"
    host(t, "settings", build="off")
    assert t.build == "off" and reload(t).build == "off" and reload(t, lambda s: {k: v for k, v in s.items() if k != "build"}).build == "host"
    assert code(host, t, "settings", build="everybody") == "invalid"

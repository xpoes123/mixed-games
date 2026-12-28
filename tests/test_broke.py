"""The next hand waits a little for somebody who just lost everything, so they can ask for chips."""
import pytest

from poker.table import Clock
from test_flip_roll import due, view
from test_table import NOW, fold_out, host, make, move

C = Clock()


def bust():
    """P1 has lost everything in the hand that just ended. Returns when the next one would come without them."""
    t = make(3)
    host(t, "start")
    due(t, NOW + 60)
    p = t.people[t.dealt[1]]
    fold_out(t)
    p.stack = 0
    return t, p, t.next_at


def test_the_deal_waits_and_goes_on_without_them():
    t, p, base = bust()
    v = view(t)
    assert v["rebuy_wait"] == {"people": [p.id], "from": round(base * 1000)} and v["next_hand_at"] == round((base + C.broke) * 1000)
    t.tick(base + C.broke - .1)
    assert not t.hand
    t.tick(base + C.broke)
    assert t.hand and p.seat not in t.dealt and view(t)["rebuy_wait"] is None


def test_chips_before_the_deal_put_them_in_it():
    t, p, base = bust()
    t.command(p.id, {"type": "rebuy", "amount": 1000}, base + 4)
    t.tick(base + C.broke)  # the host has not answered
    assert not t.hand
    assert view(t, t.people[t.dealt[2]])["rebuys"] == []  # the others do not see that they asked
    host(t, "rebuy_answer", base + 7, person=p.id, ok=True)
    t.tick(base + 7)
    assert t.hand and t.dealt[p.seat] == p.id


def test_nobody_can_hold_the_table_up():
    t, p, base = bust()
    now = base
    while not t.hand and now < base + 60:
        t.command(p.id, {"type": "rebuy_cancel" if p.rebuy else "rebuy", **({} if p.rebuy else {"amount": 1000})}, now)
        t.tick(now)
        now += .5
    assert now <= base + C.broke + C.chips + 1
    while t.hand:
        move(t, "fold", now)
    assert t._deal_at() == t.next_at  # broke before that hand, so it does not wait for them again


@pytest.mark.parametrize("how", ["gone", "sits out", "no chips for them"])
def test_no_wait_for_those_who_do_not_want_to(how):
    t, p, base = bust()
    if how == "gone":
        t.set_online(p.id, False, NOW)
    elif how == "sits out":
        t.command(p.id, {"type": "sit_out"}, NOW)
    else:
        t.command(p.id, {"type": "rebuy", "amount": 1000}, NOW)
        host(t, "rebuy_answer", NOW, person=p.id, ok=False)
        t.tick(base + C.broke)
        assert t.hand
        return
    assert t._deal_at() == base
    t.tick(base)
    assert t.hand


def test_a_request_during_the_showdown_counts_and_leaves_the_host_their_time():
    """The page offers it as soon as it has said who lost, so before the next hand is due. The host's page is quiet until its own show is over."""
    t, p, base = bust()
    t.command(p.id, {"type": "rebuy", "amount": 1000}, base - 5)
    assert t._deal_at() == base + C.chips  # not shorter for the host, and not longer than with a request right after the show
    host(t, "rebuy_answer", base - 2, person=p.id, ok=True)
    assert p.stack == 1000 and t._deal_at() == base  # everybody has decided: no more wait
    t.tick(base)
    assert t.hand and t.dealt[p.seat] == p.id


def test_within_the_credit_line_the_chips_come_during_the_showdown():
    t, p, base = bust()
    host(t, "credit", base - 6, person=p.id, limit=p.bought_in + 1000)
    t.command(p.id, {"type": "rebuy", "amount": 1000}, base - 5)
    assert p.stack == 1000 and not p.rebuy and t._deal_at() == base

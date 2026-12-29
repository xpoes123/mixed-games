"""PokerKit looks a hand up in its table three or four times for each five cards it tries: is it there, and again for every comparison. That was
a good part of the time of the whole test run. Here, in tests only, a card remembers its number in the table and a hand its entry. Which hand wins
is still PokerKit's own table and its own comparison. test_quick_lookup.py holds both ways against each other, and the browser and restart checks,
which start the real server, run without this. POKERKIT=slow runs the tests without it too.
"""
from pokerkit import Card, StandardHighHand
from pokerkit.hands import Hand
from pokerkit.lookups import Lookup

slow_key, slow_entry = Lookup._get_key, Hand.entry
_PARTS = {}  # card -> its prime and its suit
for _card in Card.parse("".join(r + s for r in "23456789TJQKA" for s in "cdhs")):
    _PARTS[_card] = slow_key(StandardHighHand.lookup, (_card,))[0], _card.suit
_last = None, None


def _get_key(self, cards):
    global _last
    if type(cards) is not tuple:
        return slow_key(self, cards)
    last = _last  # one read: a test's server runs in another thread
    if cards is last[0]:  # is it there, and then what is it
        return last[1]
    product, suits = 1, set()
    for c in cards:
        try:
            prime, suit = c._parts
        except AttributeError:
            if c not in _PARTS:
                return slow_key(self, cards)
            prime, suit = c.__dict__["_parts"] = _PARTS[c]
        product *= prime
        suits.add(suit)
    key = product, len(suits) < 2
    _last = cards, key
    return key


def _entry(self):
    try:
        return self._found
    except AttributeError:
        self._found = slow_entry.fget(self)
        return self._found


def install():
    Lookup._get_key, Hand.entry = _get_key, property(_entry)


def remove():
    Lookup._get_key, Hand.entry = slow_key, slow_entry

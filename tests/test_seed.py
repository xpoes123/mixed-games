from conftest import sow
from poker.engine import _new_deck


def test_a_seed_repeats_the_deck(monkeypatch):
    def deck(seed):
        sow(monkeypatch, seed)
        return _new_deck()
    assert deck(1) == deck(1) != deck(2)

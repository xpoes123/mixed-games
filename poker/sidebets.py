"""Side bets in a round with a bank (poker/house.py): what each one is, when it wins and what it pays. No table and no state in here.

They are the usual ones of casinos with payouts of our own, worked out for the packs we deal from so that they are even. tools/bank_odds.py goes through
every deal, and tests/test_sidebets.py fails when a payout moves.
- `pairs`, Perfect Pairs: your first two cards are of the same rank. Two packs: even to the last chip.
- `three`, 21+3: your first two cards and the bank's open one make a flush, a straight, three of a kind or a straight flush. The same card three times
  is not in two packs.
- `player_pair`, `banker_pair`: the first two cards of that side are of the same rank. One pack: even to the last chip.
All of it is decided by cards that lie open as soon as they are dealt. Nothing here may look at the bank's second card in blackjack.
"""
BETS = {"blackjack": ("pairs", "three"), "baccarat": ("player_pair", "banker_pair")}
PAYS = {"pairs": {"pair": 12, "twin": 24},  # twin: the same card twice
        "three": {"flush": 9, "straight": 10, "trips": 14, "straight_flush": 19},
        "player_pair": {"pair": 16}, "banker_pair": {"pair": 16}}
WORST = {"blackjack": 24 + 14, "baccarat": 16 + 16}  # times the bet, the most one player can win with both: a twin is no straight flush
PART = 5  # the most for one side bet is this part of the max bet, but at least 1
RANKS = "A23456789TJQKA"


def side_max(max_bet: int) -> int:
    return max(1, max_bet // PART)


def _pair(cards: list[str]) -> str | None:
    return None if cards[0][0] != cards[1][0] else "twin" if cards[0] == cards[1] else "pair"


def _three(cards: list[str]) -> str | None:
    ranks, flush = {c[0] for c in cards}, len({c[1] for c in cards}) == 1
    if len(ranks) == 1:
        return "trips"
    if len(ranks) == 3 and any(set(RANKS[i:i + 3]) == ranks for i in range(12)):
        return "straight_flush" if flush else "straight"
    return "flush" if flush else None


def made(bet: str, cards: list[str]) -> str | None:
    """What this side bet has won with, a key of PAYS[bet], or None. `cards`: the two of the hand it is on, for `three` the bank's open one too."""
    if bet == "three":
        return _three(cards)
    return _pair(cards) and ("pair" if bet != "pairs" else _pair(cards))


def net(bet: str, amount: int, what: str | None) -> int:
    return amount * PAYS[bet][what] if what else -amount

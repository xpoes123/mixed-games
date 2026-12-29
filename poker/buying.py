"""What may be bought: the host's least and most for a stack, matching the largest one, and topping up by itself. Whether the host is asked, and
how far a player's own limit goes, is in table.py: _free_to and _past_limit."""
from math import inf


class BuyTable:
    def _buying(self) -> None:
        self.buy_min = self.buy_max = 0  # the least to sit down with, or to have after buying when broke. The most a stack may be bought up to. 0: none
        self.match = True  # may anybody buy up to the largest stack, above `buy_max` too
        self.tops: dict[str, dict] = {}  # person id -> {"to": chips, None: the largest stack}: bought by itself before a hand. Not a field of Person, see `bots`
        # Memory only: what the last buying of each came to, for them alone. A page says it once.
        self.bought: dict[str, dict] = {}

    def _has(self, p) -> int:
        """In front of them now, as everybody sees it. A rebuy is worked out again when it comes, from what they have then."""
        return self._behind(p) if self._in_hand(p) else p.stack

    def _largest(self, p) -> int:
        return max((self._has(q) for q in self.people.values() if q is not p and q.token), default=0)

    def _buy_top(self, p) -> float:
        """Up to what this stack may be bought. Never a limit on what is won."""
        return max(self.buy_max, self._largest(p) if self.match else 0) if self.buy_max and p.id not in self.bots else inf

    def _outside(self, p, amount: int) -> str | None:
        """Which of the host's limits these chips would not keep. Then the host is asked, whatever may be bought without."""
        has = self._has(p)
        if has + amount > self._buy_top(p):
            return "above"
        return "below" if not has and amount < self.buy_min and p.id not in self.bots else None

    def _seat_outside(self, stack: int) -> str | None:
        """The same for somebody who asks for a seat."""
        top = self.buy_max and max(self.buy_max, max((self._has(q) for q in self.people.values() if q.token), default=0) if self.match else 0)
        return "below" if stack < self.buy_min else "above" if top and stack > top else None

    def _usual(self) -> int:
        """The buy-in of who asks for a seat and names none."""
        return max(self.buy_min, min(self.starting_stack, self.buy_max or self.starting_stack))

    def _match_gap(self, p) -> int:
        if not self.match:
            raise self.no("illegal")
        if (gap := self._largest(p) - self._has(p)) <= 0:
            raise self.no("no_match")
        return gap

    def _comes_to(self, p, rebuy: dict, amount: int) -> int:
        """What of a rebuy is still right when it comes: stacks have changed since. Never more than was asked for. What the host has said yes to stands."""
        if rebuy.get("auto"):
            amount = min(amount, self._buy_top(p) - p.stack)
        if rebuy.get("match"):
            amount = min(amount, self._largest(p) - p.stack)
        return max(0, int(amount))

    def _note_buy(self, p, why: str, asked: int, amount: int) -> None:
        self.bought[p.id] = {"number": self.bought.get(p.id, {"number": 0})["number"] + 1, "why": why, "asked": asked, "amount": amount}

    # --- topping up ---

    def _do_top_up(self, p, m, now: float) -> None:
        if m.match and m.to:
            raise self.no("invalid")
        if m.match and not self.match:
            raise self.no("illegal")
        self.tops = {**{k: v for k, v in self.tops.items() if k != p.id}, **({p.id: {"to": m.to}} if m.match or m.to else {})}
        self._record(now, "top_up", person=p.id, to=m.to, match=m.match)
        if not self.hand:
            self._top_up(p, now)

    def _top_ups(self, now: float) -> None:
        for p in sorted(self.people.values(), key=lambda p: p.seat):
            self._top_up(p, now)

    def _top_up(self, p, now: float) -> None:
        """All of it or nothing, only what may be bought without asking, and only for somebody who is here and plays."""
        want = self.tops.get(p.id)
        if not want or not p.token or p.rebuy or p.new_stack is not None or p.sitting_out or p.id not in self.online or want["to"] is None and not self.match:
            return
        to = min(want["to"] or self._largest(p), self._buy_top(p))
        amount = int(to) - p.stack
        if amount <= 0 or to > self.MOST or self._outside(p, amount) or self._past_limit(p, amount) or p.bought_in + self._craps_held(p) + amount > self._free_to(p):
            return
        self._set_chips(p, p.stack + amount, now, "top_up")
        self._note_buy(p, "top_up", amount, amount)
        self._say(now, f"{p.name} topped up ¤", amount)

    # --- stored, and in cents ---

    def _buying_to_cents(self, most: int) -> None:
        self.buy_min, self.buy_max = min(most, self.buy_min * 100), min(most, self.buy_max * 100)
        self.tops = {pid: {"to": t["to"] and min(most, t["to"] * 100)} for pid, t in self.tops.items()}

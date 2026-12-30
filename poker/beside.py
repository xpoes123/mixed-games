"""Games beside the poker game, each on a page of its own, played out of the bankroll. This is what they share, and it knows none of them.

A game is a mixin of Table with its name in `Table.BESIDE`. For the name "x" it has:
  x_now                 what is open, or None. Its commands start with "x_" and count only while `x_on` is true.
  _x_held(p)            chips of theirs that are bound in it now. SECRET together with their limit
  _x_due()              when `tick` must call `_x_step(now)` by itself, or None
  _x_step(now)          called when that has come
  _x_leaves(p, now)     they gave up the seat or were removed. Whatever is still bound is their ledger line's from now on, under the same id
  _x_follow(old, new)   a ledger line goes on as another: what is bound under `old` belongs to `new`
  _x_end(now, why)      over, and everything bound is free again. why: "done", "closed" or "fault" from here. Does nothing when nothing is open
  _x_wake(until)        after a restart: nothing of it may run out before that
Its state is one attribute `x_game`, named in Table._SAVED and replaced, never changed in place: the old one may be on its way to the disk.

Money. No stack is ever touched. What is bound has not moved: `_held` counts it as brought in wherever a limit or the credit line is asked, so it cannot be a rebuy too, and a version
of the server that does not know the game gives it back by not mentioning it. A result goes through `_beside_pay`, onto the person's ledger line, and `beside_net` remembers which part of the line it is.
"""
import logging


class BesideTable:
    BESIDE: tuple[str, ...] = ()

    def _besides(self) -> None:
        self.beside_net: dict[str, dict[str, int]] = {}  # game -> person or ledger line -> what it has done to that line so far. Sums to zero in each game

    def _each(self, what: str, *a) -> list:
        return [getattr(self, f"_{x}_{what}")(*a) for x in self.BESIDE]

    def _besides_open(self) -> list[str]:
        return [x for x in self.BESIDE if getattr(self, f"{x}_now")]

    def _beside_off(self, command: str) -> bool:
        return any(command.startswith(f"{x}_") and not getattr(self, f"{x}_on") for x in self.BESIDE)

    # ---- money

    def _held(self, p) -> int:
        return sum(self._each("held", p))

    def _purse(self, p) -> float:
        """How much more they can bind. SECRET, as it tells their limit. What they asked to buy is not here either."""
        return max(0, self._bankroll_left(p) - self._promised(p) - self.adding.get(p.id, 0) - (p.rebuy["amount"] if p.rebuy else 0))

    def _beside_line(self, pid: str) -> str:
        return pid if pid in self.people or any(g["person"] == pid for g in self.gone) else "earlier"

    def _beside_name(self, pid: str) -> str:
        line = self._beside_line(pid)
        return self.people[line].name if line in self.people else next((x["name"] for x in self.gone if x["person"] == line), "Earlier players")

    def _beside_pay(self, x: str, nets: dict[str, int]) -> None:
        """What each person won or lost, also those who have left. Must sum to zero."""
        assert sum(nets.values()) == 0
        for pid, net in nets.items():
            if net:
                line, had = self._beside_line(pid), self.beside_net.get(x, {})
                self._change_line(line, -net, 0)
                self.beside_net = {**self.beside_net, x: {**had, line: had.get(line, 0) + net}}

    def _beside_nets(self, line: str) -> dict[str, int]:
        return {x: n for x, nets in self.beside_net.items() if (n := nets.get(line))}

    def _beside_purses(self) -> None:
        """After anything was bound, freed or paid: a round of blackjack or baccarat keeps how much each can lose."""
        r = self.round_now
        if r and r.purses:
            for p in self.people.values():
                if p.limit and self._in_hand(p):
                    r.purses[p.seat] = self._can_pay(p)

    def _beside_follow(self, old: str, new: str) -> None:
        if old == new:
            return
        self.beside_net = {x: {**{k: n for k, n in nets.items() if k != old}, new: nets.get(new, 0) + nets[old]} if old in nets else nets for x, nets in self.beside_net.items()}
        self._each("follow", old, new)

    def _beside_part(self, line: str, into: str, nets: dict[str, int]) -> None:
        """Two lines are taken apart again: `nets` was the part of `line`."""
        for x, n in nets.items():
            self.beside_net = {**self.beside_net, x: {**self.beside_net[x], line: n, into: self.beside_net[x].get(into, 0) - n}}

    # ---- time

    def _beside_step(self, now: float) -> None:
        """From `tick`. A fault in one of them must not reach the poker hand, which would be called off for it: then that game is closed instead, as if its last step had not been."""
        for x in self.BESIDE:
            if (due := getattr(self, f"_{x}_due")()) is None or now < due:
                continue
            before, had = {k: getattr(self, k) for k in (f"{x}_game", "beside_net", "gone")}, {p.id: p.bought_in for p in self.people.values()}
            try:
                getattr(self, f"_{x}_step")(now)
            except Exception as e:
                logging.getLogger("poker").error("%s failed: %s", x, type(e).__name__)
                for k, v in before.items():
                    setattr(self, k, v)
                for p in self.people.values():
                    p.bought_in = had[p.id]
                getattr(self, f"_{x}_end")(now, "fault")

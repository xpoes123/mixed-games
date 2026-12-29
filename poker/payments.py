"""Who already paid whom. Beside the ledger and never in it: what somebody won or lost stays as it is, and only Settle up (static/panel.js) counts these.
Kept by the `person` of ledger lines, so a payment goes where its line goes: joined, taken apart, under another name."""
import secrets
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

MOST_PAYMENTS = 60  # each is in every state that is sent
MOST_PAID = 1_000_000_000  # in one payment. Somebody can win many full stacks

Line = Annotated[str, Field(min_length=1, max_length=40)]


class Paid(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    payer: Line
    to: Line
    amount: Annotated[int, Field(gt=0, le=MOST_PAID)]
    seen: Annotated[int, Field(ge=0, le=MOST_PAYMENTS)]  # how many payments from the one to the other their page shows


class Unpaid(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    payment: Line


class PaymentsTable:
    def _payments(self) -> None:
        self.payments: list[dict] = []  # {"id", "payer", "to": person of a ledger line, or "rake", "amount", "by": name of who wrote it down, or None}

    def _payments_view(self) -> list[dict]:
        """For whoever sees the ledger, with the lines as they are now. What one person paid themselves, now that two lines are one, is nothing, and is back when they are parted."""
        if not self.payments:
            return []
        now = self._lines_now()
        return [y for x in self.payments if (y := {**x, "payer": now(x["payer"]), "to": now(x["to"])})["payer"] != y["to"]]

    def _lines_now(self):
        """Which ledger line somebody's line is in now, as long as the host may still take them apart."""
        here, into = {r["person"] for r in self._ledger()}, {x["line"]["person"]: x["into"] for x in self.merged}

        def now(pid: str) -> str:
            for _ in into:
                if pid in here:
                    break
                pid = into.get(pid, pid)
            return pid
        return now

    def _payments_fold(self, lines: set[str]) -> None:
        """Those lines are added to the earlier players, for good, with all that was joined to them."""
        now = self._lines_now()
        self.payments = [{**x, **{k: "earlier" for k in ("payer", "to") if now(x[k]) in lines}} for x in self.payments]

    def _payments_follow(self, old: str, new: str) -> None:
        self.payments = [{**x, **{k: new for k in ("payer", "to") if x[k] == old}} for x in self.payments]

    def _may_note(self, p, payer: str, to: str) -> bool:
        return p.id in (payer, to, self.host, self.cohost)

    def _do_paid(self, p, m: Paid, now: float) -> None:
        """It counts at once, and everybody reads who wrote it down: the list, and the table log."""
        names = {r["person"]: r["name"] for r in self._ledger()}
        if self.practice or m.payer == m.to or {m.payer, m.to} - names.keys():
            raise self.no("invalid")
        if not self._may_note(p, m.payer, m.to):
            raise self.no("forbidden")
        if m.seen != sum((x["payer"], x["to"]) == (m.payer, m.to) for x in self._payments_view()):
            raise self.no("payments_changed")  # both write down the same one, or one presses twice
        if len(self.payments) >= MOST_PAYMENTS:
            raise self.no("payments_full")
        self.payments = [*self.payments, {"id": secrets.token_hex(8), "payer": m.payer, "to": m.to, "amount": m.amount, "by": p.name}]
        self._record(now, "paid", person=m.payer, to=m.to, amount=m.amount, by=p.id)
        self._say(now, f"{p.name} wrote down: {self._paid_words(names, m.payer, m.to)}", m.amount)

    def _do_unpaid(self, p, m: Unpaid, now: float) -> None:
        x = next((x for x in self._payments_view() if x["id"] == m.payment), None)
        if not x:
            raise self.no("payments_changed")
        if not self._may_note(p, x["payer"], x["to"]):
            raise self.no("forbidden")
        self.payments = [y for y in self.payments if y["id"] != m.payment]
        self._record(now, "unpaid", person=x["payer"], to=x["to"], amount=x["amount"], by=p.id)
        self._say(now, f"{p.name} took back: {self._paid_words({r['person']: r['name'] for r in self._ledger()}, x['payer'], x['to'])}", x["amount"])

    @staticmethod
    def _paid_words(names: dict, payer: str, to: str) -> str:
        a, b = ("the rake" if pid == "rake" else names[pid] for pid in (payer, to))
        return f"{a} paid {b} ¤"

    def _old_ticks(self) -> list[list]:
        """What the versions up to Dec 29 2026 read when a game is over: [payer, to, amount], by name."""
        names = {r["person"]: "the rake" if r["person"] == "rake" else r["name"] for r in self._ledger()}
        return [[names[x["payer"]], names[x["to"]], x["amount"]] for x in self._payments_view()]

    def _load_ticks(self, ticks: list[list]) -> None:
        """And what they stored. A name is the first line of that name, as in Settle up."""
        ids = {}
        for r in self._ledger():
            ids.setdefault("the rake" if r["person"] == "rake" else r["name"], r["person"])
        self.payments = [{"id": secrets.token_hex(8), "payer": ids[a], "to": ids[b], "amount": n, "by": None} for a, b, n in ticks if a in ids and b in ids]

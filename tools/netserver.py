"""The real server with short clocks and a journal of what it really applied. Started by netlab.py, never used to play.

  netserver.py '{"port": 7851, "db": "...", "journal": "...", "clock": {"turn": 1}, "limits": 100, "plant": null}'

`plant` breaks the server on purpose, to show that the lab notices. Nothing in poker/ knows about any of this.
"""
import asyncio
import dataclasses
import json
import logging
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import poker  # noqa: E402
from poker import server, table  # noqa: E402

assert Path(poker.__file__).is_relative_to(ROOT), "this is another checkout's poker package"


def journal(path: str) -> None:
    """One line per action a person's command really changed the hand with. No cards."""
    fd, act = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), table.Table._do_act
    os.write(fd, b'{"boot": true}\n')

    def _do_act(self, p, m, now):
        hand, before, seat = self.hand, self.hand and self.hand.turn, p.seat
        out = act(self, p, m, now)
        os.write(fd, (json.dumps({"person": p.id, "seat": seat, "hand": hand and hand.id, "turn": before, "action": m.action,
                                  "amount": m.amount, "at": now}) + "\n").encode())
        return out

    table.Table._do_act = _do_act


def fast_disk() -> None:
    """Forty tables ten times faster than life would mostly wait for the disk. Leaves out the flush to the platter: a killed
    process still loses nothing, a power cut would. Not tested here."""
    real = sqlite3.connect

    class Connection(sqlite3.Connection):
        def execute(self, sql, *a):
            return super().execute(sql.replace("synchronous=FULL", "synchronous=OFF"), *a)

    sqlite3.connect = lambda *a, **k: real(*a, factory=Connection, **k)


# --- bugs on purpose ---

def plant(name: str) -> None:
    T, S, n = table.Table, server.Sock, [0]

    def every(k: int) -> bool:
        n[0] += 1
        return n[0] % k == 0

    if name == "wrong_turn":  # act on whatever turn it is now
        inner = T._do_act

        def _do_act(self, p, m, now):
            if self.hand:
                m = m.model_copy(update={"hand": self.hand_id, "turn": self.hand.turn, "turn_id": None})
            return inner(self, p, m, now)
        T._do_act = _do_act
    elif name == "leak":  # now and then somebody gets another seat's view of the cards
        inner = T._hand_view

        def _hand_view(self, hand, seat):
            if seat is not None and every(200):
                seat = next(s for s in self.dealt if s != seat)
            return inner(self, hand, seat)
        T._hand_view = _hand_view
    elif name == "chips":
        inner = T._finish

        def _finish(self, now):
            inner(self, now)
            if every(20):
                next(iter(self.people.values())).stack += 1
        T._finish = _finish
    elif name == "lost_state":
        inner = S.push

        def push(self, state):
            if not every(15):
                inner(self, state)
        S.push = push
    elif name == "lost_answer":
        inner = S.reply

        def reply(self, msg):
            early = type(msg["re"]) is not int or msg["re"] < 8  # the lab's own commands that set up the table
            if "error" in msg or early or not every(20):
                inner(self, msg)
        S.reply = reply
    elif name == "false_answer":  # says yes, does nothing
        inner = T._do_act

        def _do_act(self, p, m, now):
            hand, turn = (m.turn_id.rsplit(":", 1) if getattr(m, "turn_id", None) else (m.hand, m.turn))
            if self.hand and hand == self.hand_id and int(turn) == self.hand.turn and self._actor() is p and every(40):
                return
            return inner(self, p, m, now)
        T._do_act = _do_act
    elif name == "version":
        inner = S.push

        def push(self, state):
            if every(40):
                m = json.loads(state)
                state = json.dumps({**m, "version": m["version"] - 100_000})
            inner(self, state)
        S.push = push
    elif name == "echo":  # tells you that something you may not see has happened
        inner = S.push

        def push(self, state):
            inner(self, state)
            if every(40):
                m = json.loads(state)
                asyncio.get_running_loop().call_later(.01, inner, self, json.dumps({**m, "version": m["version"] + 1}))
        S.push = push
    elif name == "slow":  # everybody waits for everybody
        inner = T.command

        def command(self, *a):
            time.sleep(.12)
            return inner(self, *a)
        T.command = command
    else:
        raise SystemExit(f"no such bug: {name}")


def main() -> None:
    import uvicorn

    a = json.loads(sys.argv[1])
    logging.basicConfig(level=logging.WARNING)
    if a.get("plant") not in (None, "none"):
        plant(a["plant"])  # under the journal, so the journal tells the truth about the planted bug
    journal(a["journal"])
    if a.get("fast_disk"):
        fast_disk()
    clock = dataclasses.replace(table.Clock(), **{k: v for k, v in a["clock"].items() if hasattr(table.Clock, k)})
    k = a.get("limits", 1)
    config = server.Config(db=a["db"], origin=f"http://127.0.0.1:{a['port']}", insecure_cookies=True, port=a["port"],
                           clock=clock, limits={n: (b * k, r * k) for n, (b, r) in server.LIMITS.items()},
                           max_sockets=5000, max_sockets_ip=200)
    uvicorn.run(server.create_app(config), **server.uvicorn_options(config))


if __name__ == "__main__":
    main()

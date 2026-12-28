# The bad-network lab

Starts its own server, puts a bad network in front of it, and checks that everybody ends on the right table and that it feels quick.
```
~/code/games/games/venv/bin/python tools/netlab.py          both parts, two to three minutes, prints one table
  --only protocol | browser    --profiles wifi,lte,train,one-bad    --seed N    --long    --save FILE
  --selftest                   plants ten bugs, each must be caught, and a clean run must be clean (three to four minutes)
  --fast-disk                  browser part without database flushes, to see what the disk costs
  --engine firefox             needs a Python whose Playwright has that browser
```
Any Python with `httpx`, `websockets` and Playwright will do; the server runs with the project's `.venv`. It takes two free ports, `--port` sets the first.
Traces of failures: `~/data/mixed-games/sync/netlab/fail-*.json` (turns and message kinds, no cards).

| File | What |
|---|---|
| `tools/netproxy.py` | the network: one port per player. Delay, jitter, stalls (a lost packet holds up all behind it), bandwidth, handshakes; cuts, one-way or two-way dead connections, outages. From a seed, order kept as in TCP |
| `tools/netserver.py` | the real server with short clocks, a journal of what was really applied, and the bugs for `--selftest` |
| `tools/netlab.py` | players, browsers, checks, the table |

**Protocol part.** Tables of scripted players, network and clocks ten times faster than life (`--speed`). They send twice, resend after a
reconnect, draw cards, choose games, offer rolls, act at the last moment, repeat old turns and act out of turn. The server is restarted once politely and once with `kill -9`.
Checked on every message: chips, rising versions, no equal state twice, one public story, no card or salt its reader may not have. At rest: each
player has what a second tab on a good line has. At the end: every action the server applied was meant for that turn, once; every "ok" is true;
everything got an answer. Database flushes are off here, so a power cut is not covered.

**Browser part.** Three pages (one 1280x800, two 390x844; one with its clock 95 s off), real time, real rate limits. Times are taken in the pages, at
the frame that shows the change. "Press to the others" has the network's own p95 for that profile plus 50 ms as its target. The time after a lost
line starts when the network returns; the target is 1 s, or what the handshakes alone need on that line. "Silent" means the connection looks open and
carries nothing: with "phone says online" the page gets the browser's `online` event, without it only pings can tell, and 6 s may pass from the loss. At rest each screen's stacks,
bets, pot, cards, turn and buttons are compared with the server's state.

**Reading it.** `wifi`, `lte`, `train`: everybody has that line. `one-bad`: two on wifi, one on a terrible line; only the two are timed. A seed fixes the
faults and the players' choices, not the cards or the machine, so a failure comes back often, not always. When it says TOO BUSY, believe nothing
that failed. Frame gaps and wifi times also
suffer from a busy machine; the load is printed. A rule from the plan that the server does not know yet reads "not there yet".

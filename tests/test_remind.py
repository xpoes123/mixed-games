"""The second call of a turn that nobody seems to have noticed: static/remind.js with a clock of its own."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

FILE = (Path(__file__).parent.parent / "poker/static/remind.js").as_uri()


def heard(steps):
    """steps: [ms from the start, what happens]. Gives back when it was said again."""
    code = f"""const on = {{}}; let t = 0, key = "", late = false; const out = [], stop = new AbortController();
      globalThis.addEventListener = (name, f) => {{ on[name] = f; }};
      const {{ mountRemind }} = await import({json.dumps(FILE)});
      const table = {{ closest: () => null }}, chat = {{ closest: (q) => q.includes("input") }}, root = {{ contains: (e) => e === table }};
      const r = mountRemind({{ root, key: () => key, late: () => late, again: () => out.push(t), signal: stop.signal, now: () => t }});
      const DO = {{ turn: (k) => {{ key = k; }}, move: (x) => on.pointermove({{ screenX: x, screenY: 0 }}), press: () => on.pointerdown({{ target: table }}), chat: () => on.keydown({{ type: "keydown", target: chat }}), key: () => on.keydown({{ type: "keydown", target: {{ closest: () => null }} }}), late: () => {{ late = true; }}, said: () => r.said() }};
      const L = {json.dumps(steps)};
      for (; t <= 60000; t += 500) {{ while (L.length && L[0][0] <= t) {{ const [, what, x] = L.shift(); DO[what](x); }} r.look(); }}
      stop.abort(); console.log(JSON.stringify(out));"""
    got = subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True)
    assert not got.returncode, got.stderr[-800:]
    return json.loads(got.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
@pytest.mark.parametrize("steps, at", [
    ([], []),
    ([[1000, "turn", "a"]], [11000]),  # once, however long it takes
    ([[1000, "turn", "a"], [9000, "turn", ""]], []),
    ([[1000, "turn", "a"], [20000, "turn", "b"]], [11000, 30000]),  # each turn anew
    ([[1000, "turn", "a"], [5000, "press"]], []),  # they are there, and think
    ([[1000, "turn", "a"], [5000, "key"]], []),
    ([[1000, "turn", "a"], [5000, "chat"]], [15000]),  # typing to somebody is no answer
    ([[1000, "turn", "a"], [5000, "move", 7]], [15000]),
    ([[500, "move", 7], [1000, "turn", "a"], [5000, "move", 7]], [11000]),  # the page moved, not the mouse
    ([[1000, "turn", "a"], [4000, "said"]], []),
    ([[1000, "turn", "a"], [9000, "late"]], []),  # the last seconds have their own sound
])
def test_a_turn_is_said_once_more(steps, at):
    assert heard(steps) == at

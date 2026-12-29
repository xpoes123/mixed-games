"""Every module of the page is one a browser can start: two things with one name in a file, and the table never opens."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_every_module_parses(tmp_path):
    bad = []
    for f in sorted(Path("poker/static").glob("*.js")):
        (tmp_path / "x.mjs").write_text(f.read_text())
        r = subprocess.run(["node", "--check", tmp_path / "x.mjs"], capture_output=True, text=True)
        if r.returncode: bad.append((f.name, r.stderr[-300:]))
    assert not bad


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_does_not_tell_an_end_early():
    r = subprocess.run(["node", "--test", "--test-force-exit", "tests/sync.test.mjs"], capture_output=True, text=True, timeout=60)
    assert not r.returncode, r.stdout[-3000:]


def declared(line):
    """The names a line of `const a = ..., b = ...` or a function declares. Commas inside brackets or texts belong to what is in there."""
    if m := re.match(r"\s*(?:export )?(?:async )?function\*? (\w+)", line):
        return [m[1]]
    if not (m := re.match(r"\s*(?:export )?(?:const|let|var) ", line)):
        return []
    line, depth, out, start = re.sub(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`", "''", line).split("//")[0], 0, [], True
    for i, c in enumerate(line[(at := m.end()):], at):
        if start and (name := re.match(r"\s*(\w+)", line[i:])):
            out.append(name[1])
        if start and line[i:].lstrip()[:1] in ("{", "["):  # const {a, b: c} = ...
            out += [part.split(":")[-1].split("=")[0].strip(" .") for part in re.match(r"\s*[{\[]([^}\]]*)", line[i:])[1].split(",")]
        depth += (c in "([{") - (c in ")]}")
        start = c == "," and not depth
        if c == ";" and not depth or depth < 0:
            break
    return [x for x in out if x]


def clashes(text):
    """[(line, name)]: a name that means something else at the top of a module, or of a function in it, than before: an import that is hidden there, or a second function of one name.
    A name two scopes further in may hide an import: there it is a few lines, and everybody sees it. Goes by the indentation, which is two spaces everywhere."""
    lines, imported, bad = text.split("\n"), {}, []
    for m in re.finditer(r"^import (?:\* as (\w+)|\{([^}]*)\})", text, re.M):
        for x in [m[1]] if m[1] else m[2].split(","):
            if x.strip():
                imported[x.split(" as ")[-1].strip()] = 1
    here = {0: set(), 2: set()}
    for n, line in enumerate(lines, 1):
        deep = len(line) - len(line.lstrip())
        if deep not in here or not line.strip():
            continue
        if deep == 0:
            here[2] = set()
        for name in declared(line):
            if name in imported or name in here[deep]:
                bad.append((n, name))
            here[deep].add(name)
    return bad


def test_no_name_means_two_things():
    """It parses, and it runs until somebody calls the wrong one. A merge does that without a conflict: two branches, one name."""
    assert not {f.name: bad for f in sorted(Path("poker/static").glob("*.js")) if (bad := clashes(f.read_text()))}


@pytest.mark.parametrize("text, name", [  # both have been in table.js: every hand stood still, and a refused rebuy said nothing
    ("import {nets, paid} from './ending.js';\nexport function mount() {\n  const shown = 1;\n  const paid = seat => S.shown[seat];\n}", "paid"),
    ("import {askSeat, run} from './panel.js';\nexport function mount() {\n  function run(steps, k = 1) { queue = steps; }\n}", "run"),
    ("function a() {\n  function show(x) {}\n  const y = [1, 2], z = f(1, 2);\n  function show() {}\n}", "show"),
    ("import { left } from './die.js';\nfunction a() {\n  const x = f(1, 2), left = 3;\n}", "left"),
    ("function a() {\n  const paid = 1;\n}\nfunction b() {\n  const paid = 2;\n}", None),
    ("import {left} from './die.js';\nfunction a() {\n  const x = f(1, left);\n  for (;;) {\n    const left = 1;\n  }\n}", None)])
def test_the_check_of_names_finds_them(text, name):
    assert [x for _, x in clashes(text)] == [name] * bool(name)


def test_what_the_table_calls_itself_is_nobody_elses_style():
    """`hush` was a quiet table and, in another file, a small button: during a roll the table was 40 pixels wide."""
    static = Path(__file__).parent.parent / "poker/static"
    js = "\n".join(p.read_text() for p in static.glob("*.js"))
    own = set(re.findall(r"\b(?:root|stage)\.classList\.\w+\(['\"]([\w-]+)['\"]", js)) - {"ptable", "beside"}  # beside: the root of another page, beside.js, where there is no table
    assert {"hush", "over", "square"} <= own
    for sheet in static.glob("*.css"):
        text = re.sub(r"/\*.*?\*/", "", sheet.read_text(), flags=re.S)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)", text):
            for one in selector.split(","):
                if (m := re.fullmatch(r"\s*\.([\w-]+)\s*", one)) and m[1] in own:
                    assert not re.search(r"(?<![\w-])(width|height|display|margin|position|flex)\s*:", body), f"{sheet.name}: .{m[1]} is a class of the whole table"


def test_no_class_gets_its_looks_from_two_sheets():
    """`quick` was the row of games, the row of buttons under Players and an amount to buy: each had something of the others."""
    seen = {}
    for sheet in (Path(__file__).parent.parent / "poker/static").glob("*.css"):
        text = re.sub(r"/\*.*?\*/", "", sheet.read_text(), flags=re.S)
        for selector, _ in re.findall(r"^([^\s{}@][^{}]*)\{([^{}]*)", text, re.M):
            for one in selector.split(","):
                if m := re.fullmatch(r"\s*\.([\w-]+)\s*", one):
                    seen.setdefault(m[1], set()).add(sheet.name)
    assert not {c: sheets for c, sheets in seen.items() if len(sheets) > 1 and c not in ("ptable", "bk")}  # bk: a color in one, upright letters in the other

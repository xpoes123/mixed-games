"""The menus of games on the real page, with 3, 8, 17 and all games: the question to the button, your next game, a flip, the list of games for a player, the host and a watcher, and the rules of a game.
  ~/code/games/games/venv/bin/python tools/check_menus.py [--out DIR] [--size WxH] [--only ask|short|ahead|flip|list|own|stars|plain|rules]
Get 0 problems, then LOOK at the pictures."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_table import OUTSIDE, SIZES, Sim  # noqa: E402
from check_picks import FIVE, GROUPS, Page, toggle, whole  # noqa: E402
SIZES["390x844"] = (390, 844)
from poker.games import FAMILY, READY  # noqa: E402
from poker.table import Clock, digest  # noqa: E402,F401
from playwright.sync_api import sync_playwright  # noqa: E402

LISTS = {"3": ["nlhe", "plo", "drawmaha"], "8": ["nlhe", "pineapple", "plo", "plo5", "auction", "drawmaha", "sohe", "omahabac", "drawmabacc", "tictac"], "all": list(READY)}
LISTS["17"] = [g for g in READY if FAMILY.get(g, g) == g] + ["plo5"]
TOP = {"nlhe": 14, "plo5": 9, "drawmaha49": 6, "sobacc": 3, "tictac": 2, "drawmabacc": 1}
# Whole words, no text cut off (but a long name that somebody made up, which its tile has whole), every button big enough for a finger, nothing over the side of its box.
TIDY = """(where)=>{const bad=[],root=document.querySelector(where);for(const e of root.querySelectorAll('button,.tile,b,small,span,p,h4')){if(!e.checkVisibility())continue;const r=e.getBoundingClientRect();if(r.width<2)continue;
  if(e.scrollWidth>e.clientWidth+1&&!(e.closest('.told .name')&&e.textContent.length>14)&&getComputedStyle(e).display!='inline'&&e.clientWidth)bad.push('too wide: '+e.textContent.slice(0,30)+' '+e.scrollWidth+'>'+e.clientWidth);
  if(e.tagName=='BUTTON'&&(r.height<39.5||r.width<39.5))bad.push('small button: '+e.textContent.slice(0,30)+' '+Math.round(r.width)+'x'+Math.round(r.height));
  const f=parseFloat(getComputedStyle(e).fontSize)*(e.currentCSSZoom||1);if(e.childNodes.length&&[...e.childNodes].some(n=>n.nodeType==3&&n.textContent.trim())&&f<11.5)bad.push('small words: '+e.textContent.slice(0,30)+' '+f.toFixed(1))}if(/undefined|null|NaN/.test(root.innerText))bad.push('a word that is none');return[...new Set(bad)]}"""


def table(p, games, n=3, choice="hand", counts=None, likes=None, **sides):
    s = p.sim = Sim(n, now=p.last[1] / 1000 + 100 if p.last[1] else 1_000_000.0, sides={"games": games, "choice": choice, "bomb": 10, "double": True, "house": True, **sides})
    s.version = p.v = getattr(p, "v", 0) + 1000
    t = s.t
    t.counts = {g: k for g, k in (TOP if counts is None else counts).items() if g in games}
    t.usual = {"games": sorted({FAMILY.get(g, g) for g in t.counts}, key=lambda e: -sum(k for g, k in t.counts.items() if FAMILY.get(g, g) == e)), "at": sum(t.counts.values())}
    t.likes = {s.ids[i]: L for i, L in (likes or {}).items()}
    return s


def tidy(p, where, name):
    p.bad += [f"{p.size} {name}: {x}" for x in p.g.evaluate(TIDY, where)]


def ask(p, label, games):
    g, s = p.g, table(p, games)
    p.still(s.view())
    g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
    g.wait_for_timeout(100)
    whole(p)
    tidy(p, ".question", f"ask-{label}")
    p.fits(".question", 6, f"ask-{label}")
    box = lambda: g.evaluate("(()=>{const q=document.querySelector('.question').getBoundingClientRect(),d=document.querySelector('.question .deal').getBoundingClientRect();return[q.top,q.bottom,d.top].map(Math.round)})()")
    first, was, height = box(), len(p.sent), {}
    if label == "all":  # whatever of a family is chosen: its tile stays where it is, and what will be dealt is named in full
        spots = lambda: g.locator(".question .grid button").evaluate_all("L=>L.map(b=>[b.offsetLeft,b.offsetTop].join())")
        at = spots()
        for head, L in (("sohe", {"sobacc": "SOHE Omahabac", "sojack": "SOHE Omahajack", "sodraw": "SOHE Drawmaha", "sodrawbacc": "SOHE Drawmabacc"}), ("auction", {"auctionplo": "Auction PLO", "auctionbacc": "Auction Drawmabacc"}), ("plo", {"plo5": "PLO5", "plo6": "PLO6"})):
            g.locator(f".question .tile[data-id={head}]").click()
            for id, name in L.items():
                g.locator(f".question .told [data-t={id}]").click()
                p.need(spots() == at and g.locator(".question .told p b").inner_text() == name and not g.evaluate("(()=>{const e=document.querySelector('.question .told p');return e.scrollHeight-e.clientHeight>1||e.scrollWidth-e.clientWidth>1})()"), f"ask-{label} {id}: the tiles move, or its name is not all there")
                p.need(g.locator(".question .tile[aria-pressed=true] b").inner_text() == ("SOHE" if head == "sohe" else "Auction" if head == "auction" else name), f"ask-{label} {id}: its tile has another name")
                if id in ("sodrawbacc", "auctionbacc"): p.shot(f"ask-{label}-{id}")
            g.locator(f".question .told [data-t={head}]").click()
        g.locator(".question .tile[data-id=nlhe]").click()
    # The others share one line where there is room: narrower than the rest, but never under 100.
    out = g.evaluate("(()=>{const q=document.querySelector('.question .builder'),b=q.getBoundingClientRect();return{side:[...q.querySelectorAll('*')].some(e=>e.scrollWidth>e.clientWidth+1&&e.clientWidth&&/auto|scroll/.test(getComputedStyle(e).overflowX)),hidden:[...q.querySelectorAll('.tile')].filter(e=>{const r=e.getBoundingClientRect();return r.bottom>b.bottom+1||r.top<b.top-1||r.left<b.left-1||r.right>b.right+1}).map(e=>e.textContent),sizes:[...new Set([...q.querySelectorAll('.tile:not(.long)')].map(e=>[e.closest('.others')&&innerWidth>=700&&e.offsetWidth>=100?'line':Math.round(e.offsetWidth/4),e.offsetHeight].join('x')))]}})()")
    p.need(not out["side"] and not out["hidden"] and len({x.split("x")[1] for x in out["sizes"]}) == 1 and len(set(out["sizes"]) - {"linex40"}) == 1, f"ask-{label}: not every game in sight at once and as big: {out}")
    for i, b in enumerate(g.locator(".question .tile:not(.own, [disabled])").all()):
        b.scroll_into_view_if_needed()
        b.click()
        height[b.get_attribute("data-id")] = box()
        p.bad += [f"{p.size} ask-{label}-{b.get_attribute('data-id')}: {x}" for x in g.evaluate(OUTSIDE, [".question", 6])]
        if label == "all": tidy(p, ".question", f"ask-{b.get_attribute('data-id')}")
    if odd := {k: v for k, v in height.items() if max(abs(a - b) for a, b in zip(v, first)) > 1}: p.bad.append(f"{p.size} ask-{label}: the question moves from {first}: {odd}")
    if g.locator(".question .random").is_visible():
        g.click(".question .random")
        p.need(max(abs(a - b) for a, b in zip(box(), first)) <= 1, f"ask-{label}: Random moves the question")
    if label == "all":
        for id in ("sohe", "blackjack", "plo", "drawmajack"):
            g.locator(f".question [data-id={id}]").click()
            p.fits(".question", 6, f"ask-{label}-{id}")
        mixes(p, box, first)
        # the clock runs behind the rules, and Deal in them deals
        g.locator(".question .told").get_by_role("button", name="All games").click()
        g.locator(".question [data-id=drawmaha]").click()
        g.locator(".question").get_by_role("button", name="Rules").click()
        p.fits("dialog[open]", 4, "ask-rules")
        p.need("Back, " in g.locator("dialog[open] .foot").inner_text(), "no clock in the rules")
        g.locator("dialog[open] .foot .red").click()
        g.wait_for_timeout(300)
        p.need([m["type"] for m in p.sent[was:] if m["type"] != "mark_game"] == ["choose_game"] and p.sent[-1].get("game") == "drawmaha" and not g.locator("dialog[open]").count(), f"Deal in the rules sends {p.sent[was:]}")
    else:
        g.keyboard.press("2")
        g.keyboard.press("Enter")
        g.wait_for_timeout(200)
        p.need([m["type"] for m in p.sent[was:] if m["type"] != "mark_game"] == ["choose_game"], f"2 and Enter send {p.sent[was:]}")


def short(p, label, games):
    """With more than 14 on: 14 first, the others in place of one line, and nothing moves. Which: what is starred, what is played, what is chosen already."""
    g = p.g
    ids = lambda where: g.locator(f"{where} .tile[data-id]").evaluate_all("L=>L.map(b=>b.dataset.id)")
    spots = lambda where, n: g.locator(f"{where} .tile").evaluate_all("L=>L.map(b=>[b.dataset.id||b.className,Math.round(b.getBoundingClientRect().x),Math.round(b.getBoundingClientRect().y)].join())")[:n]
    heads, banks, row = {FAMILY.get(x, x) for x in games}, {"blackjack", "baccarat", "ofc"}, ".question .allgames"
    many = len(heads) > 14
    def ask(n=4, stars=(), **more):
        g.evaluate("L=>localStorage.setItem('poker.stars',JSON.stringify(L))", list(stars))
        s = table(p, games, n=n, **more); p.still(s.view())
        g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000); g.wait_for_timeout(150)
        return s
    for how in ("press", "0", "Enter", *(["ofc"] if int(p.size.split("x")[1]) > 400 else [])):  # ofc: with a tile more, the others need a line more on a phone. On its side all of it is longer than the screen, and scrolls to them
        s = ask(counts={}, **({"ofc": "on"} if how == "ofc" else {}))
        tidy(p, ".question", f"short-{label}"); p.fits(".question", 6, f"short-{label}")
        L = [x for x in ids(".question") if x not in banks]
        if not many:
            p.need(not g.locator(row).count() and {FAMILY.get(x, x) for x in L} == heads, f"short-{label}: {L}"); break
        p.need(len(L) == 15 and L[0] == "nlhe" and g.locator(".question .tile[data-id=nlhe]").get_attribute("aria-pressed") == "true", f"short-{label}: a new table shows {L}")
        names = g.locator(f"{row} small").inner_text().replace("\u00a0", " ")
        p.need(all(x in names for x in ("Team PLO", "Omaha Hi-Lo", "Big O Hi-Lo", "Irish")), f"short-{label}: the line does not name the new games: {names}")
        n = g.locator(".question .tile").count(); was = spots(".question", n); sent = len(p.sent)
        if how in ("press", "ofc"): g.click(row)
        elif how == "0": g.keyboard.press("0")
        else: g.locator(row).focus(); g.keyboard.press("Enter")
        g.wait_for_timeout(100)
        now = {FAMILY.get(x, x) for x in ids(".question") if x not in banks}
        p.need(now == heads and not g.locator(row).count() and len(p.sent) == sent, f"short-{label} {how}: not all games are there, or something was dealt: {heads - now} {p.sent[sent:]}")
        at = [(x, y) for x, y in zip(was, spots(".question", n)) if x != y]
        p.need(not at, f"short-{label} {how}: {len(at)} tiles move, the first from {at and at[0]}")
        if how == "Enter": p.need(g.evaluate("!!document.activeElement.closest('.others')"), "the keys are not on the first of the others")
        tidy(p, ".question", f"short-{label}-open"); p.fits(".question", 6, f"short-{label}-open")
        g.click(".question .tile[data-id=bigo]"); g.keyboard.press("Enter"); g.wait_for_timeout(200)
        p.need(p.sent[-1].get("game") == "bigo", f"short-{label}: a game from the others is not dealt: {p.sent[-1]}")
    if many:
        ask(counts={"omahajack": 30, "bigo": 9, "nlhe": 2}, stars=["irish"])
        L = ids(".question"); p.need({"omahajack", "bigo", "irish", "nlhe"} <= set(L) and len([x for x in L if x not in banks]) == 14, f"short-{label}: played and starred: {L}"); p.shot(f"short-{label}-played")
    g.evaluate("localStorage.removeItem('poker.stars')")
    for key, where, name in (("n", "dialog[open]", "ahead"), ("Shift+F", "dialog[open]", "flip")):
        s = table(p, games, n=4); s.t.choosing = None; p.still({**s.view(), "choosing": None}); g.keyboard.press(key); g.wait_for_selector(where)
        if name == "flip": g.click("dialog[open] .game")
        p.need(bool(g.locator(f"{where} .allgames").count()) == many, f"short-{name}-{label}: the line is {'not ' * many}there")
        tidy(p, where, f"short-{name}-{label}"); p.fits(where, 4, f"short-{name}-{label}")
        whole(p, where); p.need({FAMILY.get(x, x) for x in ids(where)} >= heads, f"short-{name}-{label}: not all games"); p.fits(where, 4, f"short-{name}-{label}-open")
        g.keyboard.press("Escape"); g.keyboard.press("Escape"); g.wait_for_timeout(200)


def mixes(p, box, first):
    """All toggles: nothing moves, a dim one says why, five parts of the pot fit, and an own game gets a name and stands beside the usual ones."""
    g, name = p.g, lambda: g.locator(".question .told .name b").inner_text()
    p.need(not g.locator(".question [data-t^=tab-], .question .mix-rows button").locator("visible=true").count(), "the toggles are there before anybody asked for them")
    all_games = lambda: g.locator(".question .told").get_by_role("button", name="All games").click()
    g.locator(".question .own").click()
    first = box()
    for group, L in GROUPS.items():
        for t in L:
            tab = g.locator(f".question [data-t=tab-{group}]")
            if tab.is_visible(): tab.click()
            b = g.locator(f".question .mix-rows [data-t={t}]")
            if not b.count(): p.bad.append(f"{p.size} no toggle {t}"); continue
            dim = "dim" in (b.get_attribute("class") or "")
            b.click()
            p.need(dim == bool(g.locator(".question .told .why").count()), f"{t}: {'dim and says nothing' if dim else 'says no and is not dim'}")
            tidy(p, ".question", f"mix-{t}")
            p.need(max(abs(a - b) for a, b in zip(box(), first)) <= 1, f"{t} moves the question from {first} to {box()}")
        p.fits(".question", 6, f"mix-{group}")
    toggle(p, "draw") if g.locator(".question .mix-rows [data-t=draw][aria-pressed=true]").count() else None
    all_games()
    g.locator(".question [data-id=omahabac]").click()
    toggle(p, "fewest")
    g.locator(".question .told").get_by_role("button", name="Save").click()
    g.keyboard.type("Friday Special That Is Long")
    p.fits("dialog[open]", 3, "mix-name")
    g.keyboard.press("Enter")
    p.need(name() == "Friday Special That Is Lo"[:24] and g.locator(".question .tile[aria-pressed=true] b").text_content() == name(), f"saved as {name()}")
    tidy(p, ".question", "mix-saved")
    p.fits(".question", 4, "mix-saved")
    all_games()
    p.need(g.locator(".question .tile[aria-pressed=true]").is_visible(), "a saved game is not among all games")
    tidy(p, ".question", "mix-saved-games")
    p.fits(".question", 4, "mix-saved-games")
    g.locator(".question .own").click()
    g.locator(".question .told").get_by_role("button", name="Edit").click()
    g.locator("dialog[open]").get_by_role("button", name="Delete").click()
    p.need(name() == "Your mix" and not g.locator(".question .tile[aria-pressed=true]").count(), "a deleted game is still there")


def ahead(p, label, games):
    g, s = p.g, table(p, games)
    s.t.choosing = None
    p.still({**s.view(), "choosing": None})
    g.keyboard.press("n")
    g.wait_for_selector("dialog[open] .ahead")
    p.fits("dialog[open]", 4, f"ahead-{label}-none")
    whole(p, "dialog[open]")
    g.locator("dialog[open] [data-id=plo]").first.click()
    g.wait_for_timeout(600)
    toggle(p, "omaha5", "dialog[open]") if "plo5" in games else None
    g.wait_for_timeout(600)
    p.need((s.t.people[s.ids[0]].pick or {}).get("game") == ("plo5" if "plo5" in games else "plo"), f"ahead: {s.t.people[s.ids[0]].pick}")
    tidy(p, "dialog[open]", f"ahead-{label}")
    p.fits("dialog[open]", 4, f"ahead-{label}")
    g.evaluate("document.querySelector('dialog[open]').scrollTop=9999")
    p.shot(f"ahead-{label}-end")


def flip(p, label, games):
    g, s = p.g, table(p, games)
    s.t.choosing = None
    p.still({**s.view(), "choosing": None})
    g.keyboard.press("Shift+F")
    g.wait_for_selector("dialog[open].flip, dialog[open] .flip, .flip[open]")
    p.fits("dialog[open]", 3, f"flip-{label}")
    g.click("dialog[open] .game")
    whole(p, "dialog[open]")
    tidy(p, "dialog[open]", f"flip-{label}")
    p.fits("dialog[open]", 4, f"flip-{label}-games")
    g.locator("dialog[open] [data-id=drawmaha]").first.click()
    p.need(g.locator("dialog[open] .game b").inner_text() == "Drawmaha" and g.locator("dialog[open] form").is_visible(), "a flip's game takes more than one press")


def games_list(p, label, games):
    g = p.g
    for who, i in (("host", 0), ("player", 1), ("watcher", None)):
        s = table(p, games, choice="hand" if label != "3" else "off", likes={1: ["tictac", "omahajack", "nlhe"], 2: ["tictac", "nlhe"]})
        s.t.choosing = None
        def view(i=i):
            if i is not None: return {**s.view(i), "choosing": None}
            s.t.guests = getattr(s.t, "guests", {})
            v = s.view(1)
            v["you"] = {**v["you"], "watching": True, "seat": None, "can": []}
            return {**v, "choosing": None}
        s.t.choosing = None
        p.still(view())
        if i != 0: p.sim = None
        if not g.locator("#view-games").is_visible(): g.keyboard.press("a")
        g.wait_for_timeout(400)
        g.evaluate("document.querySelector('#view-games').scrollTop=0")
        tidy(p, "#view-games", f"list-{label}-{who}")
        p.fits("#view-games", 4, f"list-{label}-{who}")
        if who == "host":
            tabs = g.locator("[role=tablist] [role=tab]").evaluate_all("L=>L.filter(e=>e.checkVisibility()).map(e=>[e.scrollWidth-e.clientWidth,Math.round(e.getBoundingClientRect().right)])")
            p.need(all(x <= 1 and r <= p.w for x, r in tabs), f"the tabs do not fit: {tabs}")
            was = list(s.t.games)
            switch = g.locator("#view-games [data-k=s-drawmaha]")
            switch.click(); g.wait_for_timeout(250)
            p.need("drawmaha" not in s.t.docket_view() and switch.get_attribute("aria-checked") == "false", f"a switch does nothing: {p.sent[-1:]}")
            switch.click(); g.wait_for_timeout(250)
            p.need(set(s.t.docket_view()) == set(was), "and again does not bring it back")
            p.need("2 like this" in g.locator("#view-games").inner_text(), "no number of stars")
            nights = g.locator("#view-games .nights .tile"); line = g.locator("#view-games .night")
            g.evaluate("document.querySelector('#view-games').scrollTop=0")
            nights.filter(has_text="Omaha night").click(); g.wait_for_timeout(300)
            p.need(s.t.docket_view() == ["plo", "plo5", "plo6"] and "Omaha night: 3 games" in line.inner_text(), f"a list: {s.t.docket_view()} {line.inner_text()}")
            p.fits("#view-games", 4, f"list-{label}-night"); tidy(p, "#view-games", f"list-{label}-night")
            line.get_by_role("button", name="Undo").click(); g.wait_for_timeout(300)
            p.need(set(s.t.docket_view()) == set(was), "Undo does not")
            if line.inner_text().startswith("All games"): switch.click(); g.wait_for_timeout(250); g.evaluate("document.querySelector('#view-games').scrollTop=0")  # that list has a name
            line.get_by_role("button", name="Save this list").click()
            g.keyboard.type("Our Friday"); p.fits("dialog[open]", 2, f"list-{label}-save"); g.keyboard.press("Enter"); g.wait_for_timeout(200)
            p.need(nights.last.inner_text().startswith("Our Friday") and nights.last.get_attribute("aria-pressed") == "true", "the list is not saved")
            line.get_by_role("button", name="Delete list").click(); g.wait_for_timeout(200)
            p.need(not nights.filter(has_text="Our Friday").count(), "a deleted list is there")
            nights.filter(has_text="Favourites").click(); g.wait_for_timeout(300)
            p.need(s.t.docket_view() == ["nlhe", "tictac"], f"favourites: {s.t.docket_view()}")
            line.get_by_role("button", name="Undo").click(); g.wait_for_timeout(300)
            if label == "3":
                g.locator("#view-games [data-k=s-tictac]").click(); g.wait_for_timeout(250)
                p.need("tictac" in s.t.docket_view(), f"Put it on sends {p.sent[-1:]}")
        if who == "player" and label in ("3", "8"):  # with the others nothing is off
            p.need("like this" not in g.locator("#view-games").inner_text() and not g.locator("#view-games .nights").is_visible(), "a player sees what is the host's")
            p.need("Tic Tac" not in g.locator("#view-games").inner_text() or "tictac" in games, "a player sees what is off")
            g.locator("#view-games summary").click(); g.wait_for_timeout(150)
            tidy(p, "#view-games", f"list-{label}-ask"); g.locator("#view-games summary").scroll_into_view_if_needed(); p.fits("#view-games", 4, f"list-{label}-ask")
            p.bad = [x for x in p.bad if not ("-ask: covered" in x and any(y in x for y in ("by BUTTON", "by sections")))]  # lines go under the row that stays on top
            b = g.locator("#view-games [data-k=l-tictac]" if label == "3" else "#view-games [data-k=l-drawmaha]"); b.click(); g.wait_for_timeout(200)
            p.need(b.get_attribute("aria-pressed") == "true" and p.sent[-1]["type"] == "like" and len(p.sent[-1]["games"]) == 1, f"a star sends {p.sent[-1:]}")
            b.click(); g.wait_for_timeout(200)
            p.need(p.sent[-1] == {**p.sent[-1], "type": "like", "games": []}, f"and taken back {p.sent[-1:]}")
            g.locator("#view-games summary").click()
        g.locator("#view-games .sections button").nth(1).click()
        p.shot(f"list-{label}-{who}-played")
        g.locator("#view-games .sections button").first.click()
        g.evaluate("document.querySelector('#view-games .info').click()")
        p.need(g.locator("dialog[open] .kin").is_visible(), f"list-{label}-{who}: no rules")
        g.keyboard.press("Escape")


def plain(p, label, games):
    """Without the builder: only whole games of tonight, one row for the size of a family, and nothing that is off."""
    g, s = p.g, table(p, games)
    s.t.build = "off"
    p.still(s.view())
    g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
    whole(p)
    p.need(not g.locator(".question [data-t^=tab-], .question [data-t=k-omaha], .question .dim").locator("visible=true").count(), "there are toggles")
    box = lambda: g.evaluate("(()=>{const q=document.querySelector('.question').getBoundingClientRect();return[q.top,q.bottom].map(Math.round)})()")
    first = box()
    for b in g.locator(".question .tile:not(.own)").all():
        b.scroll_into_view_if_needed(); b.click(); g.wait_for_timeout(30)
        p.need(max(abs(a - b) for a, b in zip(box(), first)) <= 1, f"plain-{label}-{b.get_attribute('data-id')} moves the question from {first} to {box()}")
        tidy(p, ".question", f"plain-{label}-{b.get_attribute('data-id')}")
    g.locator(".question .tile[data-id=plo], .question .tile[data-id=plo5]").first.click()
    p.fits(".question", 4, f"plain-{label}")
    want = "plo"
    if "plo5" in games:
        g.click(".question [data-t=plo5]"); want = "plo5"
    g.locator(".question").get_by_role("button", name="Double board").click()
    g.keyboard.press("Enter"); g.wait_for_timeout(300)
    p.need(p.sent and p.sent[-1].get("game") == want and p.sent[-1].get("double") is True, f"plain-{label} sends {p.sent[-1:]}")


def stars(p, label, games):
    """Mine are marked in every menu, and nothing changes its place for it: with none, two and a dozen, and the star on the rules of a game."""
    if label != "17": return
    g, order = p.g, None
    for name, L in (("none", []), ("two", ["drawmabacc", "sohe"]), ("many", ["drawmabacc", "sohe", "tictac", "plo", "omahabac", "omahajack", "drawmaha", "drawmaha49", "pass49", "tictacbacc", "pineapple", "nlhe"])):
        g.evaluate("L=>localStorage.setItem('poker.stars',JSON.stringify(L))", L)
        s = table(p, games); p.still(s.view())
        g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000); g.wait_for_timeout(200)
        whole(p)
        first = g.locator(".question .tile[data-id]").evaluate_all("L=>L.map(b=>b.dataset.id)")
        order = order or first
        heads = [FAMILY.get(x, x) for x in first]
        p.need(set(first) == set(order) and len(set(heads)) == len(heads) and g.locator(".question .tile .liked").count() == len(L), f"stars-{name}: {first}")
        p.fits(".question", 4, f"stars-{name}"); tidy(p, ".question", f"stars-{name}")
    g.locator(".question").get_by_role("button", name="Rules").click()
    b = g.locator("dialog[open] .star"); was = b.get_attribute("aria-pressed"); b.click()
    p.need(b.get_attribute("aria-pressed") != was, "the star on the rules does nothing")
    p.fits("dialog[open]", 4, "stars-rules")


def own(p, label, games):
    """A game somebody made: saved, put on, dealt and named at the table. One that is asked for: a number and its name in the host's list, and on with one press."""
    if label != "8": return
    g, s, mix = p.g, table(p, games), "o5-bacc-few"
    p.still(s.view())
    g.wait_for_selector(".question:not([hidden]) .deal", timeout=15000)
    g.locator(".question [data-id=omahabac]").click()
    toggle(p, "fewest")
    g.locator(".question .told").get_by_role("button", name="Save").click()
    g.keyboard.type("Friday Special"); g.keyboard.press("Enter")
    p.need(g.locator(".question .deal").is_enabled(), "who may build cannot deal it")
    p.fits(".question", 4, "own-on"); tidy(p, ".question", "own-on")
    g.locator(".question .deal").click(); g.wait_for_timeout(1500)
    s.now += 30; s.t.tick(s.now); p.push(); g.wait_for_timeout(800)
    p.need(s.t.own_names == {mix: "Friday Special"}, f"no name: {p.sent[-1:]}")
    p.need(s.t.hand and s.t.hand.game == mix and "Friday Special" in g.locator("body").inner_text(), f"dealt: {s.t.hand and s.t.hand.game}")
    p.shot("own-dealt")
    s = table(p, games, choice="off")
    for i in (1, 2): s.t.command(s.ids[i], {"type": "like", "games": ["o6-draw-most"], "names": {"o6-draw-most": "Six and Ten"}}, s.now)
    s.t.choosing = None
    p.still({**s.view(), "choosing": None})
    if not g.locator("#view-games").is_visible(): g.keyboard.press("a")
    g.wait_for_timeout(400)
    p.need("Six and Ten" in g.locator("#view-games").inner_text(), "the list does not say what is asked for")
    p.fits("#view-games", 4, "own-asked"); tidy(p, "#view-games", "own-asked")
    g.locator("#view-games section [role=switch]").first.click(); g.wait_for_timeout(300)
    p.need("o6-draw-most" in s.t.docket_view(), f"what is starred comes on: {p.sent[-1:]}")
    p.fits("#view-games", 4, "own-granted")
    g.locator("#view-games .info").first.evaluate("e=>e.click()")
    g.keyboard.press("Escape")
    g.evaluate("""async id=>{const m=await import('/static/rules.js');m.showRules({open:id,games:[id,'nlhe']})}""", mix)
    p.fits("dialog[open]", 4, "own-rules"); tidy(p, "dialog[open]", "own-rules")


def rules(p, label, games):
    g, s = p.g, table(p, games, choice="off")
    p.still(s.view())
    for id in games:
        g.evaluate("""async id=>{document.querySelector('dialog[open]')?.close();const m=await import('/static/rules.js');m.showRules({open:id,games:%s,banks:['blackjack','baccarat'],bomb:true,straddle:true,table:{all:true}})}""" % json.dumps(games), id)
        tidy(p, "dialog[open]", f"rules-{id}")
        p.fits("dialog[open]", 4, f"rules-{id}")
    p.need(g.locator("dialog[open] details:nth-of-type(2)").get_attribute("open") is not None, "the other games are shut")
    g.evaluate("document.querySelector('dialog[open] details:nth-of-type(2)').scrollIntoView()")
    p.fits("dialog[open]", 4, "rules-others")
    p.bad = [x for x in p.bad if "wide foot" not in x]  # it stays at the bottom, and the page scrolls under it
    g.locator("dialog[open] [data-id=nlhe]").click()
    p.need(g.locator("dialog[open] h2").inner_text().endswith("Hold'em") and g.evaluate("document.querySelector('dialog[open]').scrollTop") == 0, "another game does not open")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", default=str(Path.home() / "data/mixed-games/shots/menus")); a.add_argument("--size"); a.add_argument("--only"); a.add_argument("--games")
    a = a.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    bad = []
    with sync_playwright() as pw:
        for size in [a.size] if a.size else [*(f"{w}x{h}" for w, h in FIVE), "390x844"]:
            for name, what in {"ask": ask, "short": short, "ahead": ahead, "flip": flip, "list": games_list, "own": own, "stars": stars, "plain": plain, "rules": rules}.items():
                if a.only and name != a.only or size == "390x844" and name != "short": continue  # a high phone: only there the menu grows upwards
                for label, games in LISTS.items():
                    if a.games and label != a.games or name == "rules" and label != "all": continue
                    p = Page(pw, size, a.out, int(size.split("x")[0]) < 1000)
                    try: what(p, label, games)
                    except Exception as e: p.bad.append(f"{size} {name}-{label}: {str(e)[:400]}"); p.shot(f"broken-{name}-{label}")
                    bad += p.end()
            print(size, "done", len(bad), flush=True)
    print(*bad, sep="\n")
    print(len(bad), "problems")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())

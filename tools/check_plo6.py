"""Six-card Omaha in the prototype: the hand rule, pot limit, the deal and full hands with bots."""
import pathlib, sys
from playwright.sync_api import sync_playwright
url = (sys.argv[1] if len(sys.argv) > 1 else (pathlib.Path(__file__).parents[1] / "design/feel.html").as_uri())
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    g = b.new_context(viewport={"width": 1280, "height": 720}, bypass_csp=True).new_page(); g.on("pageerror", lambda e: errs.append(str(e)))
    g.on("console", lambda m: m.type == "error" and errs.append(m.text))
    g.add_init_script("window.still=true"); g.goto(url + "?game=plo6"); g.wait_for_timeout(400)
    ev = g.evaluate
    c = "const c=s=>s.split(' ').map(x=>'23456789TJQKA'.indexOf(x[0])*4+'shdc'.indexOf(x[1]));"
    # four spades on the board and one in hand is no flush; four of a kind in hand is only a pair; board straight does not play
    assert ev("()=>{" + c + "return best(c('As Kh Kd 9c 8d 2h'),c('3s 7s Js Qs 5d')).cat}") == 1
    assert ev("()=>{" + c + "return best(c('Kh Kd Ks Kc 2h 3d'),c('7s 8d Jc Qs 5d')).cat}") == 1
    assert ev("()=>{" + c + "return best(c('Ah Ad 2c 2d 7h 7c'),c('8s 9d Tc Js Qd')).cat}") == 1
    assert ev("()=>{" + c + "return best(c('As Ks 2c 2d 7h 7c'),c('Qs Js Ts 3d 4d')).cat}") == 8
    # pot limit: blinds 10/20, first raise is to at most 70; facing 100 into 150 the most is 450
    assert ev("()=>{P.forEach(p=>{p.bet=0;p.stack=2000});P[4].bet=10;P[5].bet=20;pot=0;G.cur=20;return most(P[0])}") == 70
    assert ev("()=>{P.forEach(p=>{p.bet=0;p.stack=2000});P[4].bet=100;pot=150;G.cur=100;return most(P[0])}") == 450
    assert ev("()=>{P[0].stack=300;return most(P[0])}") == 300
    g.close()
    g = b.new_context(viewport={"width": 1280, "height": 720}, bypass_csp=True).new_page(); g.on("pageerror", lambda e: errs.append(str(e)))
    g.on("console", lambda m: m.type == "error" and errs.append(m.text)); g.goto(url + "?game=plo6&auto=1")
    g.wait_for_function("window.hands>=10", timeout=50000)
    assert g.evaluate("P.every(p=>!p.cards.length||p.cards.length==6)"); print("hands played by bots:", g.evaluate("window.hands"))
    b.close(); assert not errs, errs[:3]; print("ok")

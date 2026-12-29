"""One hand against bots in Firefox or in WebKit, the engine of Safari: raise with the slider, emote, chat, settings, flick to fold. Look at the pictures.
   tools/check_engines.py firefox|webkit URL    pictures in ~/data/mixed-games/engines
WebKit does not start on this system. Playwright's container has it (the same version as the Python package):
   docker run -d --rm --init --ipc=host --name poker-wk --user 1000:1000 -e HOME=/tmp -p 127.0.0.1:7871:7871 -v $DRIVER:/driver:ro \\
     mcr.microsoft.com/playwright/python:v1.59.0-noble /driver/node /driver/package/cli.js run-server --port 7871 --host 0.0.0.0
with DRIVER=…/site-packages/playwright/driver. That WebKit draws nothing in 3D and warns about a stylesheet at every picture: both are its own."""
import sys,pathlib,re
from playwright.sync_api import sync_playwright
H=pathlib.Path.home(); O=H/"data/mixed-games/engines"; O.mkdir(parents=True,exist_ok=True); eng,url=sys.argv[1:3]; bad=0
with sync_playwright() as p:
    if eng=="webkit": b=p.webkit.connect("ws://127.0.0.1:7871/",expose_network="<loopback>")
    else: b=p.firefox.launch(executable_path=str(sorted((H/".cache/ms-playwright").glob("firefox-*"))[-1]/"firefox/firefox"))
    g=b.new_context(viewport={"width":390,"height":664},device_scale_factor=2,has_touch=True).new_page(); g.set_default_timeout(6000); errs=[]
    g.on("pageerror",lambda e:errs.append(str(e)[:200])); g.on("console",lambda m:m.type=="error" and "stylesheet" not in m.text and errs.append(m.text[:200]))
    g.goto(url); g.get_by_role("button",name="Play with bots").click(); g.get_by_role("button",name="Play",exact=True).click(); q=g.locator("section.question:visible"); q.wait_for(); q.locator(".tile").nth(1).click(); g.get_by_role("button",name="Deal").first.click(); n=0
    def snap(t):
        global n; n+=1; g.wait_for_timeout(500); g.screenshot(path=O/f"{eng}-{n}.png"); print("  ok",t)
    def step(t,f):
        try: f(); snap(t)
        except Exception as e: globals()["bad"]+=1; print("  FAIL",t,str(e).split("\n")[0][:200])
    bar=g.locator("section.bar[aria-label='Your action']:not(.wait)")
    def turn(): bar.locator(".go").first.wait_for(timeout=25000); g.wait_for_timeout(700)
    step("my turn",turn)
    def raise_():
        g.locator(".go button, button.go").last.click() if g.locator(".go button").count() else g.get_by_role("button",name=re.compile("^(Raise|Bet)")).last.click()
        g.wait_for_timeout(500); x=g.locator(".bar .track").bounding_box(); L=lambda:[t for t in g.locator(".bar button:visible").all_inner_texts() if re.match("Raise to|Bet",t)]; a=L(); y=x["y"]+x["height"]/2
        g.mouse.move(x["x"]+x["width"]*.1,y); g.mouse.down(); g.mouse.move(x["x"]+x["width"]*.6,y,steps=8); g.mouse.up(); g.wait_for_timeout(200); c=L(); print("   slider",a,"->",c); assert a!=c
    step("raise slider",raise_); step("raise it",lambda:g.locator(".bar button:visible").filter(has_text="Raise to").click())
    def emote(): g.get_by_role("button",name="Chat").first.click(); g.locator(".talkbar").wait_for(); g.wait_for_timeout(300); g.locator(".talkbar .moods button").nth(1).click()
    step("emote",emote)
    def chat():
        if not g.locator(".talkbar input:visible").count(): g.get_by_role("button",name="Chat").first.click()
        g.locator(".talkbar input").fill("nice hand"); g.keyboard.press("Enter")
    step("chat",chat); step("panel",lambda:(g.keyboard.press("Escape"),g.keyboard.press("Escape"),g.keyboard.press("s"),g.wait_for_timeout(500),g.keyboard.press("v")))
    def fold():
        g.keyboard.press("Escape"); turn(); c=g.locator(".card.mine").nth(1).bounding_box(); x,y=c["x"]+10,c["y"]+30; g.mouse.move(x,y); g.mouse.down(); g.mouse.move(x+10,y-190,steps=5); g.mouse.up(); g.wait_for_timeout(900); print("   cards faded:",g.locator(".card.laid").count())
    step("flick to fold, or no turn left",fold)
    print(eng,"errors",errs[:5]); b.close()
sys.exit(bool(bad or errs))

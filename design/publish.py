"""Pack the prototype and sound picker (everything inlined, each in an iframe) into the share repo. Usage: python design/publish.py"""
import base64, html, pathlib, sys
here = pathlib.Path(__file__).parent
share = pathlib.Path.home() / "code/infra/david-share"
font = base64.b64encode((here / "fonts/archivo.woff2").read_bytes()).decode()
takes = (here / "sounds/takes.js").read_text()
PAGES = {"feel.html": ("mixed-games/2026-12-26-poker-table-feel.html", "Poker table: play the prototype"),
         "pick.html": ("mixed-games/2026-12-26-poker-sounds.html", "Poker table: pick the sounds")}
sys.path.insert(0, str(share))
from app import manifest
d = manifest.load()
for src, (rel, title) in PAGES.items():
    page = (here / src).read_text()
    for old, new in (("url(fonts/archivo.woff2)", f"url(data:font/woff2;base64,{font})"), ('<script src="sounds/takes.js"></script>', f"<script>{takes}</script>")):
        assert old in page, (src, old)
        page = page.replace(old, new)
    (share / rel).write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>{title}</title>
<style>html,body{{margin:0;height:100%;overflow:hidden;background:#0b0c0e}}body{{display:flex;flex-direction:column;height:100dvh}}iframe{{flex:1;min-height:0;width:100%;border:0;display:block}}</style>
</head><body><iframe title="{title}" allow="autoplay; clipboard-write" srcdoc="{html.escape(page)}"></iframe></body></html>""")
    manifest.upsert_page(d, {"file": rel, "project": "mixed-games", "date": "2026-12-26", "title": title,
                             "tag": "app", "visibility": None, "password": None, "redirect_from": []})
    print("https://share.djiang.xyz/" + rel)
manifest.save(d)

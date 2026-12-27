"""Pack feel.html (font inlined, isolated in an iframe) into the share repo. Usage: python design/publish.py"""
import base64, html, pathlib, sys
here = pathlib.Path(__file__).parent
share = pathlib.Path.home() / "code/infra/david-share"
font = base64.b64encode((here / "fonts/archivo.woff2").read_bytes()).decode()
page = (here / "feel.html").read_text()
assert "url(fonts/archivo.woff2)" in page
page = page.replace("url(fonts/archivo.woff2)", f"url(data:font/woff2;base64,{font})")
for f in ("sounds", "refs"):
    tag = f'<script src="sounds/{f}.js"></script>'
    assert tag in page
    page = page.replace(tag, "<script>" + (here / f"sounds/{f}.js").read_text() + "</script>")
rel = "mixed-games/2026-12-26-poker-table-feel.html"
(share / rel).write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>Poker table: play the prototype</title>
<style>html,body{{margin:0;height:100%;overflow:hidden;background:#0b0c0e}}body{{display:flex;flex-direction:column;height:100dvh}}iframe{{flex:1;min-height:0;width:100%;border:0;display:block}}</style>
</head><body><iframe title="Poker table prototype" allow="autoplay" srcdoc="{html.escape(page)}"></iframe></body></html>""")
sys.path.insert(0, str(share))
from app import manifest
d = manifest.load()
manifest.upsert_page(d, {"file": rel, "project": "mixed-games", "date": "2026-12-26", "title": "Poker table: play the prototype",
                         "tag": "app", "visibility": None, "password": None, "redirect_from": []})
manifest.save(d)
print("https://share.djiang.xyz/" + rel)

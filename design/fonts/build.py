"""Overpass (SIL OFL 1.1, github.com/RedHatOfficial/Overpass): keep Latin with accents and weights 500 to 800, and centre capitals and
figures on the line so numbers sit in the middle of plates and buttons. Usage: build.py overpass.ttf overpass.woff2 (needs fonttools, brotli)"""
import sys
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
t = instancer.instantiateVariableFont(TTFont(sys.argv[1]), {"wght": (500, 800)})
o = subset.Options(); o.layout_features = ["kern", "ccmp", "locl", "mark", "tnum", "lnum", "calt"]
s = subset.Subsetter(o); s.populate(unicodes=[*range(0x20, 0x7f), *range(0xa0, 0x180), *range(0x300, 0x30d), 0x2010, 0x2013, 0x2014, 0x2018, 0x2019, 0x201c, 0x201d, 0x2026, 0x20ac, 0x2190, 0x2192]); s.subset(t)
u = t["head"].unitsPerEm; cap = t["glyf"]["H"].yMax; a, d = round((1.2 * u + cap) / 2), round((1.2 * u - cap) / 2)
h, w = t["hhea"], t["OS/2"]; h.ascent = w.sTypoAscender = w.usWinAscent = a; h.descent = w.sTypoDescender = -d; w.usWinDescent = d; h.lineGap = w.sTypoLineGap = 0
if "MVAR" in t: del t["MVAR"]
t.flavor = "woff2"; t.save(sys.argv[2]); print("capital height", round(cap / u, 3), "em")

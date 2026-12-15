"""Phase-93 tests: eight more shades from the owner's
second batch (owner: add whichever is not already added;
skip what exists). None of the eight duplicated the first
fifteen, so the list grows 15 -> 23:

  Milk & Plum (#694261/#F3E7DB), Night & Kiwi
  (#515151/#96C552), Black & Gold (dopely wedding set of
  five), Peach Bloom (dopely peach set of five — Cocoa
  Detail's label was unreadable in the screenshot, so its
  hex #7E655A was sampled from the card's own fill, the
  method validated against the set's labelled cards),
  Champagne & Slate (#797B80/#D8CCA6), Cocoa & Cloud
  (#795A51/#BFCCD9), Meadow & Violet (#7C5E96/#A5AF7F),
  Winter & Cherry (#BC3F4C/#A8BACD).

All 23 palettes were re-run through the real deriveTheme
engine in a node harness: worst ink/card 7.02, dim 4.21,
accent-text 4.59 — every shade still honours the owner's
no-blend rule.
"""
import re

HTML = open("webapp/index.html").read()
APP = open("webapp/app.js").read()

block = APP[APP.index("const THEME_PALETTES"):APP.index("];", APP.index("const THEME_PALETTES"))]
ids = re.findall(r'id: "([a-z0-9-]+)"', block)
assert len(ids) == 35, ids  # 23 at Phase 93; 27 since Phase 98; 33 since Phase 104; 35 since Phase 316
assert len(set(ids)) == 35, "duplicate palette ids"
for pid in ("milk-plum", "night-kiwi", "black-gold",
            "peach-bloom", "champagne-slate", "cocoa-cloud",
            "meadow-violet", "winter-cherry"):
    assert pid in ids, pid
for name in ("Milk & Plum", "Night & Kiwi", "Black & Gold",
             "Peach Bloom", "Champagne & Slate", "Cocoa & Cloud",
             "Meadow & Violet", "Winter & Cherry"):
    assert name in APP, name
for hexv in ("#694261", "#F3E7DB", "#515151", "#96C552",
             "#3C3C3C", "#C1B597", "#E7BFB6", "#D7ABAD",
             "#EFDBCF", "#F5EBE0", "#7E655A", "#797B80",
             "#D8CCA6", "#795A51", "#BFCCD9", "#7C5E96",
             "#A5AF7F", "#BC3F4C", "#A8BACD"):
    assert hexv in APP, hexv
assert "app.js?v=318" in HTML and "games.js?v=318" in HTML
print("PHASE 93 OK")

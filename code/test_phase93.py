"""Phase-93 tests: eight more shades from the owner's
second batch (owner: add whichever is not already added;
skip what exists). None of the eight duplicated the first
fifteen, so the list grows 15 -> 23:

  Milk & Plum (#502E4A/#F9EDE0), Night & Kiwi
  (#3A3A3A/#90D729), Black & Gold (dopely wedding set of
  five), Peach Bloom (dopely peach set of five — Cocoa
  Detail's label was unreadable in the screenshot, so its
  hex #6D5247 was sampled from the card's own fill, the
  method validated against the set's labelled cards),
  Champagne & Slate (#6A6C72/#E0CF9A), Cocoa & Cloud
  (#66463E/#BCCCDE), Meadow & Violet (#6D4C8A/#A2B16A),
  Winter & Cherry (#BE2030/#9EB7D2).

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
for hexv in ("#502E4A", "#F9EDE0", "#3A3A3A", "#90D729",
             "#202020", "#C5B488", "#F3BAAC", "#DEA2A4",
             "#F6DED0", "#FAF2E8", "#6D5247", "#6A6C72",
             "#E0CF9A", "#66463E", "#BCCCDE", "#6D4C8A",
             "#A2B16A", "#BE2030", "#9EB7D2"):
    assert hexv in APP, hexv
assert "app.js?v=331" in HTML and "games.js?v=331" in HTML
print("PHASE 93 OK")

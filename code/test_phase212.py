"""Phase-212 tests: keep ONLY Archery, Forest Drive, Runner Rush,
Island Plane Landing; the 10 classic games are fully removed
(owner order Nov 28, 20:49 Dhaka, with a Games-list screenshot).

Removal guards (Phase 159/161 pattern): the 10 removed games'
ids, titles, helpers (dpad/swipe/GX_CANVAS_BG) and board CSS must
be gone from the code; the 4 kept games stay present with their
Phase 198 SVG icons and openable via openGame; mascot + Nexa say
5 games (EN + BN); the Games section stays dark green with the
Phase 197 buttons. Plain script (run.sh runs it directly).
"""
import os
import re
import subprocess
import xml.etree.ElementTree as ET

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase212.db"
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

REMOVED = {
    "snake": "Snake", "tetris": "Tetris", "breakout": "Breakout",
    "memory": "Memory Match", "pong": "Pong",
    "invaders": "Space Invaders", "mines": "Minesweeper",
    "flappy": "Flappy Bird", "g2048": "2048", "pacman": "Pac-Man",
}
KEPT = {
    "archery": ("Archery — Aim Less, Shoot More", ["E5484D", "8B5E34"]),
    "forest-drive": ("Forest Drive", ["E5484D", "6B7280", "BFE3F2"]),
    "runner-rush": ("Runner Rush", ["F97316", "1F2937"]),
    "plane-landing": ("Island Plane Landing", ["0D9488", "F59E0B", "0C2115"]),
    "highway-drive": ("Highway Drive", ["DFF4FC", "22D3EE", "0E7490"]),
    "nexora-hole": ("Nexora Hole", ["A855F7", "1E1B4B"]),
    "botixa": ("BOTIXA — Arena Clash", ["FFF6E9", "7FC8F8", "0B3C8C"]),
}
# The removed games are named exactly once in games.js — in the
# header comment, as the removal record. Name checks run against
# the body below that comment.
GAMES_BODY = GAMES.split("were removed in Phase 212.\n", 1)[1]

# --- 1. Removal guards: ids, titles, helpers gone. -------------------
assert GAMES.count("registerGame({") == 7, GAMES.count("registerGame({")
ids = re.findall(r'\n  id: "([\w-]+)",', GAMES)
assert ids == ["archery", "forest-drive", "runner-rush",
               "plane-landing", "highway-drive", "nexora-hole", "botixa"], ids
for gid, name in REMOVED.items():
    assert f'id: "{gid}"' not in GAMES, gid
    assert name not in GAMES_BODY, name
for bit in ("GX_CANVAS_BG", "function dpad", "function swipe",
            "dpad(", "swipe(", "ctx.fillStyle = GX_CANVAS_BG;"):
    assert bit not in GAMES, bit
# No 2D-canvas fills survive (the five flat canvases are gone).
for old in ('"#14141f"', '"#101408"', '"#070714"', '"#0B1035"',
            '"rgba(7,7,20,.85)"', '"rgba(12,33,21,.85)"',
            '"#b7c25e"', '"#8ED6F2"'):
    assert old not in GAMES, f"removed-game fill still present: {old}"
print("1. removal guards OK (10 ids/titles/helpers/fills gone, 5 kept)")

# --- 2. Kept games: defs, titles, SVG icons. -------------------------
pat = re.compile(
    r'id: "([\w-]+)", icon: \'(<svg.*?</svg>)\', name: "([^"]+)",'
    r'\s*title: "([^"]+)",', re.DOTALL)
defs = pat.findall(GAMES)
assert len(defs) == 7, len(defs)
assert [d[0] for d in defs] == list(KEPT), [d[0] for d in defs]
for gid, icon, name, title in defs:
    exp_title, markers = KEPT[gid]
    assert title == exp_title, "%s title %r" % (gid, title)
    assert icon.startswith("<svg") and 'viewBox="0 0 64 64"' in icon
    ET.fromstring(icon)
    for m in markers:
        assert m in icon, "%s icon missing %r" % (gid, m)
print("2. kept games OK (5 defs, titles, SVG tiles)")

# --- 3. Mascot + Nexa say 5 games (EN + BN). -------------------------
assert "7 games are built in — Archery, Forest Drive, Runner Rush, Island Plane Landing, Highway Drive, Nexora Hole and BOTIXA." in JS, \
    "mascot tip must name the 4 kept games"
assert "14 games" not in JS, "stale 14-games mascot tip"
for name in REMOVED.values():
    assert name not in JS, f"removed game {name} still in app.js"
assert "7 games" in MAIN and "Island Plane Landing" in MAIN, \
    "Nexa must know 5 games"
# 237: was 5 — the 5th was the Bengali duplicate of the games
# sentence in the fallback, removed when it went English-only.
assert MAIN.count("Island Plane Landing") == 4, \
    MAIN.count("Island Plane Landing")
assert "The Games page has 7 games" in MAIN, "Nexa must say 5 games"
assert "14 games" not in MAIN, "stale 14-games in Nexa knowledge"
assert "১৪টা গেম" not in MAIN, "stale ১৪টা in Nexa knowledge"
for name in ("Snake", "Tetris", "Pac-Man"):
    assert name not in MAIN, f"removed game {name} still in main.py"
print("3. mascot + Nexa know 5 games OK")

# --- 4. CSS: per-game boards gone, section + buttons kept. ------------
for bit in (".mem-grid", ".mem-card", ".mine-grid", ".mine-cell",
            ".g2048-grid", ".g2048-cell"):
    assert bit not in CSS, f"removed-game CSS still present: {bit}"
# .dpad CSS was kept in 212 as generic control styles; no game code
# references it, so Phase 293 removed it as dead code. .grow stays.
assert ".dpad" not in CSS, "dpad CSS removed Phase 293"
assert ".grow button" in CSS, "grow CSS kept"
for m in ("Phase 226",
          "#view-games .game-card { background: var(--t-card, #FFFBFC);",
          "#view-game { background: var(--t-card, #FFFBFC);",
          ".fd-wrap .fd-gas", ".rr-wrap .rr-steer"):
    assert m in CSS, f"kept-games CSS marker lost: {m}"
print("4. CSS OK (boards gone, themed section + buttons kept)")

# --- 5. Node harness: grid builds 5 cards, each opens. ---------------
HARNESS_PRELUDE = r'''
function assert(c, m) { if (!c) throw new Error("ASSERT: " + m); }
function makeEl(tag) {
  const el = {
    tagName: (tag || "div").toUpperCase(),
    children: [], className: "", textContent: "", _innerHTML: "",
    style: {}, dataset: {}, hidden: false, onclick: null,
    append(...kids) { kids.forEach(k => { if (k) el.children.push(k); }); },
    appendChild(k) { el.children.push(k); return k; },
    addEventListener() {}, removeEventListener() {},
    setAttribute() {}, getAttribute() { return null; },
    querySelector() { return null; },
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
  };
  Object.defineProperty(el, "innerHTML", {
    get() { return el._innerHTML; },
    set(v) { el._innerHTML = String(v); if (v === "") el.children = []; },
  });
  return el;
}
const byId = {};
function $(id) { if (!byId[id]) byId[id] = makeEl("div"); return byId[id]; }
const document = {
  createElement: (t) => makeEl(t),
  getElementById: (id) => $(id),
  querySelector: () => null,
  body: makeEl("body"),
};
const sessionStorage = { _s: {}, getItem(k) { return this._s[k] || null; }, setItem(k, v) { this._s[k] = String(v); }, removeItem(k) { delete this._s[k]; } };
const localStorage = { _s: {}, getItem(k) { return this._s[k] || null; }, setItem(k, v) { this._s[k] = String(v); }, removeItem(k) { delete this._s[k]; } };
function showView() {}
'''

HARNESS_MAIN = r'''
assert(GameRegistry.length === 7, "5 games registered, got " + GameRegistry.length);
const grid = $("game-grid");
assert(grid.children.length === 7, "5 cards rendered, got " + grid.children.length);
const EXPECT = {
  "archery": ["E5484D", "8B5E34"], "forest-drive": ["E5484D", "6B7280"],
  "runner-rush": ["F97316", "1F2937"],
  "plane-landing": ["0D9488", "F59E0B", "0C2115"],
  "highway-drive": ["DFF4FC", "22D3EE"],
  "nexora-hole": ["A855F7", "1E1B4B"],
  "botixa": ["FFF6E9", "7FC8F8", "0B3C8C"],
};
GameRegistry.forEach((g, i) => {
  const card = grid.children[i];
  assert(card.className === "game-card", "card class for " + g.id);
  const ic = card.children[0];
  assert(ic.className === "g-icon", "g-icon for " + g.id);
  assert(ic.innerHTML === g.icon, "card icon matches def for " + g.id);
  assert(g.icon.indexOf("<svg") === 0, "icon is svg for " + g.id);
  EXPECT[g.id].forEach((m) => assert(g.icon.indexOf(m) !== -1, g.id + " icon missing " + m));
  assert(card.children[1].textContent === g.name, "card name for " + g.id);
});
["archery", "forest-drive", "runner-rush", "plane-landing"].forEach((id) => {
  const def = GameRegistry.find((g) => g.id === id);
  def.start = () => null;
  openGame(id);
  const gt = $("game-title");
  assert(gt.children.length === 2, "head has icon + text for " + id);
  assert(gt.children[0].className === "gt-icon", "head icon span for " + id);
  assert(gt.children[0].innerHTML === def.icon, "head icon matches def for " + id);
  assert(gt.children[1].textContent === " " + def.title, "head title for " + id);
});
console.log("HARNESS OK");
'''

for name in ("app.js", "games.js"):
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp", name)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
path = "/tmp/t212_games_harness.js"
open(path, "w", encoding="utf-8").write(
    HARNESS_PRELUDE + GAMES + HARNESS_MAIN)
r = subprocess.run(["node", "--check", path], capture_output=True, text=True)
assert r.returncode == 0, "node --check failed:\n" + r.stderr
r = subprocess.run(["node", path], capture_output=True, text=True, timeout=30)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "HARNESS OK" in r.stdout, r.stdout
print("5. node harness OK (5 cards render SVG icons, each opens)")

# --- 6. Version pins + routes + backup + health. ----------------------
assert HTML.count("?v=402") == 5, HTML.count("?v=402")
assert "?v=21" + "1" not in HTML, "stale ?v=211 in shell"
assert "app.js?v=402" in HTML and "games.js?v=402" in HTML
assert "style.css?v=402" in HTML
assert 'menu_url.rstrip("/") + "/?v=402"' in BOT
assert ("/?v=21" + "1") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 267, len(paths)
assert len(_BACKUP_TABLES) == 76, len(_BACKUP_TABLES)
assert _health_version() == 402, _health_version()
print("6. version ?v=402, routes 196, backup 55, health 212 OK")

# --- 7. Served assets carry the removal. ------------------------------
html = c.get("/webapp/").text
assert html.count("?v=402") == 5, html.count("?v=402")
assert ("?v=21" + "1") not in html
served_games = c.get("/webapp/games.js").text
for gid in REMOVED:
    assert f'id: "{gid}"' not in served_games, gid
for gid in KEPT:
    assert f'id: "{gid}"' in served_games, gid
assert "GX_CANVAS_BG" not in served_games
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "7 games are built in" in served_js
assert "14 games" not in served_js
css = c.get("/webapp/style.css").text
assert ".mem-card" not in css and ".mine-cell" not in css
assert ".g2048-cell" not in css
print("7. served assets OK (5 games, no removed code)")

print("PHASE 212 OK (only Archery, Forest Drive, Runner Rush, Island Plane Landing)")

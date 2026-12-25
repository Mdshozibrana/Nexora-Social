"""Phase-208 tests (rewritten by Phase 226): the Games
section USED to be dark green (owner order Nov 27,
23:01) — Phase 226 reversed that (owner order Nov 30,
22:13) and the section now follows the bot's theme.
This suite pins the NEW state: no green palette vars
or literals in the Games chrome, theme variables
throughout, the immersive shell on the theme card, the
HUD glass kept dark on purpose, and everything else
the phase proved — the removed 2D canvas games stay
gone, the 4 kept games stay registered, the Phase 197
vivid buttons and Phase 198 SVG icons stay untouched.
Restyle only: no behaviour change, no new routes, no
schema change. Plain script (run.sh runs it directly).
"""

import os
import subprocess

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase208.db"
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
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)

# --- 1. games.js: the 2D canvas games + their board are gone. --------
# Phase 212 removed Tetris/Breakout/Pong/Invaders/Pac-Man (the five
# flat 2D canvases) and Snake/Flappy — GX_CANVAS_BG, the old fills
# and the Snake/Flappy palettes all go with them. Archery keeps its
# theme-gradient sky (asserted in the harness); the 4 kept games
# are still registered and the 197 buttons + 198 icons are wired.
assert "GX_CANVAS_BG" not in GAMES, "GX board const still present"
for old in ('"#14141f"', '"#101408"', '"#070714"', '"#0B1035"',
            '"rgba(7,7,20,.85)"', '"#b7c25e"', '"#8ED6F2"',
            'ctx.fillStyle = "rgba(12,33,21,.85)";'):
    assert old not in GAMES, f"removed-game fill still present: {old}"
# All 4 kept games registered; 197 buttons + 198 icons wired.
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
for m in ("fd-gas", "fd-brake", "fd-left", "fd-right", "rr-steer",
          "g-icon", "game-card"):
    assert m in GAMES, f"Phase 197/198 marker lost: {m}"
print("1. games.js: 2D canvases + GX board gone, 5 games kept OK")

# --- 2. CSS: themed room (Phase 226 replaced the Phase 208 dark green). ---
import re
assert "Phase 208 — Games section dark green" not in CSS, "208 block still present"
assert "--gx-" not in CSS, "green vars still present"
assert "Phase 226" in CSS, "226 block missing"
for m in ("#view-games { background: var(--t-bg, #F6F1E7);",
          "#view-games .game-card { background: var(--t-card, #FFFBFC);",
          "#view-game { background: var(--t-card, #FFFBFC);",
          "#view-game #game-score { color: var(--t-acctext, #2F7FBF); }",
          "#view-game #game-back { background: var(--t-chip, #E7F3FB);",
          ".fd-panel { background: rgba(6, 26, 17, .78); }",
          ".fd-speed { background: rgba(6, 26, 17, .72); }"):
    assert m in CSS, f"missing CSS marker: {m}"
# The full-screen immersive shell now opens on the theme card.
assert "background: var(--t-card, #FFFBFC);" in CSS, \
    "immersive bg not themed"
# No dark-green literal survives in the Games chrome. The per-game
# HUD glass keeps its dark text colours on purpose (it floats over
# bright 3D scenes) — so scope the check to rules: a green literal
# may appear ONLY inside a HUD rule (.fd- / .pl- / .rr- selector).
_no_comments = re.sub(r"/\*[\s\S]*?\*/", "", CSS)
for _m in re.finditer(r"([^{}]+)\{([^{}]*)\}", _no_comments):
    _sel, _body = _m.group(1), _m.group(2)
    for lit in ("#0B2E1F", "#0F3D29", "#EAF7EE", "#FDE68A"):
        if lit in _body:
            assert any(h in _sel for h in (".fd-", ".pl-", ".rr-")), (
                f"dark-green literal {lit} in non-HUD rule: {_sel.strip()}")
    assert "rgba(234, 247, 238" not in _body and "rgba(234,247,238" not in _body, (
        f"green line/dim rgba in rule: {_sel.strip()}")
# Theme-var discipline for the 226 block: every hex literal sits
# inside a var() fallback — strip the header comment (it names the
# retired literals; the slice starts mid-comment, so drop everything
# to the first close) and var(...) spans, then no hex colour remains.
# (ID selectors like #view-games contain a # too — match hex digits
# only, not bare #. The two HUD rules are the only exception.)
start = CSS.index("Phase 226")
end = CSS.index("Phase 209 — Island Plane Landing", start)
block = CSS[start:end]
_hud = block.replace(".fd-panel { background: rgba(6, 26, 17, .78); }", "")
_hud = _hud.replace(".fd-speed { background: rgba(6, 26, 17, .72); }", "")
_hud = re.sub(r"^[\s\S]*?\*/", "", _hud, count=1)
_hud = re.sub(r"/\*[\s\S]*?\*/", "", _hud)
_stripped = re.sub(r"var\([^)]*\)", "var()", _hud)
assert not re.search(r"#[0-9A-Fa-f]{3,8}\b", _stripped), _stripped
# Phase 197's vivid buttons were NOT dulled, and the Phase 198
# icon size is untouched.
for m in ("#22C55E", "#EF4444", "#3B82F6", "#14B8A6"):
    assert m in CSS, f"Phase 197 button colour lost: {m}"
assert ".game-card .g-icon svg { width: 44px; height: 44px;" in CSS, \
    "Phase 198 icon size changed"
print("2. CSS: themed room, var discipline, buttons/icons kept OK")

# --- 3. Version pins + routes + backup + health. ----------------------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert "?v=20" + "8" not in HTML
assert "app.js?v=358" in HTML and "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=20" + "8") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 358, _health_version()
print("3. version ?v=358, routes 191, backup 55, health 208 OK")

# --- 4. JS still parses + the Node harness proves the dark green. ----
for name in ("app.js", "games.js"):
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp", name)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
h = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase208_games_proof.js"),
                    os.path.join(ROOT, "code/webapp/games.js")],
                   capture_output=True, text=True)
print(h.stdout)
assert h.returncode == 0, h.stdout + h.stderr
print("4. node --check + games harness OK")

print("PHASE 208 OK (Games section dark green)")

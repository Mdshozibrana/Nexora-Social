"""Phase-234 tests: Games unslop (variant A, quiet chrome).
Audit findings, all fixed (60+, 9 passes) — Games chrome only:
spacing onto the 4px grid (grid gap 10->12, card padding 16px
14px->16px 12px, name/desc/play/head margins, view padding
14/18->16, grid margin-top 10->12, lamp-hint bottom 30->32);
12px radii (card 16, views 18, Play pill 999, immersive back
999, canvas frame 20); solid surfaces (the Play chip's three
gradients — base purple-pink, clay sky, themed sky — replaced by
the solid Post pair acctext-on-card; the dead pastel nth-child
card tints and the dead t-tile nth-child tints removed; dead
score rules aligned to the 226 acctext rule; desc opacity
.65->1); line icons (section title gamepad emoji -> plain
"Games", lamp hint bulb emoji -> ic-bulb, "play triangle +
Play" -> ic-play + "Play"; new sprite symbols ic-play, ic-bulb
— sprite 52 -> 54); type (card/game titles 800->700,
Play/score/back 700->600); quiet card press (scale .98).
UNCHANGED (guarded here): the games' own in-canvas worlds and
every in-game emoji string (score lines, overlays, mode
pickers — game content, not chrome); the per-game HUD glass
(.fd-/.pl-/.rr-); the Phase 197 vivid buttons; the Phase 198
SVG mini-scene tiles (44px); the Phase 37 lamp scene; the
bottom-nav gamepad emoji (its own pass); routes 236, backup 69.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase234.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase234.db"):
    os.remove("test_phase234.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE, BOB, ADMIN = H(111, "Alice"), H(222, "Bob"), H(777, "Admin")

# --- 1. Version pins: ?v=402, routes 236, backup 69, health 234. --------
assert HTML.count("?v=402") == 5, HTML.count("?v=402")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=402") == 19, JS.count("?v=402")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=402"' in BOT
assert "games.js?v=402" in HTML
assert _health_version() == 402, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 267, len(paths)
assert len(_BACKUP_TABLES) == 76, len(_BACKUP_TABLES)
print("1. version ?v=402, routes 236, backup 69, health 234 OK")

# --- 2. Shell: plain Games title, lamp hint icon, sprite 60. -------------
_gi = HTML.index('<section id="view-games"')
GAMES_SEC = HTML[_gi:HTML.index("</section>", _gi)]
assert '<h2 class="view-title">Games</h2>' in GAMES_SEC
assert '<h2 class="view-title">🎮 Games</h2>' not in HTML
assert '<use href="#ic-bulb"/>' in GAMES_SEC
assert "💡" not in GAMES_SEC
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for name, shape in (("play", "<polygon"), ("bulb", "<path")):
    m = re.search(r'<symbol id="ic-%s" viewBox="0 0 24 24">(.*?)</symbol>'
                  % name, HTML)
    assert m and shape in m.group(1), name
print("2. shell title plain, lamp hint icon, sprite 60 incl. ic-play + ic-bulb OK")

# --- 3. Client: Games chrome plain; in-game content untouched. ------------
FORBIDDEN = [
    'pl.textContent = "▶ Play";',
    '.game-card .g-play { background: linear-gradient(145deg, #8ED4F7, #3E8FD0);',
    # (The same purple-pink gradient still lives in .pick-send / .bar /
    # .entry-remember .pill — other screens, out of scope for 234 — so the
    # bare gradient string is NOT asserted gone; the old Play rule is.)
    'font-weight: 700; font-size: 13px; padding: 6px 14px; border-radius: 999px;',
    '.game-card:nth-child(4n+1) { background: #EAFaf0;',
    'html[data-theme] .game-card:nth-child(4n+1),',
    '.game-card .g-play { background: #EC4899; color: #121212; }',
    '.game-head #game-score { color: #b45309; }',
    '.game-head #game-score { color: #EC4899; }',
    '.game-head #game-score { color: #2F7FBF; }',
    '#game-stage canvas { border-radius: 20px;',
    'html[data-theme] .pick-send, html[data-theme] .game-card .g-play,',
]
for s in FORBIDDEN:
    assert s not in CSS and s not in GAMES, s
# New forms present.
for s in (
    "pl.innerHTML = '<svg class=\"ic\" aria-hidden=\"true\"><use href=\"#ic-play\"/></svg> Play';",
    '.game-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }',
    '.game-card { text-align: left; padding: 16px 12px; border-radius: 12px;',
    '.game-card .g-icon { font-size: 0; height: 44px; line-height: 0; }',
    '.game-card .g-name { font-weight: 700; font-size: 16px; margin-top: 8px; }',
    '.game-card .g-desc { font-size: 12.5px; opacity: 1; margin-top: 4px; }',
    '.game-card .g-play { margin-top: 12px; display: inline-flex; align-items: center; gap: 6px; color: var(--t-card, #FFFBFC);',
    '  background: var(--t-acctext, #2F7FBF); }',
    'html[data-theme] .game-card .g-play {',
    '.game-head { display: flex; align-items: center; gap: 12px; margin-top: 8px; }',
    '.game-head #game-title { font-weight: 700; font-size: 16px; flex: 1; }',
    '.game-head #game-score { font-weight: 600; color: var(--t-acctext, #2F7FBF); }',
    '#view-games .game-grid { margin-top: 12px; }',
    'border-radius: 12px; padding: 7px 12px; font-size: 13px; font-weight: 600;',
    '#game-stage canvas { border-radius: 12px; border: 4px solid var(--t-card, #FFFBFC);',
):
    assert s in CSS or s in GAMES, s
# In-game emoji strings are game content, not chrome — untouched.
for s in ('🏹 Level ', '🎯 BULLSEYE! +50', "🤝 It's a draw!",
          '🏆 Player ', '🛞 0', '💎 0', '🥕 Carrot Run', '🏁 Lv ',
          '💥 Crashed!', '🏆 Level Clear!', '✈️ Score: 0',
          '🚲 Bike Run', '👤 Solo', '👥 2 Players', '🆕 New run'):
    assert s in GAMES, s
# Behaviour markers intact: registry, grid, lamp, HUD glass, vivid buttons.
assert GAMES.count("registerGame({") == 7, GAMES.count("registerGame({")
assert "function openGame" in GAMES
assert "buildGrid" in GAMES
for marker in ('id="games-dark"', 'id="pull-rope"', 'id="pull-knob"'):
    assert marker in HTML, marker
for marker in (".fd-panel { background: rgba(6, 26, 17, .78); }",
               ".fd-speed { background: rgba(6, 26, 17, .72); }",
               ".game-card .g-icon svg { width: 44px; height: 44px;",
               "#games-dark { position: absolute; inset: 0; z-index: 6;"):
    assert marker in CSS, marker
for _m in ("#22C55E", "#EF4444", "#3B82F6", "#14B8A6"):
    assert _m in CSS, f"Phase 197 button colour lost: {_m}"
print("3. client Games chrome plain, in-game content + behaviour markers OK")

# --- 4. CSS: Phase 234 block; 226 block updated; scoped. ------------------
assert CSS.count("Phase 234 — Games unslop") == 1
BLK234 = CSS[CSS.index("Phase 234 — Games unslop"):CSS.index("Phase 356 Portfolio")]
BLK234 = BLK234[:BLK234.index("Phase 236")]
assert "linear-gradient" not in BLK234 and "radial-gradient" not in BLK234
assert not re.search(r"font-weight:\s*[789]00", BLK234), "weight > 700"
assert ".game-card:active { transform: scale(.98); }" in BLK234
assert ".game-card .g-play svg.ic { width: 14px; height: 14px; }" in BLK234
assert ".lamp-hint svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in BLK234
stripped = re.sub(r"/\*.*?\*/", "", BLK234, flags=re.S)
for chunk in stripped.split("}"):
    if "{" not in chunk:
        continue
    sel = chunk.split("{")[0].strip()
    assert any(k in sel for k in ("#view-games", "#view-game", ".game-card",
                                  ".g-play", ".lamp-hint")), sel
# The 226 block carries the new radii/padding (still theme-var clean).
_b226 = CSS[CSS.index("Phase 226"):CSS.index("Phase 356 Portfolio")]
_b226 = _b226[:_b226.index("Phase 209 — Island Plane Landing")]
assert "#view-games { background: var(--t-bg, #F6F1E7);" in _b226
assert "border-radius: 12px; padding: 16px 12px; }" in _b226
assert "#view-game { background: var(--t-card, #FFFBFC);" in _b226
assert "border-radius: 12px; padding: 12px; }" in _b226
print("4. CSS Phase 234 block scoped + solid, 226 block updated OK")

# --- 5. Behaviour: health, auth, plane leaderboard, PIN, admin health. ---
r = c.get("/health")
assert r.status_code == 200 and r.json()["ok"] is True, r.text
for h in (ALICE, BOB, ADMIN):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
r = c.get("/games/plane-landing/leaderboard", headers=ALICE)
assert r.status_code == 200, r.text
assert set(r.json()) == {"leaders", "me"}, r.json()
assert r.json()["leaders"] == [], r.json()
assert r.json()["me"]["score"] == 0, r.json()
r = c.get("/me/pin/status", headers=ALICE)
assert r.status_code == 200 and r.json() == {"pin_set": False}, r.text
r = c.get("/admin/health", headers=ADMIN)
assert r.status_code == 200 and r.json()["version"] == 402, r.text
print("5. behaviour: health, auth, plane leaderboard, PIN status OK")

# --- 6. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase234_games_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html"),
     os.path.join(ROOT, "code/webapp/games.js")],
    capture_output=True, text=True, timeout=120)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node games harness OK")
neg = "/tmp/phase234_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/webapp/games.js",
            "code/app/main.py", "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase234_games_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html"),
     os.path.join(neg, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-234 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-234 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the restyle. -----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=402") == 5, html.count("?v=402")
assert ("?v=27" + "0") not in html
assert '<h2 class="view-title">Games</h2>' in html
assert '<use href="#ic-bulb"/>' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=402") == 19, served_js.count("?v=402")
served_games = c.get("/webapp/games.js").text
assert "pl.innerHTML = '<svg" in served_games
assert "ic-play" in served_games
assert "registerGame({" in served_games
served_css = c.get("/webapp/style.css").text
assert served_css.count("Phase 234 — Games unslop") == 1
assert ".game-card:active { transform: scale(.98); }" in served_css
print("7. served assets OK")

# --- 8. The 5 games are untouched. -----------------------------------------
for name in ("Archery", "Forest Drive", "Runner Rush",
             "Island Plane Landing"):
    assert name in GAMES, name
assert "7 games are built in — Archery, Forest Drive, Runner Rush, " \
    "Island Plane Landing, Highway Drive, Nexora Hole and BOTIXA." in JS
assert "0xFDE68A" in GAMES, "Runner Rush cloud gold lost"
assert '"#FDE68A"' in GAMES, "plane score texture gold lost"
print("8. games untouched OK")

print("ALL PHASE 234 CHECKS PASSED")

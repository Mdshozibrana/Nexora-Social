"""Phase-226 tests: Games section colours follow the bot's theme.

Owner order (Nov 30, 22:13 Dhaka): "Games section-er
colour-tao bot-er theme-e rakho". This REPLACES the Phase
208 fixed dark-green palette wholesale — the owner
reversed that decision, so the green vars are gone
entirely. The list is the page surface (var(--t-bg))
with solid theme cards (var(--t-card)); the game view is
a card surface (var(--t-card)) so the score pair is the
Post-button pair (var(--t-acctext) on var(--t-card),
worst 4.59 across all 33 shades). The back button is a
quiet chip (var(--t-chip)). The per-game HUD glass stays
dark on purpose (it floats over bright 3D scenes), as do
the games' own in-canvas worlds, the Phase 197 vivid
buttons, the Phase 198 SVG icons and the Phase 37 lamp.
No server change: routes stay 199, backup tables stay
57, sprite stays 39."""

import hashlib, hmac, json, os, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "777"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase31.db"

import app.bot as bot_mod


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod


async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

from fastapi.testclient import TestClient
from app.main import app

JS = open("webapp/app.js").read(); _APP358 = len(JS.encode()); JS += open("webapp/admin.js").read()
CSS = open("webapp/style.css").read()
HTML = open("webapp/index.html").read()

import re

# --- client wiring (static contract) ---
GAMES = open("webapp/games.js").read()
# The Phase 208 block is GONE (replaced in place by Phase 226);
# the Games chrome now comes from theme variables only.
assert "Phase 208 — Games section dark green" not in CSS
assert "--gx-" not in CSS
assert "Phase 226" in CSS
_b226 = CSS[CSS.index("Phase 226"):CSS.index("Phase 356 Portfolio")]
_b226 = _b226[:_b226.index("Phase 209 — Island Plane Landing")]
# The new theme mapping (exact literals from the 226 block).
assert "#view-games { background: var(--t-bg, #F6F1E7);" in _b226
assert "#view-games .game-card { background: var(--t-card, #FFFBFC);" in _b226
assert "#view-game { background: var(--t-card, #FFFBFC);" in _b226
assert "#view-game #game-score { color: var(--t-acctext, #2F7FBF); }" in _b226
assert "#view-game #game-back { background: var(--t-chip, #E7F3FB);" in _b226
assert "#view-game #game-help { color: var(--ink-dim, #8A6D7B); opacity: 1; }" in _b226
# The canvas frame is themed at its base rule (it sits on the view card).
assert ("#game-stage canvas { border-radius: 12px; border: 4px solid "
        "var(--t-card, #FFFBFC);\n  box-shadow: var(--clay-shadow); }") in CSS
# HUD glass kept dark on purpose (game HUD, not section chrome).
assert ".fd-panel { background: rgba(6, 26, 17, .78); }" in _b226
assert ".fd-speed { background: rgba(6, 26, 17, .72); }" in _b226
# No green literal survives in the 226 block (HUD glass excepted).
_hud = _b226.replace(".fd-panel { background: rgba(6, 26, 17, .78); }", "")
_hud = _hud.replace(".fd-speed { background: rgba(6, 26, 17, .72); }", "")
for _lit in ("#0B2E1F", "#0F3D29", "#EAF7EE", "#FDE68A"):
    assert _lit not in _hud, _lit
assert "rgba(234, 247, 238" not in _hud
assert "rgba(6, 26, 17" not in _hud
# Theme-var discipline: every hex in the block sits inside a var()
# fallback — strip comments (the header names the retired literals;
# the slice starts mid-comment, so drop everything to the first
# close) and var(...) spans, then no hex colour remains. (ID
# selectors like #view-games contain a # too — match hex digits
# only, not bare #.)
_hud = re.sub(r"^[\s\S]*?\*/", "", _hud, count=1)
_hud = re.sub(r"/\*[\s\S]*?\*/", "", _hud)
_stripped = re.sub(r"var\([^)]*\)", "var()", _hud)
assert not re.search(r"#[0-9A-Fa-f]{3,8}", _stripped), _stripped
# The immersive shell + its back button follow the theme too.
_imm = re.search(r"#view-game\.immersive \{([^}]*)\}", CSS).group(1)
assert "background: var(--t-card, #FFFBFC);" in _imm, _imm
_back = re.search(r"#view-game\.immersive #game-back \{([^}]*)\}", CSS).group(1)
assert "background: var(--t-chip, #E7F3FB);" in _back, _back
assert "color: var(--ink, #3A2E33);" in _back, _back
assert "border: 1px solid var(--t-line, rgba(58, 46, 51, .12));" in _back, _back
# Phase 197 vivid buttons + Phase 198 icons untouched.
for _m in ("#22C55E", "#EF4444", "#3B82F6", "#14B8A6"):
    assert _m in CSS, f"Phase 197 button colour lost: {_m}"
assert ".game-card .g-icon svg { width: 44px; height: 44px;" in CSS
# The games' own worlds are untouched: Archery keeps its gradient
# sky (proved by the 208 harness), Runner Rush keeps its cloud
# golds and the plane game its score texture gold.
assert "0xFDE68A" in GAMES, "Runner Rush cloud gold lost"
assert '"#FDE68A"' in GAMES, "plane score texture gold lost"
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
# The Phase 37 lamp is untouched (its own dark overlay).
assert "#games-dark { position: absolute; inset: 0; z-index: 6;" in CSS
assert "background: #0a0612;" in CSS
# The list + game-view markup is untouched.
assert '<section id="view-games" hidden>' in HTML
assert '<div id="game-grid" class="game-grid"></div>' in HTML
assert '<section id="view-game" hidden>' in HTML
assert '<button id="game-back">' in HTML
assert '<div id="game-title"></div>' in HTML
assert '<div id="game-score"></div>' in HTML
print("client wiring OK")


def make_init_data(user):
    params = {"auth_date": str(int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, act_as=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if act_as:
        h["X-Act-As"] = str(act_as)
    return h


OWNER = H(777, "Owner")
OFFICIAL = H(777, "Owner", act_as=1)
A = H(801, "Ayesha")
B = H(802, "Bilal")
PNG = ("poster.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")

import os
import re
import subprocess
import tempfile

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")

with TestClient(app) as c:
    # --- version pins + routes + backup + health + sprite ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5, html.count("?v=361")
    assert ("?v=22" + "5") not in html
    assert "app.js?v=361" in html and "games.js?v=361" in html
    assert "style.css?v=361" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=361") == 12, js.count("?v=361")
    assert ("?v=22" + "5") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
    assert ("/?v=22" + "5") not in BOT
    assert html.count('<symbol id="ic-') == 60, html.count('<symbol id="ic-')
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 361, main_mod._health_version()
    print("version pins + routes + backup + health + sprite OK")

    # --- app.js parses + the Node harness proves the theme ---
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp/app.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase226_games_theme_proof.js"),
                        os.path.join(ROOT, "code/webapp/app.js"),
                        os.path.join(ROOT, "code/webapp/style.css"),
                        os.path.join(ROOT, "code/webapp/index.html")],
                       capture_output=True, text=True)
    print(h.stdout)
    assert h.returncode == 0, h.stdout + h.stderr
    # Negative control: the harness must FAIL on the pre-226 files
    # (pinned to 92b2fa1, "?v=22" + "5") — the checks are discriminating.
    tmp = tempfile.mkdtemp()
    for _rel in ("code/webapp/app.js", "code/webapp/style.css",
                 "code/webapp/index.html"):
        _out = subprocess.run(["git", "show", "92b2fa1:" + _rel], cwd=ROOT,
                              capture_output=True, text=True)
        assert _out.returncode == 0, _out.stderr
        _p = os.path.join(tmp, _rel)
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        open(_p, "w").write(_out.stdout)
    h_old = subprocess.run(["node",
                            os.path.join(DESIGNS, "phase226_games_theme_proof.js"),
                            os.path.join(tmp, "code/webapp/app.js"),
                            os.path.join(tmp, "code/webapp/style.css"),
                            os.path.join(tmp, "code/webapp/index.html")],
                           capture_output=True, text=True)
    print(h_old.stdout)
    assert h_old.returncode != 0, "harness passes on pre-226 code (not discriminating)"
    assert "DONE failures=" in h_old.stdout
    _n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
    assert _n > 0, "negative control reports zero failures"
    print("node --check + games-theme harness OK (negative control fails as expected)")

print("PHASE 226 OK (Games section follows the bot theme)")

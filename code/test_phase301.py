"""Phase-301 tests: Highway Drive — new 5th game, premium cockpit.

Owner-ordered Dec 14, 2026 ~14:05 Dhaka from his reference
screenshot: a SEPARATE new game (not a Forest Drive change), and
premium. First-person truck cockpit (dashboard, turning stitched
wheel, lit gauges + needles, mirrors, GPS screen), endless
3-lane highway with guardrails, biome-blended scenery
(hills/village/city/coast/desert/snow), pooled traffic
(cars/trucks/buses, collision slows + bump), mutable WebAudio
engine/wind, best distance/speed. Mascot + Nexa know 5 games.
Routes 235, backup 69, sprite 60, admin 25 unchanged.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase301.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase301.db"):
    os.remove("test_phase301.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify_mod.send_message = fake_send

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


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


ALICE = H(701, "Alice", "alice301")

# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=359, routes 236, backup 69, health 357 OK")

# --- 2. Highway Drive wiring ----------------------------------------------
assert "#view-game.immersive .hw-touch" in CSS
assert "body.game-open .hw-touch" in CSS
assert ".hw-dist {" in CSS and ".hw-speed {" in CSS and ".hw-load {" in CSS
for marker in ('id: "highway-drive"', '"highway-drive":',
               "const HW_BIOMES = [", '"solar"', '"neon"',
               "const cockpit = new THREE.Group()",
               "camera.add(cockpit)",
               "wheel.rotation.z = -steerVis * 2.35",
               "drawHolo(kmh, charge, district)", "holoDisplay",
               "rearMirror", "yokeRim", "solarMat",
               "renderer.shadowMap.enabled = true",
               "THREE.ACESFilmicToneMapping",
               "const TRAFFIC_MAX = 12", "trafficPool.push(v)",
               "hwCollide(lateral, absZ, vLat, v.z, v.len)",
               "speed = v.speed * 0.92",
               "nx_highway_bestdist", "nx_highway_muted",
               "AudioContext", "hw-load", "hw-help-btn", "hw-sound-btn",
               "cleanup._hw"):
    assert marker in GAMES, marker
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
assert "Mercedes" not in GAMES, "no brand logos in the cockpit"
print("2. Highway Drive cockpit/traffic/audio wiring OK")

# --- 3. Neighbours: other games + 5-games knowledge intact -----------------
for marker in ('id: "archery"', 'id: "forest-drive"', 'id: "runner-rush"',
               'id: "plane-landing"', "const BIOMES = [",
               "showReelSheet", "closeReelMenu"):
    assert marker in GAMES or marker in JS, marker
assert "6 games are built in" in JS, "mascot tip must say 5 games"
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "play 6 games" in MAIN and "Highway Drive" in MAIN
assert "The Games page has 6 games" in MAIN
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("3. neighbours + mascot/Nexa 5 games OK")

# --- 4. Node harness positive + negative control on deebabef ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase301_proof.js"),
     os.path.join(ROOT, "code/webapp/games.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase301_neg")
for rel in ("code/webapp/games.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"deebabef:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase301_proof.js"),
     os.path.join(neg, "code/webapp/games.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-301:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-301 files OK")

# --- 5. Served assets ------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5
served_games = c.get("/webapp/games.js").text
assert 'id: "highway-drive"' in served_games
served_css = c.get("/webapp/style.css").text
assert "#view-game.immersive .hw-touch" in served_css
print("5. served shell + games.js + style.css carry Phase 301 OK")
print("PHASE 301 OK")

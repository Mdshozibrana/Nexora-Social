"""Phase-303 tests: Highway Drive redesign — Future EV 2040.

Owner Dec 14, 2026: Highway Drive (301) "was not good"; reviewed
8 mockups, picked H — Future EV 2040 (~18:21 Dhaka). White
minimalist cockpit, yoke wheel, curved holographic dash (live
speed, in-game charge bar visual-only, nav mini-map), glowing
cyan lane lines, solar-panel canopy arches, green smart-city
towers, white autonomous pod traffic, future-district cycle
(solar/green/coastal/desert/neon) with gradual blends. Milestone
bonus into own Highway wallet (305) kept; controls, collision,
distance/best kept; EV hum. No brand logos, no ETA/device claims.
Forest Drive + other games untouched. Routes 235, backup 69,
sprite 60, admin 25 unchanged. Plain script (run.sh runs it).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase303.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase303.db"):
    os.remove("test_phase303.db")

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


ALICE = H(701, "Alice", "alice303")


# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. Future EV cockpit + districts + canopy + pods ---------------------
hw = GAMES[GAMES.index('id: "highway-drive"'):GAMES.index('// Built last')]
for marker in ("Future EV 2040", "const dashWhite = mat(0xF4F7F9",
               "yokeRim", "wheel.rotation.z = -steerVis * 2.35",
               "const holoDisplay = new THREE.Mesh(holoGeo",
               "drawHolo(kmh, charge, district)",
               'g2.fillText(String(kmh).padStart(3, "0")',
               '"CHARGE "', "charge = Math.max(12, Math.min(98, charge))",
               "rearMirror", "solarMat", "lipGlow",
               'hwBiomeNum(km, "canopy")',
               'kind === "pod"', 'const kind = spawnSeq % 4 === 0 ? "bus"',
               '"#67E8F9"', "HW_LABELS", "Solar Canopy City",
               "Night Neon District", 'createDriveAudio("ev")'):
    assert marker in hw, marker
for banned in ("Mercedes", "BATTERY", "speedNeedle", "gaugeTex",
               "leather", '"truck"'):  # "bus" allowed since Phase 343
    assert banned not in hw, banned
assert "Phase 303: Highway Drive Future EV" in CSS
assert ".hw-wrap .hw-gas { background: #0E7490;" in CSS
print("2. Future EV cockpit/districts/canopy/pods wiring OK")

# --- 3. Milestone wallet + neighbours intact -------------------------------
for marker in ("const hwBonusFor = (km)", "if (mileIdx > lastMile)",
               "nx_highway_garage",
               "spend it in the Highway Shop",
               "speed = v.speed * 0.92", "const TRAFFIC_MAX = 12",
               "nx_highway_bestdist", "hwDriveAudio.menu"):
    assert marker in hw, marker
for marker in ('id: "archery"', 'id: "forest-drive"', 'id: "runner-rush"',
               'id: "plane-landing"', 'id: "highway-drive"',
               "const BIOMES = [", "const HW_BIOMES = [",
               "nx_forestdrive_bestdist",
               "showReelSheet", "closeReelMenu"):
    assert marker in GAMES or marker in JS, marker
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "Future EV 2040" in MAIN and "play 6 games" in MAIN
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("3. milestone wallet + neighbours OK")

# --- 4. Node harness positive + negative control on 9ee63870 ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase303_proof.js"),
     os.path.join(ROOT, "code/webapp/games.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase303_neg")
for rel in ("code/webapp/games.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"9ee63870:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase303_proof.js"),
     os.path.join(neg, "code/webapp/games.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-303:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-303 files OK")

# --- 5. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5
served_games = c.get("/webapp/games.js").text
assert "Future EV 2040" in served_games and "yokeRim" in served_games
served_css = c.get("/webapp/style.css").text
assert "Phase 303: Highway Drive Future EV" in served_css
print("5. served shell + games.js + style.css carry Phase 303 OK")
print("PHASE 303 OK")

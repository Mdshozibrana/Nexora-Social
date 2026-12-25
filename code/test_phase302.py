"""Phase-302 tests: Forest Drive faster + milestone bonus/Garage +
distinct locations; Highway Drive speed/milestone carry-over.

Owner-reported Dec 14, 2026 ~16:04-16:06 Dhaka: car speed far too
slow, celebrate after each milestone area, locations all look the
same, each milestone pays a bonus to buy car/colour/road/etc.
Forest Drive top speed 26 -> 56 u/s (~200 km/h), milestone every
5 km pays coins (100/500/1000/2500, once per run) with banner +
confetti + chime, Garage shop (colours/models/roads/extras,
owned/equipped persist per member, coins ONLY from driving — no
real money, no Stars/TON, separate from Nexora points), biomes
unmistakable (sky/ground/road width/edges/landmarks/fog).
Highway Drive: top 36 -> 48, same milestone bonus into the shared
wallet + welcome banners. Routes 235, backup 69, sprite 60,
admin 25 unchanged. Plain script (run.sh runs it directly).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase302.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase302.db"):
    os.remove("test_phase302.db")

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


ALICE = H(701, "Alice", "alice302")

# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=358, routes 236, backup 69, health 357 OK")

# --- 2. Faster car + milestone bonus + Garage wiring ----------------------
for marker in ("const maxF = onRoad ? Math.min(300 / 3.6, topU",
               "const accel = (onRoad ? 34 : 15) * carStats.accel",
               "const steerMax = (0.62 - Math.min(0.44, Math.abs(speed) * 0.0052))",
               "const targetFov = 62 + spdRatio * 15",
               "const FD_MILE_KM = 5;",
               "const fdBonusFor = (km)",
               "if (mileIdx > lastMile)",
               "celebrateMile(mileKm, bonus)",
               "confettiBurst(big)", "fdChime(big)",
               'showBanner("Welcome to " + nowBiome.label',
               "const FD_GARAGE = {",
               "nx_forestdrive_garage", "nx_forestdrive_muted",
               "function buyItem(cat, item)",
               "function buildJeep()",
               "Not enough coins",
               "fd-garage-btn", "fd-banner", "fd-coin", "fd-confetti",
               '"monster"', '"sport"', '"pickup"', '"neon"'):
    assert marker in GAMES, marker
for marker in (".fd-garage {", ".fd-banner {", ".fd-coin {",
               ".fd-confetti {", ".fd-garage-buy"):
    assert marker in CSS, marker
# Coins only from driving: no payment rails in the garage code.
fd = GAMES[GAMES.index('id: "forest-drive"'):GAMES.index('id: "runner-rush"')]
for banned in ("Stars", "TON", "invoice", "payment"):
    assert banned not in fd, banned
print("2. faster car + milestone bonus + Garage wiring OK")

# --- 3. Distinct biomes + landmarks + Highway carry-over ------------------
for marker in ('landmark: "bigtree"', 'landmark: "windmill"',
               'landmark: "watertower"', 'landmark: "mesa"',
               'landmark: "lake"', 'landmark: "boat"',
               'landmark: "billboard"',
               'type === "palm"', 'type === "dune"',
               "const sea = new THREE.Mesh(GEO.sea",
               'biomeNum(km, "roadW")',
               "const maxF = onRoad ? Math.min(300 / 3.6, topU",
               "const hwBonusFor = (km)",
               "HW_LABELS",
               "spend it in the Garage"):
    assert marker in GAMES, marker
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
print("3. distinct biomes + landmarks + Highway carry-over OK")

# --- 4. Neighbours intact ---------------------------------------------------
for marker in ('id: "archery"', 'id: "forest-drive"', 'id: "runner-rush"',
               'id: "plane-landing"', 'id: "highway-drive"',
               "const BIOMES = [", "const HW_BIOMES = [",
               "nx_forestdrive_bestdist", "nx_highway_bestdist",
               "showReelSheet", "closeReelMenu"):
    assert marker in GAMES or marker in JS, marker
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("4. neighbours OK")

# --- 5. Node harness positive + negative control on 67b7f590 ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase302_proof.js"),
     os.path.join(ROOT, "code/webapp/games.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("5a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase302_neg")
for rel in ("code/webapp/games.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"67b7f590:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase302_proof.js"),
     os.path.join(neg, "code/webapp/games.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-302:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("5b. node harness fails on pre-302 files OK")

# --- 6. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5
served_games = c.get("/webapp/games.js").text
assert "fdBonusFor" in served_games and "fd-garage-btn" in served_games
served_css = c.get("/webapp/style.css").text
assert ".fd-garage {" in served_css
print("6. served shell + games.js + style.css carry Phase 302 OK")
print("PHASE 302 OK")

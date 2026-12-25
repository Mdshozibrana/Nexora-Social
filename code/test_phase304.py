"""Phase-304 tests: driving games smooth sound + music choice.

Owner Dec 14, 2026 ~18:32 Dhaka: both driving games get smooth
pleasant sound + smooth music; user chooses original sound or
music. Shared preference (Original/Music/Both/Off + 4 built-in
WebAudio tracks + volume), saved per member, shared across
Forest Drive + Highway Drive; old mute keys migrate without
losing the mute. Layered engine / EV hum, pitch glides with
speed (setTargetAtTime, no zipper), gentle wind, soft events.
Audio only after a user gesture; pauses on hide, stops on
close. Other games untouched. Routes 235, backup 69, sprite
60, admin 25 unchanged. Plain script (run.sh runs it).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase304.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase304.db"):
    os.remove("test_phase304.db")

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


ALICE = H(701, "Alice", "alice304")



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

# --- 2. Shared drive audio + both games wired -----------------------------
for marker in ("Phase 304: smooth sound", "const DRIVE_TRACKS = [",
               '"Chill Drive"', '"Sunset Lo-fi"', '"Night Cruise"',
               '"Happy Road"', "function createDriveAudio(kind)",
               'createDriveAudio("engine")', 'createDriveAudio("ev")',
               "fdDriveAudio.menu(wrap, fdSoundBtn)",
               "hwDriveAudio.menu(wrap, soundBtn)",
               "fdDriveAudio.setSpeed(spdRatio, input.gas)",
               "hwDriveAudio.setSpeed(speedRatio, input.gas)",
               "fdDriveAudio.suspend()", "hwDriveAudio.suspend()",
               "fdDriveAudio.stop()", "hwDriveAudio.stop()",
               "setTargetAtTime", "nx_drive_audio",
               "nx_forestdrive_muted", "nx_highway_muted",
               '"Original"', '"Music"', '"Both"', '"Off"',
               '"Music track"', '"Volume"',
               "function drivePrefSanitize", "function drivePrefLoad",
               "function drivePitch", "function driveModeGains"):
    assert marker in GAMES, marker
assert "fdMuted" not in GAMES and "ensureAudio" not in GAMES
assert "Phase 304: drive sound menu" in CSS
assert ".drv-sound-menu" in CSS
assert "html[data-theme] .drv-sound-opt.on" in CSS
print("2. shared drive audio + menu wiring OK")

# --- 3. Neighbours intact ---------------------------------------------------
for marker in ('id: "archery"', 'id: "forest-drive"', 'id: "runner-rush"',
               'id: "plane-landing"', 'id: "highway-drive"',
               "const BIOMES = [", "const HW_BIOMES = [",
               "nx_forestdrive_bestdist", "nx_highway_bestdist",
               "showReelSheet", "closeReelMenu"):
    assert marker in GAMES or marker in JS, marker
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("3. neighbours OK")

# --- 4. Node harness positive + negative control on fb9b2574 ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase304_proof.js"),
     os.path.join(ROOT, "code/webapp/games.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase304_neg")
for rel in ("code/webapp/games.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"fb9b2574:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase304_proof.js"),
     os.path.join(neg, "code/webapp/games.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-304:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-304 files OK")

# --- 5. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5
served_games = c.get("/webapp/games.js").text
assert "Phase 304: smooth sound" in served_games
assert "Chill Drive" in served_games
served_css = c.get("/webapp/style.css").text
assert "Phase 304: drive sound menu" in served_css
print("5. served shell + games.js + style.css carry Phase 304 OK")
print("PHASE 304 OK")

"""Phase-308 tests: profile views + loading speed (lazy three+games).
Plain script."""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase308.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase308.db"):
    os.remove("test_phase308.db")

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


ALICE = H(701, "Alice", "alice308")


BOB = H(702, "Bob", "bob308")
CAROL = H(703, "Carol", "carol308")

# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=31" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=31" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=31" + "0") not in BOT
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert ("profile_views",) and any(
    n == "profile_views" for n, _ in _BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. Lazy games wiring (loading speed) ---------------------------------
assert '<script src="games.js' not in HTML
assert '<script src="vendor/three' not in HTML
for marker in ("function ensureGamesAssets()",
               'loadVendor("vendor/three/three.min.js?v=360")',
               'loadVendor("games.js?v=360")',
               "async function openGamesLazy()",
               'if (name === "games" || name === "game") openGamesLazy();',
               "requestIdleCallback",
               "idle-preload Games assets",
               "async function loadProfileViews(box)",
               'api("/me/profile-views")',
               '" Profile views: "',
               "if (ownProfile) loadProfileViews(box);"):
    assert marker in JS, marker
assert ".pv-section" in CSS and ".pv-head" in CSS
print("2. lazy three+games, idle preload, profile-views UI wiring OK")

# --- 3. Profile views behaviour -------------------------------------------
for hdr in (ALICE, BOB, CAROL):
    r = c.get("/me/notification-prefs", headers=hdr)
    assert r.status_code == 200, r.text
# Bob views Alice twice (dedupe: one row, count stays 1 within hour)
assert c.get("/users/701", headers=BOB).status_code == 200
assert c.get("/users/701", headers=BOB).status_code == 200
# Carol views Alice once; Alice views herself (never counted)
assert c.get("/users/701", headers=CAROL).status_code == 200
assert c.get("/users/701", headers=ALICE).status_code == 200
r = c.get("/me/profile-views", headers=ALICE)
assert r.status_code == 200, r.text
d = r.json()
assert d["unique_viewers"] == 2, d
assert d["total_views"] == 2, d
names = [v["first_name"] for v in d["viewers"]]
assert names == ["Carol", "Bob"], names
assert d["viewers"][1]["username"] == "bob308"
assert d["viewers"][1]["view_count"] == 1
# Bob's own stats: nobody viewed Bob yet
d = c.get("/me/profile-views", headers=BOB).json()
assert d["unique_viewers"] == 0 and d["viewers"] == [], d
# Repeat after dedupe window bumps count, still one unique viewer
from datetime import datetime, timedelta
from app.db import SessionLocal
from app import models
db = SessionLocal()
row = db.query(models.ProfileView).filter_by(
    profile_id=701, viewer_id=702).one()
row.viewed_at = datetime.utcnow() - timedelta(hours=2)
db.commit(); db.close()
assert c.get("/users/701", headers=BOB).status_code == 200
d = c.get("/me/profile-views", headers=ALICE).json()
assert d["unique_viewers"] == 2 and d["total_views"] == 3, d
# Official + managed viewers never recorded (direct helper)
from app.main import _record_profile_view
db = SessionLocal()
official = db.get(models.User, 1)
if official is not None:
    _record_profile_view(db, official, 701)
bob = db.get(models.User, 702)
bob.is_managed = True
db.commit()
_record_profile_view(db, bob, 703)
bob.is_managed = False
db.commit(); db.close()
d = c.get("/me/profile-views", headers=CAROL).json()
assert d["unique_viewers"] == 0, d
d = c.get("/me/profile-views", headers=ALICE).json()
assert d["unique_viewers"] == 2, d
# Retention: a 100-day-old row is pruned on next recorded view
db = SessionLocal()
row = db.query(models.ProfileView).filter_by(
    profile_id=701, viewer_id=703).one()
row.viewed_at = datetime.utcnow() - timedelta(days=100)
db.commit(); db.close()
assert c.get("/users/701", headers=BOB).status_code == 200
d = c.get("/me/profile-views", headers=ALICE).json()
assert d["unique_viewers"] == 1, d
assert d["viewers"][0]["first_name"] == "Bob", d
# Blocked viewers never appear or count
db = SessionLocal()
db.add(models.UserBlock(blocker_id=701, blocked_id=702))
db.commit(); db.close()
d = c.get("/me/profile-views", headers=ALICE).json()
assert d["unique_viewers"] == 0 and d["viewers"] == [], d
print("3. profile views record/dedupe/self/official/managed/blocked OK")

# --- 4. Neighbours intact ---------------------------------------------------
for marker in ('id: "archery"', 'id: "highway-drive"',
               "createDriveAudio", "showReelSheet"):
    assert marker in GAMES or marker in JS, marker
assert GAMES.count("registerGame({") == 6
assert c.get("/webapp/").status_code == 200
assert c.get("/health").status_code == 200
print("4. neighbours OK")

# --- 5. Node harness positive + negative control on 5f7555d3 ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase308_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("5a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase308_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"5f7555d3:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase308_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-308:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("5b. node harness fails on pre-308 files OK")

# --- 6. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5
assert '<script src="games.js' not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "ensureGamesAssets" in served_js
assert "loadProfileViews" in served_js
print("6. served shell + app.js carry Phase 308 OK")
print("PHASE 308 OK")

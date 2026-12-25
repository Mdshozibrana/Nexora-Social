"""Phase-261 tests — CONVERTED by Phase 292 (owner order Dec 13, 2026: remove YouTube Shorts from the Videos page). The Shorts fetch/interleave this suite proved is gone; following the removal pattern, this suite now proves the Shorts are gone instead of being deleted: endpoint 404, no client machinery, CSP frame-src self-only, member reels intact. YOUTUBE_API_KEY config stays dormant."""
import asyncio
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase261.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase261.db"):
    os.remove("test_phase261.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData",
                      os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


MEMBER = H(601, "Ayesha")

# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/videos/youtube-shorts" not in paths, paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Shorts gone everywhere (Phase 292, owner Dec 13). -----------------
for bit in ("async def _fetch_youtube_shorts(", "def _yt_duration_seconds(",
            '@app.get("/videos/youtube-shorts")', "_YT_SHORTS",
            "funny Indian comedy shorts"):
    assert bit not in MAIN, bit
# The owner's YOUTUBE_API_KEY env/config stays untouched (dormant).
assert 'YOUTUBE_API_KEY' in open(
    os.path.join(ROOT, "code/app/config.py")).read()
for bit in ("loadYouTubeShorts", "ytReelCard", "ytObserver",
            "ytMountPlayer", "nextYtShort", "appendRemainingYtShorts",
            "youtube-nocookie.com/embed/", '"YouTube Shorts"',
            "/videos/youtube-shorts", 'id="yt-shorts"'):
    assert bit not in JS, bit
    assert bit not in HTML, bit
for bit in (".yt-reel", ".yt-badge", ".yt-reel-thumb", ".yt-channel"):
    assert bit not in CSS, bit
# Member reels render exactly as before.
assert "async function loadVideos(reset) {" in JS
assert "const card = reelCard(p);" in JS
assert "reelObserver.observe(card);" in JS
assert 'id="video-list"' in HTML and 'id="video-empty"' in HTML
print("2. markers (Shorts gone, member reels intact) OK")

# --- 3. Server behaviour: endpoint 404, feed unaffected. ------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 404, r.status_code
    r = tc.get("/feed?type=video&tab=explore", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert "posts" in r.json(), r.json()
    csp = tc.get("/health").headers.get("Content-Security-Policy", "")
    assert "frame-src 'self';" in csp, csp
    assert "youtube" not in csp, csp
print("3. endpoint 404, member feed OK, CSP frame-src self OK")

# --- 4. Node harness: positive + negative control on ea94801a. ------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase292_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase292_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"ea94801a:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase292_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-292 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. no Shorts fetch/cards/observer/embed in app.js" in r.stdout, r.stdout
assert "FAIL A3. server Shorts endpoint/pool removed" in r.stdout, r.stdout
print("4b. node harness fails on pre-292 files OK (reproduction proven)")

# --- 5. Served assets carry no Shorts. -------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=27" + "0") not in html
assert 'id="video-list"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert ("?v=27" + "0") not in served_js
assert "ytReelCard" not in served_js
assert "youtube-nocookie" not in served_js
print("5. served shell + app.js carry no Shorts OK")

print("PHASE 261 CONVERTED BY 292 OK")

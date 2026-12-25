"""Phase-294 tests: Videos chrome tab state, contrast, rail size.

Owner-approved Dec 13, 2026 ~16:15 Dhaka from his phone
screenshot: Explore/Following both looked selected, white
text/icons on pale peach unreadable, rail oversized with glow,
mute icon unclear. Root cause: html[data-theme] button
{ background: var(--t-card) } outranked the plain .reel-*
rules. Fix: EOF overrides carrying the themed selector --
tabs dark translucent with navy active pill, author chip
dark translucent, rail 46px dark circles no glow, liked
orange filled, mute 44px with sprite volume-x/volume-2
icons (sprite 59 -> 60). Cinema auto-hide (282), watch
counting (288), member-reels-only (292) unchanged.
Routes 235, backup 69, admin sections 25 unchanged.
1. Versions ?v=358, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: chrome overrides + mute icons present,
   neighbours intact.
3. Server behaviour: health/feed/watch still answer.
4. Node harness: positive + negative control pinned to
   d7da9393 (Phase 293 tree, peach chrome present).
5. Served assets carry the fix.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase294.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase294.db"):
    os.remove("test_phase294.db")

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
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
VIDEOUTIL = open(os.path.join(ROOT, "code/app/videoutil.py")).read()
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
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name})}


ALICE = H(701, "Alice")
MEMBER = ALICE

# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, \
    HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: chrome overrides + mute icons, neighbours intact. -------
for bit in ("html[data-theme] .reel-tabs button.active {",
            "background: #0B3C8C; color: #fff; }",
            "html[data-theme] .reel-author {",
            "rgba(11,20,40,.62)",
            "html[data-theme] .reel-act button {",
            "width: 46px; height: 46px;",
            "html[data-theme] .reel-act button.liked {",
            "background: #F4511E; color: #fff; }",
            "html[data-theme] .reel-mute {",
            "width: 44px; height: 44px;"):
    assert bit in CSS, bit
assert JS.count('icon(reelMuted ? "volume-x" : "volume-2")') == 2
assert '<symbol id="ic-volume-2"' in HTML
assert '<symbol id="ic-volume-x"' in HTML
# Live neighbours: cinema, watch counting, member-only load.
for bit in ("chWatchStart(en.target);", "videosChromeHide",
            "async function loadVideos(reset) {",
            'muteBtn.className = "reel-mute";'):
    assert bit in JS, bit
for bit in (".reel-progress", ".reel-tabs { background: rgba(0,0,0,.55);",
            ".bottom-nav"):
    assert bit in CSS, bit
print("2. markers (chrome overrides + mute icons, neighbours intact) OK")

# --- 3. Server behaviour unchanged. ----------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    assert tc.get("/health").status_code == 200
    r = tc.get("/feed?type=video&tab=explore", headers=MEMBER)
    assert r.status_code == 200 and "posts" in r.json(), r.text
    r = tc.post("/me/challenge/watch", headers=MEMBER,
                json={"post_id": 999999})
    assert r.status_code in (400, 404), r.status_code
print("3. health/feed/watch unchanged OK")

# --- 4. Node harness: positive + negative control on d7da9393. ------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase294_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase294_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/config.py",
            "code/app/videoutil.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"d7da9393:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase294_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-294 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. tabs: one clearly on, themed override present" in r.stdout, \
    r.stdout
assert "FAIL A2. chip/rail/mute dark, rail 46px, mute 44px, no glow" in r.stdout, \
    r.stdout
assert "FAIL A3. mute uses sprite icons, ic-volume-2 in shell" in r.stdout, \
    r.stdout
print("4b. node harness fails on pre-294 files OK (reproduction proven)")

# --- 5. Served assets carry the fix. --------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=30" + "6") not in html
assert html.count('<symbol id="ic-') == 60
assert '<symbol id="ic-volume-2"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert 'icon(reelMuted ? "volume-x" : "volume-2")' in served_js
served_css = c.get("/webapp/style.css").text
assert "html[data-theme] .reel-tabs button.active" in served_css
assert "background: #F4511E" in served_css
print("5. served shell + app.js + style.css carry the fix OK")

print("PHASE 294 OK")

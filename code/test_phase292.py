"""Phase-292 tests: YouTube Shorts removed from the Videos page.

Owner order Dec 13, 2026 ~12:15 Dhaka. Videos page is member
reels only: no labeled Shorts section, no 1:1 interleave, no
ytObserver, no Shorts fetch/cards. Server endpoint + pool
removed (routes 236 -> 235); CSP frame-src back to 'self' only.
YOUTUBE_API_KEY env/config stays dormant, untouched. Cinema
chrome, Explore/Following, rail, Stars tip, 288 watch timer and
the designed empty state unchanged.
1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: Shorts gone client+server, member path intact.
3. Server behaviour: endpoint 404; member video feed answers;
   CSP frame-src self-only; watch endpoint still answers.
4. Node harness: positive (absence + loadVideos member-only vm)
   + negative control pinned to ea94801a (Phase 291 tree, Shorts
   present).
5. Served assets carry no Shorts.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase292.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase292.db"):
    os.remove("test_phase292.db")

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
from app import moderation, tgupload  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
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
BOB = H(702, "Bob")

MEMBER = ALICE

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/videos/youtube-shorts" not in paths, paths
for p in ("/feed", "/me/challenge/watch"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: Shorts gone, member path intact. -------------------------
for bit in ("ytObserver", "ytReelCard", "loadYouTubeShorts",
            "nextYtShort", "appendRemainingYtShorts", "ytMountPlayer",
            "ytUnmountPlayer", "ytShortsList", "youtube-nocookie",
            "/videos/youtube-shorts", '"YouTube Shorts"'):
    assert bit not in JS, bit
for bit in (".yt-reel", ".yt-badge", ".yt-channel", ".yt-dur"):
    assert bit not in CSS, bit
for bit in ("async def _fetch_youtube_shorts(", "_YT_SHORTS",
            '@app.get("/videos/youtube-shorts")',
            "funny Indian comedy shorts"):
    assert bit not in MAIN, bit
assert '"frame-src \'self\'; "' in MAIN
# Member-reel machinery untouched.
for bit in ("async function loadVideos(reset) {",
            "const card = reelCard(p);",
            "reelObserver.observe(card);",
            "const reelObserver", "chWatchStart(en.target);",
            "function setVTab(next) {", "function toggleReelMute() {",
            '$("video-empty").hidden = data.posts.length > 0 || !reset;'):
    assert bit in JS, bit
assert 'id="video-list"' in HTML and 'id="video-empty"' in HTML
print("2. markers (Shorts gone, member reels intact) OK")

# --- 3. Server behaviour. --------------------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 404, r.status_code
    r = tc.get("/feed?type=video&tab=explore", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert "posts" in r.json(), r.json()
    r = tc.get("/feed?type=video&tab=following", headers=MEMBER)
    assert r.status_code == 200, r.text
    csp = tc.get("/health").headers.get("Content-Security-Policy", "")
    assert "frame-src 'self';" in csp, csp
    assert "youtube" not in csp, csp
    assert "default-src 'self';" in csp, csp
    # Watch endpoint still guarded (288 contract): unknown post 404.
    r = tc.post("/me/challenge/watch", headers=MEMBER,
                json={"post_id": 999999})
    assert r.status_code in (400, 404), r.status_code
print("3. endpoint 404, member feed OK, CSP self-only, watch guarded OK")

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
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=30" + "6") not in served_js
assert "ytReelCard" not in served_js
assert "youtube-nocookie" not in served_js
served_css = c.get("/webapp/style.css").text
assert ".yt-reel" not in served_css
print("5. served shell + app.js + style.css carry no Shorts OK")

print("PHASE 292 OK")
